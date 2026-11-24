"""app.py -- STEP 10. The Streamlit demo interface, for field officers.

WHAT THIS IS FOR. Everything upstream reports to a terminal: a score, a
meta row, a log line. This is the first surface a field officer sees, and a
surface hides things a log does not. The three the demo must not hide:

  1. WHICH MODEL ANSWERED. One provider, one pinned model, named on screen.
  2. WHY AN ABSTENTION HAPPENED. There are THREE ways this system declines
     to answer and they are not interchangeable: the score floor refuses
     before any model call, the post-filter discards an answer the model
     did produce, and the model itself refuses under rule 4 after reading
     the clauses. All three look identical on a page that does not say
     which fired -- "the system knows nothing" instead of "the system
     refused to guess", which is the opposite of what was built. The third
     is the one that arrives as ordinary prose with no marker on it; see
     the measurement at the abstention branch in main().
  3. WHETHER A NAMED PRODUCT IS STILL SOLD. The status registry is present
     and EMPTY: 43 rows, 0 statuses. Silence there is indistinguishable
     from "available" unless the emptiness is on the page.

RETRIEVAL AND GENERATION ARE NOT REIMPLEMENTED HERE. retrieve.Index.search
and generate.answer_one are called exactly as a run calls them, and this
file adds no scoring, no filtering and no prompt of its own. It is the
configuration, the chrome and the disclosure.

CONFIGURATION IS SET HERE, NOT INHERITED. The measured configuration below
is pinned in this file: the demo's model choice must be visible and must
not move when an evaluation changes GROQ_PREFERENCE or BFA_INDEX_DIR.

Run:
  streamlit run app.py
  BFA_DEV=1 streamlit run app.py     # with the developer diagnostics
"""

import base64
import html
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from string import Template

import streamlit as st

import generate
import embed
import deploy_data
import faq
import faqmatch
import forbidden_store
import retrieve
from bnnorm import canon
import ui_strings


# ------------------------------------------------------------------- brand
# ONE PLACE TO CORRECT. Every colour, font stack and size the chrome uses
# comes from here; nothing below writes a hex or a px for brand identity.
#
# OFFICIAL CODES ONLY: the brand book's colour table, BRAND.md section 3.1,
# as quoted in the restyle brief. BRAND.md itself was NOT on this machine
# when this was written (journal 4m), so these are the brief's transcription
# of the table and have not been read off the table directly. Nothing that
# is not in that list appears here -- the old #2b2f38 top bar, #f7f7f7 band,
# #e6e6e6 rule and #6b7078 grey are gone for that reason, and yellow
# #FBD00F is deliberately absent.
PALETTE = {
    "magenta": "#EC008C",        # 100%: logo area, tab underline, large
                                 # headings, the footer bar. 4.25:1 on white,
                                 # so never small text.
    "magenta_text": "#B8006B",   # approved tint for magenta TEXT on light
    "magenta_hi": "#FDE6F2",     # magenta highlight tint (fill)
    "magenta_hi_line": "#F6B3D6",  # its border; also small magenta text on dark
    "ink": "#27281C",            # body text, near-black
    "grey": "#4D4F53",           # supporting text
    "card": "#F3F3F4",           # neutral card
    "card_line": "#D9D9DC",      # its border
    "white": "#FFFFFF",
    "teal": "#00594C",           # status: active (text)
    "teal_tint": "#E4F2EE",      # status: active (fill)
    "brick": "#A41E22",          # status: suspended (text)
    "risk_tint": "#F8E6E6",      # status: suspended (fill)
}


def _mix(a, b, share):
    """`share` of colour b laid over colour a. -> '#RRGGBB'

    The ONE way the dark theme gets a colour the table does not hold: as a
    stated blend of two official codes. Each use below names both parents
    and the share, so a reviewer can rebuild it -- and reject it."""
    a, b = a.lstrip("#"), b.lstrip("#")
    return "#" + "".join(
        f"{round(int(a[i:i + 2], 16) * (1 - share) + int(b[i:i + 2], 16) * share):02X}"
        for i in (0, 2, 4))


# ROLES, PER THEME. CSS reads these as custom properties, so the stylesheet
# names a role (--ink, --chip-bg) and never a hex.
#
# THE DARK THEME IS DERIVED AND UNAPPROVED. BRAND.md has no dark palette.
# Every value below is an official code, or a blend of two official codes
# stated in place; none is a new colour. It needs brand-team approval before
# it is anything more than a reading aid -- journal 4m.
#
# Contrast, measured (WCAG 2.x), for the pairs that carry text:
#   light  ink/white 14.93  grey/card 7.40  magenta_text/white 6.46
#          chip text/fill 5.47  active 7.20  suspended 6.26
#          button white on #B8006B 6.46   (white on #EC008C is 4.25 -- fails)
#   dark   ink/ground 13.46  grey/card 8.83  #F6B3D6 on ground 8.77, on card
#          7.31, on chip fill 7.68  button #27281C on #F6B3D6 8.77
#          #EC008C on ground 3.52 -- large headings only; on a card 2.93,
#          which is why a stat figure on a dark card is #F6B3D6, not magenta.
THEMES = {
    "light": {
        "bg": PALETTE["white"], "ink": PALETTE["ink"], "muted": PALETTE["grey"],
        "card": PALETTE["card"], "card-line": PALETTE["card_line"],
        "raised": PALETTE["white"],           # a flag inside a card
        "magenta": PALETTE["magenta"],        # non-text and large text only
        "heading": PALETTE["magenta"],        # large headings, on the ground
        "stat": PALETTE["magenta"],           # 30px bold figure, on a card
        "accent": PALETTE["magenta_text"],    # SMALL magenta text
        "chip-bg": PALETTE["magenta_hi"], "chip-line": PALETTE["magenta_hi_line"],
        "chip-ink": PALETTE["magenta_text"],
        "ok-bg": PALETTE["teal_tint"], "ok-ink": PALETTE["teal"],
        "risk-bg": PALETTE["risk_tint"], "risk-ink": PALETTE["brick"],
        "upd-bg": PALETTE["magenta_hi"], "upd-ink": PALETTE["magenta_text"],
        "input-bg": PALETTE["white"], "input-line": PALETTE["grey"],
        "focus": PALETTE["magenta"],
        "btn-bg": PALETTE["magenta_text"], "btn-ink": PALETTE["white"],
        "logo": "logo",
        # THE OFFICIAL VECTORS (svg_html): every path is currentColor, so
        # these set their colour. The logo is magenta on light (BRAND.md
        # 2.4). The stitch's grey and opacity and the illustration's tint
        # are the design brief's values (2026-11-02), not codes from the
        # table: at 1200px the stitch matches the certificate's weight.
        "logo-ink": PALETTE["magenta"],
        "stitch": "#333333", "stitch-op": ".85",
        "illus": PALETTE["magenta_text"],
    },
    "dark": {
        "bg": PALETTE["ink"], "ink": PALETTE["card"],
        "muted": PALETTE["card_line"],
        "card": _mix(PALETTE["ink"], PALETTE["white"], 0.06),     # #34352A
        "card-line": PALETTE["grey"],
        "raised": PALETTE["ink"],
        "magenta": PALETTE["magenta"],
        "heading": PALETTE["magenta"],
        "stat": PALETTE["magenta_hi_line"],
        "accent": PALETTE["magenta_hi_line"],
        "chip-bg": _mix(PALETTE["ink"], PALETTE["magenta"], 0.22),  # #521F35
        "chip-line": PALETTE["magenta"],
        "chip-ink": PALETTE["magenta_hi_line"],
        # Status in dark: the SAME official pair, inverted -- the deep colour
        # becomes the fill and its tint the text. No new hue.
        "ok-bg": PALETTE["teal"], "ok-ink": PALETTE["teal_tint"],
        "risk-bg": PALETTE["brick"], "risk-ink": PALETTE["risk_tint"],
        "upd-bg": PALETTE["magenta_text"], "upd-ink": PALETTE["magenta_hi"],
        "input-bg": _mix(PALETTE["ink"], PALETTE["white"], 0.12),  # #414237
        "input-line": PALETTE["card_line"],
        "focus": PALETTE["magenta_hi_line"],
        "btn-bg": PALETTE["magenta_hi_line"], "btn-ink": PALETTE["ink"],
        "logo": "logo_white",
        # White, reversed out, on the dark ground (BRAND.md 2.4). The
        # stitch and illustration tints are the brief's, like the rest of
        # this theme unapproved.
        "logo-ink": PALETTE["white"],
        "stitch": "#E0E0E0", "stitch-op": ".6",
        "illus": "#F48CC6",
    },
}
DEFAULT_THEME = "light"

# FONTS. BRAND.md: Kohinoor Bangla for Bengali, Helvetica Neue then Arial for
# English.
#
# ONE STACK FOR MIXED TEXT, AND THE ORDER IS THE MECHANISM. Arial has no
# Bengali glyphs, so the browser falls through it, per character, to the
# Bengali faces listed after it -- Latin lands on Helvetica Neue or Arial
# and Bengali on Kohinoor Bangla or its fallback, inside one sentence.
# Without a Bengali face in the chrome stack, a Bengali label falls to
# whatever the OS has (Nirmala UI on Windows), which is neither.
#
# KOHINOOR BANGLA IS NOT SELF-HOSTED. No BRAC font pack -- no web font files
# and no licence permitting web use -- was found on this machine, so there is
# nothing to put behind an @font-face. Kohinoor is named first so the brand
# face is used wherever it is installed (it ships with macOS and iOS); Noto
# Sans Bengali, loaded from Google Fonts, is the DEVIATION everywhere else.
# Recorded in journal 4m. Helvetica Neue is in the same position: named,
# used where installed, Arial otherwise -- which is the brand's own fallback.
BRAND = {
    "magenta": PALETTE["magenta"],   # must equal primaryColor in config.toml
    "latin": ('"Helvetica Neue", Arial, '
              '"Kohinoor Bangla", "Noto Sans Bengali", sans-serif'),
    "bengali": ('"Kohinoor Bangla", "Noto Sans Bengali", '
                '"Helvetica Neue", Arial, sans-serif'),
    # Bengali sits at 21px against 13-14px English chrome. Not a preference:
    # at a matching point size Bengali renders visually smaller than Latin,
    # the figures ARE the answer, and a wrong figure at 14px is easy to miss.
    "bengali_px": "21px",
    # The chrome, per interface language, for the same reason: Bengali
    # chrome at the English 13px reads as a size smaller.
    "chrome_px": {"en": "13px", "bn": "15px"},
    "small_px": {"en": "12px", "bn": "14px"},
    # LINE HEIGHT, per interface language. BRAND.md 4: "Line height is 1.4
    # for body text and 1.0-1.25 for headings." English interface text now
    # takes that 1.4.
    #
    # Bengali does not, and the reason is the same one that puts Bengali at
    # 21px against 13px English chrome: the script carries ascenders,
    # descenders and the matra bar above the x-height, so glyphs collide
    # vertically at a leading Latin handles comfortably. 1.6 is the floor of
    # the exception and the value most of this stylesheet already used; the
    # Bengali ANSWER body stays at 1.8, its ceiling, because it is 21px.
    "leading": {"en": "1.4", "bn": "1.6"},
}

# ------------------------------------------------------- the configuration
# THE MEASURED CONFIGURATION, pinned. Each line is a decision made upstream;
# none of it is read from the environment.
PROVIDER = "groq"
# PINNED, and deliberately NOT generate.GROQ_PREFERENCE[0]. The preference
# order is the evaluation's -- it puts qwen first for a measured reason. The
# demo answers on gpt-oss-120b, which is what was measured end to end, and
# pinning also disables the fallthrough: if it fails, the demo says so
# rather than quietly answering as a different model.
MODEL = "openai/gpt-oss-120b"
K = 5
# A FIELD OFFICER DOES NOT WAIT MINUTES. Each request to Groq gets this
# long (the Gemini embedder has its own 15 s, embed.GeminiEmbedder); a
# rate limit is waited out only while it fits in the budget, then the page
# says "limit reached" in the interface language (QA hunt 2026-11-24,
# BUG-12, BUG-13). Before, one 429 could keep the spinner up for 12
# minutes and a stalled connection for ever.
EXTERNAL_TIMEOUT_S = 20
# The longest real question in gold, the FAQ and the tests is 89
# characters; a longer paste is a document, embedded and sent in full.
MAX_QUESTION_CHARS = 500
RATE_LIMIT_WAIT_S = 10
# GEMINI, dim 768, hosted. Switched 2026-10-18; see the journal (4l) for
# why on an incomplete comparison. BFA_INDEX_DIR still overrides, so
# `BFA_INDEX_DIR=out/index streamlit run app.py` puts LaBSE back on a
# machine that can load it -- which this one currently cannot.
#
# The default is the literal below rather than the env var alone, so an
# evaluation that exports BFA_INDEX_DIR cannot move the demo without the
# person running it having typed the path.
INDEX_DIR = Path(os.environ.get("BFA_INDEX_DIR", "out/index_gemini_v2"))
POST_FILTER = True
# THE DEVELOPER SWITCH. Off unless BFA_DEV=1. A field officer reads answers,
# not diagnostics: "k=5", "top fused", "meta row", "post-filter", chunk ids,
# token counts, file paths and raw provider errors are operator information
# (BRAND.md 1 and 10.1: jargon-free). With the switch on, every one of them
# is back exactly as before; with it off, the page says the same things in
# plain words, or -- for pure diagnostics -- not at all. Nothing about how
# an answer is produced changes either way.
DEV = os.environ.get("BFA_DEV", "").strip() == "1"
GLOSSARY = False                      # measured, not adopted; see generate.py
# THE FLOOR BELONGS TO THE INDEX AND TO ITS FUSION WEIGHTS.
#
# generate.SCORE_FLOOR is 0.4044: the lowest top-fused score at which a gold
# chunk was actually retrieved, measured on LaBSE at the old 0.8/0.4 weights.
# It is a number on that scale and transfers to nothing else.
#
# On the Gemini index at those same old weights the equivalent came out at
# 0.7002. That figure is NOT used here, because the weights changed in the
# same session: the sweep moved this index to pure dense (1.0/1.0), so the
# fused score IS the cosine now and 0.7002 was measured on a different
# quantity. Applying it unchanged would abstain on ordinary answers --
# Gemini cosines for related Bengali text sit in the same 0.7-0.9 band --
# and a floor that silently refuses good answers is worse than no floor.
#
# 0.0 keeps exactly the guarantee the LaBSE floor actually delivered. The
# journal is explicit that at 0.4044 it "fires on nothing in this sample"
# and guards only the degenerate case; `not chunks` in generate.answer_one
# still catches an empty retrieval, which is that case.
#
# DERIVED 2026-10-20 on the 1.0/1.0 weights, 23 scoreable questions, k=5:
#   gold retrieved      n=19  min=0.6253  median=0.7516  max=0.8103
#   gold NOT retrieved  n=4   min=0.7412  median=0.7636  max=0.7761
#   -> lowest score with a hit = 0.6253
#
# THE INVERSION SURVIVED THE EMBEDDER. On LaBSE the misses scored higher
# than the hits, which is why that floor could only ever guard the
# degenerate case. On Gemini they still do -- median miss 0.7636 against
# median hit 0.7516, and the highest-scoring MISS (0.7761) is above every
# hit but one. So this floor cannot separate a found answer from a lost
# one here either; no threshold on this distribution can. It is set to the
# measured value because that is what the method says to do, and the thing
# it actually buys is unchanged: it catches a retrieval that came back
# near-empty, and nothing else.
#
# SET BELOW THE LOWEST HIT, NOT AT IT. 0.6253 was the measured lowest hit
# and it is the wrong number to ship, for the reason the distribution
# already gives: the floor cannot separate a found answer from a lost one
# here, so every point of it above the degenerate case is pure cost. At
# 0.6253 two of the eleven live tests (T-08 0.6018, T-09 0.6246) stopped
# before the model, and a legitimate question landing at 0.61 would stop
# too -- refusing real questions to catch nothing.
#
# 0.55 is below every observed hit (min 0.6253) with room to spare, so it
# refuses nothing the retriever actually found, and it still does the one
# job a floor can do on this distribution: catch a search that came back
# with nothing related. `not chunks` in generate.answer_one catches the
# empty case; this catches the near-empty one.
#
# Re-derive it when the corpus, the chunking or the weighting changes --
# and re-derive it on MORE questions than 23. With n=19 hits the minimum
# is one question's score, not a property of the index.
INDEX_FLOOR = {"out/index_gemini": 0.55,
               # The v2 corpus: same embedder, same weights, same
               # question set, re-derived after the table re-render
               # changed the chunking. Kept at 0.55 because the
               # measurement says it is still below every hit, not
               # because it was the number already here.
               "out/index_gemini_v2": 0.55}
