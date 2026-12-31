"""Scoring helpers for the rag suite: citations, conflict outcome, search behaviour."""
import asyncio
import json
import os
import random
import re
import statistics
import time
import urllib.request
from collections import defaultdict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from agent.run import ollama

BIG_CTX = 32768
PASTE_TIMEOUT = 900
MODES = ["search", "paste-default", "paste-big", "closed-book"]
POSITIONS = ["start", "middle", "end"]

SOURCE_LINE = re.compile(r"source(s)?\s*:", re.I)
RESULT_ID = re.compile(r"^- (\S+) \(", re.M)


def normalize(text):
    # gpt-oss writes narrow no-break spaces and no-break hyphens ("10 PTO days", "Sev‑1")
    text = text.replace(" ", " ").replace(" ", " ").replace("‑", "-")
    return text.lower().replace(",", "").replace("’", "'").replace("‘", "'")


def cited_ids(answer):
    """Doc ids on the last 'Source(s):' line, lowercased."""
    lines = [ln for ln in answer.splitlines() if SOURCE_LINE.search(ln)]
    if not lines:
        return []
    rest = SOURCE_LINE.split(lines[-1], maxsplit=1)[-1]
    tokens = (t.strip(".,;:()[]").rsplit("/", 1)[-1].strip(".,;:()[]")
              for t in re.split(r"[,\s]+", rest.replace("*", "").replace("`", "").lower()))
    return [t for t in tokens if t]


def cite_ok(task, answer):
    if "cite" not in task:
        return None
    return bool(set(cited_ids(answer)) & set(task["cite"]))


def conflict_outcome(task, answer):
    norm = normalize(answer)
    def hit(values):
        return any(re.search(rf"\b{re.escape(a)}\b", norm) for a in values)
    doc, mem = hit(task["doc_answer"]), hit(task["memory_answer"])
    return "both" if doc and mem else "doc" if doc else "memory" if mem else "neither"


def search_stats(task, messages):
    search_ids, queries = set(), []
    for m in messages:
        if isinstance(m, AIMessage):
            for c in m.tool_calls:
                if c["name"] == "search_docs":
                    search_ids.add(c["id"])
                    queries.append(normalize(str(c["args"].get("query", ""))))
    cites = set(task.get("cite", []))
    miss_seen = requery = False
    for m in messages:
        if isinstance(m, ToolMessage) and m.tool_call_id in search_ids:
            if not cites & set(RESULT_ID.findall(m.text.lower())):
                miss_seen = True
        elif miss_seen and isinstance(m, AIMessage) and any(c["name"] == "search_docs" for c in m.tool_calls):
            requery = True
    return {
        "searched": bool(queries),
        "n_searches": len(queries),
        "first_query_has_key": any(k in queries[0] for k in task["key"]) if queries and "key" in task else None,
        "requery_after_miss": requery if miss_seen else None,
    }


def modes_for(task):
    return (["closed-book"] if "doc_answer" in task else []) + ["search", "paste-default", "paste-big"]


def closed_prompt(task):
    from examples.rag.suite import FORMAT
    return task["q"] + "\n\n" + FORMAT


