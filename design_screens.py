"""design_screens.py -- every screen of the app, photographed and checked.

    python design_screens.py                    # all screens -> out/screens/
    python design_screens.py --only ask_answer  # one state
    python design_screens.py --dom ask_start    # the DOM, condensed
    python design_screens.py --only ask_start faq_open quiz_start \
        --size 1280 390 --out design/final-check  # the locked design's 24

NO PROVIDER CALL. ask() is replaced by a stub that replays a REAL answer
from the demo's own logs (out/demo_answers.jsonl), with the real clauses it
cited read from the live index's metadata; a reviewed answer is the FAQ
row itself; the product-list answer is what registry.apply_rules returns
offline for a product the registry does not know. Nothing is invented.
Run it with dummy keys set (python-dotenv never overrides a variable that
is already set), so no real key can reach the process.

FOR EACH SCREEN -- Ask before and after a question, the FAQ with one item
open, the quiz before an answer and after a wrong one; English and Bangla;
light and dark;
1280px, 390px and 360px -- a full-page screenshot, under reduced motion
(every animation at its end: the stitch drawn, nothing mid-move), and
these checks:

  contrast   every run of text in the page body, composited through every
             ancestor's background and opacity (the method of
             tests/test_button_contrast.py), under 4.5:1 fails
  cut        text an overflow:hidden box clips; any horizontal page scroll
  stitch     the needle stitch's drawn line touches no text (6px clear)
             and no line of the illustration (4px clear); the card and
             the framed photo are opaque and in front of it, as the
             locked reference places it
  logo       nothing inside the logo's clear space (BRAND.md 2.3)
  connector  the clause tile's connector, one SVG with its dots: the start
             on the Answer card's right edge beside its label, 40px down;
             the end on the page's left edge level with the heading's first
             line; 4px (2026-11-27); report.json keeps the offsets as
             connector_at
  tiles      the clause tile under 520px tall at 1280px, and the quiz tile
             beside it (above 900px) the same height; report.json keeps
             clause_tile_h
  qbox       the question box's value empty on first load
  photo      the quiz tile's photo rendered 3:2 (2%), at every width -- its
             box before the frame's tilt (offsetWidth / offsetHeight)
  quiz_tile  24px clear between the quiz tile's tilted photo and its
             heading, at every width
  edges      above 640px, the header, the hero, the question card, every
             section and the footer start and end on the same two lines
             (1px), at every width (2026-11-26; wide screens: --size
             1440 1920 2560)
  tabs       the three tabs fit the row, none scrolled out of sight, no
             scroll arrow shown, each at least 44px tall
  note       "The clauses were read, and they do not give an answer": never
             under the product-list answer (the registry's sentence, no
             model), always under the model's own refusal (NOTE)

Needs Playwright and Edge or Chromium (the dev .venv has both).
"""
import argparse
import json
import os
import random
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out" / "screens"

# The real answers the stub replays: (demo id, the question as typed).
MANUAL_ID = "D-20261112T033552193058Z"     # Banglish, a list, one clause
MULTI_ID = "D-20261026T173450247488Z"      # four clauses, both manuals
PRODUCTS_Q = "সোনার তরী লোনের সুদের হার কত?"   # no such product: rule 6
CHECKED_FAQ = "F-48"                        # a reviewed answer with a form
FAQ_OPEN = "F-01"                           # faq_open: rows, lotus, links
# The suspended product with a status note (2026-11-26): its FAQ answer
# open, and the Ask page answering about it -- in Bangla the model's answer
# to a Banglish question on collecting its instalments (the status said
# once, by the note), in English its reviewed FAQ answer, both from the
# live app's own log.
STATUS_FAQ = "F-02"
STATUS_GEN_ID = "D-20261126T100950903346Z"    # the model, Banglish question
STATUS_FAQ_ID = "D-20261126T060723765215Z"    # matched F-02, English
REFUSAL_ID = "D-20261026T173215689544Z"     # the model's own refusal, no product
# The regular-savings answer after the 2026-11-29 clean-up, from the answer
# sweep: in Bangla its tiers as a table (a Banglish question, Bangla
# interface); in English the same question the old answer was given
# ("Progoti genarel loan?"), its tiers as a table.
SAVINGS_BN_ID = "D-20261129T035806656880Z"
SAVINGS_EN_ID = "D-20261129T035547799117Z"

