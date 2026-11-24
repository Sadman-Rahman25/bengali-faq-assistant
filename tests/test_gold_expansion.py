"""Gold chunks expand to twins only within scope and clause (QA hunt
2026-11-24, BUG-21).

THE DEFECT. embed._dup_expand's docstring said it was inert, but the final
chunk files now carry dup_members, so every gold ref expanded to every
declared twin. A Dabi-scoped question scored recall on a Progoti chunk
(G-219 @1 on progoti_0264, G-201 @3 on progoti_0011), and because dedupe
groups by body without the heading, G-223's §5.1.8 gold set accepted the
§5.1.9 chunks dabi_2025_0215 and progoti_0243. Replaying the stored
retrieval: recall 7/12/14 of 23 at @1/@3/@5 with the inflation, 6/10/12
without.

WHAT IS CHECKED
  - a manual-scoped question's gold chunks are all in its manual(s);
  - every chunk a ref expands to shares that ref's clause;
  - G-223's gold set no longer holds the §5.1.9 chunks;
  - a question scoped to no single manual (any / both / ambiguous) still
    accepts the same-clause twin in the other manual -- the expansion is
    limited, not removed.

CONVENTION 3. The canary expands without the limits, as before, and
requires a Dabi-scoped question to collect a chunk from another manual.

Reads the local corpus and gold; no index, no embedder.

Runs standalone (python tests/test_gold_expansion.py) or under pytest.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import embed  # noqa: E402
import retrieval_eval as RE  # noqa: E402
from dedupe import clause_of  # noqa: E402

_STATE = {}


def setup_module(_module):
    os.chdir(ROOT)


def _data():
    if not _STATE:
        os.chdir(ROOT)
        corpus = embed.load_corpus()
        qs = embed.load_questions(RE.GOLD_DEFAULT)
        _STATE.update(corpus=corpus, qs=qs,
                      by_id={c["chunk_id"]: c for c in corpus},
                      manuals={embed.manual_of(c) for c in corpus},
                      st=embed.gold_scoreability(qs, corpus))
    return _STATE


def _gold(qid, st):
    facts = st[qid]["facts"]
    return set().union(*facts.values()) if facts else set()


def test_scoped_gold_stays_in_scope():
    d = _data()
    bad = {}
    for q in d["qs"]:
        scope = embed.scope_manuals(q, d["manuals"])
        if scope is None:
            continue
        out = {c for c in _gold(q["id"], d["st"])
               if embed.manual_of(d["by_id"][c]) not in scope}
        if out:
            bad[q["id"]] = sorted(out)
    assert not bad, bad


def test_a_twin_counts_only_for_the_same_clause():
    d = _data()
    bad = []
    for c in d["corpus"]:
        for t in embed._dup_expand(c["chunk_id"], d["by_id"]):
            if clause_of(d["by_id"][t]) != clause_of(c):
                bad.append((c["chunk_id"], t))
    assert not bad, bad[:5]


def test_g223_does_not_accept_the_neighbouring_clause():
    d = _data()
    gold = _gold("G-223", d["st"])
    assert gold and not gold & {"dabi_2025_0215", "progoti_0243"}, sorted(gold)


def test_unscoped_questions_still_accept_the_twin():
    d = _data()
    found = 0
    for q in d["qs"]:
        if embed.scope_manuals(q, d["manuals"]) is not None:
            continue
        gold = _gold(q["id"], d["st"])
        for c in gold:
            twins = {t for t in d["by_id"][c].get("dup_members") or []
                     if t in d["by_id"]
                     and clause_of(d["by_id"][t]) == clause_of(d["by_id"][c])}
            assert twins <= gold, (q["id"], c, twins - gold)
            found += len(twins)
    assert found, "no unscoped question has a same-clause twin to test with"


def canary():
    d = _data()
    leaked = []
    for q in d["qs"]:
        scope = embed.scope_manuals(q, d["manuals"])
        if not scope:
            continue
        for c in _gold(q["id"], d["st"]):
            for t in d["by_id"][c].get("dup_members") or []:   # the old rule
                if t in d["by_id"] and \
                        embed.manual_of(d["by_id"][t]) not in scope:
                    leaked.append((q["id"], t))
    hit = bool(leaked)
    print("  canary unlimited_expansion  out-of-scope twins it would add: %d "
          "(e.g. %s)  [%s]" % (len(leaked), leaked[:2],
                               "DETECTED" if hit else "MISSED"))
    return hit


def test_canary_fires():
    assert canary()


def main():
    setup_module(None)
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("  PASS", name)
            except AssertionError as e:
                fails += 1
                print("  FAIL", name, "--", str(e)[:300])
    print("\nPASS" if not fails else "\nFAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
