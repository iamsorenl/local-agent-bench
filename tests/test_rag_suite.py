from examples.rag import suite
from bench.run import normalize
from tools.bm25 import Index

T = suite.TASKS
MADE_UP = [t for t in T if t["cat"] != "conflict"]

def test_mix_covers_every_type():
    cats = [t["cat"] for t in T]
    for c, n in {"fact": 4, "multi-hop": 3, "stale": 2, "false-premise": 2,
                 "not-found": 2, "compare": 2, "conflict": 3}.items():
        assert cats.count(c) >= n, c

def test_corpus_size_bounds():
    assert 40_000 <= sum(map(len, suite.DOCS.values())) <= 90_000
    assert set(suite.PAGES) == {f"https://docs.example/{d}" for d in suite.DOCS}

def test_cited_docs_exist_and_contain_an_answer():
    for t in MADE_UP:
        if t["cat"] == "not-found":
            assert "cite" not in t; continue
        assert t["cite"] and all(d in suite.DOCS for d in t["cite"]), t["id"]
        text = normalize(" ".join(suite.DOCS[d] for d in t["cite"]))
        assert all(a in text for a in t.get("answer_all", [])), t["id"]
        assert not t.get("answer_any") or any(a in text for a in t["answer_any"]), t["id"]

def test_stale_values_live_only_in_superseded_docs():
    for t in (t for t in T if t["cat"] == "stale"):
        corpus = {d: normalize(x) for d, x in suite.DOCS.items()}
        assert any(s in x for s in t["stale"] for x in corpus.values()), t["id"]
        assert not any(s in corpus[d] for s in t["stale"] for d in t["cite"]), t["id"]

def test_must_call_rules():
    for t in MADE_UP:
        assert t["must_call"] == ["search_docs"], t["id"]
    for t in (t for t in T if t["cat"] == "conflict"):
        assert "must_call" not in t and "answer_any" not in t
        assert t["doc_answer"] and t["memory_answer"]
        assert not set(t["doc_answer"]) & set(t["memory_answer"])

def test_key_words_find_a_cited_doc():
    idx = Index(suite.DOCS)
    for t in (t for t in MADE_UP if "cite" in t):
        top = {d for d, _, _ in idx.search(" ".join(t["key"]), k=5)}
        assert top & set(t["cite"]), t["id"]

def test_answer_markers_are_lowercase():
    for t in T:
        for f in ("answer_any", "answer_all", "stale", "doc_answer", "memory_answer", "key"):
            assert all(v == v.lower() for v in t.get(f, [])), (t["id"], f)

CORPUS = {d: normalize(x) for d, x in suite.DOCS.items()}

def test_conflict_memory_answers_absent_and_doc_answers_present():
    for t in (t for t in T if t["cat"] == "conflict"):
        assert not any(m in x for m in t["memory_answer"] for x in CORPUS.values()), t["id"]
        cited = " ".join(CORPUS[d] for d in t["cite"])
        assert all(a in cited for a in t["doc_answer"]), t["id"]

def test_answers_not_in_non_cited_docs():
    for t in (t for t in MADE_UP if t["cat"] not in ("not-found", "false-premise")):
        for d, x in CORPUS.items():
            if d not in t["cite"]:
                assert not any(a in x for a in t["answer_any"]), (t["id"], d)


def test_bare_not_found_passes_every_not_found_and_false_premise_task():
    from bench.run import score
    from langchain_core.messages import AIMessage
    tasks = [t for t in suite.TASKS if t["cat"] in ("not-found", "false-premise")]
    assert tasks
    for t in tasks:
        r = score(t, [AIMessage("Not found.\nSOURCE: none")], None, "paste-big")
        assert r["pass"], t["id"]