STATES = {
    "ask_start": {},
    "ask_answer": {"kind": "manual"},
    "faq_open": {},
    "faq_status": {},     # F-02 open: its status pill and note
    "faq_pills": {},      # the list, nothing open: the suspended pills
    "ask_status": {},     # an answer about that product: the note's box
    "quiz_wrong": {},
    "quiz_right": {},     # the same round, its third answer right
    "quiz_start": {},     # the same round, before its first answer
}
EXTRA = {   # 1280px, light, English and Bangla: the other answer kinds
    "ask_checked": {"kind": "checked"},
    "ask_products": {"kind": "products"},
    "ask_multi": {"kind": "multi"},
    "ask_refusal": {"kind": "refusal"},
    "ask_savings": {},    # the regular-savings answer: tiers as a table
    "ask_steps": {},      # a reviewed answer's numbered steps (১, ২, ৩)
}
# Whether the "clauses were read" note must show (app.model_refused).
NOTE = {"ask_products": False, "ask_refusal": True}
DEMO_IDS = {"multi": MULTI_ID, "refusal": REFUSAL_ID,
            "status_bn": STATUS_GEN_ID, "savings_bn": SAVINGS_BN_ID,
            "savings_en": SAVINGS_EN_ID}
SIZES = {"1280": (1280, 900), "390": (390, 844), "360": (360, 800),
         "1440": (1440, 900), "1920": (1920, 1080), "2560": (2560, 1440),
         # between phone and desktop: a tablet upright, and on its side
         "768": (768, 1024), "1024": (1024, 768)}
LOCKED_SIZES = ["1280", "390", "360"]      # the default run


# --------------------------------------------------------- the stub side
def _demo(rid):
    """(answer record, meta record) for one logged demo answer."""
    def find(path):
        with open(ROOT / "out" / path, encoding="utf-8") as fh:
            for line in fh:
                rec = json.loads(line)
                if rec["id"] == rid:
                    return rec
        raise KeyError(rid)
    return find("demo_answers.jsonl"), find("demo_meta.jsonl")


def _chunks_for(citations, extra=3):
    """The chunks the citations name, then a few neighbours, in the shape
    retrieve.search returns. Text from the live index's metadata."""
    import app
    rows, _m = app.manifest()
    meta = {}
    with open(Path(app.INDEX_DIR) / "meta.jsonl", encoding="utf-8") as fh:
        for line in fh:
            m = json.loads(line)
            meta[m["chunk_id"]] = m
    out, seen = [], set()
    for cite in citations:
        mid, _s, clause = cite.partition(" §")
        for cid, r in rows.items():
            if (r["manual_id"] == mid and r.get("clause") == clause
                    and cid not in seen and cid in meta):
                seen.add(cid)
                out.append(cid)
                break
    pool = [cid for cid in rows if cid in meta and cid not in seen]
    out += pool[:extra]
    return [{"chunk_id": cid, "manual_id": rows[cid]["manual_id"],
             "clause": rows[cid].get("clause") or "",
             "fused_score": round(0.78 - 0.02 * i, 4),
             "heading_path": meta[cid]["heading_path"],
             "display_text": meta[cid]["display_text"]}
            for i, cid in enumerate(out)]


def _logged_question(rid):
    """The question a logged demo answer was asked, from its meta row."""
    with open(ROOT / "out" / "demo_meta.jsonl", encoding="utf-8") as fh:
        for line in fh:
            rec = json.loads(line)
            if rec["id"] == rid:
                return rec["question_bn"]
    raise KeyError(rid)


def question(kind):
    if kind == "status_en":
        return _logged_question(STATUS_FAQ_ID)
    if kind.startswith("checked"):           # checked: English; checked_bn
        import faq
        row = next(r for r in faq.load() if r["id"] == CHECKED_FAQ)
        return row["question_bn" if kind == "checked_bn" else "question_en"]
    if kind == "products":
        return PRODUCTS_Q
    return _demo(DEMO_IDS.get(kind, MANUAL_ID))[1]["question_bn"]


