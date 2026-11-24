"""What counts as a refusal -- on the page and in metric 3 (QA hunt
2026-11-24, BUG-06).

THE DEFECT. gold_eval.is_abstention -- also app._is_abstention, the page's
"refused" label, and generate.programme_label -- matched a bare "নেই"
("there is no"). Ordinary answers say it: a full Progoti rate table was
labelled refused for "কোনো স্তরভেদ নেই", G-221's own gold fact ("…পার্থক্য
নেই") scored as a refusal, and an invented ceiling ("…ক্ষমতা তাঁর নেই")
scored as a correct abstention. Meanwhile real refusals were missed: "…এখানে
দেওয়া হয় না", "does not mention", "not found in".

WHAT IS CHECKED
  - a substantive answer that says "নেই" about something is not a refusal
    (G-221's gold fact; the stored rate table, when out/ has it);
  - the real refusals stored in out/demo_answers.jsonl -- every one the old
    bare word caught -- are still refusals, and so are the missed ones;
  - the page uses the same detector.

CONVENTION 3. The canary puts the bare "নেই" back and requires the false
refusals to return. Bengali fixtures come from gold and the stored answers;
the English ones are typed.

Runs standalone (python tests/test_abstention_detector.py) or under pytest.
"""
import json
import os
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import gold_eval as ge  # noqa: E402

DEMO = ROOT / "out/demo_answers.jsonl"
SUBSTANTIVE = "D-20261102T102749782737Z"          # a full rate table
REFUSALS = ["D-20260919T085719505193Z", "D-20260920T044922030284Z",
            "D-20260920T071058581179Z", "D-20261026T173215689544Z",
            "D-20261026T173219026673Z", "D-20261026T173029185050Z",
            "D-20261102T070105726382Z", "D-20261026T173030419203Z"]
ENGLISH_REFUSALS = ["The manual does not mention a loan ceiling for CDOs.",
                    "This information is not found in the provided context."]


def setup_module(_module):
    os.chdir(ROOT)


def _demo():
    if not DEMO.exists():
        return None
    return {json.loads(l)["id"]: json.loads(l)["answer"]
            for l in DEMO.read_text(encoding="utf-8").splitlines() if l.strip()}


def _g221_answer():
    g = yaml.safe_load((ROOT / "gold/bootstrap.yaml").read_text(encoding="utf-8"))
    q = next(q for q in g["questions"] if q["id"] == "G-221")
    return ge.fact_text(q["gold_facts"][0])


def test_saying_there_is_no_difference_is_not_a_refusal():
    assert not ge.is_abstention(_g221_answer())


def test_a_stored_substantive_answer_is_not_a_refusal():
    demo = _demo()
    if demo is None:
        print("    (skipped: no out/demo_answers.jsonl)")
        return
    assert not ge.is_abstention(demo[SUBSTANTIVE])


def test_stored_refusals_are_refusals():
    demo = _demo()
    if demo is None:
        print("    (skipped: no out/demo_answers.jsonl)")
        return
    missed = [i for i in REFUSALS if not ge.is_abstention(demo[i])]
    assert not missed, missed


def test_english_refusals_are_refusals():
    missed = [r for r in ENGLISH_REFUSALS if not ge.is_abstention(r)]
    assert not missed, missed


def test_the_page_uses_the_same_detector():
    import app
    texts = [_g221_answer()] + ENGLISH_REFUSALS
    assert [app._is_abstention(t) for t in texts] == \
        [ge.is_abstention(t) for t in texts]


def canary():
    from bn_shared import canon, canon_pattern
    bare = canon_pattern("নেই")           # নেই, by codepoint
    false_again = bool(bare.search(canon(_g221_answer())))
    print("  canary bare_nei  G-221 gold fact matches the bare word: %s  [%s]"
          % (false_again, "DETECTED" if false_again else "MISSED"))
    return false_again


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
    sys.exit(main())