FLOOR = INDEX_FLOOR.get(str(INDEX_DIR).replace("\\", "/"),
                        generate.SCORE_FLOOR)

# THE PANEL A FIELD OFFICER READS. The floor, post-filter and embedder-down
# notes are one sentence each, no score, no threshold. The numbers that used
# to be here -- the fused score, the floor, the matched figure -- are
# operator information and are written to the meta row, which is where
# every other diagnostic already lives. A reader who cannot act on "0.4012
# below a floor of 0.4044" is being shown it only because it was easy to
# print. The sentences themselves live in ui_strings (floor_note,
# filter_note, embedder_down), with the rest of the interface text.

# The gold files the post-filter draws its constraints from. The filter can
# only fire on a question it has a record for; see gold_by_text.
GOLD_FILES = ("gold/bootstrap.yaml", "gold/bootstrap_livestock_grow.yaml")
FORBIDDEN_NUMBERS = Path("out/forbidden.json")
EVAL_REPORT = Path("out/eval_report.json")
GOLD_MAIN = Path("gold/bootstrap.yaml")
# Where dedupe.py persists clause_display and the manual labels.
MANIFEST = Path("data/processed/chunk_manifest.json")

# THE CORPUS GUARD OVERRIDE, STATED IN FULL. generate.check_corpus_guard
# refuses to send real manual chunks to a hosted provider because the free
# tier may train on inputs and the data-protection decision is pending.
# This demo overrides it. The reason is written into every meta row, so a
# demo answer can never be mistaken for one produced under the guard.
DEMO_CORPUS_REASON = (
    "streamlit demo: real Dabi/Progoti manual chunks are sent to the groq "
    "free tier, which may use inputs for training; the data-protection "
    "decision is still pending and this override does not settle it"
)

OUT = Path("out")
DEMO_RETRIEVED = OUT / "demo_retrieved.jsonl"   # the context of the last query
DEMO_ANSWERS = OUT / "demo_answers.jsonl"
DEMO_META = OUT / "demo_meta.jsonl"
# The three tabs' string keys, in order.
TABS = ("tab_ask", "tab_faq", "tab_quiz")

ASSETS = Path("assets")


# ------------------------------------------------------------------ assets
def _data_uri(path, mime):
    return f"data:{mime};base64," + base64.b64encode(
        Path(path).read_bytes()).decode("ascii")


@st.cache_data(show_spinner=False)
def assets():
    """The PNG lockups, inlined -- for quiz_app's standalone page, which
    still draws them. This page draws the official vector (svg_html) since
    2026-11-02.

    MAGENTA ON LIGHT, WHITE ON DARK, never on a tint. brac-logo-white.png
    is a pixel-exact alpha conversion of the magenta file, derived here and
    not delivered (journal 4m)."""
    return {
        "logo": _data_uri(ASSETS / "brac-logo.png", "image/png"),
        "logo_white": _data_uri(ASSETS / "brac-logo-white.png", "image/png"),
    }


# THE OFFICIAL VECTORS, UNCHANGED. Extracted as vectors from the official
# BRAC certificate template (the logo and the "Always a way" stitch) and
# the social-media template (the group-meeting illustration), and copied
# into assets/ byte for byte (BRAND.md 2.1, 5). Every path is
# fill="currentColor", so CSS sets the colour per theme. Never edited, never
# redrawn, scaled only uniformly: the viewBox keeps the aspect ratio.
LOGO_SVG = ASSETS / "brac-logo.svg"
STITCH_SVG = ASSETS / "stitch.svg"
ILLUSTRATION_SVG = ASSETS / "mf-illustration.svg"

# THE FAQ PHOTO -- one line to swap. The textile photo still needs its
# signed-consent check (BRAND.md 7); if that cannot be confirmed before a
# deploy, this becomes "assets/faq-poultry.webp". Both are 1200x800, the
# 3:2 the page shows them at, so nothing is cropped.
FAQ_PHOTO = "assets/faq-textile.webp"
# Each photo the FAQ may show, and the ui_strings key of its alt text.
# NAMED, never built from the file name: a string key derived from a path
# is a key nothing checks until the page asks for it.
FAQ_PHOTOS = {"assets/faq-textile.webp": "faq_photo_alt_textile",
              "assets/faq-poultry.webp": "faq_photo_alt_poultry"}


@st.cache_resource(show_spinner=False)
def svg_markup(path):
    """An official SVG's markup, read from disk once per process. -> str"""
    return Path(path).read_text(encoding="utf-8")


_SVG_ROOT_A11Y = re.compile(r'\s(?:role|aria-label)="[^"]*"')


def svg_html(path, cls, label=None):
    """The SVG inline, so currentColor follows the theme. Only the root
    tag changes: a class, and either the label a screen reader reads or,
    for a decorative drawing, aria-hidden. The drawing is untouched."""
    markup = svg_markup(str(path))
    head, rest = markup.split(">", 1)
    head = _SVG_ROOT_A11Y.sub("", head)
    a11y = (f' role="img" aria-label="{esc(label)}"' if label
            else ' aria-hidden="true"')
    return f'{head} class="{cls}" focusable="false"{a11y}>{rest}'


@st.cache_data(show_spinner=False)
def _photo_uri(path, mtime):
    """Inline one photo. `mtime` is in the cache key on purpose: a photo
    that is replaced is picked up on the next run, not after a restart."""
    return _data_uri(path, "image/webp")


def faq_photo_html(lang):
    """The FAQ photo at its own 3:2, with its credit and its alt text from
    FAQ_PHOTOS. '' when the file is absent -- never a broken-image icon.
    A photo missing from FAQ_PHOTOS raises: tests/test_design.py renders
    the tab with each one, in both languages."""
    p = Path(FAQ_PHOTO)
    if not p.exists():
        return ""
    uri = _photo_uri(str(p), p.stat().st_mtime)
    return ('<figure class="bfa-faq-fig">'
            f'<img class="bfa-faq-photo" src="{uri}" '
            f'alt="{esc(t(FAQ_PHOTOS[FAQ_PHOTO], lang))}">'
            f'<figcaption>{esc(t("photo_credit", lang))}</figcaption>'
            '</figure>')


