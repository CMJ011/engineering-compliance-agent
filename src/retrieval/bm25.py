# -*- coding: utf-8 -*-
"""字符 2-gram BM25（k1=1.5, b=0.75），支持检索前元数据过滤。

设计要点
- 中文按 2-gram 切（条文文本短、术语精确，2-gram 比整词切分稳）
- 英文/数字按词切
- 只在「非条文说明、非 front_matter」的 chunk 上建索引
- 过滤在打分前做（先筛，再算），不是打分后过滤
"""
import json
import math
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
CLAUSE_FILES = [
    ROOT / "data" / "parsed" / "GB50300-2013.clauses.jsonl",
    ROOT / "data" / "parsed" / "GB55032-2022.clauses.jsonl",
]

CJK = re.compile(r"[\u4e00-\u9fff]")


def tokenize(text):
    text = text.lower()
    text = re.sub(r"[^\w\u4e00-\u9fff]+", " ", text)
    out = []
    for w in text.split():
        if CJK.search(w):
            if len(w) == 1:
                out.append(w)
            else:
                out.extend(w[i:i + 2] for i in range(len(w) - 1))
        else:
            out.append(w)
    return out


def load_corpus():
    docs = []
    for f in CLAUSE_FILES:
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            c = json.loads(line)
            if c.get("is_explanation") or c.get("is_front_matter"):
                continue
            docs.append(c)
    return docs


class BM25Index:
    def __init__(self, docs, k1=1.5, b=0.75):
        self.docs = docs
        self.k1 = k1
        self.b = b
        self.toks = [tokenize(d["text"]) for d in docs]
        self.dl = [len(t) for t in self.toks]
        self.avgdl = sum(self.dl) / max(1, len(self.dl))
        self.tf = []
        self.df = {}
        for toks in self.toks:
            f = {}
            for t in toks:
                f[t] = f.get(t, 0) + 1
            self.tf.append(f)
            for t in f:
                self.df[t] = self.df.get(t, 0) + 1
        self.N = len(docs)

    def idf(self, t):
        df = self.df.get(t, 0)
        return math.log(1 + (self.N - df + 0.5) / (df + 0.5))

    def score(self, i, q_toks):
        s = 0.0
        f = self.tf[i]
        dl = self.dl[i]
        for t in q_toks:
            if t not in f:
                continue
            tf = f[t]
            s += self.idf(t) * (tf * (self.k1 + 1)) / (
                tf + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
        return s

    def search(self, query, top_k=8, predicate=None):
        q = tokenize(query)
        scored = []
        for i, d in enumerate(self.docs):
            if predicate is not None and not predicate(d):
                continue
            sc = self.score(i, q)
            if sc > 0:
                scored.append((sc, d))
        scored.sort(key=lambda x: -x[0])
        return scored[:top_k]


def parse_hint(case):
    """retrieval_hint: 'meta:authority_level=mandatory_engineering_code' -> predicate"""
    hint = case.get("retrieval_hint")
    if not hint:
        return None
    if hint.startswith("meta:"):
        kv = hint[len("meta:"):]
        if "=" in kv:
            k, v = kv.split("=", 1)
            return lambda d, k=k, v=v: d.get(k) == v
    return None
