import json
import shutil

import bench.run as run
from bench.rag import cut_off, rag_report


def row(mode="search", cat="fact", ok=True, model="m1", rep=0, task="t1", **kw):
    return {"model": model, "variant": "", "task": task, "cat": cat, "seconds": 2.0, "rep": rep, "mode": mode,
            "pass": ok, "checks": {"answer": ok}, "calls": [], "answer": "", "error": None, "cite": None,
            "conflict": None, "search": None, **kw}


def test_cut_off_math():
    r = {"prompt_chars": 1000, "prompt_eval_count": 250, "answer_span": [100, 200]}
    assert cut_off(r, 500) is True
    assert cut_off({**r, "answer_span": [800, 900]}, 500) is False
    assert cut_off({**r, "prompt_eval_count": None}, 500) is None
    assert cut_off(r, None) is None


def test_report_tables_and_no_clear_difference():
    rows = []
    for m in ("m1", "m2"):
        # search: 2 then 1 passes (spread 1); paste-big: 1 then 1 (spread 0); difference 1 <= 1
        rows += [row("search", model=m, rep=0, task="a"), row("search", model=m, rep=0, task="b"),
                 row("search", model=m, rep=1, task="a"), row("search", model=m, rep=1, task="b", ok=False),
                 row("paste-big", model=m, rep=0, task="a"), row("paste-big", model=m, rep=0, task="b", ok=False),
                 row("paste-big", model=m, rep=1, task="a"), row("paste-big", model=m, rep=1, task="b", ok=False)]
        rows += [row(mode, cat="conflict", model=m, conflict=o)
                 for mode, o in (("search", "doc"), ("closed-book", "memory"), ("paste-big", "both"))]
    out = rag_report(rows)
    assert out.count("no clear difference") == 2
    heads = [out.index(h) for h in ("### Made-up set", "### paste-default failures", "### Conflict")]
    assert heads == sorted(heads)
    conflict = out[heads[2]:]
    assert conflict.index("closed-book") < conflict.index("| search |") < conflict.index("paste-big")
    assert "| `m1` | closed-book | 0 | 1 | 0 | 0 |" in conflict


def reps(mode, per_rep):
    return [row(mode, rep=i, task=f"t{j}", ok=j < n) for i, n in enumerate(per_rep) for j in range(max(per_rep) + 1)]


def verdict(search, big):
    out = rag_report(reps("search", search) + reps("paste-big", big))
    return next(ln for ln in out.splitlines() if "search vs paste-big" in ln)


def test_verdict_one_per_rep_gap_is_not_called():
    # search 3,2 vs paste-big 2,1: gap 1 every rep, spread 1
    assert "no clear difference" in verdict([3, 2], [2, 1])


def test_verdict_one_rep_is_not_called():
    assert "no clear difference (only 1 rep)" in verdict([5], [0])


def test_report_clear_difference():
    line = verdict([6, 6], [2, 3])  # mean gap 3.5 per rep, spread 1
    assert "+3.5 passes per rep" in line and "spread 1" in line and "no clear" not in line
    line = verdict([1, 1], [4, 4])  # paste-big better, spread 0 with 2 identical reps
    assert "-3.0 passes per rep" in line and "no clear" not in line


def test_report_counts_timeouts_and_context_errors():
    rows = [row("paste-big", ok=False, error="timeout after 900s"),
            row("paste-big", ok=False, error="ValueError: input length exceeds context"),
            row("paste-big")]
    line = next(ln for ln in rag_report(rows).splitlines() if "| paste-big |" in ln)
    cells = [c.strip() for c in line.strip("|").split("|")]
    assert cells[3] == "1/3" and cells[-6:-3] == ["1", "1", "2.0"]


def test_report_search_stats_columns():
    s = {"searched": True, "n_searches": 2, "first_query_has_key": False, "requery_after_miss": True}
    rows = [row("search", search=s), row("search", search={**s, "first_query_has_key": True, "requery_after_miss": None}),
            row("paste-big")]
    lines = rag_report(rows).splitlines()
    assert next(l for l in lines if "| search |" in l).endswith("| 2/2 | 1/2 | 1/1 |")
    assert next(l for l in lines if "| paste-big |" in l).endswith("| - | - | - |")


def test_report_handles_rows_missing_paste_fields():
    rows = [row("paste-default", ok=False, prompt_eval_count=None, prompt_chars=900, answer_span=[1, 2]),
            row("paste-default", ok=False)]
    out = rag_report(rows)
    assert "| `m1` | 2 | 0 | 0 | 2 |" in out


def test_report_splits_paste_default_failures():
    big = row("paste-big", prompt_eval_count=500)
    cut = row("paste-default", ok=False, prompt_eval_count=250, prompt_chars=1000, answer_span=[100, 200])
    seen = row("paste-default", ok=False, prompt_eval_count=250, prompt_chars=1000, answer_span=[800, 900])
    assert "| `m1` | 2 | 1 | 1 | 0 |" in rag_report([big, cut, seen])


def test_main_report_only_writes_stub_readme(tmp_path, monkeypatch, capsys):
    (tmp_path / "examples" / "rag").mkdir(parents=True)
    shutil.copy(run.ROOT / "examples" / "rag" / "README.md", tmp_path / "examples" / "rag" / "README.md")
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run.main(["--suite", "rag", "--report-only"])
    text = (tmp_path / "examples" / "rag" / "README.md").read_text()
    assert "### Conflict" in text and text.index("bench:start") < text.index("### Conflict") < text.index("bench:end")
    # with a results file
    (tmp_path / "examples" / "rag" / "results.jsonl").write_text(json.dumps(row("paste-big", task="berths")) + "\n")
    run.main(["--suite", "rag", "--report-only"])


def test_report_ctx_column_shows_distinct_ctx_used():
    rows = [row("search", ctx_used=32768), row("paste-default", ctx_used=4096), row("paste-default", task="t2", ctx_used=32768),
            row("paste-big", ctx_used=32768), row("paste-big", task="t2"), row("closed-book", cat="conflict", conflict="doc")]
    out = rag_report(rows)
    assert "| ctx |" in out.split("\n")[2]
    assert "| `m1` | paste-default |" in out
    line = lambda mode: next(ln for ln in out.splitlines() if ln.startswith(f"| `m1` | {mode} |"))
    assert line("paste-default").split(" | ")[2] == "4096/32768"
    assert line("paste-big").split(" | ")[2] == "32768"
    assert line("search").split(" | ")[2] == "32768"


def test_report_ctx_dash_when_unrecorded_and_cutoff_note():
    out = rag_report([row("search"), row("paste-default", ok=False)])
    assert next(ln for ln in out.splitlines() if ln.startswith("| `m1` | search |")).split(" | ")[2] == "-"
    assert "approximate" in out.split("### paste-default failures")[1]