# --------------------------------------------------------------------- CSS
# A Template, not an f-string: CSS is made of braces.
#
# TWO PARTS. CSS is the stylesheet and names ROLES only (var(--ink)); it is
# the same for every session. theme_vars() is the :root block that binds
# those roles to one theme and one interface language, and it is the only
# part that differs between sessions. A switch therefore changes nine-odd
# custom properties, not the stylesheet.
#
# STREAMLIT'S OWN WIDGETS ARE RESTYLED HERE, AND THAT IS NEW. config.toml
# pins base = "light", so the widgets no longer follow the OS -- that was
# the black-input-in-a-white-page defect. But a pinned light base cannot
# follow a per-session dark switch either: Streamlit's theme is a server
# option shared by every session, and changing it for one viewer would
# change it for all of them. So the input, select, radio, button, tabs,
# expander and the switches themselves are given the role colours here,
# under both themes. Colour and type only; no widget is reshaped. Every
# selector below was checked against the computed style of the running page
# (journal 4m has the measurements) -- the lesson of 4e is that a rule that
# exists is not a rule that applies.
CSS = Template("""
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+Bengali:wght@400;500;600;700&display=swap');

html, body, [data-testid="stApp"], [data-testid="stAppViewContainer"],
[data-testid="stMain"] { font-family: $latin; color: var(--ink);
        background: var(--bg); }

/* MEASURED, not assumed (4e). Streamlit puts its own font-family on the
   markdown container and on every widget, so the face is named on each
   explicitly. Never `*`: the expander arrow and the select chevron are
   Material Symbols glyphs, and a blanket rule turns them into words. */
.bfa-header, .bfa-title, .bfa-sub, .bfa-card, .bfa-label, .bfa-answer-en,
.bfa-faq-en,
.bfa-chip, .bfa-flag, .bfa-meta, .bfa-chunk, .bfa-footer, .bfa-foot-note,
.bfa-budget, .bfa-stat, .bfa-soon, .bfa-orphan, .bfa-badge,
[data-testid="stMarkdownContainer"], [data-testid="stWidgetLabel"],
[data-testid="stTextInputField"], [data-testid="stSelectbox"] input,
[data-testid="stRadio"] label, [data-testid="stTab"] p,
[data-testid="stForm"] button,
[data-testid="stExpander"] summary, [data-testid="stButtonGroup"] button,
[data-testid="stSpinner"] { font-family: $latin; }
.bfa-answer, .bfa-flag .bn, .bfa-name, .bfa-footer .name.bn {
    font-family: $bengali; }
.bfa-footer .name.en { font-family: $latin; }

/* The page starts at the logo, so Streamlit's own toolbar and the block
   padding go. This is the app frame, not a widget. */
header[data-testid="stHeader"] { display: none; }
.block-container { padding: 0 !important; max-width: 100% !important; }
/* THE FOOTER FOLLOWS THE CONTENT: the last element in flow -- not fixed,
   not sticky, not pushed down. Until 2026-11-02 the last element took the
   slack (margin-top: auto in a full-height column), so on a short page the
   bar sat on the window's bottom edge and read as pinned to it.

   THE -16px. Streamlit puts margin-bottom: -16px on EVERY
   stMarkdownContainer to trim the trailing margin of a markdown paragraph.
   These blocks are not paragraphs -- they are full-bleed bands -- so each
   one would draw 16px into the next. Zeroed for the top-level sections
   only, so the chunk rows nested inside the expander keep Streamlit's
   spacing. */
[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"]
  > [data-testid="stElementContainer"] [data-testid="stMarkdownContainer"] {
    margin-bottom: 0; }

/* SCOPED TO THE TOP-LEVEL BLOCK, and the scoping is the whole point.
   A bare `[data-testid="stVerticalBlock"] { gap: 0 }` reached the block
   inside the form too and glued the submit button to the input. The page
   sections want no gap because each sets its own spacing; the widgets
   inside a form want Streamlit's. */
[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] {
    gap: 0; }

/* ---------------------------------------------------- Streamlit widgets */
[data-testid="stWidgetLabel"], [data-testid="stWidgetLabel"] p {
    color: var(--muted) !important; font-size: var(--chrome); }

/* SELECTORS ARE STREAMLIT 1.64's DOM, and that is a dependency. 1.64
   renders its widgets with react-aria, not BaseWeb: every data-baseweb
   selector written for the older DOM matched NOTHING when measured. Only
   data-testid, role and aria-* attributes are used below -- the emotion
   class names are hashes and change between builds. After a Streamlit
   upgrade, re-run the measurement in journal 4m before trusting this. */

/* Text input. The fill, the border and the text, all three, in both
   themes: setting only the text is how a dark page gets a white box. */
[data-testid="stTextInputRootElement"] {
    background-color: var(--input-bg) !important;
    border: 1px solid var(--input-line) !important; }
[data-testid="stTextInputRootElement"]:focus-within {
    border-color: var(--focus) !important; }
[data-testid="stTextInputField"] { font-size: 15px;
    color: var(--ink) !important; -webkit-text-fill-color: var(--ink);
    caret-color: var(--ink); background-color: transparent !important; }
[data-testid="stTextInputField"]::placeholder { color: var(--muted);
    -webkit-text-fill-color: var(--muted); opacity: 1; }

/* Select box, and its menu -- which renders in a portal under <body>, not
   under the select, so it is targeted on its own. */
[data-testid="stSelectbox"] [role="group"] {
    background-color: var(--input-bg) !important;
    border: 1px solid var(--input-line) !important; }
[data-testid="stSelectbox"] [role="group"]:focus-within {
    border-color: var(--focus) !important; }
[data-testid="stSelectbox"] input[role="combobox"] {
    color: var(--ink) !important; -webkit-text-fill-color: var(--ink); }
[data-testid="stSelectbox"] input[role="combobox"]::placeholder {
    color: var(--muted); -webkit-text-fill-color: var(--muted); opacity: 1; }
[data-testid="stSelectbox"] svg { color: var(--muted); }
[data-testid="stSelectboxVirtualDropdown"] {
    background-color: var(--card) !important;
    border: 1px solid var(--card-line) !important; }
[data-testid="stSelectboxVirtualDropdown"] [role="option"] {
    color: var(--ink) !important; font-family: $latin; }
[data-testid="stSelectboxVirtualDropdown"] [role="option"][data-focused],
[data-testid="stSelectboxVirtualDropdown"] [role="option"]:hover,
[data-testid="stSelectboxVirtualDropdown"] [role="option"][aria-selected="true"] {
    background-color: var(--input-bg) !important; }

/* Radio. The text, and the ring: Streamlit draws an unselected ring at 20%
   of textColor, which is near-black and so vanishes on the dark ground.
   Ring muted, selected ring the brand magenta (4.25:1 on white, 3.52:1 on
   the dark ground, both above the 3:1 a control needs), centre the page. */
[data-testid="stRadioOption"] p { color: var(--ink) !important;
    font-size: var(--chrome); }
[data-testid="stRadioOption"] > div > div:first-child {
    background-color: var(--muted) !important; }
[data-testid="stRadioOption"]:has(input:checked) > div > div:first-child {
    background-color: var(--magenta) !important; }
[data-testid="stRadioOption"] > div > div:first-child > div {
    background-color: var(--bg) !important; }

/* Primary buttons. NOT plain magenta: white on #EC008C is 4.25:1, under
   the 4.5:1 a 14px label needs. Light uses the approved text tint #B8006B
   as the fill (6.46:1); dark uses the light tint #F6B3D6 with near-black
   text (8.77:1). */
[data-testid="stBaseButton-primaryFormSubmit"],
[data-testid="stBaseButton-primary"] {
    background-color: var(--btn-bg) !important;
    border-color: var(--btn-bg) !important; color: var(--btn-ink) !important; }
[data-testid="stBaseButton-primaryFormSubmit"] p,
[data-testid="stBaseButton-primary"] p { color: var(--btn-ink) !important;
    font-size: var(--chrome); font-weight: 600; }
[data-testid="stBaseButton-primaryFormSubmit"]:hover,
[data-testid="stBaseButton-primary"]:hover,
[data-testid="stBaseButton-primaryFormSubmit"]:focus-visible {
    box-shadow: 0 0 0 2px var(--bg), 0 0 0 4px var(--magenta) !important; }

/* SECONDARY BUTTONS: "Open it in the FAQ" under a reviewed answer, and the
   form download. OUTLINED in the magenta text tint on the page ground, and
   on hover the magenta highlight fill (BRAND.md 3.3) -- not a magenta fill,
   which is white on #EC008C at 4.25:1, and not filled like the primary
   button, which is the page's one main action. Until 2026-11-02 they had no
   rule: the light base drew them white, and in the dark theme they took
   the page's near-white ink, 1.11:1. Measured (test_button_contrast.py):
   light #B8006B on white 6.46, on #FDE6F2 5.47; dark #F6B3D6 on #27281C
   8.77, on #521F35 7.68.
   IN stMain ONLY: Streamlit's own "install skills" card -- drawn on a
   local, non-headless server, never on Streamlit Cloud -- is outside it,
   has a secondary button of its own, and keeps its own look. */
[data-testid="stMain"] [data-testid="stBaseButton-secondary"] {
    background-color: var(--bg) !important; color: var(--accent) !important;
    border: 1px solid var(--accent) !important; }
[data-testid="stMain"] [data-testid="stBaseButton-secondary"] p {
    color: var(--accent) !important; font-size: var(--chrome);
    font-weight: 600; }
[data-testid="stMain"] [data-testid="stBaseButton-secondary"]:hover,
[data-testid="stMain"] [data-testid="stBaseButton-secondary"]:focus-visible {
    background-color: var(--chip-bg) !important; }

/* The two switches. Segmented controls: the selected half is the button
   colour, the other is the page. */
[data-testid="stButtonGroup"] button[role="radio"] {
    background-color: var(--bg) !important; color: var(--ink) !important;
    border-color: var(--input-line) !important; }
[data-testid="stButtonGroup"] button[role="radio"] * {
    color: inherit !important; font-size: var(--small); }
[data-testid="stButtonGroup"] button[role="radio"][aria-checked="true"] {
    background-color: var(--btn-bg) !important; color: var(--btn-ink) !important;
    border-color: var(--btn-bg) !important; font-weight: 600; }

/* DISABLED, every button. None is disabled today. When one is, it must
   still read (Streamlit's own was 2.36:1 light, 1.00:1 dark) and must look
   unavailable: the neutral card, grey text, no magenta. Light #4D4F53 on
   #F3F3F4 7.40, dark #D9D9DC on #34352A 8.83. After the rules above, which
   it overrides at equal weight; in stMain, like the secondary buttons. */
[data-testid="stMain"] [data-testid^="stBaseButton"]:disabled,
[data-testid="stMain"] [data-testid="stButtonGroup"] button[role="radio"]:disabled {
    background-color: var(--card) !important; color: var(--muted) !important;
    border-color: var(--card-line) !important; box-shadow: none !important;
    cursor: not-allowed; }
[data-testid="stMain"] [data-testid^="stBaseButton"]:disabled p {
    color: var(--muted) !important; }

/* Tabs. The underline is 100% magenta; the selected label is small text,
   so it is the text tint -- Streamlit's default puts #EC008C on it, 4.25:1
   at 14px, which is the failure the tint exists to fix. */
[data-testid="stTabs"] { padding: 0 22px; }
[data-testid="stTab"] p { font-size: 14px; color: var(--muted) !important; }
[data-testid="stTab"][aria-selected="true"] p { color: var(--accent) !important;
    font-weight: 600; }
[data-testid="stTab"] .react-aria-SelectionIndicator,
[data-testid="stTabs"] [role="tablist"] .react-aria-SelectionIndicator {
    background-color: var(--magenta) !important; }
[data-testid="stTabs"] [role="tablist"] {
    border-bottom-color: var(--card-line) !important; }

/* Expander. A CLOSED EXPANDER MUST NOT LAY OUT ITS BODY: measured, the
   collapsed <details> kept a 97px body box running past the footer, so
   the footer sat mid-page. Containment, not restyling. */
details:not([open]) [data-testid="stExpanderDetails"] { display: none; }
[data-testid="stExpander"] details { background-color: var(--bg) !important;
    border-color: var(--card-line) !important; }
[data-testid="stExpander"] summary { color: var(--ink) !important;
    background-color: var(--bg) !important; }
[data-testid="stExpander"] summary p { font-size: 20px; }
[data-testid="stExpander"] summary:hover { color: var(--accent) !important; }
[data-testid="stExpander"] summary [data-testid="stIconMaterial"] {
    color: var(--accent) !important; }

/* The spinner's arc is a <span> with an animated top border -- no <svg>,
   no <i> -- so that is what is coloured. The label is a <p>. */
[data-testid="stSpinner"] span { border-top-color: var(--magenta) !important; }
[data-testid="stSpinner"] p { color: var(--muted); }

/* THE SWITCHES ON THE TAB ROW (render_prefs). Drawn just before the tabs.
   On a wide screen the strip takes no height and sits on the right end of
   the tab row, so the tabs and the switches share one row -- and nothing is
   above the header, where the stitch's right end leaves it. Below 640px it
   is an ordinary right-aligned row above the tabs, so the tabs never wrap. */
.st-key-prefs { padding: 8px 16px 0; }
@media (min-width: 641px) {
  /* The wrapper Streamlit puts round the strip is what takes the height;
     collapsed (this page's column gap is 0), the tab row starts where the
     strip does, and the switches sit centred on the 40px tab row. */
  [data-testid="stLayoutWrapper"]:has(> .st-key-prefs) {
      position: relative; z-index: 5; height: 0 !important;
      min-height: 0 !important; overflow: visible; pointer-events: none; }
  .st-key-prefs { padding: 4px 22px 0 !important; pointer-events: none; }
  .st-key-prefs > * { pointer-events: auto; }
  /* The stitch's left end leaves the header through its bottom edge, just
     above the tab row; this keeps the tab labels clear of it. */
  .bfa-mast { margin-bottom: 24px; }
}
.st-key-mode { padding: 16px 22px 0; }
.st-key-ask { padding: 10px 22px 18px; }
.st-key-chunks { padding: 40px 22px 28px; }

/* ------------------------------------------------------------- the page */
/* THE LOGO STANDS ALONE. Top left, on the page ground, with nothing in its
   row: the canvas already holds its clear space (the mark sits ~25% in
   from every edge), and the title starts below it rather than beside it. */
.bfa-header { padding: 0 22px; background: var(--bg); }
.bfa-header img { height: 64px; display: block; margin-left: -15px; }
.bfa-title { font-size: 28px; font-weight: 700; line-height: 1.2;
             color: var(--heading); margin: 6px 0 2px; }
.bfa-sub { font-size: var(--chrome); color: var(--muted);
           line-height: var(--leading);
           margin-bottom: 18px; }

/* THE MASTHEAD, laid out like the BRAC certificate. The official stitch
   runs behind the whole header: its left piece ends before the title and
   its right piece starts after it and sweeps up to the top right, as it
   runs around COMPLETION on the certificate. overflow:hidden lets the page
   edges cut its ends, as the certificate's do. Its size is fixed and its
   aspect ratio the SVG's own: smaller, the line is too thin to see.
   The logo is the official vector, top left, with clear space of at least
   the circle in its symbol (BRAND.md 2.3: about 0.4 of its height, 13px at
   96px wide) -- nothing enters it.
   (.bfa-header above is quiz_app's standalone page; it is not drawn here.) */
.bfa-mast { position: relative; height: 220px; overflow: hidden;
            background: var(--bg); }
.bfa-stitch { position: absolute; left: 50%; transform: translateX(-50%);
              top: -40px; width: 1200px; height: 419px; max-width: none;
              pointer-events: none; color: var(--stitch);
              opacity: var(--stitch-op); z-index: 0; }
.bfa-mast-logo { position: absolute; left: 22px; top: 22px; width: 96px;
                 height: auto; aspect-ratio: 155.91 / 51.79;
                 color: var(--logo-ink); z-index: 2; }
.bfa-mast-text { position: absolute; left: 50%; transform: translateX(-50%);
                 top: 96px; width: 420px; text-align: center; z-index: 1; }
.bfa-mast-title { font-size: 28px; font-weight: 700; line-height: 1.2;
                  color: var(--heading); }
.bfa-mast-sub { font-size: var(--chrome); color: var(--muted);
                line-height: var(--leading); margin-top: 2px; }
@media (max-width: 640px) {
  /* Only the string's two ends show beside the title here, as intended. */
  .bfa-mast { height: 200px; }
  .bfa-stitch { width: 720px; height: 251px; top: -14px; }
  .bfa-mast-text { width: 260px; top: 84px; }
  /* MEASURED, 390px: at the title's height the string's ends leave a gap
     from about -154px to +109px around the centre, so a centred title has
     about 204px. The Bangla title is wider and touched the right end; it
     wraps to two lines instead, and the box is not widened. */
  .bfa-mast-title { max-width: 204px; margin: 0 auto; }
  .bfa-mast-logo { width: 84px; left: 16px; top: 16px; }
}

/* THE WELCOME CARD (render_ask): the official group-meeting illustration
   beside the intro and the controls, until the first question; then it
   goes, and the answer has the space. Whole, at its natural ratio. */
.st-key-welcome { background: var(--card); border: 1px solid var(--card-line);
                  border-radius: 10px; padding: 22px;
                  margin: 12px 22px 18px; width: calc(100% - 44px) !important; }
.st-key-welcome .st-key-mode, .st-key-welcome .st-key-ask {
  padding-left: 0; padding-right: 0; }
.bfa-illus { display: block; width: 100%; height: auto;
             aspect-ratio: 578.75 / 350.21; color: var(--illus); }
.bfa-welcome-intro { font-size: 15px; line-height: var(--leading);
                     color: var(--ink); }
@media (max-width: 640px) {
  .bfa-illus { max-width: 340px; margin: 0 auto; }
}

/* Stat cards. Four across, collapsing to two then one on a narrow
   screen -- an officer's phone should not scroll sideways. */
.bfa-stats { display: grid; grid-template-columns: repeat(4, 1fr);
             gap: 12px; padding: 0 22px 18px; }
@media (max-width: 900px) { .bfa-stats { grid-template-columns: 1fr 1fr; } }
@media (max-width: 520px) { .bfa-stats { grid-template-columns: 1fr; } }
.bfa-stat { background: var(--card); border: 1px solid var(--card-line);
            border-radius: 10px; padding: 14px 16px; }
.bfa-stat .v { font-size: 30px; font-weight: 700; line-height: 1.1;
               color: var(--stat); }
.bfa-stat .l { font-size: var(--chrome); color: var(--ink); margin-top: 4px; }
.bfa-stat .n { font-size: 11px; color: var(--muted); margin-top: 3px;
               overflow-wrap: anywhere; }

/* THE FAQ INTRO PHOTO, AT ITS OWN 3:2. The file is 1200x800, so
   cover at 3/2 crops nothing -- the banners this replaces showed a 3:2
   photo at about 5.5:1 and cut away some 70% of it. !important, MEASURED:
   Streamlit's markdown image rule otherwise wins (journal 4m). */
.bfa-faq-fig { margin: 0; }
.bfa-faq-photo { display: block; width: 100% !important;
                 max-width: 100% !important; height: auto !important;
                 aspect-ratio: 3 / 2; object-fit: cover !important;
                 border-radius: 10px; }
.bfa-faq-fig figcaption { font-size: var(--small); color: var(--muted);
                          margin-top: 6px; }
.bfa-faq-head { font-size: 22px; font-weight: 700; line-height: 1.25;
                color: var(--heading); margin-bottom: 6px; }
.st-key-faq_intro { margin-bottom: 6px; }
/* THE FAQ (render_faq). One expander per approved question, in the same
   22px gutter as every other section. The answer keeps its line breaks:
   a figure list is lines, and run together it is a paragraph of numbers. */
.st-key-faq { padding: 4px 22px 28px; }
.st-key-faq .bfa-label { margin-top: 18px; }
.st-key-faq [data-testid="stExpander"] summary p { font-size: 17px; }
.bfa-faq-body { white-space: pre-line; }
.bfa-faq-en { font-size: 15px; line-height: var(--leading);
              color: var(--ink); }
.bfa-soon { background: var(--card); border: 1px solid var(--card-line);
            border-radius: 10px; padding: 22px; margin: 4px 22px 22px;
            font-size: 14px; line-height: var(--leading);
            color: var(--ink); }
.bfa-soon .k { font-weight: 700; color: var(--accent);
               text-transform: uppercase; letter-spacing: .12em;
               font-size: var(--small); display: block; margin-bottom: 8px; }

.bfa-section { padding: 4px 22px 18px; }
.bfa-card { background: var(--card); border: 1px solid var(--card-line);
            border-radius: 10px; padding: 20px 22px; }
.bfa-label { font-size: var(--small); font-weight: 700; letter-spacing: .14em;
             text-transform: uppercase; color: var(--accent);
             margin: 0 0 12px; }
/* THE ONE LITERAL LEADING LEFT. The answer body is Bengali whatever
   the interface language is, so it does not follow --leading: 1.8 is
   the top of the exception and this is 21px text. */
.bfa-answer { font-size: $bengali_px; line-height: 1.8;
              color: var(--ink); }
.bfa-answer-en { font-size: 14px; line-height: var(--leading);
                 color: var(--muted); }
.bfa-chips { margin-top: 14px; }
/* Citation chips: the magenta highlight tint, not white on magenta, which
   is 4.25:1 and under the 4.5:1 a 12px label needs. */
.bfa-chip { display: inline-block; background: var(--chip-bg);
            border: 1px solid var(--chip-line); color: var(--chip-ink);
            /* 1.6 LITERAL, not --leading: a chip is one line inside a
               pill, so this sets the pill's height, not the leading of a
               paragraph. Tying it to the language would change the
               chip's geometry between en and bn for no reason.
               .bfa-badge below is left alone for the same reason. */
            font-size: var(--small); line-height: 1.6;
            border-radius: 999px;
            padding: 2px 11px; margin: 0 6px 6px 0; }

/* Disclosure rows, in TWO weights, and the split is the point (4e).
     .bfa-flag        why THIS answer is not what the model first said.
                      Magenta bar, full size. At most one ever shows.
     .bfa-flag.note   standing conditions true of every query. Quieter,
                      grey, and they stay ON the page. */
.bfa-flag { border-left: 3px solid var(--magenta); background: var(--raised);
            padding: 10px 14px; margin-top: 14px; font-size: var(--chrome);
            line-height: var(--leading); color: var(--ink); }
.bfa-flag.note { border-left: 2px solid var(--card-line);
                 font-size: var(--small); color: var(--muted);
                 padding: 7px 12px; margin-top: 10px; }
.bfa-flag.note .k { color: var(--ink); }
.bfa-flag .k { font-weight: 600; }
.bfa-flag .bn { font-size: 16px; }
.bfa-flag code, .bfa-meta code { font-size: var(--small);
    color: var(--muted); background: transparent; }

/* Status badges, by MEANING (BRAND.md 3.2): active teal, suspended risk,
   updated rule magenta highlight. Anything else -- including the empty
   registry's "unknown" -- is neutral, because colouring a status nobody
   recorded would be a claim. */
.bfa-status { margin-top: 6px; }
.bfa-name { font-size: 16px; color: var(--ink); margin-right: 8px; }
.bfa-badge { display: inline-block; font-size: var(--small); font-weight: 600;
             line-height: 1.5; border-radius: 999px; padding: 1px 10px;
             border: 1px solid transparent; }
.bfa-badge.ok { background: var(--ok-bg); color: var(--ok-ink); }
.bfa-badge.risk { background: var(--risk-bg); color: var(--risk-ink); }
.bfa-badge.upd { background: var(--upd-bg); color: var(--upd-ink);
                 border-color: var(--chip-line); }
.bfa-badge.neutral { background: var(--card); color: var(--muted);
                     border-color: var(--card-line); }

/* The token budget is a condition of the DAY, not of this answer, so it
   sits outside the answer card. */
.bfa-budget { padding: 0 22px 18px; }
.bfa-budget .inner { border-left: 3px solid var(--muted);
                     background: var(--card); padding: 10px 14px;
                     font-size: var(--chrome);
                     line-height: var(--leading);
                     color: var(--ink); }
.bfa-budget .k { font-weight: 600; }
.bfa-meta { margin-top: 12px; font-size: var(--small); color: var(--muted); }

.bfa-chunk { display: flex; flex-wrap: wrap; gap: 4px 16px;
             align-items: baseline; padding: 9px 0;
             border-bottom: 1px solid var(--card-line);
             font-size: var(--chrome); color: var(--ink); }
.bfa-chunk .id { min-width: 180px; }
.bfa-chunk .cl { min-width: 190px; color: var(--muted); }
.bfa-chunk .sc { color: var(--muted); }
/* An outline, not a fill: a chip is what the model claimed, this badge is
   where that claim landed in the evidence. Small text, so the tint. */
.bfa-chunk .cited { font-size: 10px; font-weight: 700; letter-spacing: .08em;
                    color: var(--accent); border: 1px solid var(--accent);
                    border-radius: 3px; padding: 1px 5px; margin-left: 2px; }
.bfa-orphan { border-left: 3px solid var(--magenta); background: var(--card);
              padding: 10px 14px; margin: 4px 0 12px; font-size: var(--chrome);
              line-height: var(--leading); color: var(--ink); }
.bfa-orphan .k { font-weight: 600; }

/* THE NOTE IS OFF THE BAR. Small text on the page ground, in grey, where
   it reads at 8.21:1 (light) / 10.60:1 (dark) -- on magenta it was 4.25:1. */
.bfa-foot-note { font-size: var(--small); line-height: var(--leading);
                 color: var(--muted); max-width: 820px;
                 padding: 32px 22px 16px; }
/* THE BAR: the programme name and nothing else, left-aligned, 21px white
   on #EC008C, in a 52px bar (BRAND.md 11), in the interface language --
   English in the Helvetica/Arial stack, Bangla in the Bengali one. BOLD
   700, not BRAND.md's semibold -- a RECORDED EXCEPTION (journal 4p): white
   on #EC008C is 4.25:1, a pass only as WCAG large text, and at 21px that
   needs bold. Full width as a block: width 100% of its column, padding
   inside it, never 100vw -- so it ends at the scrollbar and adds no
   horizontal scroll. */
.bfa-footer { background: var(--magenta); height: 52px; width: 100%;
               box-sizing: border-box; padding: 0 22px;
               display: flex; align-items: center; }
.bfa-footer .name { font-size: 21px; font-weight: 700; line-height: 1;
                    color: var(--on-magenta); text-align: left; }
""").safe_substitute(latin=BRAND["latin"], bengali=BRAND["bengali"],
                     bengali_px=BRAND["bengali_px"])


