"""Stdlib BM25 over paragraph-packed passages, for the rag suite's search_docs tool."""
import math
import re
from collections import Counter

STOP = {"the", "a", "an", "of", "in", "on", "for", "to", "is", "what", "who", "when",
        "how", "and", "or", "does", "did", "do"}
K1, B = 1.5, 0.75


def tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP]


def chunk(doc_id: str, text: str, size: int = 600) -> list[tuple[str, str]]:
    """Pack whole paragraphs up to ~size chars; an oversized paragraph stays alone."""
    passages: list[str] = []
    for para in filter(None, (p.strip() for p in text.split("\n\n"))):
        if passages and len(passages[-1]) + len(para) + 2 <= size:
            passages[-1] += "\n\n" + para
        else:
            passages.append(para)
    return [(doc_id, p) for p in passages]


class Index:
    def __init__(self, docs: dict[str, str]):
        self.passages = [c for doc_id, text in docs.items() for c in chunk(doc_id, text)]
        self.tf = [Counter(tokens(p)) for _, p in self.passages]
        self.lens = [sum(tf.values()) for tf in self.tf]
        self.avg = sum(self.lens) / len(self.lens) if self.lens else 0.0
        self.df = Counter(t for tf in self.tf for t in tf)

    def search(self, query: str, k: int = 5) -> list[tuple[str, str, float]]:
        n = len(self.passages)
        scored = []
        for (doc_id, passage), tf, length in zip(self.passages, self.tf, self.lens):
            score = 0.0
            for t in set(tokens(query)):
                if t in tf:
                    idf = math.log(1 + (n - self.df[t] + 0.5) / (self.df[t] + 0.5))
                    score += idf * tf[t] * (K1 + 1) / (tf[t] + K1 * (1 - B + B * length / self.avg))
            if score > 0:
                scored.append((doc_id, passage, score))
        return sorted(scored, key=lambda h: h[2], reverse=True)[:k]
