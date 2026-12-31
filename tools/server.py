"""MCP tool server. Every tool registered below is picked up by the agent automatically.

Normally it serves web_search, read_page and calculator. When BENCH_OFFLINE=1 and the suite defines DOCS
(examples/rag), it serves search_docs and read_page instead. Every function stays importable either way."""
import ast
import importlib
import operator
import os
import time
from urllib.parse import urlparse

import trafilatura
from ddgs import DDGS
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from tools.bm25 import Index

mcp = FastMCP("tools", log_level="WARNING")

PAGE_CHARS = 5000
OFFLINE = os.environ.get("BENCH_OFFLINE") == "1"  # serve recorded results instead of the live web
if OFFLINE:
    from bench import fixtures
    # BENCH_SUITE=<name> serves examples/<name>/suite.py instead of the main benchmark's fixtures
    SUITE = os.environ.get("BENCH_SUITE")
    data = importlib.import_module(f"examples.{SUITE}.suite") if SUITE else fixtures
DOCS = OFFLINE and hasattr(data, "DOCS")
if DOCS:
    INDEX = Index(data.DOCS)

# TOOL_HINTS=1 adds one sentence to each description. The benchmark uses it to test whether wording changes behavior.
HINTS = os.environ.get("TOOL_HINTS") == "1"
SEARCH_DOC = "Search the web. Returns up to 5 results with title, url and snippet."
READ_DOC = "Read a web page as plain text, 5000 characters at a time. Use offset to read further."
if HINTS:
    SEARCH_DOC += " Snippets are short and often miss the answer; call read_page on a result url for details."
    READ_DOC += " You can open any http(s) url with this tool, including ones from search results."


def untrusted(text: str) -> str:
    # Web content is data, not instructions. The system prompt tells the model so.
    return f"<untrusted>\n{text}\n</untrusted>"


# All three tools only read. The web ones reach outside the machine; the calculator does not.
WEB = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=True)
LOCAL = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)


def web_search(query: str) -> str:
    for attempt in range(3):
        try:
            hits = fixtures.search(query, data.SEARCH) if OFFLINE else DDGS().text(query, max_results=5)
            break
        except Exception as e:  # ddgs rate-limits under load
            if attempt == 2:
                return f"search failed: {e}"
            time.sleep(2 ** attempt)
    lines = [f"- {h['title']}\n  {h['href']}\n  {h['body']}" for h in hits]
    return untrusted("\n".join(lines) or "no results")


def read_page(url: str, offset: int = 0) -> str:
    if urlparse(url).scheme not in ("http", "https"):
        return "only http(s) urls are allowed"
    if OFFLINE:
        text = data.PAGES.get(url)
    else:
        html = trafilatura.fetch_url(url)
        text = trafilatura.extract(html) if html else None
    if not text:
        return f"could not read {url}"
    return untrusted(clip(text, offset))


def search_docs(query: str) -> str:
    hits = INDEX.search(query, k=5)
    lines = [f"- {i} (https://docs.example/{i})\n  {passage}" for i, passage, _ in hits]
    return untrusted("\n".join(lines) or "no results")


def clip(text: str, offset: int) -> str:
    offset = max(0, offset)
    chunk = text[offset:offset + PAGE_CHARS]
    if not chunk:
        return "[end of page]"
    end = offset + len(chunk)
    if end < len(text):
        chunk += f"\n[{len(text) - end} more characters, call again with offset={end}]"
    return chunk


OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
    ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos,
}


def _eval(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("exponent too large")
        return OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        return OPS[type(node.op)](_eval(node.operand))
    raise ValueError("only numbers and + - * / // % ** are allowed")


def calculator(expression: str) -> str:
    """Evaluate arithmetic, e.g. '0.175 * 2340'. Numbers and + - * / // % ** only."""
    try:
        return str(_eval(ast.parse(expression, mode="eval").body))
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError) as e:
        return f"error: {e}"


if DOCS:
    mcp.tool(description="Search the internal docs. Returns up to 5 passages with doc id and url. "
                         "Call read_page on the url for the full doc.", annotations=LOCAL)(search_docs)
else:
    mcp.tool(description=SEARCH_DOC, annotations=WEB)(web_search)
mcp.tool(description=READ_DOC, annotations=WEB)(read_page)
if not DOCS:  # tool order is part of the prompt: keep web_search, read_page, calculator as in the published runs
    mcp.tool(annotations=LOCAL)(calculator)


if __name__ == "__main__":
    mcp.run()