def theme_vars(theme, lang):
    """The :root block binding the stylesheet's roles to one theme and one
    interface language. -> str"""
    roles = {k: v for k, v in THEMES[theme].items() if k != "logo"}
    roles["on-magenta"] = PALETTE["white"]
    roles["chrome"] = BRAND["chrome_px"][lang]
    roles["small"] = BRAND["small_px"][lang]
    roles["leading"] = BRAND["leading"][lang]
    body = " ".join(f"--{k}: {v};" for k, v in roles.items())
    # color-scheme tells the browser which way to draw what CSS cannot
    # reach -- scrollbars, autofill, the caret.
    scheme = "dark" if theme == "dark" else "light"
    return f":root {{ {body} color-scheme: {scheme}; }}"


# --------------------------------------------------------------- the parts
# No spinner text of its own: index() is only called inside ask(), which
# already runs under the translated "Searching the manuals" spinner. (The
# old text also named LaBSE, which is no longer the default index.)
@st.cache_resource(show_spinner=False)
def index():
    """One index per process. Given the directory explicitly."""
    return retrieve.Index(INDEX_DIR)


@st.cache_data(show_spinner=False)
def gold_by_text():
    """{canon(question text): gold question} across the gold files.

    THE POST-FILTER NEEDS A GOLD RECORD, and a typed question has no id. Its
    constraints -- must_not_contain_literals, forbidden_numbers_from_clause
    -- are per question and cannot be inferred from the text, so a question
    with no record has NOTHING to filter against. That is reported on screen
    rather than rendered as a clean pass: an unarmed filter and a filter
    that found nothing look identical from the outside.

    Variants are indexed too; a field officer is likelier to type one.
    """
    out = {}
    for path in GOLD_FILES:
        for q in generate.load_questions_by_id(path).values():
            for text in [q.get("question_bn")] + list(
                    q.get("question_variants") or []):
                if text:
                    out[canon(text).strip()] = q
    return out


def forbidden_numbers():
    """The post-filter's forbidden figures, raw (out/forbidden.json, local)
    or hashed (out/forbidden.hashed.json, the deploy bundle) -- or None.

    NONE IS NOT {}. An empty dict made the post-filter pass every answer and
    log "filter_fired: false", the same as a filter that checked: on
    Streamlit Cloud, where out/ is not in git, that was every answer (QA
    hunt 2026-11-24, BUG-03). ask() refuses on None. Cached by the files'
    mtimes, so a file that appears or changes is read without a restart."""
    import forbidden_store
    paths = (Path(FORBIDDEN_NUMBERS), Path(forbidden_store.HASHED))
    return _forbidden_numbers(tuple(
        (str(p), p.stat().st_mtime if p.exists() else None) for p in paths))


# The key is the paths and their mtimes. NOT "_stamp": Streamlit leaves a
# parameter whose name starts with "_" out of the cache key, and the first
# result -- "missing" -- would then be served for ever.
@st.cache_data(show_spinner=False)
def _forbidden_numbers(stamp):
    import forbidden_store
    (raw, _m1), (hashed, _m2) = stamp
    return forbidden_store.load(raw=Path(raw), hashed_path=Path(hashed))


# forbidden_numbers was itself the cached function; callers clear it.
forbidden_numbers.clear = _forbidden_numbers.clear


@st.cache_data(show_spinner=False)
def product_names():
    """{product_key: display name} from productmatch. Convention 2: no
    product literal is typed in this file, in a pattern or anywhere else."""
    import productmatch as pm
    return {key: name for key, name, _alias, _pat in pm.NAMED}


@st.cache_data(show_spinner=False)
def manifest(path=MANIFEST):
    """-> ({chunk_id: row}, {manual_id: display name}).

    THE DISPLAY FORMS ARE READ, NEVER DERIVED HERE. dedupe.clause_pair is
    the one parser and the manifest is where its output is persisted; this
    file holds no clause regex and no manual label, so a rename lands in
    one place and reaches the page without anyone editing the page.
    """
    if not Path(path).exists():
        return {}, {}
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    return ({r["chunk_id"]: r for r in doc.get("chunks") or []},
            doc.get("manuals") or {})


def cite_display(cite, chunks):
    """One model-written citation, rendered as the manual prints it. -> str

    The model writes its own CITATIONS line -- "progoti §1.1.2" -- built
    from the corpus tag and the FOLDED clause it was shown. Both are the
    matching forms, and neither is what an officer can look up: the manual
    is titled in Bengali and prints ১.১.২.

    Resolved through the chunks this query actually retrieved, so a
    citation is only re-rendered when it corresponds to something the model
    was really given. Anything else is returned UNCHANGED and therefore
    shows on the page in its raw form -- which is the useful signal, not a
    cosmetic failure: a citation that matches no retrieved chunk is one the
    model made up, and dressing it in a Bengali title would hide that.
    """
    rows, manuals = manifest()
    c = canon(cite)
    for ch in chunks:
        r = rows.get(ch["chunk_id"])
        if not r or not r.get("clause") or not r.get("clause_display"):
            continue
        if r["manual_id"] not in c:
            continue
        # digit-bounded: 1.1.2 must not match inside 1.1.20
        if not re.search(r"(?<!\d)" + re.escape(r["clause"]) + r"(?!\d)", c):
            continue
        return (f'{manuals.get(r["manual_id"], r["manual_id"])} '
                f'§{r["clause_display"]}')
    return cite


def display_answer(text, chunks):
    """The answer with every raw citation -- "dabi_2025 §2.1.2", "【progoti
    §1.1.2】" -- shown the way the chips show it. -> str

    The chips render the CITATIONS line; the model also writes citations
    inline, and those reached the page as corpus tags. Each is resolved
    through cite_display(), the chips' own renderer. One that matches no
    retrieved chunk still gets the manual's printed title and Bengali
    numerals (faq.cite_text): an answer must never show a corpus tag. The
    chip keeps the raw form in that case, because the chip is where the
    "this citation matched nothing" signal belongs, not the prose.
    """
    _rows, manuals = manifest()
    if not manuals or not text:
        return text
    ids = "|".join(re.escape(m) for m in sorted(manuals, key=len,
                                                reverse=True))
    cited = re.compile(r"(%s)\s*§\s*([0-9০-৯]+(?:\.[0-9০-৯]+)*"
                       r"(?:\s*\([^)\s]{1,4}\))?)" % ids)
    # The model also writes the tag alone -- "**dabi_2025**" as a heading
    # over its own list (seen 2026-10-26). A tag is never prose; the
    # manual's title replaces it.
    bare = re.compile(r"(?<![\w])(%s)(?![\w])" % ids)

    def show(m):
        raw = f"{m.group(1)} §{m.group(2)}"
        out = cite_display(raw, chunks)
        return out if out != raw else faq.cite_text(raw, "bn", manuals)
    text = cited.sub(show, text)
    return bare.sub(lambda m: manuals.get(m.group(1), m.group(1)), text)


@st.cache_data(show_spinner=False)
def stat_cards():
    """[(value, label, note)] -- every number READ, none typed.

    A card whose number cannot be read is not rendered. A dashboard that
    hardcodes a figure is a screenshot with extra steps: it keeps saying
    867 after the corpus changes, and nobody finds out from the page.

    THE LABEL IS A KEY, NOT TEXT. The figures are cached and the language is
    not, so the card carries a ui_strings key and the render translates it;
    the note is a file path, which is the same in both languages, or a
    (key, numbers) pair when it is a sentence.
    """
    cards = []
    rows, manuals = manifest()
    if rows:
        cards.append((f"{len(rows):,}", "stat_chunks", MANIFEST.as_posix()))
    if manuals:
        cards.append((str(len(manuals)), "stat_manuals",
                      f'{MANIFEST.name} ["manuals"]'))
    if EVAL_REPORT.exists():
        try:
            ev = json.loads(EVAL_REPORT.read_text(encoding="utf-8"))
        except ValueError:
            ev = None
        if ev:
            viol = sum(1 for r in ev if r.get("violations"))
            cards.append((f"{viol}/{len(ev)}", "stat_violations",
                          EVAL_REPORT.as_posix()))
            # THE AGGREGATION IS IMPORTED, NOT RESTATED. This card first
            # computed its own rate by filtering on `citation_achievable`
            # and read 6/10 = 60%, where the metric's own rule gives
            # 7/11 = 63.6% -- because a PASS IS PROOF OF ACHIEVABILITY and
            # the restatement dropped demonstrated successes. One number
            # on a dashboard disagreeing with the same number in the
            # report is worse than either being wrong alone. See 4h.
            from gold_eval import citation_accuracy
            hit, scored, _unach = citation_accuracy(ev)
            if scored:
                cards.append((f"{100 * hit / scored:.1f}%",
                              "stat_citation",
                              ("stat_citation_note",
                               {"hit": hit, "scored": scored})))
    return cards


