"""The official vectors, the FAQ photo and the welcome card.

Runs standalone (python tests/test_design.py) or under pytest. No provider
call: the page is rendered with nothing asked, and once with a question
already answered from a stub.

  - each official SVG reaches the page with its drawing byte for byte as
    in assets/ -- only the root tag gains a class and an accessible name
  - every photo the FAQ may show (app.FAQ_PHOTOS) is 3:2, the ratio the
    page shows it at, so nothing is cropped; and the FAQ TAB IS RENDERED
    with each one as FAQ_PHOTO, in both languages, through the real t():
    the alt text on the page is that photo's, and nothing raises

WHY THE OLD PHOTO TEST MISSED THE CRASH REPORTED ON 2026-11-02 (KeyError
'faq-textile_photo_alt' in faq_photo_html). It built the key the way the
app did -- f"{stem}_photo_alt" -- and looked it up in STRINGS itself, so it
re-ran the app's logic instead of the page: it could only ever agree with
the app. The one test that drew the page drew it once, with the default
photo, in English. Now the key is named in FAQ_PHOTOS, the page is drawn
for every photo in both languages, and the canary is that exact crash.
  - the welcome card (the illustration) is drawn until a question is in
    the input, and not after
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def setup_module(_module):
    # Done here and in main(), not at import (Convention 1).
    os.chdir(ROOT)


def _drawing(markup):
    """Everything after the root <svg ...> tag: the drawing itself."""
    return markup.split(">", 1)[1]


def test_the_vectors_are_inlined_unchanged():
    import app
    for path, cls, label in ((app.LOGO_SVG, "bfa-mast-logo", "BRAC"),
                             (app.STITCH_SVG, "bfa-stitch", None),
                             (app.ILLUSTRATION_SVG, "bfa-illus", None)):
        on_disk = Path(path).read_text(encoding="utf-8")
        shown = app.svg_html(path, cls, label=label)
        assert _drawing(shown) == _drawing(on_disk), path
        root = shown.split(">", 1)[0]
        assert f'class="{cls}"' in root
        assert ('aria-label="BRAC"' in root) if label \
            else ('aria-hidden="true"' in root)
        assert root.count("aria-label=") <= 1


def test_every_faq_photo_is_whole_and_named():
    import app
    import ui_strings
    from PIL import Image
    assert app.FAQ_PHOTO in app.FAQ_PHOTOS
    for f, key in app.FAQ_PHOTOS.items():
        w, h = Image.open(f).size
        assert w * 2 == h * 3, (f, w, h)
        for lang in ui_strings.LANGS:
            assert len(ui_strings.STRINGS[key][lang]) > 40, (key, lang)


FAQ_SCRIPT = """
import os, sys
sys.path.insert(0, {root!r})
os.chdir({root!r})
import app
app.FAQ_PHOTO = os.environ["DESIGN_TEST_PHOTO"]
app.render_faq(os.environ["DESIGN_TEST_LANG"])
"""


def _faq_tab(photo, lang):
    """The FAQ tab, drawn by the app with `photo` as FAQ_PHOTO. -> its
    markdown, or raises AssertionError if the page raised."""
    from streamlit.testing.v1 import AppTest
    d = Path(tempfile.mkdtemp())
    try:
        (d / "s.py").write_text(FAQ_SCRIPT.format(root=str(ROOT)),
                                encoding="utf-8")
        os.environ.update(DESIGN_TEST_PHOTO=photo, DESIGN_TEST_LANG=lang)
        at = AppTest.from_file(str(d / "s.py"), default_timeout=120)
        at.run()
        assert not at.exception, (photo, lang, at.exception)
        return " ".join(m.value for m in at.markdown)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_the_faq_tab_draws_each_photo_in_both_languages():
    import base64
    import app
    import ui_strings
    real_photo = app.FAQ_PHOTO
    try:
        for photo, key in app.FAQ_PHOTOS.items():
            data = base64.b64encode(Path(photo).read_bytes()).decode("ascii")
            for lang in ui_strings.LANGS:
                md = _faq_tab(photo, lang)
                assert f'src="data:image/webp;base64,{data}"' in md, (
                    photo, lang, "not this photo")
                assert f'alt="{app.esc(app.t(key, lang))}"' in md, (
                    photo, lang, "not its alt text")
                assert app.esc(app.t("photo_credit", lang)) in md
    finally:
        app.FAQ_PHOTO = real_photo


SCRIPT = """
import os, sys
sys.path.insert(0, {root!r})
os.chdir({root!r})
import app, faq
import streamlit as st
row = next(r for r in faq.load() if r["id"] == "F-07")
app.ask = lambda q: {{"id": "D-test", "chunks": [], "meta": {{}},
                     "faq": {{"id": "F-07", "score": 0.95, "lang": "bn",
                              "row": row, "view": faq.view(row, "bn")}}}}
import quiz_app
quiz_app.render_quiz = lambda lang: None
if os.environ.get("DESIGN_TEST_Q"):
    st.session_state.setdefault("q", os.environ["DESIGN_TEST_Q"])
app.main()
"""


def _page(question):
    from streamlit.testing.v1 import AppTest
    d = Path(tempfile.mkdtemp())
    try:
        (d / "s.py").write_text(SCRIPT.format(root=str(ROOT)), encoding="utf-8")
        os.environ["DESIGN_TEST_Q"] = question
        at = AppTest.from_file(str(d / "s.py"), default_timeout=120)
        at.run()
        assert not at.exception, at.exception
        return " ".join(m.value for m in at.markdown)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_the_welcome_card_goes_after_the_first_question():
    before = _page("")
    assert 'class="bfa-illus"' in before
    assert 'class="bfa-stitch"' in before and 'class="bfa-mast-logo"' in before
    after = _page("a question")
    assert 'class="bfa-illus"' not in after
    assert 'class="bfa-stitch"' in after


def canary():
    """Convention 3, twice. If svg_html altered the drawing, the identity
    test must fail. And with the alt-text keys built from the file names
    again -- the crash of 2026-11-02 -- the FAQ-tab test must fail."""
    import app
    real = app.svg_markup
    app.svg_markup = lambda path: real(path).replace("currentColor", "#000",
                                                     1)
    try:
        test_the_vectors_are_inlined_unchanged()
        vectors = False
    except AssertionError:
        vectors = True
    finally:
        app.svg_markup = real
    named = dict(app.FAQ_PHOTOS)
    app.FAQ_PHOTOS.update({f: f"{Path(f).stem}_photo_alt" for f in named})
    try:
        test_the_faq_tab_draws_each_photo_in_both_languages()
        photos = False
    except AssertionError:
        photos = True
    finally:
        app.FAQ_PHOTOS.clear()
        app.FAQ_PHOTOS.update(named)
    return vectors and photos


def test_canary_fires():
    assert canary(), "a test passes with what it guards against broken"


def main():
    setup_module(None)
    sys.stdout.reconfigure(encoding="utf-8")
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    bad = 0
    for t in tests:
        try:
            t()
            print(f"  ok    {t.__name__}")
        except AssertionError as e:
            bad += 1
            print(f"  FAIL  {t.__name__}: {e}")
    print(f"{len(tests) - bad}/{len(tests)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