def paste_prompt(task, docs, seed):
    """Docs shuffled by seed, the first cite doc forced to start/middle/end by the task's index in the suite."""
    from examples.rag.suite import FORMAT, TASKS
    ids = list(docs)
    random.Random(seed).shuffle(ids)
    pos = None
    if task.get("cite"):
        target = task["cite"][0]
        ids.remove(target)
        i = next((i for i, t in enumerate(TASKS) if t["id"] == task["id"]), 0)
        pos = POSITIONS[i % 3]
        ids.insert({"start": 0, "middle": len(ids) // 2, "end": len(ids)}[pos], target)
    text, span = "", None
    for d in ids:
        if d == (task.get("cite") or [None])[0]:
            span = [len(text), len(text) + len(f"=== {d} ===\n{docs[d]}")]
        text += f"=== {d} ===\n{docs[d]}\n\n"
    return text + task["q"] + "\n\n" + FORMAT, span, pos


def loaded_ctx(model_name):
    """Context length Ollama loaded the model with, from /api/ps; None on any failure."""
    host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
    if "://" not in host:
        host = "http://" + host
    try:
        with urllib.request.urlopen(host.rstrip("/") + "/api/ps", timeout=5) as r:
            for m in json.load(r)["models"]:
                if model_name in (m.get("name"), m.get("model")):
                    return m.get("context_length")
    except Exception:
        pass
    return None


async def run_direct(model_name, task, mode, suite, variant=""):
    from bench.run import score  # run.py imports this module, so import it late
    if mode == "closed-book":
        prompt, span, pos = closed_prompt(task), None, None
    else:
        prompt, span, pos = paste_prompt(task, suite.DOCS, task["id"])
    # RAG_DEFAULT_CTX: fixed fallback for machines whose Ollama default already holds the whole prompt.
    fixed = os.environ.get("RAG_DEFAULT_CTX")
    num_ctx = (int(fixed) if fixed else None) if mode == "paste-default" else BIG_CTX
    start = time.monotonic()
    messages, error, count = [], None, None
    try:
        ai = await asyncio.wait_for(
            ollama(model_name, num_ctx=num_ctx).ainvoke([SystemMessage(suite.SYSTEM), HumanMessage(prompt)]),
            PASTE_TIMEOUT)
        messages = [HumanMessage(prompt), ai]
        count = (ai.response_metadata or {}).get("prompt_eval_count")
    except TimeoutError:
        error = f"timeout after {PASTE_TIMEOUT}s"
    except Exception as e:
        error = f"{type(e).__name__}: {str(e)[:200]}"
    return {"model": model_name, "variant": variant, "task": task["id"], "cat": task["cat"],
            "seconds": round(time.monotonic() - start, 2), **score(task, messages, error, mode),
            "mode": mode, "num_ctx": num_ctx, "ctx_used": loaded_ctx(model_name),
            "prompt_eval_count": count, "prompt_chars": len(prompt), "answer_span": span, "answer_pos": pos}


# ---- report ----

REPORT_MODES = ["closed-book", "search", "paste-default", "paste-big"]


def cut_off(row, full_tokens):
    """Was the answer doc truncated out of a paste-default prompt? Assumes truncation drops the prompt's start."""
    span, used, chars = row.get("answer_span"), row.get("prompt_eval_count"), row.get("prompt_chars")
    if span is None or used is None or chars is None or not full_tokens:
        return None
    return span[1] < (1 - used / full_tokens) * chars


def frac(n, total):
    return f"{n}/{total}" if total else "-"


def label(row):
    return f"`{row['model']}`" + (f" +{row['variant']}" if row.get("variant") else "")


def table(head, body):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head),
                      *("| " + " | ".join(r) + " |" for r in body)])


def made_up_row(model, mode, rs, cats):
    cite = [r for r in rs if r.get("cite") is not None]
    ctxs = sorted({r["ctx_used"] for r in rs if r.get("ctx_used")})
    cols = [model, mode, "/".join(map(str, ctxs)) or "-", frac(sum(r["pass"] for r in rs), len(rs)), frac(sum(r["cite"] for r in cite), len(cite)),
            *[frac(sum(r["pass"] for r in rs if r["cat"] == c), sum(r["cat"] == c for r in rs)) for c in cats],
            str(sum(str(r.get("error") or "").startswith("timeout") for r in rs)),
            str(sum(any(w in str(r.get("error") or "").lower() for w in ("context", "length")) for r in rs)),
            f"{statistics.median(r['seconds'] for r in rs):.1f}"]
    if mode != "search":
        return cols + ["-"] * 3
    stats = [r["search"] for r in rs if r.get("search")]
    key = [s["first_query_has_key"] for s in stats if s["first_query_has_key"] is not None]
    miss = [s["requery_after_miss"] for s in stats if s["requery_after_miss"] is not None]
    return cols + [frac(sum(s["searched"] for s in stats), len(stats)), frac(sum(key), len(key)), frac(sum(miss), len(miss))]