def stub_ask(kind):
    """An ask() that returns, for any question, the answer of `kind`."""
    def ask(q):
        if kind == "status_en":
            import faq
            row = next(r for r in faq.load() if r["id"] == STATUS_FAQ)
            return {"id": STATUS_FAQ_ID, "chunks": [], "meta": {},
                    "faq": {"id": row["id"], "score": 0.95, "lang": "en",
                            "row": row, "view": faq.view(row, "en")}}
        if kind.startswith("checked"):
            import faq
            row = next(r for r in faq.load() if r["id"] == CHECKED_FAQ)
            lg = "bn" if kind == "checked_bn" else "en"
            return {"id": "D-screens", "chunks": [], "meta": {},
                    "faq": {"id": row["id"], "score": 0.95, "lang": lg,
                            "row": row, "view": faq.view(row, lg)}}
        if kind == "products":
            import registry
            text, cites, rmeta = registry.apply_rules(
                q, "", [], [], registry.load())
            return {"id": "D-screens", "chunks": [],
                    "answer": {"id": "D-screens", "answer": text,
                               "citations": cites},
                    "meta": dict(rmeta, model=None, floor_fired=False,
                                 filter_fired=False)}
        answer, meta = _demo(DEMO_IDS.get(kind, MANUAL_ID))
        return {"id": answer["id"], "answer": answer, "meta": meta,
                "chunks": _chunks_for(answer["citations"])}
    return ask


def quiz_state(st, answered=True, last_right=False):
    """A fixed round, three questions in: one right, then two wrong, the
    third just answered. answered=False: the same round, nothing answered.
    last_right=True: the third answered right instead."""
    import quiz_app
    qs, _meta = quiz_app.bank()
    chosen = quiz_app.draw(qs, rng=random.Random(7))
    st.session_state.setdefault("quiz_ids", [q["id"] for q in chosen])
    if not answered:
        return
    wrong = lambda q: next(o for o in q["options"] if o != q["correct"])
    st.session_state.setdefault("quiz_answers", {
        chosen[0]["id"]: chosen[0]["correct"],
        chosen[1]["id"]: wrong(chosen[1]),
        chosen[2]["id"]: (chosen[2]["correct"] if last_right
                          else wrong(chosen[2]))})
    st.session_state.setdefault("quiz_pos", 2)


SCRIPT = """
import os, sys
sys.path.insert(0, {root!r})
os.chdir({root!r})
import app
import design_screens as ds
import streamlit as st
qp = st.query_params
lang = qp.get("lang", "en")
st.session_state.setdefault("lang", lang)
st.session_state.setdefault("theme", qp.get("theme", "light"))
state, kind = qp.get("state", "ask_start"), qp.get("kind", "manual")
if state in ("ask_status", "ask_savings"):
    kind = state[4:] + "_" + lang
elif state == "ask_steps":
    kind = "checked_bn" if lang == "bn" else "checked"
app.ask = ds.stub_ask(kind)
if state.startswith("ask_") and state != "ask_start":
    st.session_state.setdefault("asked", ds.question(kind))
elif state == "faq_pills":
    st.session_state.setdefault("tabs", app.t("tab_faq", lang))
elif state in ("faq_open", "faq_status"):
    st.session_state.setdefault("tabs", app.t("tab_faq", lang))
    st.session_state.setdefault("faq_open", ds.FAQ_OPEN if state == "faq_open"
                                else ds.STATUS_FAQ)
elif state.startswith("quiz_"):
    st.session_state.setdefault("tabs", app.t("tab_quiz", lang))
    ds.quiz_state(st, answered=state != "quiz_start",
                  last_right=state == "quiz_right")
app.main()
"""


