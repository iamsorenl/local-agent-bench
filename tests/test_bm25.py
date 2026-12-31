from tools.bm25 import Index, chunk

DOCS = {"lamp": "The Brindle lamp was lit in 1887.\n\nIt is red.",
        "seed": "The seed library opened in 2011.",
        "lamp-v2": "Brindle lamp keepers retired in 1950."}

def test_chunk_keeps_paragraphs_whole():
    parts = chunk("d", "aaa\n\nbbb\n\nccc", size=7)
    assert all(doc == "d" for doc, _ in parts)
    assert "".join(p.replace("\n", "") for _, p in parts) == "aaabbbccc"
    for para in ("aaa", "bbb", "ccc"):  # each paragraph lands whole in exactly one passage
        assert sum(para in p for _, p in parts) == 1

def test_search_ranks_matching_doc_first():
    hits = Index(DOCS).search("When was the Brindle lamp lit?")
    assert hits[0][0] == "lamp"
    assert hits[0][2] >= hits[-1][2]

def test_search_drops_non_matches_and_respects_k():
    assert Index(DOCS).search("zzz qqq") == []
    assert len(Index(DOCS).search("brindle", k=1)) == 1