@st.cache_data(show_spinner=False)
def gold_menu():
    """[(id, question, mark_key)] for the browse dropdown. Read, never typed.

    The unanswerable ones are marked. A viewer who picks one and sees a
    refusal should be able to tell that the refusal is CORRECT -- the
    manual has no answer -- rather than reading it as the demo failing.

    The mark is a ui_strings key, translated at render: this is cached
    and the interface language is not. The widget's VALUE is the id, so
    switching language relabels the options without changing the pick.
    """
    import yaml
    if not GOLD_MAIN.exists():
        return []
    doc = yaml.safe_load(GOLD_MAIN.read_text(encoding="utf-8")) or {}
    out = []
    for q in doc.get("questions") or []:
        text = (q.get("question_bn") or "").strip()
        if not text:
            continue
        ans = str(q.get("answerable", "")).lower()
        mark = {"no": "gold_mark_no",
                "partial": "gold_mark_partial"}.get(ans)
        out.append((q["id"], text, mark))
    return out


def _mf_manual(c):
    """The chunk's manual, as a human names it. Falls back to the corpus
    tag, visibly, when the manifest has no label for it."""
    rows, manuals = manifest()
    mid = (rows.get(c["chunk_id"]) or {}).get("manual_id") or c["manual_id"]
    return manuals.get(mid) or mid


def _mf_clause(c):
    """The chunk's clause as printed. Falls back to the folded form rather
    than to nothing -- a number in the wrong script still beats silence."""
    r = manifest()[0].get(c["chunk_id"]) or {}
    return r.get("clause_display") or r.get("clause") or c.get("clause") or ""


def cite_match(citations, chunks):
    """Which retrieved chunks each citation names. -> (by_chunk, orphans)

    by_chunk  {chunk_id: [citation, ...]} for every chunk a citation names
    orphans   [citation, ...] naming NO retrieved chunk

    ONE COMPARISON, SHARED WITH THE METRIC. gold_eval.cite_covers is what
    cite_ok uses to decide whether a citation matched, and it is what this
    uses to decide whether to badge a chunk. A second matcher here would
    drift from the score, and the drift would be invisible in the worst
    way: the page would show CITED on a chunk the metric counted as a miss,
    which is a page confidently disagreeing with the number in the report.

    ORPHANS ARE THE POINT. A citation matching nothing retrieved is either
    fabricated or scoped to a manual the query never searched, and it is
    the one thing this view can surface that no score on its own will --
    metric-side it is just "citation wrong", with no way to see that the
    clause was never in the context. Surfaced above the list, not hidden in
    it, because an absent row is not something a reader notices.

    SEVERAL CHUNKS PER CITATION IS NORMAL HERE, not an ambiguity to resolve.
    516 of 867 chunks are byte-identical across the two manuals and the same
    clause number is often carried by several retrieved chunks -- §1.1.2
    alone can return three. Every chunk a citation legitimately names is
    badged; picking one would assert a precision the citation does not have.
    """
    from gold_eval import cite_covers
    by_chunk, orphans = {}, []
    for cite in citations or []:
        hit = False
        for ch in chunks:
            if not ch.get("clause"):
                continue
            # The chunk's own citation, in the form the model was shown.
            own = f'{ch["manual_id"]} §{ch["clause"]}'
            # cite_ok's test: the same manual, this clause or a sub-clause.
            # A bare manual id badges nothing and is an orphan (BUG-09).
            if cite_covers(own, cite):
                by_chunk.setdefault(ch["chunk_id"], []).append(cite)
                hit = True
        if not hit:
            orphans.append(cite)
    return by_chunk, orphans


# A PROVIDER'S RATE LIMIT, in the words each one uses. Groq's survives in
# generate's "every model failed; tried [... 'status': 429 ...]" (the SDK's
# own text: "Error code: 429 ... rate_limit_exceeded"); Gemini's in the
# EmbeddingUnavailable text ("429 RESOURCE_EXHAUSTED"). Never a bare 429:
# an error's detail can carry token counts, and "1,429" is not a limit.
_RATE_LIMIT = re.compile(r"RESOURCE_EXHAUSTED|rate[ _-]?limit|'status': 429"
                         r"|code: 429|too many requests", re.I)


def rate_limited(exc):
    """-> bool: did the provider refuse for its rate limit or quota?"""
    return bool(_RATE_LIMIT.search(str(exc)))


def _is_memory_exhaustion(exc):
    """Is this the machine running out of room, rather than a real fault?

    TWO DIFFERENT EXCEPTIONS, and catching only the obvious one is not
    enough. Measured on this machine, 19 Sep 2026, loading the same model
    under the same conditions:

      MemoryError                              the allocator gave up
      OSError 1455, "The paging file is too    the COMMIT ceiling was hit,
      small for this operation to complete"    in safetensors' mmap

    The second is the one that actually fired during the live incident, and
    it is an OSError -- so a handler written for MemoryError alone still
    renders a traceback for the failure most likely to happen here. §4f
    records why: the binding limit on this machine is commit charge, not
    physical RAM, and Windows reports a commit failure as 1455.

    NARROW ON PURPOSE. FileNotFoundError is an OSError too, and a missing
    or moved index must NOT be reported as "out of memory" -- that would
    send someone to close applications over a broken path. Anything that is
    not recognisably the commit ceiling is re-raised.
    """
    if isinstance(exc, MemoryError):
        return True
    return (isinstance(exc, OSError)
            and (getattr(exc, "winerror", None) == 1455
                 or "paging file is too small" in str(exc).lower()))


def _is_abstention(text):
    """Did the MODEL refuse, in its own words? -> bool

    gold_eval's detector, not a second one. The page and metric 3 must
    agree about what counts as an abstention: a page that called something
    a refusal while the score counted it as an answer would be worse than
    silent, because it would look authoritative.
    """
    from gold_eval import is_abstention
    return is_abstention(text or "")


def model_refused(answer, meta):
    """Is this answer a refusal the MODEL wrote, from clauses it read? -> bool

    Only then is "the clauses were read, and they do not give an answer"
    true. A fixed sentence is not that, though the detector matches it: the
    registry's NO_SUCH_NAME_BN for an unknown product (rule 6), every
    withheld answer (rule 4, no model call at all), a current-rule sentence
    (rule 2) -- the note sat under each of them (BUG-06 follow-up). So: the
    model was called, its own text survived the registry (answer_kept), the
    floor and the post-filter did not substitute theirs, and no suspended
    product is named -- "open the clauses and judge for yourself" must not
    send an officer to a withdrawn product's terms.
    """
    return (bool(meta.get("model")) and meta.get("answer_kept", True)
            and not meta.get("floor_fired") and not meta.get("filter_fired")
            and not meta.get("suspended")
            and _is_abstention(answer))


def esc(s):
    return html.escape(s or "")


def esc_lines(s):
    """esc(), with each line break kept as <br>. The answer sits in ONE
    markdown string, and CommonMark ends an HTML block at a blank line: the
    rest of a multi-line answer rendered as markdown ("- " and "**" literal
    beside rendered bullets), and a figure list ran together (QA hunt
    2026-11-24, BUG-15)."""
    return esc(s).replace("\r\n", "\n").replace("\n", "<br>")


def _ts():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def ask(question):
    """Reviewed FAQ first; else retrieve, guard, budget-check, generate,
    post-filter. -> render dict.

    Calls retrieve and generate as a run does. The only thing added is that
    every branch it can take is reported back, so nothing that changed the
    answer is invisible on the page.

    A question an approved FAQ answer answers (faqmatch.py) gets that answer
    and never reaches the model, so the registry's refusal rules in
    generate.py are not consulted for it. The reviewed text is what a
    person approved against the manuals and the registry's statuses, and
    an edit to it voids that approval (faq.py).
    """
    qid = "D-" + _ts()

    # NEVER UNPROTECTED. Without the forbidden figures the post-filter -- the
    # guarantee that a clause figure the model must not quote never reaches
    # the page -- would pass everything and say nothing. Checked before the
    # embedder or the model is called, so a broken deployment costs no quota
    # and is seen on the first question (QA hunt 2026-11-24, BUG-03).
    import forbidden_store
    fb = forbidden_numbers()
    gold = gold_by_text().get(canon(question).strip())
    # No data, or hashes the key cannot open: the same refusal.
    why = forbidden_store.problem(fb)
    unarmed = forbidden_store.armed_but_missing(gold, fb) if not why else []
    if why or unarmed:
        why = why or "the forbidden-figure data lacks clause(s) %s" % unarmed
        meta = {"id": qid, "run_id": qid, "source": "demo",
                "question_bn": question, "answered": False,
                "infrastructure_failure": "forbidden_figures_missing",
                "failure_detail": why, "provider": None, "model": None,
                "pinned_model": MODEL, "index_dir": str(INDEX_DIR)}
        OUT.mkdir(parents=True, exist_ok=True)
        with DEMO_META.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(meta, ensure_ascii=False) + "\n")
        return {"id": qid, "chunks": [], "unprotected": True, "error": why,
                "meta": meta}

    # THE MACHINE, NOT THE INDEX. Loading LaBSE and encoding the query are
    # the two steps here that can exhaust memory, and on this machine they
    # do: journal §4f records the measurement -- the same Index() call that
    # succeeded at 14:53 raised MemoryError at 19:19, at 11.5 GB commit
    # charge against a 14.4 GB limit, with the editors and a browser open.
    # The index files were verified intact afterwards.
    #
    # WHY THIS IS CAUGHT RATHER THAN ALLOWED TO PROPAGATE. Uncaught, this
    # renders a full traceback in the answer area, whose top frames name
    # retrieve.Index and faiss -- so the obvious reading is "the index is
    # broken", which is precisely the wrong conclusion and the expensive
    # one. It is a property of the machine, and the page says so.
    #
    # The cache entry is dropped so the next ask retries the load: the
    # advice on screen is to close applications and reload, and that advice
    # has to actually work.
    loaded = False
    try:
        ix = index()
        loaded = True
        # ONE EMBEDDING: matched against the reviewed FAQ first, then -- only
        # if nothing matches -- reused for retrieval.
        qv = ix.query_vector(question)
        hit, match_why = faq_match(question, qv, ix)
        if hit:
            return reviewed_answer(qid, question, hit)
        chunks = ix.search(question, k=K, qv=qv)
    except embed.EmbeddingUnavailable as exc:
        # THE HOSTED EMBEDDER IS DOWN OR THE DAY'S QUOTA IS SPENT.
        #
        # A plain Bengali sentence, never a traceback. Without an embedder
        # there is no retrieval, and without retrieval there is no answer --
        # but that is a fact about the service, not about the manual, and the
        # reader is a field officer who can only act on one of those. The
        # operator detail goes to the meta row with everything else.
        #
        # NOT an abstention. An abstention is a decision the system made
        # about the question; this is the system not having run. The meta row
        # says answered=False and names the failure so the two can never be
        # counted together.
        meta = {"id": qid, "run_id": qid, "source": "demo",
                "question_bn": question, "k": K,
                "index_dir": str(INDEX_DIR), "answered": False,
                "infrastructure_failure": "EmbeddingUnavailable",
                "rate_limited": rate_limited(exc),
                "failure_detail": str(exc)[:200],
                "failed_at": "retrieval: embedding the question",
                "note": "hosted embedder unreachable or daily quota spent",
                "provider": None, "model": None, "pinned_model": MODEL,
                "floor_fired": False, "filter_fired": False,
                "filter_hits": [], "top_fused": None, "n_chunks": 0,
                "prompt_tokens": None, "output_tokens": None}
        OUT.mkdir(parents=True, exist_ok=True)
        with DEMO_META.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(meta, ensure_ascii=False) + "\n")
        # "infra" names WHICH failure. The card used to read only the flag,
        # so this branch rendered the out-of-memory card: a spent quota was
        # reported to the reader as a machine fault, with advice (close
        # applications, raise the page file) that cannot help.
        return {"id": qid, "chunks": [], "infra": "embedder", "meta": meta,
                "limit": meta["rate_limited"]}
    except generate.MissingKey as exc:
        # A KEY NOT CONFIGURED: a deployment fault, not the reader's. The
        # officer gets the plain error card; with BFA_DEV=1 the reason names
        # the variable (never a value).
        return {"id": qid, "chunks": [], "error": str(exc).splitlines()[0]}
    except (MemoryError, OSError) as exc:
        if not _is_memory_exhaustion(exc):
            raise               # a real fault: a missing index, a bad path
        # ONLY DROP THE CACHE IF THE LOAD ITSELF FAILED. If the index was
        # already resident and it was the query encode that ran out of
        # room, the index is fine -- clearing it would throw away a good
        # model and make the NEXT question pay a full reload it did not
        # need, on a machine that has just demonstrated it cannot afford
        # one. Streamlit does not cache a failed cache_resource call, so
        # when the load is what failed there is nothing cached anyway and
        # this is belt and braces.
        if not loaded:
            try:
                index.clear()
            except Exception:             # clearing is best-effort; the
                pass                      # message matters more
        # RECORDED AS INFRASTRUCTURE, NOT AS AN ANSWER. No answer row is
        # written at all -- there is no answer, and a placeholder one would
        # be counted by anything that reads the answers file. The meta row
        # is written because the attempt happened and should be traceable,
        # and it carries answered=False plus the failure so it can never be
        # mistaken for an abstention, which is a decision the system made.
        meta = {"id": qid, "run_id": qid, "source": "demo",
                "question_bn": question, "k": K,
                "index_dir": str(INDEX_DIR),
                "answered": False,
                "infrastructure_failure": type(exc).__name__,
                "failure_detail": str(exc)[:200],
                "winerror": getattr(exc, "winerror", None),
                "failed_at": "retrieval: loading the index or encoding "
                             "the query",
                "note": "machine commit ceiling, not the index; "
                        "see journal 4f",
                "provider": None, "model": None, "pinned_model": MODEL,
                "floor_fired": False, "filter_fired": False,
                "filter_hits": [], "top_fused": None, "n_chunks": 0,
                "prompt_tokens": None, "output_tokens": None}
        OUT.mkdir(parents=True, exist_ok=True)
        with DEMO_META.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(meta, ensure_ascii=False) + "\n")
        return {"id": qid, "chunks": [], "infra": "memory", "meta": meta}

    row = {"question_id": qid, "question_bn": question, "chunks": chunks}

    # The context of this query, written before anything is sent. It is also
    # what the corpus guard is asked about: the guard decides from the file,
    # so the demo goes through the same door a run does rather than
    # asserting its own answer to the question the guard asks.
    OUT.mkdir(parents=True, exist_ok=True)
    DEMO_RETRIEVED.write_text(
        json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
    try:
        guard = generate.check_corpus_guard(
            DEMO_RETRIEVED, PROVIDER, DEMO_CORPUS_REASON)
    except generate.ProviderError as e:
        return {"id": qid, "chunks": chunks, "error": str(e)}

    # THE TPD LEDGER. Groq's free tier is 200,000 tokens per day per model
    # and the response headers do not carry it, so the ceiling otherwise
    # arrives as a refusal part-way through. Checked before the call: a
    # demo that dies on a provider error looks like a broken demo.
    #
    # THE FLOOR IS CHECKED FIRST, and the order is not cosmetic. A query
    # that abstains below the floor never calls the provider and costs
    # nothing, so running the preflight over it would refuse a free answer
    # on a budget it was never going to touch -- measured here on 19 Sep
    # 2026, with the day's budget at 99% and a below-floor question
    # returning "REFUSING TO START" instead of its abstention. answer_one
    # owns the floor decision; this only asks whether it is about to fire.
    top = chunks[0]["fused_score"] if chunks else 0.0
    if chunks and top >= FLOOR:
        notes = []
        ok, budget_msg = generate.tpd_preflight(
            PROVIDER, MODEL, [row], out=notes.append)
        if not ok:
            return {"id": qid, "chunks": chunks, "error": budget_msg,
                    "budget": budget_msg, "limit": True}
    else:
        budget_msg = (f"no provider call: top fused {top:.4f} is below the "
                      f"floor of {FLOOR}, so nothing counts against today's "
                      f"budget")

    generate.configure(PROVIDER, MODEL, timeout_s=EXTERNAL_TIMEOUT_S,
                       wait_budget_s=RATE_LIMIT_WAIT_S)
    try:
        answer, meta = generate.answer_one(row, FLOOR, glossary=GLOSSARY)
    except generate.ProviderError as e:
        return {"id": qid, "chunks": chunks, "error": str(e),
                "limit": rate_limited(e)}

    if POST_FILTER and gold is not None:
        answer, fmeta = generate.post_filter(answer, gold, fb)
        meta.update(fmeta)
    else:
        meta.update({"filter_fired": False, "filter_hits": [],
                     "filter_skipped": ("post-filter off" if not POST_FILTER
                                        else "question not in gold file")})
    meta["corpus_guard"] = guard
    meta["pinned_model"] = MODEL
    meta["run_id"] = qid
    meta["glossary"] = GLOSSARY
    # Demo-only additions to the run's meta shape. A demo row must be
    # findable, and must never be mistaken for an evaluation row.
    meta["source"] = "demo"
    meta["question_bn"] = question
    meta["k"] = K
    meta["index_dir"] = str(INDEX_DIR)
    meta["tpd_note"] = budget_msg
    # the closest FAQ and why it was not shown: the evidence for moving
    # faqmatch.THRESHOLD, collected from real questions
    meta["faq_match"] = match_why

    for path, rec in ((DEMO_ANSWERS, answer), (DEMO_META, meta)):
        with path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    return {"id": qid, "answer": answer, "meta": meta, "chunks": chunks,
            "guard": guard, "budget": budget_msg,
            "gold_id": (gold or {}).get("id")}


def crashed(question, exc):
    """The render dict for an exception ask() raised, and its meta row.
    Not an abstention and not an answer: answered=False, with the failure
    named, like the other infrastructure rows."""
    qid = "D-" + _ts()
    detail = "%s: %s" % (type(exc).__name__, str(exc)[:200])
    meta = {"id": qid, "run_id": qid, "source": "demo",
            "question_bn": question, "answered": False,
            "infrastructure_failure": "exception",
            "failure_detail": detail, "pinned_model": MODEL,
            "index_dir": str(INDEX_DIR)}
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        with DEMO_META.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(meta, ensure_ascii=False) + "\n")
    except OSError:
        pass                    # the card matters more than the log row
    return {"id": qid, "chunks": [], "error": detail, "meta": meta}