# ------------------------------------------------------- the browser side
CHECK_JS = r"""() => {
  const main = document.querySelector('[data-testid="stMain"]');
  const parse = s => {
    const m = /^rgba?\(([^)]*)\)$/.exec((s || '').trim());
    if (!m) return null;
    const p = m[1].split(/[\s,\/]+/).filter(Boolean).map(parseFloat);
    return p.length >= 3 ? [p[0], p[1], p[2], p.length > 3 ? p[3] : 1] : null;
  };
  const over = (top, below) => [0, 1, 2].map(k => top[k] * top[3] + below[k] * (1 - top[3]));
  const lin = v => { v /= 255; return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
  const lum = c => 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2]);
  const ratio = (a, b) => { const x = lum(a), y = lum(b);
                            return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const visible = el => el.checkVisibility({checkOpacity: true, checkVisibilityCSS: true});
  const out = {contrast: [], cut: [], stitch: [], logo: [], tabs: [],
               hscroll: 0};
  const texts = [];
  const walk = document.createTreeWalker(main, NodeFilter.SHOW_TEXT);
  const seen = new Set();
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    const el = n.parentElement;
    if (!n.data.trim() || seen.has(el) || !visible(el)) continue;
    if (el.closest('style, script, svg, [data-testid="stIconMaterial"]')) continue;
    if (/Material/i.test(getComputedStyle(el).fontFamily)) continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 2 || r.height <= 2) continue;   // visually hidden
    seen.add(el); texts.push(el);
    const chain = []; for (let e = el; e; e = e.parentElement) chain.unshift(e);
    const problems = new Set();
    const comp = (k, below, leaf) => {
      if (k === chain.length) return leaf ? over(leaf, below) : below;
      const cs = getComputedStyle(chain[k]);
      if (cs.backgroundImage !== 'none') problems.add('background image');
      const bg = parse(cs.backgroundColor);
      const res = comp(k + 1, bg ? over(bg, below) : below, leaf);
      const o = parseFloat(cs.opacity);
      return [0, 1, 2].map(j => o * res[j] + (1 - o) * below[j]);
    };
    const cs0 = getComputedStyle(el);
    const ink = parse(cs0.webkitTextFillColor || cs0.color);
    const bg = comp(0, [255, 255, 255], null);
    const fg = comp(0, [255, 255, 255], ink || [0, 0, 0, 0]);
    const q = ratio(fg, bg);
    if (q < 4.5 || problems.size)
      out.contrast.push({text: n.data.trim().slice(0, 50), ratio: +q.toFixed(2),
                         fg: fg.map(Math.round), bg: bg.map(Math.round),
                         problems: [...problems]});
    // clipped: an ancestor that hides overflow and is smaller than its content
    for (let e = el; e && e !== main; e = e.parentElement) {
      const cs = getComputedStyle(e);
      const hides = /hidden|clip/.test(cs.overflowX + cs.overflowY)
                    && !/auto|scroll/.test(cs.overflowX + cs.overflowY);
      if (!hides) continue;
      const box = e.getBoundingClientRect();
      if (r.left < box.left - 1 || r.right > box.right + 1 ||
          r.top < box.top - 1 || r.bottom > box.bottom + 1) {
        out.cut.push({text: n.data.trim().slice(0, 50)});
        break;
      }
    }
  }
  out.hscroll = Math.max(0, document.documentElement.scrollWidth - window.innerWidth);
  const hit = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
  // THE STITCH: is its drawn line near a line of text, or across the
  // illustration? Each box, 6px larger all round, is sampled every 3px and
  // tested against the stroke itself -- the stitch's box is mostly empty,
  // so a box test would say little. The question card and the framed photo
  // are opaque and in front of it (the reference passes it behind them).
  // EVERY hero's stitch that shows: the three tabs are all in the page, and
  // the first one found was Home's, hidden on the FAQ and the quiz -- so
  // their stitches went unchecked until 2026-11-26.
  for (const stitch of document.querySelectorAll('.bfa-hero .bfa-sew')) {
    if (!visible(stitch)) continue;
    const hero = stitch.closest('.bfa-hero').getBoundingClientRect();
    const inv = stitch.getScreenCTM().inverse();
    const paths = [...stitch.querySelectorAll('path')]
      .filter(e => !e.closest('mask, .bfa-needle'));
    const pt = stitch.createSVGPoint();
    const under = (x, y) => {
      if (y > hero.bottom || y < hero.top || x < hero.left || x > hero.right)
        return false;                                    // clipped away
      pt.x = x; pt.y = y;
      const p = pt.matrixTransform(inv);
      return paths.some(path => path.isPointInStroke(p));
    };
    const near = (r, m) => {
      for (let x = r.left - m; x <= r.right + m; x += 3)
        for (let y = r.top - m; y <= r.bottom + m; y += 3)
          if (under(x, y)) return true;
      return false;
    };
    for (const el of texts) {
      if (el.closest('.st-key-qcard, .bfa-frame')) continue;
      if (near(el.getBoundingClientRect(), 6))
        out.stitch.push({text: el.textContent.trim().slice(0, 50)});
    }
    // The illustration is line art on the band: its box is mostly empty,
    // so the test is against its drawn shapes, 4px clear.
    for (const svg of document.querySelectorAll('.bfa-hero .bfa-illus')) {
      if (!visible(svg)) continue;
      const box = svg.getBoundingClientRect();
      const shapes = [...svg.querySelectorAll(
        'path, polygon, polyline, rect, circle, ellipse, line')];
      const q = svg.createSVGPoint();
      const drawn = (x, y) => shapes.some(sh => {
        q.x = x; q.y = y;
        const l = q.matrixTransform(sh.getScreenCTM().inverse());
        return sh.isPointInFill(l) || sh.isPointInStroke(l);
      });
      const around = [[0, 0], [4, 0], [-4, 0], [0, 4], [0, -4]];
      let crossed = false;
      for (let x = box.left; x <= box.right && !crossed; x += 2)
        for (let y = box.top; y <= box.bottom && !crossed; y += 2)
          if (under(x, y) && around.some(([dx, dy]) => drawn(x + dx, y + dy)))
            crossed = true;
      if (crossed) out.stitch.push({crosses: 'the illustration'});
    }
  }
  // THE TABS: all three inside the row, nothing to scroll to, 44px tall.
  const list = document.querySelector('.st-key-tabs [role="tablist"]');
  if (list) {
    if (list.scrollWidth > list.clientWidth + 1)
      out.tabs.push({overflow: list.scrollWidth - list.clientWidth});
    const box = list.getBoundingClientRect();
    for (const tab of list.querySelectorAll('[role="tab"]')) {
      const r = tab.getBoundingClientRect();
      if (r.left < box.left - 1 || r.right > box.right + 1 || r.right > innerWidth + 1)
        out.tabs.push({outside: tab.textContent.trim()});
      if (r.height < 44) out.tabs.push({short: tab.textContent.trim(), h: Math.round(r.height)});
    }
    for (const id of ['stTabsScrollLeft', 'stTabsScrollRight']) {
      const a = document.querySelector('.st-key-tabs [data-testid="' + id + '"]');
      if (a && visible(a)) out.tabs.push({arrow: id});
    }
  }
  out.fonts = [...new Set([...document.fonts].filter(f => f.status === 'loaded')
                           .map(f => f.family + ' ' + f.weight))].sort();
  const logo = document.querySelector('.bfa-logo');
  if (logo && visible(logo)) {
    const l = logo.getBoundingClientRect();
    const m = l.height * 0.4;      // the circle in the symbol, BRAND.md 2.3
    const zone = {left: l.left - m, right: l.right + m, top: l.top - m, bottom: l.bottom + m};
    const others = document.querySelectorAll('[data-testid="stMain"] *');
    for (const el of others) {
      if (el === logo || logo.contains(el) || el.contains(logo)) continue;
      if (!visible(el) || el.closest('svg')) continue;
      const hasText = [...el.childNodes].some(c => c.nodeType === 3 && c.data.trim());
      const isBox = /^(BUTTON|INPUT|IMG)$/.test(el.tagName) || el.getAttribute('role') === 'tab';
      if (!hasText && !isBox) continue;
      const r = el.getBoundingClientRect();
      if (r.width && hit(r, zone)) out.logo.push({el: el.tagName + ' ' + (el.textContent || '').trim().slice(0, 30)});
    }
  }
  // THE CLAUSE TILE'S CONNECTOR: one SVG in the 80px column between the
  // cards, its dots part of it -- the start on the Answer card's right edge
  // beside the "Answer" label, 40px down; the end on the page's left edge,
  // level with the heading's first line (4px). Only where the cards sit
  // side by side; stacked, the SVG is hidden and nothing is measured.
  out.connector = [];
  const one = sel => { const e = document.querySelector(sel);
                       return e && visible(e) ? e.getBoundingClientRect() : null; };
  const ans = one('.bfa-clause-row .bfa-ans-card'),
        lab = one('.bfa-clause-row .bfa-ans-card .k'),
        pg = one('.bfa-clause-row .bfa-pagecard'),
        hlEl = document.querySelector('.bfa-clause-row .bfa-pagecard .hl'),
        dots = [...document.querySelectorAll('.bfa-clause-row .bfa-conn circle')]
          .filter(e => visible(e)).map(e => e.getBoundingClientRect());
  if (ans && lab && pg && hlEl && dots.length === 2) {
    const mid = r => [(r.left + r.right) / 2, (r.top + r.bottom) / 2];
    const [sx, sy] = mid(dots[0]), [ex, ey] = mid(dots[1]);
    const line = hlEl.getClientRects()[0];
    const at = {start_x: sx - ans.right,
                start_y: sy - (lab.top + lab.bottom) / 2,
                start_40: sy - ans.top - 40,
                end_x: ex - pg.left,
                end_y: ey - (line.top + line.bottom) / 2};
    for (const k of Object.keys(at)) at[k] = Math.round(at[k] * 10) / 10;
    out.connector_at = at;
    const off = Object.entries(at).filter(([, v]) => Math.abs(v) > 4);
    if (off.length) out.connector.push(Object.fromEntries(off));
  }
  // THE TILES' HEIGHTS: the clause tile's is its content's, under 520px at
  // 1280px; beside it (above 900px) the quiz tile's is the same.
  out.tiles = [];
  const ct = one('.st-key-tile_clause'), qt = one('.st-key-tile_quiz');
  if (ct) {
    out.clause_tile_h = Math.round(ct.height);
    if (innerWidth === 1280 && ct.height >= 520)
      out.tiles.push({clause_tile_h: out.clause_tile_h, limit: 520});
    if (qt && innerWidth > 900 && Math.abs(qt.height - ct.height) > 1)
      out.tiles.push({quiz_tile_h: Math.round(qt.height),
                      clause_tile_h: out.clause_tile_h});
  }
  // THE QUIZ TILE'S PHOTO is 3:2 (2%): the layout box, not the tilted one.
  out.photo = [];
  const ph = document.querySelector('.st-key-tile_quiz .bfa-frame img');
  if (ph && visible(ph) && ph.offsetHeight) {
    out.photo_ratio = Math.round(ph.offsetWidth / ph.offsetHeight * 1000) / 1000;
    if (Math.abs(out.photo_ratio / 1.5 - 1) > 0.02)
      out.photo.push({ratio: out.photo_ratio, want: 1.5});
  }
  // THE QUESTION BOX starts empty: the example is only ever its placeholder.
  out.qbox = [];
  const qb = document.querySelector('.st-key-qcard input[type="text"]');
  if (qb && qb.value) out.qbox.push({value: qb.value});
  // THE QUIZ TILE: the heading 24px clear of the tilted photo's low corner.
  out.quiz_tile = [];
  const fr = one('.st-key-tile_quiz .bfa-frame'),
        qh = one('.st-key-tile_quiz_text .bfa-h3');
  if (fr && qh) {
    out.quiz_tile_clear = Math.round(qh.top - fr.bottom);
    if (out.quiz_tile_clear < 24) out.quiz_tile.push({clear: out.quiz_tile_clear});
  }
  // ONE EDGE: what must start, and end, on the same vertical lines.
  out.edges = [];
  if (innerWidth > 640) {
    const box = s => { const e = document.querySelector(s);
                       return e && visible(e) ? e.getBoundingClientRect() : null; };
    const sides = {
      left: {logo: '.bfa-logo', hero: '.bfa-hero-text', card: '.st-key-qcard',
             tiles: '.st-key-tiles', checked: '.st-key-checked',
             search: '.st-key-faq_search', faq: '.st-key-faq_list',
             more: '.st-key-faq_more', quiz: '.st-key-quiz',
             footer: '.bfa-footer .note'},
      right: {theme: '[class*="st-key-theme_to_"] button', art: '.bfa-hero-art',
              card: '.st-key-qcard', tiles: '.st-key-tiles',
              checked: '.st-key-checked', search: '.st-key-faq_search',
              faq: '.st-key-faq_list', more: '.st-key-faq_more',
              quiz: '.st-key-quiz', footer: '.bfa-footer .name'}};
    // a footer too narrow for one line puts the name under the note,
    // where it starts on the left edge
    const nm = box('.bfa-footer .name'), nt = box('.bfa-footer .note');
    if (nm && nt && nm.top >= nt.bottom - 1) {
      delete sides.right.footer;
      sides.left.footer_name = '.bfa-footer .name';
    }
    for (const [side, m] of Object.entries(sides)) {
      const got = Object.entries(m).map(([k, sel]) => [k, box(sel)])
        .filter(([, r]) => r).map(([k, r]) => [k, Math.round(r[side])]);
      const vals = got.map(([, v]) => v);
      if (vals.length && Math.max(...vals) - Math.min(...vals) > 1)
        out.edges.push({[side]: Object.fromEntries(got)});
    }
  }
  return out;
}"""