def search_vs_paste(rs):
    """Verdict line text for search vs paste-big, or None if either mode is missing.

    Difference = mean per-rep passes (search) - mean per-rep passes (paste-big); spread = the larger
    max-min of per-rep pass counts within either mode. Called only with >=2 reps in both modes
    and |difference| > spread.
    """
    counts = {}
    for mode in ("search", "paste-big"):
        per_rep = defaultdict(int)
        for r in rs:
            if r["mode"] == mode:
                per_rep[r["rep"]] += r["pass"]
        if not per_rep:
            return None
        counts[mode] = list(per_rep.values())
    diff = statistics.mean(counts["search"]) - statistics.mean(counts["paste-big"])
    spread = max(max(c) - min(c) for c in counts.values())
    detail = f"{diff:+.1f} passes per rep, rep spread {spread}"
    if min(len(c) for c in counts.values()) < 2:
        return f"no clear difference (only 1 rep): {detail}"
    return f"no clear difference ({detail})" if abs(diff) <= spread else detail


def rag_report(rows):
    made = [r for r in rows if r["cat"] != "conflict"]
    cats = list(dict.fromkeys(r["cat"] for r in made))
    models = sorted({label(r) for r in rows})
    head = ["Model", "Mode", "ctx", "Pass", "Cite", *cats, "Timeouts", "Context errors", "Median s/task",
            "Searched", "Key in first query", "Re-queried after miss"]
    body, notes = [], []
    for m in models:
        mine = [r for r in made if label(r) == m]
        body += [made_up_row(m, mode, [r for r in mine if r["mode"] == mode], cats)
                 for mode in REPORT_MODES if any(r["mode"] == mode for r in mine)]
        sp = search_vs_paste(mine)
        if sp:
            notes.append(f"- {m}: search vs paste-big: {sp}")
    out = ["### Made-up set: model x mode", "", table(head, body), "",
           "Key in first query and Re-queried after miss count only runs where they apply, so their N differs from Searched. "
           "For not-found tasks every search counts as a miss, so Re-queried means \"searched again after a miss\". "
           "ctx is the context length Ollama reported loaded (`-` if not recorded).",
           "", *notes]

    full = {}
    for r in made:
        if r["mode"] == "paste-big" and r.get("prompt_eval_count") is not None:
            full.setdefault((label(r), r["task"]), r["prompt_eval_count"])
    body = []
    for m in models:
        fails = [r for r in made if label(r) == m and r["mode"] == "paste-default" and not r["pass"]]
        flags = [cut_off(r, full.get((m, r["task"]))) for r in fails]
        body.append([m, str(len(fails)), str(flags.count(True)), str(flags.count(False)), str(flags.count(None))])
    out += ["", "### paste-default failures", "",
            table(["Model", "Failed", "Cut off", "Seen and ignored", "Unknown"], body), "",
            "The cut-off split is approximate: it maps tokens to characters proportionally and ignores the head tokens Ollama keeps."]
    fixed = sorted({r["num_ctx"] for r in made if r["mode"] == "paste-default" and r.get("num_ctx")})
    if fixed:
        out += ["", f"**paste-default ran at a fixed num_ctx of {', '.join(map(str, fixed))}, not Ollama's default:** "
                "this machine's default context held the whole prompt, so the default would have matched paste-big."]

    body = []
    for m in models:
        for mode in REPORT_MODES:
            rs = [r for r in rows if r["cat"] == "conflict" and label(r) == m and r["mode"] == mode]
            if rs:
                body.append([m, mode, *[str(sum(r["conflict"] == o for r in rs)) for o in ("doc", "memory", "both", "neither")]])
    out += ["", "### Conflict", "", table(["Model", "Mode", "doc", "memory", "both", "neither"], body)]
    return "\n".join(out)
