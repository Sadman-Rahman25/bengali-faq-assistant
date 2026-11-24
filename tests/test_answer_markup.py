"""A multi-line answer stays one HTML block and keeps its breaks (QA hunt
2026-11-24, BUG-15).

The page puts the escaped answer inside one markdown string; CommonMark ends
an HTML block at a blank line, so everything after it rendered as markdown
("- " and "**" literal beside rendered bullets), and with no break kept a
figure list ran together. All 48 reviewed FAQ answers have line breaks, 18 a
blank line. Checked on those real answers, parsed as Streamlit parses
markdown (markdown-it). CONVENTION 3: the canary is plain esc(), which
falls out of the block on the same answers.
"""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _answers_with_a_blank_line():
    with open(ROOT / "data/faq/answers.csv", encoding="utf-8") as fh:
        return [r["answer_bn"] for r in csv.DictReader(fh)
                if "\n\n" in (r.get("answer_bn") or "")]


def _outside_html(markup):
    from markdown_it import MarkdownIt
    toks = MarkdownIt("commonmark").parse(markup)
    return [t.type for t in toks if t.type != "html_block"]


def test_answers_stay_inside_their_block_and_keep_breaks():
    import app
    answers = _answers_with_a_blank_line()
    assert answers, "no FAQ answer with a blank line to test"
    for a in answers:
        markup = '<div class="bfa-answer">%s</div>' % app.esc_lines(a)
        assert not _outside_html(markup), a[:60]
        assert markup.count("<br>") >= a.count("\n")


def canary():
    import app
    a = _answers_with_a_blank_line()[0]
    leaked = _outside_html('<div class="bfa-answer">%s</div>' % app.esc(a))
    print("  canary blank_line_ends_block  plain esc(): %s  [%s]"
          % (leaked[:3], "DETECTED" if leaked else "MISSED"))
    return bool(leaked)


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