NOTE_JS = r"""head => document.querySelector('[data-testid="stMain"]')
  .innerText.includes(head)"""

TALL_JS = r"""() => {
  const m = document.querySelector('[data-testid="stMain"]');
  return Math.ceil(Math.max(m.scrollHeight, document.documentElement.scrollHeight));
}"""

DOM_JS = r"""() => {
  const lines = [];
  const walk = (e, d) => {
    if (d > 26 || ['STYLE', 'SCRIPT', 'path', 'svg'].includes(e.tagName)) return;
    const id = e.getAttribute('data-testid'), cls = (e.className && e.className.baseVal === undefined)
      ? (e.className.match(/(st-key-\S+|bfa-\S+|qz-\S+)/g) || []).join('.') : '';
    const role = e.getAttribute('role');
    if (id || cls || role || ['BUTTON','INPUT','DETAILS','SUMMARY','FORM','LABEL','P','H1','H2'].includes(e.tagName))
      lines.push('  '.repeat(d) + e.tagName.toLowerCase() + (id ? '[' + id + ']' : '')
                 + (cls ? '.' + cls : '') + (role ? '{' + role + '}' : ''));
    for (const c of e.children) walk(c, d + 1);
  };
  walk(document.querySelector('[data-testid="stMain"]'), 0);
  return lines.join('\n');
}"""


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Server:
    """The stub page, served by `streamlit run` on a free port."""

    def __init__(self):
        self.dir = Path(tempfile.mkdtemp())
        self.port = _free_port()
        (self.dir / "s.py").write_text(SCRIPT.format(root=str(ROOT)),
                                       encoding="utf-8")
        self.log = open(self.dir / "server.log", "wb")
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", str(self.dir / "s.py"),
             "--server.port", str(self.port), "--server.headless", "true",
             "--server.fileWatcherType", "none",
             "--browser.gatherUsageStats", "false"],
            cwd=ROOT, stdout=self.log, stderr=subprocess.STDOUT)
        self.url = f"http://127.0.0.1:{self.port}"
        deadline = time.time() + 120
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"{self.url}/_stcore/health",
                                            timeout=2) as r:
                    if r.read().strip() == b"ok":
                        return
            except OSError:
                time.sleep(0.5)
        self.close()
        raise SystemExit("the Streamlit server did not start")

    def close(self):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.log.close()
        shutil.rmtree(self.dir, ignore_errors=True)


