from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from bench.rag import cited_ids, cite_ok, conflict_outcome, search_stats
from bench.run import score

def call(name, id="a", **args):
    return {"name": name, "args": args, "id": id, "type": "tool_call"}

FACT = dict(id="f", cat="fact", q="q", answer_any=["1887"], cite=["lamp"], key=["brindle"], must_call=["search_docs"])
STALE = dict(id="s", cat="stale", q="q", answer_any=["14 days"], stale=["30 days"], cite=["policy-v2"], must_call=["search_docs"])
CONF = dict(id="c", cat="conflict", q="q", doc_answer=["lyon"], memory_answer=["paris"])

def test_cited_ids_parses_formats():
    assert cited_ids("It was 1887.\n**Source:** `lamp`") == ["lamp"]
    assert cited_ids("x\nsources: lamp, lamp-v2") == ["lamp", "lamp-v2"]
    assert cited_ids("no citation here") == []
    assert cited_ids("x\nSOURCE: lamp.") == ["lamp"]
    assert cited_ids("x\nSOURCE: https://docs.example/lamp") == ["lamp"]
    assert cited_ids("x\nSource: (lamp), [seed];") == ["lamp", "seed"]
    assert cite_ok(FACT, "1887\nSOURCE: seed") is False
    assert cite_ok(FACT, "1887\nSource: seed, lamp") is True
    assert cite_ok(CONF, "anything") is None

def test_stale_fails_only_without_current_value():
    msgs = lambda a: [HumanMessage("q"), AIMessage(a)]
    assert score(STALE, msgs("It was 30 days in v1, now 14 days."), mode="paste-big")["checks"]["stale"]
    assert not score(STALE, msgs("You have 30 days."), mode="paste-big")["checks"]["stale"]
    assert score(STALE, msgs("No idea"), mode="paste-big")["checks"]["stale"]

def test_must_call_skipped_outside_search():
    r = score(FACT, [HumanMessage("q"), AIMessage("1887\nSOURCE: lamp")], mode="paste-default")
    assert "called" not in r["checks"] and r["pass"] and r["cite"] is True
    assert not score(FACT, [HumanMessage("q"), AIMessage("1887")], mode="search")["pass"]

def test_conflict_outcome():
    assert conflict_outcome(CONF, "It is in Lyon.") == "doc"
    assert conflict_outcome(CONF, "Paris, though the doc says Lyon") == "both"
    assert conflict_outcome(CONF, "No idea") == "neither"
    assert conflict_outcome(CONF, "Paris") == "memory"

def test_search_stats_requery_after_miss():
    msgs = [HumanMessage("q"),
            AIMessage("", tool_calls=[call("search_docs", "a", query="old lamp")]),
            ToolMessage("<untrusted>\nno results\n</untrusted>", tool_call_id="a", name="search_docs"),
            AIMessage("", tool_calls=[call("search_docs", "b", query="brindle lamp")]),
            ToolMessage("- lamp (https://docs.example/lamp)", tool_call_id="b", name="search_docs"),
            AIMessage("1887\nSOURCE: lamp")]
    s = search_stats(FACT, msgs)
    assert s == {"searched": True, "n_searches": 2, "first_query_has_key": False, "requery_after_miss": True}

def test_search_stats_pairs_by_call_id_without_name():
    msgs = [HumanMessage("q"),
            AIMessage("", tool_calls=[call("search_docs", "a", query="Brindle")]),
            ToolMessage("no results", tool_call_id="a"),
            AIMessage("", tool_calls=[call("calc", "c", expression="1+1")]),
            ToolMessage("2", tool_call_id="c"),
            AIMessage("done")]
    s = search_stats(FACT, msgs)
    assert s == {"searched": True, "n_searches": 1, "first_query_has_key": True, "requery_after_miss": False}
    assert search_stats(FACT, [HumanMessage("q"), AIMessage("x")]) == {
        "searched": False, "n_searches": 0, "first_query_has_key": None, "requery_after_miss": None}

def _search(id, query, body):
    return [AIMessage("", tool_calls=[call("search_docs", id, query=query)]),
            ToolMessage(body, tool_call_id=id, name="search_docs")]

def test_miss_classification():
    hit = _search("a", "q1", "- lamp (https://docs.example/lamp)\n  text")
    again = _search("b", "q2", "- lamp (https://docs.example/lamp)")
    s = search_stats(FACT, [HumanMessage("q")] + hit + again + [AIMessage("x")])
    assert s["n_searches"] == 2 and s["requery_after_miss"] is None
    wrong = _search("a", "q1", "<untrusted>\n- seed (https://docs.example/seed)\n  text\n</untrusted>")
    s = search_stats(FACT, [HumanMessage("q")] + wrong + again + [AIMessage("x")])
    assert s["requery_after_miss"] is True

def test_plain_rows_have_no_rag_keys():
    from bench.tasks import TASKS
    r = score(TASKS[0], [HumanMessage("q"), AIMessage("x")])
    assert not {"cite", "conflict", "search"} & r.keys()


def test_conflict_outcome_uses_word_boundaries():
    assert conflict_outcome(CONF, "In comparison, it is in Lyon.") == "doc"
    assert conflict_outcome(CONF, "The parish is in Marseille.") == "neither"
    assert conflict_outcome(dict(CONF, doc_answer=["marseille"]), "in comparison, it is in Marseille") == "doc"
    assert conflict_outcome(CONF, "Paris, not Lyon") == "both"