def faq_match(question, qv, ix):
    """REVIEWED ANSWERS FIRST. The approved FAQ answer this question asks
    for, or None. -> (hit or None, why)

    faqmatch decides; this only supplies the FAQ as it stands on disk and
    keeps a failure here from costing the officer an answer. The FAQ
    questions' vectors are cached by content (out/faq_match/), so this
    embeds nothing on a warm cache; on a cold one -- a fresh clone, or a
    question just re-worded by a reviewer -- it embeds them once. If that
    fails, the question goes to retrieval as it did before this existed:
    a missed match costs a generated answer, never the answer.

    Only an index built with faqmatch.MODEL can match: a vector from any
    other embedder is not comparable with the FAQ's."""
    if ix.cfg.get("model") != faqmatch.MODEL:
        return None, {"faq_skipped": f"index embedder {ix.cfg.get('model')} "
                                     f"is not {faqmatch.MODEL}"}
    p = faq.PATH
    rows = faq_rows(str(p), p.stat().st_mtime if p.exists() else 0)
    try:
        hit, why = faqmatch.match(question, qv, ix.model, rows)
    except embed.EmbeddingUnavailable as exc:
        return None, {"faq_skipped": "embedding the FAQ questions: "
                                     + str(exc)[:160]}
    except Exception as exc:                             # noqa: BLE001
        # ANY failure here costs a match, never the answer: the docstring's
        # promise, which a corrupt or half-written vector cache used to break
        # with a traceback on every question (BUG-14).
        return None, {"faq_skipped": "%s: %s" % (type(exc).__name__,
                                                 str(exc)[:160])}
    if hit:
        # The officer's language, and the answer as approved in it --
        # faq.view falls back to the reviewed Bengali, and says so, when
        # the English is not approved.
        row = next(r for r in faq.shown(rows) if r["id"] == hit["id"])  # BUG-19
        hit["row"] = row
        hit["view"] = faq.view(row, faqmatch.answer_lang(question,
                                                         hit["lang"]),
                               manifest()[1])
    return hit, why


def reviewed_answer(qid, question, hit):
    """The render dict for a question the reviewed FAQ answers. No
    retrieval and no provider call, so no tokens; the meta row says which
    FAQ answered it and at what similarity, so a wrong match can be traced
    and the threshold moved on evidence."""
    meta = {"id": qid, "run_id": qid, "source": "demo",
            "question_bn": question, "answered": True,
            "answer_source": "reviewed FAQ", "faq_id": hit["id"],
            "faq_score": hit["score"], "faq_matched_lang": hit["lang"],
            "faq_answer_lang": hit["view"]["lang_used"],
            "faq_threshold": faqmatch.THRESHOLD,
            "provider": None, "model": None, "pinned_model": MODEL,
            "floor_fired": False, "filter_fired": False, "filter_hits": [],
            "top_fused": None, "n_chunks": 0,
            "prompt_tokens": None, "output_tokens": None}
    OUT.mkdir(parents=True, exist_ok=True)
    with DEMO_META.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(meta, ensure_ascii=False) + "\n")
    return {"id": qid, "faq": hit, "chunks": [], "meta": meta}


def open_in_faq(fid, lang):
    """The reviewed answer's link: switch to the FAQ tab with that answer
    open. A button callback, so both are set before the rerun draws the
    tabs."""
    st.session_state["tabs"] = t("tab_faq", lang)
    st.session_state["faq_open"] = fid
    st.session_state["faq_q"] = ""      # a search must not hide it


def product_rows(question):
    """(rows, populated, total) for the products THE QUESTION names.

    Read from data/registry/products.csv AT QUERY TIME, never from a chunk --
    a chunk records what the manual said, not whether the product is still
    sold. Each row is (name_bn, status), status "" when unknown.

    THE REGISTRY, NOT THE CATALOGUE. This panel used to read
    products_catalogue.csv, whose status column is empty (0 of 43), so it
    said "unknown" for every product while generate.py -- which applies the
    registry's rules -- was already leading the answer with the registry's
    status sentence. The page and the answer disagreed about the same
    product. Both now read the same file, through registry.py.

    THE REGISTRY IS THE FIELD TEAM'S SHEET, so a status from it is shown as
    a status. The old "unverified" qualifier existed because the catalogue
    recorded no one who had checked; the registry is the check.

    QUESTION-NAMED ONLY. If the question names no product there is no panel:
    a status the officer did not ask for is noise, and noise in the
    disclosure is how a real disclosure stops being read. A product
    productmatch recognises but the registry does not list gets a row saying
    so -- silence there would read as "available".
    """
    import registry
    reg = registry.load()
    # registry.products_named puts suspended first, so the row that changes
    # what an officer may offer is the one read first.
    hits = {p["product_id"]: p for p in reg.products_named(question)}
    keys = list(hits) + [k for k in retrieve.products_named(question)
                         if k not in hits]
    if not keys:
        return [], 0, 0
    by_id = {p["product_id"]: p for p in reg.products}
    names = product_names()
    rows = []
    for k in keys:
        p = hits.get(k) or by_id.get(k)
        rows.append((p["name_bn"], (p.get("status") or "").strip()) if p
                    else (names.get(k, k), ""))
    populated = sum(1 for p in reg.products if (p.get("status") or "").strip())
    return rows, populated, len(reg.products)


# STATUS BY MEANING (BRAND.md 3.2), keyed by the registry's OWN values --
# data/registry/README.md: active · suspended · pilot. active is the teal
# pair and suspended the risk pair. pilot has no colour in the brief's list
# (its magenta highlight is for an UPDATED RULE, which is a different
# table), so it is neutral; no product is in pilot today. A value outside
# this list is shown as written, neutral, never coloured as if understood.
STATUS_CLASS = {"active": "ok", "suspended": "risk", "pilot": "neutral"}


def status_badge(raw, lang):
    """One registry status, as a badge in the colour of what it means. -> html"""
    if not raw:
        return (f'<span class="bfa-badge neutral">'
                f'{esc(t("status_unknown", lang))}</span>')
    key = raw.lower()
    label = (t(f"status_{key}", lang) if f"status_{key}" in ui_strings.STRINGS
             else raw)
    return (f'<span class="bfa-badge {STATUS_CLASS.get(key, "neutral")}">'
            f'{esc(label)}</span>')


# -------------------------------------------------------------- the render
def current_lang():
    """The interface language for this session. The segmented control owns
    the value (key "lang"); this only reads it."""
    v = st.session_state.get("lang")
    return v if v in ui_strings.LANGS else ui_strings.DEFAULT_LANG


def current_theme():
    v = st.session_state.get("theme")
    return v if v in THEMES else DEFAULT_THEME


def programme_names():
    """{dabi, progoti} for the strings that name them. Read from productmatch,
    never typed here (Convention 2)."""
    import productmatch as pm
    return {k: pm.PROGRAMME_NAMES[k][0] for k in ("dabi", "progoti")}


def t(key, lang, **kw):
    """ui_strings.t, with the programme names always available to fill."""
    return ui_strings.t(key, lang, **{**programme_names(), **kw})


def n(value, lang):
    """A number already formatted as text, in the interface's numerals."""
    return ui_strings.num(value) if lang == "bn" else str(value)


def keep_choice(key, default, options):
    """Before a choice widget with TRANSLATED labels is drawn: hand it its
    stored choice again, in this run's language. -> the widget's key

    STREAMLIT STORES A CHOICE BY ITS LABEL. In 1.64 radio, selectbox and
    segmented_control all serialise the formatted option, not the option:
    "Ask your own", not "own". A language switch changes every label, so
    the stored one matched nothing -- the radio showed no selection and the
    value fell back to its default, putting an officer who had chosen "Ask
    your own" back on the samples. Stable option keys alone cannot fix it.

    So the choice lives under `key`, as the option's own stable key; the
    widget lives under `key + "_w"`, is given that choice on every run (and
    so shows it in the current language), and hands a change back through
    choice_changed. Never pass the widget a default as well: Streamlit
    warns when both are set. A stored choice that is no longer an option
    (the sample list changed) goes back to the default."""
    if st.session_state.get(key, default) not in options:
        st.session_state[key] = default
    st.session_state.setdefault(key, default)
    wkey = key + "_w"
    st.session_state[wkey] = st.session_state[key]
    return wkey


def choice_changed(key):
    """on_change for a keep_choice widget: the new choice is stored."""
    st.session_state[key] = st.session_state[key + "_w"]


def render_prefs(lang):
    """The language and display switches, at the right end of the tab row
    (below 640px, on their own row above it). Not in the header: there the
    stitch's right end ran into them.

    REMEMBERED FOR THE SESSION, in session_state, and NOT in the URL.
    Streamlit's bind="query-params" was tried and rejected on measurement:
    it writes the option's DISPLAYED label to the URL, and the display
    switch's label is translated -- so after a language switch the URL's
    ?theme=Dark no longer names an option, and Streamlit silently drops it.
    A reload starts a new Streamlit session anyway, so session_state is
    exactly "for the session".

    THE LANGUAGE SWITCH keeps key="lang": its labels ("English", "বাংলা")
    are the same in both languages, so its stored label never goes stale.
    THE DISPLAY SWITCH's labels are translated ("Light", "লাইট"), so its
    choice is kept by keep_choice -- the same defect as the ask-mode radio.
    required=True, because a segmented control otherwise deselects on a
    second click and leaves the page with no language at all."""
    st.session_state.setdefault("lang", ui_strings.DEFAULT_LANG)
    with st.container(key="prefs", horizontal=True,
                      horizontal_alignment="right", gap="small"):
        st.segmented_control(
            t("lang_label", lang), ui_strings.LANGS,
            format_func=lambda v: t(f"lang_{v}", lang),
            required=True, key="lang", persist_state="session",
            label_visibility="collapsed")
        st.segmented_control(
            t("theme_label", lang), tuple(THEMES),
            format_func=lambda v: t(f"theme_{v}", lang),
            required=True, key=keep_choice("theme", DEFAULT_THEME, THEMES),
            on_change=choice_changed, args=("theme",),
            label_visibility="collapsed")


# The provider keys, by the names generate.load_key reads, and the key of
# the forbidden-figure hashes (forbidden_store.secret reads it the same way).
SECRET_KEYS = (generate.KEY_ENV["groq"], generate.KEY_ENV["gemini"],
               forbidden_store.KEY_ENV)


def load_secrets():
    """The keys from st.secrets -- Streamlit Cloud's Secrets box, or a local
    .streamlit/secrets.toml -- and from the environment (.env) where a key
    is not there. -> [names taken from st.secrets]

    generate.load_key reads os.environ, so a secret is copied into it; its
    load_dotenv never overrides a variable already set, so a secret wins.
    No secrets file is not an error: load_if_toml_exists says so quietly,
    where reading st.secrets would print a warning on the page."""
    try:
        if not st.secrets.load_if_toml_exists():
            return []
        found = [k for k in SECRET_KEYS if st.secrets.get(k)]
    except Exception:              # noqa: BLE001 -- a malformed secrets.toml:
        return []                  # the environment still works
    for k in found:
        os.environ[k] = str(st.secrets[k])
    return found