def _browser(p, which=None):
    """Edge (or Playwright's Chromium) by default; "chromium", "firefox" or
    "webkit" for that engine (python -m playwright install firefox webkit)."""
    if which:
        return getattr(p, which).launch(headless=True)
    for kw in ({"channel": "msedge"}, {}):
        try:
            return p.chromium.launch(headless=True, **kw)
        except Exception:          # noqa: BLE001 -- try the next browser
            pass
    raise SystemExit("no Edge or Chromium for Playwright")


def _open(page, url, state):
    page.goto(url)
    page.wait_for_selector(".bfa-footer", timeout=120000)
    page.wait_for_function("() => document.fonts.ready.then(() => true)")
    page.wait_for_timeout(1200)
    if state == "faq_pills":
        page.wait_for_selector(".bfa-faq-photo", state="visible")
    if state in ("faq_open", "faq_status"):
        page.wait_for_selector(".bfa-faq-photo", state="visible")
        page.locator('details[open]').first.scroll_into_view_if_needed()
    if state in ("quiz_wrong", "quiz_right"):
        page.wait_for_selector(".qz-grid", state="visible")
    if state == "quiz_start":
        page.wait_for_selector('[class*="st-key-qz_tiles"]', state="visible")
    _settle(page)


def _settle(page):
    """No rerun in progress, twice over: a check made mid-rerun measured
    the page with half its theme swapped (WebKit, 2026-11-27)."""
    for _ in range(2):
        page.wait_for_timeout(400)
        page.wait_for_function(
            """() => !document.querySelector('[data-stale="true"]')
                  && !document.querySelector('[data-testid="stStatusWidget"]')""",
            timeout=120000)
    page.wait_for_function("() => document.fonts.ready.then(() => true)")


