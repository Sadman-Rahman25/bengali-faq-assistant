"""FAQ coverage checks figures as whole numbers and plurals gently (QA hunt
2026-11-24, BUG-20).

Coverage stops "same product, but a fact the answer lacks". It dropped
single-digit figures ("৬ মাস" passed for the 18-month loan), covered "২০" by
200, and stripped every trailing s ("loss" -> "lo" matched "loan"). Measured
after the fix: faqmatch --measure unchanged, 74 of 123 should-match
questions still get their answer, 0 a wrong one.
CONVENTION 3: the canary is the old rule covering 20 with 200.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import faqmatch as fm  # noqa: E402


def test_figures_are_whole_numbers():
    assert "6" in fm.content_words("loan of 6 months")
    assert not fm._covered("6", "loan of 18 months")
    assert not fm._covered("20", "a fee of 200 taka")
    assert fm._covered("200", "a fee of 200 taka")


def test_a_plural_loses_one_s():
    assert not fm._covered("loss", "loan rules")
    assert fm._covered("loans", "loan rules")
    assert fm._covered("class", "class rules")


def test_either_i_reaches_the_answer():
    """গবাদিপ্রাণি (the manuals) and গবাদিপ্রাণী (the FAQ since the wording
    review): either spelling is covered by the other, and nothing else
    is covered by the fold."""
    def row(q):
        return {"question_bn": q, "answer_bn": "", "question_en": "",
                "answer_en": ""}
    assert fm.uncovered("গবাদিপ্রাণি সুরক্ষা বিমা কী?",
                        row("গবাদিপ্রাণী সুরক্ষা বিমা কী?")) == []
    assert fm.uncovered("গবাদিপ্রাণী বিমার দাবি",
                        row("গবাদিপ্রাণি বিমার দাবি")) == []
    assert fm.uncovered("ছাগল বিমা", row("গবাদিপ্রাণী বিমা")) == ["ছাগল"]


def canary():
    old = re.search(r"(?<![a-z])" + re.escape("20".rstrip("s")), "a fee of 200 taka")
    print("  canary number_prefix  old rule covers 20 with 200: %s  [%s]"
          % (bool(old), "DETECTED" if old else "MISSED"))
    return bool(old)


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
