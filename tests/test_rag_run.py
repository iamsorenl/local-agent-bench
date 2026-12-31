import asyncio

import pytest
from langchain_core.messages import AIMessage

import bench.rag as rag
from bench.run import main
from bench.rag import modes_for, paste_prompt, run_direct
from examples.rag import suite

FACT = next(t for t in suite.TASKS if t["id"] == "berths")


def test_paste_prompt_has_every_doc_and_question_last():
    prompt, span, pos = paste_prompt(FACT, suite.DOCS, FACT["id"])
    assert all(f"=== {d} ===" in prompt for d in suite.DOCS)
    assert prompt.endswith(suite.FORMAT)
    assert prompt.rindex("=== ") < prompt.index(FACT["q"])
    assert prompt[span[0]:span[1]].startswith("=== south-basin ===")
    assert pos in ("start", "middle", "end")


def test_paste_order_is_seeded_per_task():
    a, b = suite.TASKS[0], suite.TASKS[1]
    assert paste_prompt(a, suite.DOCS, a["id"]) == paste_prompt(a, suite.DOCS, a["id"])
    order = lambda t: [ln for ln in paste_prompt(t, suite.DOCS, t["id"])[0].splitlines() if ln.startswith("=== ")]
    assert order(a) != order(b)


def test_answer_position_rotates():
    poss = {paste_prompt(t, suite.DOCS, t["id"])[2] for t in suite.TASKS if "cite" in t}
    assert poss == {"start", "middle", "end"}


class Fake:
    def __init__(self, reply=None, exc=None):
        self.reply, self.exc = reply, exc

    async def ainvoke(self, msgs):
        if self.exc:
            raise self.exc
        return self.reply


def patch(monkeypatch, fake):
    seen = []
    monkeypatch.setattr(rag, "ollama", lambda name, num_ctx=32768: seen.append(num_ctx) or fake)
    monkeypatch.setattr(rag, "loaded_ctx", lambda name: 4096)
    return seen


def test_run_direct_records_paste_fields(monkeypatch):
    seen = patch(monkeypatch, Fake(AIMessage("1887\nSOURCE: lamp", response_metadata={"prompt_eval_count": 4096})))
    row = asyncio.run(run_direct("m", FACT, "paste-default", suite))
    assert row["mode"] == "paste-default" and row["num_ctx"] is None and seen == [None]
    monkeypatch.setenv("RAG_DEFAULT_CTX", "4096")
    row = asyncio.run(run_direct("m", FACT, "paste-default", suite))
    assert row["num_ctx"] == 4096 and seen[-1] == 4096
    assert row["prompt_eval_count"] == 4096 and row["ctx_used"] == 4096
    assert row["answer_span"] and row["prompt_chars"] > 1000
    seen = patch(monkeypatch, Fake(AIMessage("x")))
    asyncio.run(run_direct("m", FACT, "paste-big", suite))
    assert seen == [rag.BIG_CTX]


def test_run_direct_survives_missing_metadata_and_errors(monkeypatch):
    patch(monkeypatch, Fake(AIMessage("x")))
    assert asyncio.run(run_direct("m", FACT, "closed-book", suite))["prompt_eval_count"] is None
    patch(monkeypatch, Fake(exc=ValueError("input length exceeds context")))
    row = asyncio.run(run_direct("m", FACT, "paste-big", suite))
    assert "context" in row["error"] and row["pass"] is False


def test_mode_flag_requires_rag_suite():
    with pytest.raises(SystemExit):
        main(["--mode", "search", "--report-only"])


def test_modes_for():
    conflict = next(t for t in suite.TASKS if "doc_answer" in t)
    assert len(modes_for(conflict)) == 4 and "closed-book" in modes_for(conflict)
    assert modes_for(FACT) == ["search", "paste-default", "paste-big"]


import json
import bench.run as run


def scripted(monkeypatch, calls):
    async def ask(question, model, **kw):
        calls.append((question, kw))
        return [AIMessage("1887\nSOURCE: lamp")]
    monkeypatch.setattr(run, "ask", ask)
    monkeypatch.setattr(run, "ollama", lambda name, num_ctx=32768: None)