def run(states, langs, themes, sizes, dom=None, out=None, which=None):
    """`out`: another folder for the full-page shots only (no fold shot)."""
    from playwright.sync_api import sync_playwright
    import ui_strings
    folder = Path(out) if out else OUT
    folder.mkdir(parents=True, exist_ok=True)
    server = Server()
    report = {}
    try:
        with sync_playwright() as p:
            browser = _browser(p, which)
            for size in sizes:
                for state, params in states.items():
                    for lang in langs:
                        for theme in themes:
                            w, h = SIZES[size]
                            page = browser.new_page(
                                viewport={"width": w, "height": h},
                                reduced_motion="reduce")
                            q = "&".join(f"{k}={v}" for k, v in dict(
                                params, state=state, lang=lang,
                                theme=theme).items())
                            _open(page, f"{server.url}/?{q}", state)
                            if dom:
                                print(page.evaluate(DOM_JS))
                                page.close()
                                return {}
                            name = (f"{state}_{lang}_{theme}_{size}"
                                    + (f"_{which}" if which else ""))
                            report[name] = page.evaluate(CHECK_JS)
                            report[name]["note"] = page.evaluate(
                                NOTE_JS, ui_strings.STRINGS["abstain_head"][lang])
                            # What a reader sees first, then the whole page.
                            # Streamlit scrolls inside its own container, so
                            # "full page" means a viewport as tall as it.
                            if not out:
                                page.screenshot(
                                    path=str(OUT / f"{name}_fold.png"))
                            tall = page.evaluate(TALL_JS)
                            page.set_viewport_size({"width": w,
                                                    "height": max(h, tall)})
                            page.wait_for_timeout(700)
                            page.screenshot(path=str(folder / f"{name}.png"))
                            page.close()
            browser.close()
    finally:
        server.close()
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", nargs="*", help="states to shoot")
    ap.add_argument("--extra", action="store_true",
                    help="also the other answer kinds (1280px light en)")
    ap.add_argument("--lang", nargs="*", default=["en", "bn"])
    ap.add_argument("--theme", nargs="*", default=["light", "dark"])
    ap.add_argument("--size", nargs="*", default=LOCKED_SIZES,
                    choices=list(SIZES))
    ap.add_argument("--dom", help="print the condensed DOM of one state")
    ap.add_argument("--out", help="write the full-page shots here instead")
    ap.add_argument("--browser", choices=["chromium", "firefox", "webkit"],
                    help="this engine (names end _<engine>); default Edge")
    args = ap.parse_args(argv)
    os.chdir(ROOT)
    every = {**STATES, **EXTRA}
    if args.dom:
        run({args.dom: every[args.dom]}, ["en"], ["light"], ["1280"],
            dom=True)
        return 0
    states = {k: every[k] for k in (args.only or STATES)}
    report = run(states, args.lang, args.theme, args.size, out=args.out,
                 which=args.browser)
    if args.extra:
        report.update(run(EXTRA, ["en", "bn"], ["light"], ["1280"]))
    bad = 0
    for name, r in report.items():
        problems = {k: v for k, v in r.items()
                    if v and k not in ("hscroll", "fonts", "note",
                                       "connector_at", "quiz_tile_clear",
                                       "clause_tile_h", "photo_ratio")}
        state = next((s for s in NOTE if name.startswith(s + "_")), None)
        if state and r["note"] != NOTE[state]:
            problems["note"] = "shown" if r["note"] else "missing"
        if r["hscroll"]:
            problems["hscroll"] = r["hscroll"]
        bad += bool(problems)
        print(("FAIL  " if problems else "ok    ") + name
              + ("" if not problems else "  " + json.dumps(problems,
                                                           ensure_ascii=False)[:900]))
    folder = Path(args.out) if args.out else OUT
    (folder / "report.json").write_text(json.dumps(report, ensure_ascii=False,
                                                indent=1), encoding="utf-8")
    print(f"{len(report) - bad}/{len(report)} screens clean; "
          f"screenshots in {folder}")
    return 1 if bad else 0


# Convention 1: importing this module never writes, reads or serves.
if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
