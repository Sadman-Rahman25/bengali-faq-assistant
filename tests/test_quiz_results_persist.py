"""The quiz score and explanations stay after a click (QA hunt 2026-11-24,
BUG-26).

THE DEFECT. render_quiz drew the score and the per-question review only when
st.form_submit_button returned True -- on the one run the submit click
started. app.py's tabs rerun on change, and so do the language and theme
switches: any click after submitting wiped the results while the picks
stayed selected. The explanations are the point of the quiz.

WHAT IS CHECKED, through Streamlit's AppTest with the real bank: after a
submit, the score is still there after a plain rerun and after a language
switch, and it is the score of the picks as submitted.

CONVENTION 3. The canary runs a form that draws its result only on the
submit run, under the same harness, and requires the result to vanish on
the next rerun -- so these tests cannot pass on a harness whose rerun keeps
everything anyway.

No model, no index, no network.

Runs standalone (python tests/test_quiz_results_persist.py) or under pytest.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SCRIPT = """
import os, sys
sys.path.insert(0, {root!r}); os.chdir({root!r})
import streamlit as st
import quiz_app
quiz_app.render_quiz(st.session_state.get("lang", "en"))
"""

OLD = """
import streamlit as st
with st.form("f"):
    st.radio("q", ["a", "b"], key="pick")
    done = st.form_submit_button("Submit")
if done:
    st.markdown('<div class="qz-score">score</div>', unsafe_allow_html=True)
"""


def setup_module(_module):
    os.chdir(ROOT)


def _score(at):
    return [m.value for m in at.markdown if 'class="qz-score"' in m.value]


def _submitted_all_correct():
    from streamlit.testing.v1 import AppTest
    import quiz_app
    qs, _meta = quiz_app.bank()
    correct = {q["id"]: q["correct"] for q in qs}
    at = AppTest.from_string(SCRIPT.format(root=str(ROOT)), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    radios = [r for r in at.radio if (r.key or "").startswith("pick_")]
    assert radios, "no quiz questions drawn"
    for r in radios:
        r.set_value(correct[r.key[len("pick_"):]])
    at.button[0].click().run()
    assert not at.exception, at.exception
    return at, len(radios)


def test_the_score_survives_a_rerun():
    at, n = _submitted_all_correct()
    assert _score(at), "no score right after submit"
    at.run()
    shown = _score(at)
    assert shown, "score vanished on the next rerun"
    assert "<b>%d</b>" % n in shown[0], shown[0]


def test_the_score_survives_a_language_switch():
    at, _n = _submitted_all_correct()
    at.session_state["lang"] = "bn"
    at.run()
    assert _score(at), "score vanished after the language switch"


def canary():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_string(OLD).run()
    at.button[0].click().run()
    after_submit = bool(_score(at))
    at.run()
    gone = not _score(at)
    hit = after_submit and gone
    print("  canary results_only_on_submit_run  shown=%s then gone=%s  [%s]"
          % (after_submit, gone, "DETECTED" if hit else "MISSED"))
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