def main():
    # DEPLOYMENT, and a no-op on a machine that has built the corpus and
    # keeps its keys in .env. The app's paths are relative to its folder.
    os.chdir(Path(__file__).resolve().parent)
    load_secrets()
    deploy_data.install()
    lang, theme = current_lang(), current_theme()
    st.set_page_config(page_title=t("page_title", lang),
                       layout="wide", initial_sidebar_state="collapsed")
    st.markdown(f"<style>{theme_vars(theme, lang)}{CSS}</style>",
                unsafe_allow_html=True)


    # The stitch is drawn first, so it sits behind the logo and the title.
    st.markdown(
        '<div class="bfa-mast">'
        + svg_html(STITCH_SVG, "bfa-stitch")
        + svg_html(LOGO_SVG, "bfa-mast-logo", label=t("logo_alt", lang))
        + '<div class="bfa-mast-text">'
        f'<div class="bfa-mast-title">{esc(t("title", lang))}</div>'
        f'<div class="bfa-mast-sub">{esc(t("subtitle", lang))}</div>'
        '</div></div>', unsafe_allow_html=True)

    # Corpus and evaluation figures: developer information only.
    cards = stat_cards() if DEV else []
    if cards:
        def note(x):
            return t(x[0], lang, **x[1]) if isinstance(x, tuple) else x
        st.markdown(
            '<div class="bfa-stats">'
            + "".join(f'<div class="bfa-stat"><div class="v">{esc(n(v, lang))}'
                      f'</div><div class="l">{esc(t(label, lang))}</div>'
                      f'<div class="n">{esc(note(nt))}</div></div>'
                      for v, label, nt in cards)
            + '</div>', unsafe_allow_html=True)

    # TABS, NOT SEGMENTED BUTTONS, and the reason is state. Streamlit's
    # tabs switch client-side: changing tab does not re-run the script, so
    # the answer on screen survives a look at the quiz and back. A
    # segmented control is a widget -- every click is a re-run, which would
    # put the ask-guard and the quiz's one-draw-per-session through a cycle
    # they do not need. The cost is that every tab's body is rendered on
    # every run; that is affordable only because two of the three make no
    # model call and the third is guarded.
    #
    # KEYED, so a language switch -- which renames all three -- is the same
    # widget with new labels rather than three new tabs.
    #
    # on_change="rerun" SINCE THE REVIEWED-ANSWER LINK. A reviewed answer on
    # the ask tab links to its FAQ entry (open_in_faq), and the server can
    # select a tab only when the tabs track state. The cost is a rerun on
    # every tab click; it is affordable for the reason above -- the ask is
    # guarded by _asked and the quiz by its one draw per session, so a
    # rerun spends nothing.
    #
    # TRACKED STATE IS A LABEL, so a language switch would leave it naming
    # a tab that no longer exists. It is carried across here. (Before this
    # the switch reopened the first tab -- journal 4m -- and now it does
    # not.)
    labels = [t(k, lang) for k in TABS]
    open_tab = st.session_state.get("tabs")
    if open_tab is not None and open_tab not in labels:
        for k in TABS:
            if open_tab in (t(k, other) for other in ui_strings.LANGS):
                st.session_state["tabs"] = t(k, lang)
    # THE SWITCHES, drawn just before the tabs so CSS can set them on the
    # tab row's right end. A click has already reached session_state when
    # this run starts (a widget value, or choice_changed), so the lang and
    # theme read at the top of main() are the new ones.
    render_prefs(lang)
    ask_tab, faq_tab, quiz_tab = st.tabs(labels, key="tabs",
                                         on_change="rerun")
    with ask_tab:
        render_ask(lang)
    with faq_tab:
        render_faq(lang)
    with quiz_tab:
        import quiz_app
        quiz_app.render_quiz(lang)

    # The note sits on the page, above the bar, where small grey text is
    # readable; the bar carries the programme name and nothing else.
    st.markdown(
        f'<div class="bfa-foot-note">{esc(t("footer_note", lang))}</div>'
        f'<div class="bfa-footer"><div class="name {lang}">'
        f'{esc(t("footer_bar", lang))}</div></div>', unsafe_allow_html=True)



def _pick_sample(texts):
    """A sample question chosen: store it (keep_choice) and put it in the
    input. A callback, so it has run before the page is drawn -- and the
    welcome card is already gone on the run that answers it."""
    choice_changed("gold_pick")
    pick = st.session_state.get("gold_pick")
    if pick:
        st.session_state["q"] = texts[pick]
        submitted()


def submitted():
    """A question was submitted -- Search, Enter, or a sample picked. Counted,
    so render_ask can tell a submission from every other rerun."""
    st.session_state["_submits"] = st.session_state.get("_submits", 0) + 1


def _retryable(result):
    """A result that is a failure to answer, not an answer: submitting the
    same question again should try again."""
    return bool(result.get("error") or result.get("limit")
                or result.get("infra") or result.get("unprotected"))


def ask_controls(gold, lang):
    """The mode switch, the sample questions and the input. Keyed, so they
    keep their values whether they are drawn inside the welcome card or
    above the answer."""
    with st.container(key="mode"):
        # The VALUES are fixed keys and the labels come from format_func,
        # and keep_choice holds the choice across a language switch:
        # Streamlit itself stores the label, which the switch changes.
        mode = st.radio(
            t("mode_label", lang), ("browse", "own"),
            format_func=lambda v: t(f"mode_{v}", lang),
            horizontal=True, key=keep_choice("ask_mode", "browse", ("browse", "own")),
            on_change=choice_changed, args=("ask_mode",),
            label_visibility="collapsed")
        if mode == "browse" and gold:
            texts = {qid: text for qid, text, _m in gold}
            marks = {qid: m for qid, _text, m in gold}
            # Set the INPUT, do not bypass it: the chosen question then
            # travels the same path a typed one does, through the same
            # guard, so nothing about the answer surface special-cases it.
            # Its labels carry a translated mark ("[no answer in the
            # manual]"), so it is kept the same way.
            st.selectbox(
                t("gold_select", lang, n=len(gold)),
                list(texts), index=None,
                key=keep_choice("gold_pick", None, [None, *texts]),
                on_change=_pick_sample, args=(texts,),
                # The question id is an evaluation handle: developer only.
                format_func=lambda qid: (
                    (f"{qid}  " if DEV else "") + texts[qid]
                    + (f"  {t(marks[qid], lang)}" if marks[qid] else "")),
                placeholder=t("gold_placeholder", lang))

    with st.container(key="ask"):
        # The placeholder is BANGLISH, not Bengali, and not because Bengali
        # would not fit. A Bengali example would put a bare product name in
        # this file for Convention 2 to trip over, and it would advertise
        # only the input a keyboard-equipped officer can type. Banglish is
        # the harder half -- embed.expand_banglish exists for it -- so it is
        # the half worth showing on an empty page.
        # A FORM, so the question is submitted once -- by Enter or by
        # the button -- rather than on every keystroke's rerun.
        with st.form("ask", border=False, clear_on_submit=False):
            st.text_input(
                t("input_label", lang), key="q", max_chars=MAX_QUESTION_CHARS,
                placeholder=t("input_placeholder", lang))
            st.form_submit_button(t("submit", lang), type="primary",
                                  key="ask_submit", on_click=submitted)


