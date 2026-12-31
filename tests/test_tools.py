import asyncio

from tools.server import PAGE_CHARS, calculator, clip, mcp, read_page


def test_calculator():
    assert calculator("0.175 * 2340") == "409.5"
    assert calculator("-(2 + 3) ** 2") == "-25"
    assert calculator("1 / 0").startswith("error")
    assert calculator("9 ** 9 ** 9").startswith("error")  # would hang without the exponent cap
    assert calculator("__import__('os').system('ls')").startswith("error")
    assert calculator("2 +").startswith("error")


def test_clip_pages_through_long_text():
    text = "x" * (PAGE_CHARS * 2 + 10)
    first = clip(text, 0)
    assert f"offset={PAGE_CHARS}" in first
    last = clip(text, PAGE_CHARS * 2)
    assert last == "x" * 10
    assert clip("short", -5) == "short"
    assert clip("short", 500) == "[end of page]"


def test_read_page_rejects_non_http():
    assert read_page("file:///etc/passwd") == "only http(s) urls are allowed"


def test_every_tool_declares_all_four_hints():
    hints = ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")
    for tool in asyncio.run(mcp.list_tools()):
        assert tool.annotations, tool.name
        assert all(isinstance(getattr(tool.annotations, h), bool) for h in hints), tool.name


def in_server(code, **env):
    import os
    import subprocess
    import sys
    from pathlib import Path
    full = {k: v for k, v in os.environ.items() if k not in ("BENCH_SUITE", "BENCH_OFFLINE")}
    full.update(env)
    return subprocess.run([sys.executable, "-c", f"import asyncio, tools.server as s; {code}"],
                          env=full, cwd=Path(__file__).resolve().parent.parent,
                          capture_output=True, text=True, check=True).stdout


NAMES = "print([t.name for t in asyncio.run(s.mcp.list_tools())])"


def test_rag_suite_exposes_only_doc_tools():
    out = in_server(NAMES, BENCH_OFFLINE="1", BENCH_SUITE="rag")
    assert eval(out) == ["search_docs", "read_page"]


def test_default_suite_tools_unchanged():
    assert eval(in_server(NAMES)) == ["web_search", "read_page", "calculator"]
    assert eval(in_server(NAMES, BENCH_OFFLINE="1", BENCH_SUITE="helpdesk")) == ["web_search", "read_page", "calculator"]


def test_search_docs_returns_ids_and_urls():
    from examples.rag.suite import TASKS
    task = next(t for t in TASKS if t["cat"] == "fact")
    q = " ".join(task["key"])
    env = dict(BENCH_OFFLINE="1", BENCH_SUITE="rag")
    out = in_server(f"print(repr(s.search_docs({q!r})))", **env)
    assert eval(out).startswith("<untrusted>")
    assert task["cite"][0] in out and "https://docs.example/" in out
    assert "no results" in in_server("print(s.search_docs('zzz qqq'))", **env)


def test_ollama_default_ctx_is_omitted():
    from agent.run import ollama
    assert ollama("m", num_ctx=None).num_ctx is None
    assert ollama("m").num_ctx == 32768
