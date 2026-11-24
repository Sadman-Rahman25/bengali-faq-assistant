"""Identical Dabi/Progoti twins are cited by a fixed rule (QA hunt 2026-11-24,
BUG-40).

Twins score identically and retrieve.search ranked with numpy's default
argsort, so which manual got cited depended on array internals: the local
and deployed indexes (one row apart) disagreed on 104 of 260 twin pairs.
With a stable sort the earlier row wins, in every index that shares the
row order. Checked on the deployed index (tracked in git): searching with a
twin's own vector cites the earlier row of the pair. No embedding call: the
vector is given. CONVENTION 3: the canary shows the default sort putting the
later twin first for some pair.
"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import retrieve  # noqa: E402

_IX = {}


def _ix():
    if not _IX:
        _IX["ix"] = retrieve.Index(ROOT / "deploy/out/index_gemini_v2")
    return _IX["ix"]


def _pairs(ix, n=40):
    by_group = {}
    for i, m in enumerate(ix.meta):
        if m.get("dup_group"):
            by_group.setdefault(m["dup_group"], []).append(i)
    out = []
    for rows in by_group.values():
        if len(rows) == 2 and ix.meta[rows[0]]["manual_id"] != \
                ix.meta[rows[1]]["manual_id"] and \
                np.array_equal(ix.D[rows[0]], ix.D[rows[1]]):
            out.append(tuple(rows))
    return out[:n]


def test_the_earlier_twin_is_cited():
    ix = _ix()
    pairs = _pairs(ix)
    assert pairs
    bad = []
    for a, b in pairs:
        hits = ix.search(ix.meta[a]["index_text"][:80], k=5, qv=ix.D[a])
        ids = [h["chunk_id"] for h in hits]
        if ix.meta[b]["chunk_id"] in ids and ix.meta[a]["chunk_id"] not in ids:
            bad.append((ix.meta[a]["chunk_id"], ix.meta[b]["chunk_id"]))
    assert not bad, bad[:5]


def canary():
    ix = _ix()
    later_first = 0
    for a, b in _pairs(ix, n=10**6):
        order = list(np.argsort(-(ix.D @ ix.D[a])))
        later_first += order.index(b) < order.index(a)
    hit = later_first > 0
    print("  canary default_argsort  later twin first in %d pair(s)  [%s]"
          % (later_first, "DETECTED" if hit else "MISSED"))
    return hit


def test_canary_fires():
    assert canary()


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("  PASS", name)
            except AssertionError as e:
                fails += 1
                print("  FAIL", name, "--", e)
    sys.exit(1 if fails else 0)