def render_ask(lang):
    """SURFACE 1. The answer page.

    Lifted into a function so it can sit in a tab. The mode control above it
    only decides what text reaches the same input. `lang` changes the words
    around the answer, never the answer: that is in the language of the
    question, as generate.py has always produced it.

    THE WELCOME CARD, UNTIL THE FIRST QUESTION: the official group-meeting
    illustration beside the intro and the controls. Once a question is in
    the input the card is gone and the controls sit above the answer.
    """
    gold = gold_menu()
    if st.session_state.get("q"):
        ask_controls(gold, lang)
    else:
        with st.container(key="welcome"):
            pic, side = st.columns([5, 7], gap="large",
                                   vertical_alignment="center")
            with pic:
                st.markdown(svg_html(ILLUSTRATION_SVG, "bfa-illus"),
                            unsafe_allow_html=True)
            with side:
                st.markdown(f'<div class="bfa-welcome-intro">'
                            f'{esc(t("empty", lang))}</div>',
                            unsafe_allow_html=True)
                ask_controls(gold, lang)
    # Spaces or zero-width characters alone are no question: they were sent
    # to the embedder and on to the model (QA hunt 2026-11-24, BUG-29).
    question = _ZERO_WIDTH.sub("", st.session_state.get("q") or "").strip()

    # THE BUDGET, BEFORE ANYTHING IS TYPED. Warned, not enforced here: a
    # demo should say the day is nearly spent while there is still time to
    # shorten it, not fail on the question someone came to see.
    used = generate.ledger_used(PROVIDER, MODEL)
    limit = generate.TPD_LIMIT.get(PROVIDER)
    budget_warn = ""
    # Token accounting is the operator's problem, not the officer's: when
    # the budget actually runs out, the officer sees the plain error card.
    if DEV and limit and used / limit >= generate.TPD_WARN_AT:
        budget_warn = (
            '<div class="bfa-budget"><div class="inner">'
            f'<span class="k">{esc(t("budget_head", lang))}</span><br>'
            + esc(t("budget_body", lang, used=n(f"{used:,}", lang),
                    limit=n(f"{limit:,}", lang), model=MODEL))
            + '</div></div>')

    # ONLY ON A NEW QUESTION. Streamlit re-runs the script on every
    # interaction, so opening the chunk list -- or switching language or
    # theme -- would otherwise re-ask the model and spend the budget a
    # second time on the same question.
    #
    # ONCE PER QUESTION, KEPT WHERE A RERUN CANNOT LOSE IT. The result went
    # into st.session_state and the question was marked asked in a second
    # step after it. A click while the spinner showed -- Search, Enter, a
    # tab, the theme -- made Streamlit stop this run at that write, so the
    # paid result was dropped and the rerun paid again (QA hunt 2026-11-24,
    # BUG-04). Now the result goes into a plain dict, in the same statement
    # ask() returns in: filling a dict is not a point where Streamlit stops
    # a run. The dict holds the current question's result and the
    # submission it was asked under.
    #
    # A RESUBMISSION RETRIES ONLY A FAILURE. Pressing Search again with the
    # same text asks again if the last result was an error, a limit or an
    # infrastructure card -- the card says "try again" (BUG-30) -- and
    # shows the same answer, unpaid, if it was an answer. Any other rerun
    # never asks.
    sub = st.session_state.get("_submits", 0)
    answers = st.session_state.setdefault("_answers", {})
    prev = answers.get(question)
    if question and (prev is None
                     or (prev[0] != sub and _retryable(prev[1]))):
        with st.spinner(t("spinner", lang)):
            try:
                got = ask(question)
            except Exception as exc:                     # noqa: BLE001
                # NEVER A TRACEBACK ON THE PAGE. Anything ask() did not turn
                # into a card itself -- a missing index, a broken file, a
                # fault after the provider call -- becomes the plain error
                # card, and is recorded, so a theme or tab click does not run
                # it (and pay for it) again (BUG-14). The reason is logged,
                # and shown with BFA_DEV=1.
                got = crashed(question, exc)
            answers.clear()
            answers[question] = (sub, got)
    result = answers[question][1] if question and question in answers else None
    if result is None:
        # Nothing asked: the welcome card holds the intro, so there is no
        # empty answer card and no empty clause list under it.
        if budget_warn:
            st.markdown(budget_warn, unsafe_allow_html=True)
        return

    body = []
    if result.get("unprotected"):
        # THE ANSWER CHECKS COULD NOT BE LOADED (BUG-03). Nothing was asked of
        # the model: an answer that cannot be checked is not shown. The
        # officer is told who can fix it; with the developer switch on, the
        # reason names the missing file.
        body.append(f'<div class="bfa-answer-en"><b>'
                    f'{esc(t("filter_missing", lang))}</b></div>')
        if DEV:
            body.append(f'<div class="bfa-flag"><span class="k">'
                        f'{esc(t("error_reason", lang))}</span><br>'
                        f'{esc(result["error"])}</div>')
    elif result.get("limit"):
        # A RATE LIMIT -- Groq's, Gemini's, or the day's token budget. One
        # plain sentence, never the provider's text: "429 RESOURCE_EXHAUSTED"
        # is nothing an officer can act on. In BOTH languages, the
        # interface's first, because whoever hits the limit may be reading
        # the other one. Not an abstention: nothing was decided about the
        # question.
        other = "bn" if lang == "en" else "en"
        body.append(
            f'<div class="bfa-answer-en"><b>{esc(t("limit_reached", lang))}'
            f'</b></div><div class="bfa-answer-en">'
            f'{esc(t("limit_reached", other))}</div>')
    elif result.get("infra") == "embedder":
        # THE HOSTED EMBEDDER IS DOWN OR THE DAY'S QUOTA IS SPENT. One
        # sentence the reader can act on -- "try again in a while" -- and the
        # same note as the memory card: this was not a refusal.
        body.append(
            f'<div class="bfa-answer-en"><b>{esc(t("embedder_down", lang))}'
            '</b></div>')
        if DEV:
            body.append(
                f'<div class="bfa-flag note"><span class="k">'
                f'{esc(t("infra_note_head", lang))}</span><br>'
                + t("infra_note_body", lang,
                    id=f'<code>{esc(result["id"])}</code>',
                    flag='<code>answered: false</code>')
                + '</div>')
    elif result.get("infra"):
        # THE FOURTH CARD STATE. Not an abstention and not an answer: the
        # question was never put to anything. Said in the same voice as the
        # other three, and it names the cause, because the traceback this
        # replaces pointed at the index and the index is not at fault.
        body.append(
            f'<div class="bfa-answer-en"><b>{esc(t("infra_head", lang))}'
            '</b></div>')
        if not DEV:
            # The officer's version: what to do, and who to tell.
            body.append(f'<div class="bfa-flag">'
                        f'{esc(t("infra_simple", lang))}</div>')
        else:
            body.append(
                f'<div class="bfa-flag"><span class="k">'
                f'{esc(t("infra_flag_head", lang))}</span><br>'
                # infra_flag_body carries its own <br> and <b>; it is a
                # string from the table, not data, so it is not escaped.
                + t("infra_flag_body", lang, one=1, two=2, resident=2.5,
                    ceiling=15.6)
                + '</div>'
                f'<div class="bfa-flag note"><span class="k">'
                f'{esc(t("infra_note_head", lang))}</span><br>'
                + t("infra_note_body", lang,
                    id=f'<code>{esc(result["id"])}</code>',
                    flag='<code>answered: false</code>')
                + '</div>')
    elif result.get("faq"):
        # A REVIEWED ANSWER (faqmatch.py): approved text, in the officer's
        # language, with the line that says so and which FAQ question it
        # answers. The product-status panel is not added: the reviewed
        # answer states the status, as approved.
        v = result["faq"]["view"]
        cls = "bfa-answer" if v["lang_used"] == "bn" else "bfa-faq-en"
        body.append(f'<div class="{cls} bfa-faq-body">'
                    f'{esc_lines(v["answer"])}</div>')
        # citations in the INTERFACE language, as on the FAQ tab (faq.view)
        cites = [faq.cite_text(c, lang, manifest()[1])
                 for c in faq.cite_list(result["faq"]["row"])]
        if cites:
            chips = "".join(f'<span class="bfa-chip">{esc(c)}</span>'
                            for c in cites)
            body.append(f'<div class="bfa-chips">{chips}</div>')
        if v["fell_back"]:
            body.append(f'<div class="bfa-flag note">'
                        f'{esc(t("faq_en_pending", lang))}</div>')
        # The FAQ question it quotes is content, in the answer's language:
        # marked as such, inside the interface's sentence.
        quote = "\ue000"   # a private-use mark
        body.append(f'<div class="bfa-flag note">'
                    + esc(t("reviewed_note", lang, q=quote)).replace(
                        quote, f'<span class="bfa-quote">'
                               f'{esc(v["question"])}</span>')
                    + '</div>')
        if DEV:
            body.append(
                '<div class="bfa-meta">'
                + t("reviewed_meta", lang, id=esc(v["id"]),
                    score=n(f'{result["faq"]["score"]:.3f}', lang),
                    threshold=n(f'{faqmatch.THRESHOLD:.3f}', lang),
                    rid=f'<code>{esc(result["id"])}</code>',
                    path=esc(DEMO_META.as_posix()))
                + '</div>')
    elif result.get("error") and not DEV:
        # The raw reason ("groq: 429 ...") is a diagnostic; the officer gets
        # what it means for them.
        body.append(f'<div class="bfa-answer-en"><b>'
                    f'{esc(t("error_simple", lang))}</b></div>')
    elif result.get("error"):
        hint = t("error_untranslated", lang)
        body.append(
            f'<div class="bfa-answer-en"><b>{esc(t("error_head", lang))}'
            '</b></div>'
            f'<div class="bfa-flag"><span class="k">'
            f'{esc(t("error_reason", lang))}</span>'
            + (f' {esc(hint)}' if hint else '')
            + f'<br>{esc(result["error"])}</div>')
    else:
        answer, meta = result["answer"], result["meta"]
        shown = display_answer(answer["answer"], result.get("chunks") or [])
        body.append(f'<div class="bfa-answer">{esc_lines(shown)}</div>')
        if answer.get("citations"):
            chips = "".join(
                f'<span class="bfa-chip">'
                f'{esc(cite_display(c, result["chunks"]))}</span>'
                for c in answer["citations"])
            body.append(f'<div class="bfa-chips">{chips}</div>')

        # 1. THE FLOOR. No model call was made. Say which, and say why.
        if meta.get("floor_fired"):
            body.append(
                '<div class="bfa-flag"><span class="bn">'
                + esc(t("floor_note", lang)) + '</span></div>')
        # 2. THE POST-FILTER. The model answered; the answer was discarded.
        if meta.get("filter_fired"):
            body.append(
                '<div class="bfa-flag"><span class="bn">'
                + esc(t("filter_note", lang)) + '</span></div>')
        # 3. THE MODEL'S OWN ABSTENTION, and the reason this branch exists.
        # MEASURED 19 Sep 2026. The obvious test question for the floor --
        # a loan ceiling for a product whose ceiling the manuals do not
        # state -- does NOT reach the floor. It retrieves at 0.5165 against
        # a floor of 0.4044, because the clauses that NAME the product
        # score perfectly well; they simply do not carry the figure. So the
        # model is called, reads the context, and refuses in its own words
        # under rule 4.
        #
        # That refusal is the one that arrives with NO flag on it. The
        # floor and the post-filter substitute a fixed sentence this file
        # can recognise; a model-authored refusal is just prose, and on
        # screen it is indistinguishable from a system that knows nothing.
        #
        # gold_eval.is_abstention is the metric's own detector, reused
        # rather than re-written -- the page and the score must agree about
        # what an abstention is. Gated on the other two, which substitute
        # text that matches it by construction, and on every registry
        # sentence that does the same: see model_refused.
        if model_refused(answer.get("answer"), meta):
            body.append(
                f'<div class="bfa-flag"><span class="k">'
                f'{esc(t("abstain_head", lang))}</span><br>'
                f'{esc(t("abstain_body", lang))}</div>')

        if DEV and meta.get("filter_skipped"):
            # The meta row keeps generate's English reason; the page shows
            # the same reason in the interface language.
            reason = (t("filter_skip_off", lang) if not POST_FILTER
                      else t("filter_skip_nogold", lang))
            body.append(
                f'<div class="bfa-flag note"><span class="k">'
                f'{esc(t("filter_skip_head", lang))}</span><br>'
                f'{esc(t("filter_skip_body", lang, reason=reason))}</div>')

        # 4. PRODUCT STATUS, read from the registry at query time.
        rows, populated, total = product_rows(question)
        if rows:
            lines = "".join(
                f'<div class="bfa-status"><span class="bfa-name">{esc(nm)}'
                f'</span>{status_badge(raw, lang)}</div>'
                for nm, raw in rows)
            body.append(
                f'<div class="bfa-flag note"><span class="k">'
                f'{esc(t("status_head", lang))}</span>' + lines +
                f'<br>{esc(t("status_note", lang, total=total, populated=populated))}'
                '</div>')

        model_used = meta.get("model") or t("meta_no_model", lang)
        if DEV:
            body.append(
                '<div class="bfa-meta">'
                + t("meta_line", lang,
                    model=f'<b>{esc(model_used)}</b>', provider=esc(PROVIDER),
                    k=K, top=n(f'{meta.get("top_fused") or 0:.4f}', lang),
                    prompt=n(f'{meta.get("prompt_tokens") or 0:,}', lang),
                    output=n(f'{meta.get("output_tokens") or 0:,}', lang),
                    id=f'<code>{esc(result["id"])}</code>',
                    path=esc(DEMO_META.as_posix()))
                + '</div>')

    reviewed = (result or {}).get("faq")
    if reviewed:
        # A form the answer refers to, ABOVE the answer, as on the FAQ tab.
        render_attachment(reviewed["view"], lang, "ask")
    st.markdown(
        '<div class="bfa-section"><div class="bfa-card">'
        f'<div class="bfa-label">{esc(t("answer_label", lang))}</div>'
        + "".join(body) +
        '</div></div>' + budget_warn, unsafe_allow_html=True)
    if reviewed:
        st.button(t("reviewed_open", lang), key="reviewed_open",
                  on_click=open_in_faq, args=(reviewed["id"], lang))

    # THE DIVIDER IS GONE (BRAND.md 5: the motif is never redrawn, and no
    # official export is in assets/). The 40px of white space that replaces
    # it is .st-key-chunks' top padding.
    with st.container(key="chunks"):
        with st.expander(t("chunks_title", lang), expanded=False):
            chunks = (result or {}).get("chunks") or []
            cited, orphans = cite_match(
                ((result or {}).get("answer") or {}).get("citations"), chunks)
            # ABOVE THE LIST, NOT IN IT. A citation naming nothing retrieved
            # has no row to sit on, and an absent row is not something a
            # reader notices. It is also the most informative thing here.
            if orphans:
                st.markdown(
                    f'<div class="bfa-orphan"><span class="k">'
                    f'{esc(t("orphan_head", lang))}</span> '
                    + ", ".join(f"<b>{esc(cite_display(o, chunks))}</b>"
                                for o in orphans)
                    + f' – {esc(t("orphan_body", lang))}</div>',
                    unsafe_allow_html=True)
            if not chunks:
                st.markdown(
                    '<div class="bfa-chunk"><span class="cl">'
                    + esc(t("chunks_faq" if reviewed else
                            {"embedder": "chunks_embedder",
                             "memory": "chunks_infra"}.get(
                                 (result or {}).get("infra"), "chunks_none"),
                            lang))
                    + '</span></div>', unsafe_allow_html=True)
            for c in chunks:
                st.markdown(
                    '<div class="bfa-chunk">'
                    # The chunk id and the fused score are developer
                    # information; the manual and clause are what an
                    # officer can look up.
                    + (f'<span class="id">{esc(c["chunk_id"])}</span>'
                       if DEV else '')
                    + f'<span class="cl">{esc(_mf_manual(c))} '
                    + (f'&sect;{esc(_mf_clause(c))}' if _mf_clause(c)
                       else f'<i>{esc(t("no_clause", lang))}</i>') + '</span>'
                    + (f'<span class="cited">{esc(t("cited", lang))}</span>'
                       if c["chunk_id"] in cited else '')
                    + (('<span class="sc">'
                        + esc(t("fused", lang,
                                score=n(f'{c["fused_score"]:.2f}', lang)))
                        + '</span>') if DEV else '')
                    + '</div>', unsafe_allow_html=True)



@st.cache_data(show_spinner=False)
def faq_rows(path, mtime):
    """The FAQ file, re-read when it changes on disk. `mtime` is the cache
    key, so an approval recorded with `python faq.py approve` shows on the
    next rerun without restarting the app -- the quiz bank is keyed the
    same way, for the same reason.

    The path is passed, not defaulted: faq.load's default is bound when
    faq is imported, so the key and the load could name different files
    the moment anything changed faq.PATH. The render test did exactly
    that and was served the real file."""
    return faq.load(path)


def render_faq(lang):
    """SURFACE 2. The reviewed FAQ.

    ONLY WHAT A PERSON APPROVED, AS IT NOW STANDS (faq.shown): an answer
    edited after its approval drops out until it is approved again, the
    same rule as the quiz. Bengali mode shows the Bengali. English mode
    shows the English only where that translation is approved too, and
    otherwise the reviewed Bengali with a line saying why -- never an
    unreviewed translation.

    THE INTRO: the photo at its own 3:2 beside the heading, the intro and
    a search box. One photograph per screen, never inside the list or a
    citation. Below 640px Streamlit stacks the columns, photo first.
    """
    p = faq.PATH
    rows = faq.shown(faq_rows(str(p), p.stat().st_mtime if p.exists() else 0))
    with st.container(key="faq"):
        if not rows:
            st.markdown(f'<div class="bfa-sub">{esc(t("faq_empty", lang))}'
                        '</div>', unsafe_allow_html=True)
            return
        with st.container(key="faq_intro"):
            pic, side = st.columns([1, 1], gap="large",
                                   vertical_alignment="center")
            with pic:
                st.markdown(faq_photo_html(lang), unsafe_allow_html=True)
            with side:
                st.markdown(
                    f'<div class="bfa-faq-head">{esc(t("faq_heading", lang))}'
                    f'</div><div class="bfa-sub">'
                    f'{esc(t("faq_intro", lang, n=len(rows)))}</div>',
                    unsafe_allow_html=True)
                query = st.text_input(
                    t("faq_search_label", lang), key="faq_q",
                    placeholder=t("faq_search_placeholder", lang),
                    label_visibility="collapsed")
        manuals = manifest()[1]
        views = [(r, faq.view(r, lang, manuals)) for r in rows]
        if (query or "").strip():
            views = [(r, v) for r, v in views if faq_matches(r, v, query)]
            if not views:
                st.markdown(f'<div class="bfa-sub">'
                            f'{esc(t("faq_no_match", lang, q=query.strip()))}'
                            '</div>', unsafe_allow_html=True)
        for cat in faq.CATEGORIES:
            items = [v for r, v in views if r["category"] == cat]
            if not items:
                continue
            st.markdown(f'<div class="bfa-label">'
                        f'{esc(t(f"faq_cat_{cat}", lang))}</div>',
                        unsafe_allow_html=True)
            for v in items:
                render_faq_item(v, lang)


# Zero-width characters: invisible, and typed or not depending on the
# keyboard -- a ZWNJ or ZWJ between two Bengali letters, a stray BOM.
_ZERO_WIDTH = re.compile("[\u200b\u200c\u200d\u2060\ufeff\u00ad]")


def search_form(s):
    """Text as the FAQ search compares it. canon() does NFC -- which puts
    য় (U+09DF) and য + ় in the same form, whichever was typed -- and folds
    Bengali digits to ASCII, so ২০ finds 20; this also drops zero-width
    characters and case."""
    return canon(_ZERO_WIDTH.sub("", s or "")).casefold()


def faq_matches(row, v, query):
    """Every word of the search is in the question or the answer -- as
    shown, or in the reviewed Bengali, so a Bengali search finds an answer
    on the English page too. Both sides in search_form(). -> bool"""
    text = search_form(" ".join((row["question_bn"], row["answer_bn"],
                                 v["question"], v["answer"])))
    return all(w in text for w in search_form(query).split())


def render_attachment(v, lang, where):
    """The download button for a form an answer refers to, if it has one.
    `where` keeps the key unique: the same answer can be on the ask tab and
    the FAQ tab in one run."""
    import mimetypes
    att = Path(v["attachment"]) if v["attachment"] else None
    if att and att.exists():
        st.download_button(
            t(f"faq_dl_{att.stem}", lang), data=att.read_bytes(),
            file_name=att.name, key=f"{where}_dl_{v['id']}",
            mime=mimetypes.guess_type(att.name)[0]
            or "application/octet-stream")


def render_faq_item(v, lang):
    """One question. A form the answer refers to is offered ABOVE the
    answer, because the answer's first lines point at it.

    Open when the officer came here from a reviewed answer on the ask tab
    (open_in_faq); that one only."""
    with st.expander(v["question"],
                     expanded=st.session_state.get("faq_open") == v["id"]):
        render_attachment(v, lang, "faq")
        body = "bfa-answer" if v["lang_used"] == "bn" else "bfa-faq-en"
        parts = [f'<div class="{body} bfa-faq-body">{esc_lines(v["answer"])}</div>']
        if v["cites"]:
            chips = "".join(f'<span class="bfa-chip">{esc(c)}</span>'
                            for c in v["cites"])
            parts.append(f'<div class="bfa-chips">{chips}</div>')
        if v["fell_back"]:
            parts.append(f'<div class="bfa-flag note">'
                         f'{esc(t("faq_en_pending", lang))}</div>')
        st.markdown("".join(parts), unsafe_allow_html=True)

# Convention 1: importing this module must never write a file or call a
# provider. Everything above is a definition; main() does the work.
if __name__ == "__main__":
    main()