def test_search_arm_uses_format_system_and_mode(monkeypatch):
    calls = []
    scripted(monkeypatch, calls)
    row = asyncio.run(run.run_one("m", FACT, "hints", "rag"))
    q, kw = calls[0]
    assert q.startswith(FACT["q"]) and q.endswith(suite.FORMAT)
    assert kw["system"] is suite.SYSTEM and row["mode"] == "search"


def test_non_rag_row_has_plain_question_and_no_mode(monkeypatch):
    calls = []
    scripted(monkeypatch, calls)
    t = run.TASKS[0]
    row = asyncio.run(run.run_one("m", t, "", None))
    assert calls[0][0] == t["q"] and "system" not in calls[0][1] and "mode" not in row


def drive(monkeypatch, tmp_path, mode, models=("a", "b")):
    order = []

    async def fake_one(model, task, variant, suite, m):
        order.append((model, m, task["id"]))
        return {"pass": True, "seconds": 0, "calls": [], "error": None}

    monkeypatch.setattr(run, "run_one", fake_one)
    monkeypatch.setattr(run.subprocess, "run", lambda *a, **k: None)
    asyncio.run(run.run_all(list(models), 1, None, "", suite.TASKS, tmp_path / "r.jsonl", "rag", mode))
    return order


def test_run_all_groups_by_mode_per_model(monkeypatch, tmp_path):
    order = drive(monkeypatch, tmp_path, "all")
    for model in ("a", "b"):
        ms = [m for mo, m, _ in order if mo == model]
        assert ms == sorted(ms, key=["closed-book", "search", "paste-default", "paste-big"].index)
    assert [o[0] for o in order] == sorted(o[0] for o in order)
    conflict = {t["id"] for t in suite.TASKS if "doc_answer" in t}
    assert {t for _, m, t in order if m == "closed-book"} == conflict


def test_run_all_mode_filter(monkeypatch, tmp_path):
    order = drive(monkeypatch, tmp_path, "paste-big", ("a",))
    assert {m for _, m, _ in order} == {"paste-big"} and len(order) == len(suite.TASKS)


def test_run_direct_passes_variant(monkeypatch):
    patch(monkeypatch, Fake(AIMessage("x")))
    assert asyncio.run(run_direct("m", FACT, "paste-big", suite, "hints"))["variant"] == "hints"


def stops(monkeypatch, tmp_path, suite_name, mode, tasks):
    log = []
    async def fake_one(model, task, variant, suite, m):
        log.append(("run", model, m))
        return {"pass": True, "seconds": 0, "calls": [], "error": None}
    monkeypatch.setattr(run, "run_one", fake_one)
    monkeypatch.setattr(run.subprocess, "run", lambda cmd, **k: log.append(("stop", cmd[-1])))
    asyncio.run(run.run_all(["a", "b"], 1, None, "", tasks, tmp_path / "r.jsonl", suite_name, mode))
    return log


def test_rag_unloads_model_before_each_mode(monkeypatch, tmp_path):
    log = stops(monkeypatch, tmp_path, "rag", "all", suite.TASKS[:1])
    # a fact task runs in search, paste-default, paste-big: a stop precedes each, plus the between-models stop
    assert log == [("stop", "a"), ("run", "a", "search"), ("stop", "a"), ("run", "a", "paste-default"),
                   ("stop", "a"), ("run", "a", "paste-big"), ("stop", "a"),
                   ("stop", "b"), ("run", "b", "search"), ("stop", "b"), ("run", "b", "paste-default"),
                   ("stop", "b"), ("run", "b", "paste-big"), ("stop", "b")]


def test_non_rag_stops_only_between_models(monkeypatch, tmp_path):
    log = stops(monkeypatch, tmp_path, None, "all", run.TASKS[:1])
    assert log == [("run", "a", "search"), ("stop", "a"), ("run", "b", "search"), ("stop", "b")]
