"""ui_parts.py -- Direction B's pieces: the band, the cards, the panels.

LOOK ONLY. Nothing here retrieves, generates, matches an FAQ, reads the
registry's rules or scores the quiz. It lays out what app.py and quiz_app.py
already decided, and every value it shows is read from them.

ESCAPED, ALWAYS. Every piece of manual text, answer text, FAQ text, quiz
text and user text that reaches custom HTML goes through esc() first;
button labels, which Streamlit renders as markdown, go through md_label().
Only strings built here from the interface table are trusted as markup.

app.py imports this module, so this one imports app at CALL time (_app),
never at module scope -- the same arrangement as quiz_app. Importing it
reads no file and writes none (Convention 1).
"""
import html
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit

import streamlit as st

# How many sample questions the question card shows before "Show all".
N_CHIPS = 4
# How much of a clause the manual panel shows before "Open the whole clause".
EXCERPT_CHARS = 420
# The programme each manual belongs to, for the programme marks. Manual ids
# are the corpus's own keys; a manual with no programme gets no mark.
MANUAL_PROGRAMME = {"dabi_2025": "dabi", "progoti": "progoti"}
PROGRAMMES = ("dabi", "progoti")


def _app():
    import app
    return app


def esc(s):
    """HTML-escape text, quotes included. The only door into markup."""
    return html.escape(s or "", quote=True)


_MD_SPECIAL = re.compile(r"([\\`*_\[\]{}<>#~|!])")


def md_label(s):
    """Text for a widget label, which Streamlit renders as markdown: the
    characters markdown would act on are escaped, so a question with an
    asterisk or a bracket shows as typed."""
    return _MD_SPECIAL.sub(r"\\\1", s or "")


def t(key, lang, **kw):
    return _app().t(key, lang, **kw)


def _mark(field, content_html, key, lang, **kw):
    """An interface sentence with one piece of CONTENT inside it, at the
    placeholder `field`. The sentence is escaped as text, and the content
    -- already escaped by the caller, in its own class -- is spliced in at
    a private-use marker, the way app.py quotes an FAQ question."""
    marker = ""
    return esc(t(key, lang, **{**kw, field: marker})).replace(
        marker, content_html)


# ------------------------------------------------------------- which view
def active_tab():
    """The open tab's key ("tab_ask", ...), from the tabs' stored label in
    either language. -> str"""
    app = _app()
    import ui_strings
    label = st.session_state.get("tabs")
    for k in app.TABS:
        if any(label == app.t(k, lang) for lang in ui_strings.LANGS):
            return k
    return app.TABS[0]


def view():
    """ "band" -- the magenta band: Ask before a question, and the FAQ.
    "bar" -- the white top bar: an answer, and the quiz. -> str"""
    tab = active_tab()
    if tab == "tab_faq":
        return "band"
    if tab == "tab_quiz":
        return "bar"
    return "bar" if _app().asked() else "band"     # a blank one is none


def goto(tab_key, lang):
    """A button callback: open another tab."""
    st.session_state["tabs"] = t(tab_key, lang)


# ------------------------------------------------------------ shared bits
def top_html(lang):
    """The logo and the app's name, top left. The logo is the official
    vector; theme.css gives it its colour (white on the band, magenta on
    the white bar) and its clear space."""
    app = _app()
    return ('<div class="bfa-top"><div class="bfa-brand">'
            + app.svg_html(app.LOGO_SVG, "bfa-logo",
                           label=t("logo_alt", lang))
            + f'<span class="bfa-appname">{esc(t("title", lang))}</span>'
            '</div></div>')


def programme_marks(manual_ids, lang):
    """A small square in the programme's colour, then its name; one per
    programme the manuals belong to, in a fixed order. -> html"""
    progs = {MANUAL_PROGRAMME.get(m) for m in manual_ids}
    return "".join(
        f'<span class="bfa-prog"><i class="sq {p}" aria-hidden="true"></i>'
        f'{esc(t(f"prog_{p}", lang))}</span>'
        for p in PROGRAMMES if p in progs)


def footer_html(lang):
    """Plain text after the content: the note, then the programme."""
    return ('<div class="bfa-footer">'
            f'<p class="note">{esc(t("footer_note", lang))}</p>'
            f'<p class="name">{esc(t("footer_bar", lang))}</p></div>')


# A line the SOURCE numbers ("1.", "১.", "2)"), and a bulleted line. Only
# the first become numbered circles: a list of facts is not a procedure.
_NUMBERED = re.compile(r"^\s*\(?[0-9০-৯]{1,2}[.)।:]\s+")
_BULLET = re.compile(r"^\s*[-•*·▪●]\s+")
# "label: value" on a bullet (the label may be **bold**): a row.
_KV = re.compile(r"^\*{0,2}([^:*]{1,40}?):\*{0,2}\s+(\S.*)$")
_BOLD = re.compile(r"\*\*(.+?)\*\*")


def _inline(s):
    """One escaped line, with the model's **bold** kept as bold. The text
    is escaped FIRST; the bold markers are then matched in escaped text, so
    nothing the text holds can become markup."""
    return _BOLD.sub(r"<strong>\1</strong>", esc(s))


def answer_html(text, cls="bfa-answer"):
    """An answer as paragraphs, numbered steps and bullet lists. -> html

    NUMBERED CIRCLES ONLY WHERE THE SOURCE NUMBERS ITS LINES (two or more
    "1." / "১." lines): a procedure. Bulleted lines are a plain list -- a
    line that reads "label: value" a row, label in bold -- because a list
    of facts (ceiling, term, charge) is not a sequence of steps. Lettered
    lines ("a.", "ক.") stay as written. The text itself is unchanged: only
    a bullet glyph or a number is replaced by its drawn mark.

    Steps are drawn by CSS counters in the ANSWER's numerals: Bengali when
    the answer is in Bengali, whatever the interface language."""
    lines = (text or "").replace("\r", "").split("\n")
    kinds = {"steps": _NUMBERED, "facts": _BULLET}
    counts = {k: sum(1 for ln in lines if rx.match(ln))
              for k, rx in kinds.items()}
    # The answer's own script decides the numerals: an English answer that
    # quotes one Bengali term still counts 1, 2, 3.
    bengali = (len(re.findall("[ঀ-৿]", text or ""))
               > len(re.findall("[A-Za-z]", text or "")))
    out, para, items, kind = [], [], [], None

    def flush_para():
        if para:
            out.append("<p>" + "<br>".join(_inline(x) for x in para) + "</p>")
            para.clear()

    def flush_list():
        nonlocal kind
        if items:
            tag, cl = (("ol", "bfa-steps" + (" bn" if bengali else ""))
                       if kind == "steps" else ("ul", "bfa-facts"))
            out.append(f'<{tag} class="{cl}">' + "".join(items)
                       + f"</{tag}>")
            items.clear()
        kind = None

    def item(k, body):
        m = _KV.match(body) if k == "facts" else None
        if m:
            return (f'<li class="kv"><span class="k">{_inline(m.group(1))}:'
                    f'</span> <span class="v">{_inline(m.group(2))}</span>')
        return f"<li>{_inline(body)}"

    for ln in lines:
        k = next((k for k, rx in kinds.items()
                  if counts[k] >= 2 and rx.match(ln)), None)
        if k:
            flush_para()
            if k != kind:
                flush_list()
                kind = k
            items.append(item(k, kinds[k].sub("", ln, count=1)) + "</li>")
        elif not ln.strip():
            flush_para()
            flush_list()
        elif items and ln.startswith((" ", "\t")):
            # an item's 2nd line
            items[-1] = items[-1][:-5] + "<br>" + _inline(ln.strip()) + "</li>"
        else:
            flush_list()
            para.append(ln)
    flush_para()
    flush_list()
    return f'<div class="{cls}">' + "".join(out) + "</div>"


# --------------------------------------------------------------- the ask
def hero_html(lang):
    """The band's lower half on the Ask tab: the heading, one line, the
    official illustration on the right, and the stitch low in the band.
    The stitch is drawn first, so it sits behind everything after it."""
    app = _app()
    return ('<div class="bfa-hero"><div class="bfa-hero-in">'
            + app.svg_html(app.STITCH_SVG, "bfa-stitch")
            + '<div class="bfa-hero-text">'
            f'<h1 class="bfa-h1">{esc(t("hero_title", lang))}</h1>'
            f'<p class="bfa-lede">{esc(t("hero_sub", lang))}</p></div>'
            + app.svg_html(app.ILLUSTRATION_SVG, "bfa-illus")
            + '</div></div>')


def _pick_sample(text):
    """A sample chip: its question goes into the input and is submitted,
    as Ask would -- counted (app.submitted), so render_ask's once-per-
    question rule (BUG-04) treats a tap exactly as a press of Ask: one
    paid call, and a second tap shows the answer again unpaid."""
    st.session_state["q"] = text
    _app().submitted()


def _toggle_chips():
    st.session_state["chips_all"] = not st.session_state.get("chips_all")


def sample_chips(gold, lang):
    """The sample questions, as chips inside the question card. A chip puts
    its question in the input, exactly as choosing it from the old list
    did, so it travels the same path a typed question does."""
    if not gold:
        return
    dev = _app().DEV
    every = st.session_state.get("chips_all")
    # The answerable ones first (a stable sort: the file's order within
    # each), so the first chips are questions the manual answers.
    order = {None: 0, "gold_mark_partial": 1, "gold_mark_no": 2}
    gold = sorted(gold, key=lambda g: order.get(g[2], 3))
    shown = gold if every else gold[:N_CHIPS]
    st.markdown(f'<p class="bfa-chips-label">'
                f'{esc(t("samples_label", lang))}</p>',
                unsafe_allow_html=True)
    with st.container(key="chips", horizontal=True, gap="small"):
        for qid, text, mark in shown:
            label = ((f"{qid}  " if dev else "") + text
                     + (f"  ·  {t(mark, lang)}" if mark else ""))
            st.button(md_label(label), key=f"sample_{qid}",
                      on_click=_pick_sample, args=(text,))
        if len(gold) > N_CHIPS:
            st.button(t("samples_fewer" if every else "samples_more", lang,
                        n=len(gold)),
                      key="chips_toggle", on_click=_toggle_chips,
                      type="tertiary")


def _faq_rows():
    app = _app()
    import faq
    p = faq.PATH
    return faq.shown(app.faq_rows(str(p), p.stat().st_mtime
                                  if p.exists() else 0))


def _manual_ids(row):
    import faq
    return [c.partition(" §")[0] for c in faq.cite_list(row)]


def faq_question_html(row, lang):
    """An FAQ question in both languages where both are reviewed; the
    interface language first. Content: each in its own class."""
    import faq
    en = (f'<p class="bfa-faq-q en">{esc(row["question_en"])}</p>'
          if faq.approved(row, "en") and row["question_en"] else "")
    bn = f'<p class="bfa-faq-q bn" lang="bn">{esc(row["question_bn"])}</p>'
    return en + bn if lang == "en" else bn + en


def checked_cards(lang):
    """ "Already checked": three reviewed answers, one from each of the
    first three topics, as cards; and the way to all of them."""
    app = _app()
    import faq
    rows = _faq_rows()
    picks = []
    for cat in faq.CATEGORIES:
        r = next((r for r in rows if r["category"] == cat), None)
        if r:
            picks.append(r)
        if len(picks) == 3:
            break
    if not picks:
        return
    with st.container(key="checked"):
        st.markdown(f'<h2 class="bfa-h2">{esc(t("checked_head", lang))}</h2>'
                    f'<p class="bfa-sub">{esc(t("checked_sub", lang))}</p>',
                    unsafe_allow_html=True)
        cols = st.columns(len(picks), gap="medium")
        for col, r in zip(cols, picks):
            with col.container(key=f"chk_{r['id']}"):
                st.markdown(
                    '<div class="bfa-chk-top">'
                    f'<span class="bfa-fid">{esc(r["id"])}</span>'
                    + programme_marks(_manual_ids(r), lang) + '</div>'
                    + faq_question_html(r, lang), unsafe_allow_html=True)
                st.button(t("checked_open", lang), key=f"chk_open_{r['id']}",
                          on_click=app.open_in_faq, args=(r["id"], lang),
                          type="tertiary")
        st.button(t("checked_all", lang), key="checked_all", on_click=goto,
                  args=("tab_faq", lang), type="tertiary")


def ask_start(gold, lang):
    """The Ask tab before the first question: the band's hero, the
    question card over its lower edge, and the reviewed answers below."""
    app = _app()
    st.markdown(hero_html(lang), unsafe_allow_html=True)
    with st.container(key="qcard"):
        app.ask_controls(lang)
        sample_chips(gold, lang)
    checked_cards(lang)


# --------------------------------------------------------- the answer
def answer_status(result):
    """Which of the three answers this is. -> "checked" | "manual" |
    "products" | None (no answer: an error, a limit, the machine)."""
    if not result:
        return None
    if result.get("faq"):
        return "checked"
    if "answer" not in result:
        return None
    meta = result.get("meta") or {}
    fired = meta.get("rules_fired") or []
    # The registry answered on its own: an unknown or withdrawn product, an
    # ambiguous name, or a status that IS the answer. No model text in it.
    if (meta.get("status_is_answer")
            or any(r.split(":")[0] in ("1", "4", "6") and r != "1:product_status"
                   for r in fired)):
        return "products"
    return "manual"


def asked_html(question, status, lang):
    """ "You asked: ..." and the status pill. The question is the
    officer's own text: content, escaped, in its own class."""
    pill = (f'<span class="bfa-status-pill {status}">'
            f'{esc(t(f"answer_{status}", lang))}</span>' if status else "")
    return ('<div class="bfa-asked">'
            f'<p class="bfa-asked-q"><span class="k">'
            f'{esc(t("you_asked", lang))}</span> '
            f'<span class="bfa-quote">{esc(question)}</span></p>'
            f'{pill}</div>')


def answer_card_html(body):
    """The answer card around the body app.py built. -> html"""
    return '<div class="bfa-answer-card">' + "".join(body) + '</div>'


FEEDBACK = "demo_feedback.jsonl"
# The Google Form Yes / Report a problem open, by its name in st.secrets.
FORM_SECRET = "FEEDBACK_FORM_URL"
# What the form link may ask to have filled in, as {name} in the link.
FORM_FIELDS = ("id", "feedback", "lang", "kind")
# Never put in the link, even when it asks: a question can name a client,
# and the link reaches Google as soon as the form opens. Blanked instead.
NEVER_SENT = ("question",)
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")


def is_local(url):
    """True for a URL whose host is this machine. -> bool"""
    try:
        return urlsplit(url or "").hostname in LOCAL_HOSTS
    except ValueError:             # a malformed URL is not localhost
        return False


def on_localhost():
    """True when the browser reached the app at localhost: the one place
    the local feedback file is written and can be read back. On Streamlit
    Cloud, or any other host, False."""
    try:
        url = st.context.url
    except Exception:              # noqa: BLE001 -- no context: not local
        return False
    return is_local(url)


def form_url():
    """The feedback form's link from st.secrets, or None. Only an https
    link to a Google Form is taken; anything else counts as not set, so a
    typo hides the buttons rather than sending people somewhere else. No
    secrets file is not an error (load_if_toml_exists, as app.load_secrets
    reads it)."""
    try:
        if not st.secrets.load_if_toml_exists():
            return None
        url = str(st.secrets.get(FORM_SECRET) or "").strip()
    except Exception:              # noqa: BLE001 -- malformed secrets.toml
        return None
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.hostname != "docs.google.com"
            or not parts.path.startswith("/forms/")):
        return None
    return url


def prefilled(url, values):
    """The form link with each {name} in it -- as typed, or as Google's
    "Get pre-filled link" writes it, %7Bname%7D -- replaced by its value,
    URL-encoded. A name the link does not use is skipped; a NEVER_SENT
    name is replaced by nothing. -> url"""
    for name in FORM_FIELDS + NEVER_SENT:
        v = "" if name in NEVER_SENT else quote(str(values.get(name, "")),
                                                 safe="")
        for token in ("{%s}" % name, "%7B" + name + "%7D",
                      "%7b" + name + "%7d"):
            url = url.replace(token, v)
    return url


def _record_feedback(rid, question, value):
    """One line per click, beside the demo's meta rows. LOCALHOST ONLY
    (see feedback): on Streamlit Cloud the file does not outlive a
    restart."""
    app = _app()
    app.OUT.mkdir(parents=True, exist_ok=True)
    rec = {"id": rid, "question": question, "feedback": value,
           "ts": datetime.now(timezone.utc).isoformat()}
    with (app.OUT / FEEDBACK).open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    st.session_state[f"fb_{rid}"] = value


def feedback(result, question, lang):
    """Yes / Report a problem, under an answer. WHERE A CLICK GOES:

      - a Google Form is set (FEEDBACK_FORM_URL in st.secrets): each
        button opens it in a new tab, pre-filled with the answer's id, the
        choice, the language and the kind of answer -- never the question
        (NEVER_SENT); the form asks for it in its own words
      - no form, on localhost: one line in out/demo_feedback.jsonl, once
        per answer
      - no form, anywhere else (Streamlit Cloud): no buttons. The file
        would not outlive a restart, and nobody would read it."""
    url = form_url()
    if not url and not on_localhost():
        return
    rid = result.get("id") or ""
    done = None if url else st.session_state.get(f"fb_{rid}")
    with st.container(key="feedback", horizontal=True, gap="small",
                      vertical_alignment="center"):
        if done:
            st.markdown(f'<p class="bfa-fb-done">'
                        f'{esc(t("fb_thanks_" + done, lang))}</p>',
                        unsafe_allow_html=True)
            return
        st.markdown(f'<p class="bfa-fb-q">{esc(t("fb_question", lang))}</p>',
                    unsafe_allow_html=True)
        if url:
            values = {"id": rid, "lang": lang,
                      "kind": answer_status(result) or ""}
            for value, label in (("yes", "fb_yes"), ("problem", "fb_report")):
                st.link_button(md_label(t(label, lang)),
                               prefilled(url, dict(values, feedback=value)),
                               key=label, help=t("fb_form_help", lang),
                               icon=":material/open_in_new:",
                               icon_position="right")
            return
        st.button(t("fb_yes", lang), key="fb_yes", on_click=_record_feedback,
                  args=(rid, question, "yes"))
        st.button(t("fb_report", lang), key="fb_report",
                  on_click=_record_feedback, args=(rid, question, "problem"))


# ------------------------------------------------------ the manual panel
@st.cache_data(show_spinner=False)
def _texts(path, mtime):
    """{chunk_id: (heading_path, display_text)} from the live index's
    metadata -- the text the answer was drawn from. Read only."""
    out = {}
    p = Path(path)
    if not p.exists():
        return out
    with p.open(encoding="utf-8") as fh:
        for line in fh:
            m = json.loads(line)
            out[m["chunk_id"]] = (m.get("heading_path") or [],
                                  m.get("display_text") or "")
    return out


def chunk_texts():
    p = Path(_app().INDEX_DIR) / "meta.jsonl"
    return _texts(str(p), p.stat().st_mtime if p.exists() else 0)


def _clause_chunks(cite):
    """The chunk ids a "manual §clause" citation names, from the manifest.
    -> [chunk_id]"""
    rows, _manuals = _app().manifest()
    mid, sep, clause = cite.partition(" §")
    if not sep:
        return []
    clause = clause.strip()
    return [cid for cid, r in rows.items()
            if r.get("manual_id") == mid and (r.get("clause") == clause
                                              or r.get("clause_display")
                                              == clause)]


def _manual_name(mid, lang):
    import faq
    if lang == "en":
        return faq.MANUAL_EN.get(mid, mid)
    return _app().manifest()[1].get(mid, mid)


def _clause_label(cid, lang):
    """§ and the clause, in the interface's numerals. -> str"""
    r = _app().manifest()[0].get(cid) or {}
    c = (r.get("clause_display") if lang == "bn" else r.get("clause")) or ""
    return f"§{c}" if c else ""


def _excerpt(text):
    """The start of a clause, ending at a sentence where one ends near the
    limit. -> (excerpt, more?)"""
    if len(text) <= EXCERPT_CHARS:
        return text, False
    cut = text[:EXCERPT_CHARS]
    end = max(cut.rfind("।"), cut.rfind(". "), cut.rfind("\n"))
    if end > EXCERPT_CHARS // 2:
        cut = cut[:end + 1]
    return cut.rstrip() + " …", True


def page_card_html(cid, lang):
    """One cited clause, as a page: the manual's name, the clause number,
    its heading and its text. NO PAGE NUMBER: the corpus records none, and
    one is never made up. NO HIGHLIGHT: a citation names a clause, not a
    sentence, so nothing in it is marked as the cited one."""
    r = _app().manifest()[0].get(cid) or {}
    heads, text = chunk_texts().get(cid, ([], ""))
    heads = heads or r.get("heading_path") or []
    mid = r.get("manual_id") or cid.rsplit("_", 1)[0]
    head = (f'<p class="bfa-clause-head" lang="bn">{esc(heads[-1])}</p>'
            if heads else "")
    if text:
        short, more = _excerpt(text)
        body = f'<div class="bfa-excerpt" lang="bn">{esc(short)}</div>'
        if more:
            body += ('<details class="bfa-whole"><summary>'
                     f'{esc(t("clause_open", lang))}</summary>'
                     f'<div class="bfa-excerpt" lang="bn">{esc(text)}</div>'
                     '</details>')
    else:
        body = f'<p class="bfa-note">{esc(t("clause_missing", lang))}</p>'
    return ('<div class="bfa-page">'
            '<div class="bfa-page-top">'
            f'<span class="bfa-manual">{esc(_manual_name(mid, lang))}</span>'
            f'<span class="bfa-clause-no">{esc(_clause_label(cid, lang))}'
            '</span></div>' + head + body + '</div>')


def cited_chunk_ids(result):
    """The clauses an answer cites, in order, without repeats. A reviewed
    answer's from its FAQ row; a generated one's through app.cite_match,
    the metric's own comparison. -> [chunk_id]"""
    app = _app()
    if result.get("faq"):
        import faq
        ids = []
        for cite in faq.cite_list(result["faq"]["row"]):
            ids += _clause_chunks(cite)[:1]
        return list(dict.fromkeys(ids))
    chunks = result.get("chunks") or []
    by_chunk, _orphans = app.cite_match(
        (result.get("answer") or {}).get("citations"), chunks)
    return [c["chunk_id"] for c in chunks if c["chunk_id"] in by_chunk]


def manual_panel(result, status, lang):
    """The grey "In the manual" panel: one tab per cited clause, each a
    page-like card. Says so plainly when there is no clause to show."""
    ids = cited_chunk_ids(result) if status else []
    with st.container(key="manual"):
        st.markdown(f'<h2 class="bfa-panel-head">{esc(t("manual_head", lang))}'
                    '</h2>', unsafe_allow_html=True)
        if not ids:
            key = ("clause_products" if status == "products"
                   else "clause_none" if status else "clause_unavailable")
            st.markdown(f'<p class="bfa-note">{esc(t(key, lang))}</p>',
                        unsafe_allow_html=True)
            return
        plain = [_clause_label(cid, lang) or str(i + 1)
                 for i, cid in enumerate(ids)]
        # Twins in two manuals carry one clause number: each tab then names
        # its programme ("Dabi §6.3", "Progoti §6.3"), or its place.
        rows = _app().manifest()[0]
        labels = []
        for i, (cid, lab) in enumerate(zip(ids, plain)):
            prog = MANUAL_PROGRAMME.get((rows.get(cid) or {}).get("manual_id"))
            if plain.count(lab) > 1:
                lab = (f"{t(f'prog_{prog}', lang)} {lab}" if prog
                       else f"{lab} · {i + 1}")
            labels.append(lab)
        # Two pieces of one clause in one manual: number them.
        labels = [f"{lab} · {i + 1}" if labels.count(lab) > 1 else lab
                  for i, lab in enumerate(labels)]
        if len(ids) == 1:
            st.markdown(page_card_html(ids[0], lang), unsafe_allow_html=True)
            return
        for tab, cid in zip(st.tabs(labels), ids):
            with tab:
                st.markdown(page_card_html(cid, lang), unsafe_allow_html=True)


def related(result, lang):
    """Below the manual card: the reviewed FAQ answer closest to the
    question, when faqmatch found one and did not use it. -> drawn"""
    app = _app()
    why = ((result.get("meta") or {}).get("faq_match")) or {}
    fid = why.get("faq_candidate")
    row = next((r for r in _faq_rows() if r["id"] == fid), None) if fid \
        else None
    if not row:
        return
    with st.container(key="related"):
        st.markdown(
            f'<p class="bfa-kicker">{esc(t("related_head", lang))}</p>'
            '<div class="bfa-chk-top">'
            f'<span class="bfa-fid">{esc(row["id"])}</span>'
            + programme_marks(_manual_ids(row), lang) + '</div>'
            + faq_question_html(row, lang), unsafe_allow_html=True)
        st.button(t("reviewed_open", lang), key="related_open",
                  on_click=app.open_in_faq, args=(row["id"], lang))


# ------------------------------------------------------------------ FAQ
def faq_band_html(n, lang):
    """The FAQ's band: the heading and the count, the photo at 3:2."""
    app = _app()
    return ('<div class="bfa-hero faq"><div class="bfa-hero-in">'
            '<div class="bfa-hero-text">'
            f'<h1 class="bfa-h1">{esc(t("faq_heading", lang))}</h1>'
            f'<p class="bfa-lede">{esc(t("faq_intro", lang, n=n))}</p></div>'
            f'<div class="bfa-hero-photo">{app.faq_photo_html(lang)}</div>'
            '</div></div>')


def faq_filters(rows):
    """The filter pills' option keys: All, the programmes, and the topics
    the reviewed answers actually have. -> tuple"""
    import faq
    progs = [p for p in PROGRAMMES
             if any(MANUAL_PROGRAMME.get(m) == p
                    for r in rows for m in _manual_ids(r))]
    cats = [c for c in faq.CATEGORIES if any(r["category"] == c for r in rows)]
    return ("all", *progs, *cats)


def faq_filter_label(key, lang):
    if key == "all":
        return t("filter_all", lang)
    if key in PROGRAMMES:
        return t(f"prog_{key}", lang)
    return t(f"faq_cat_{key}", lang)


def faq_keep(row, key):
    """Does `row` pass the filter `key`? -> bool"""
    if key in (None, "all"):
        return True
    if key in PROGRAMMES:
        return any(MANUAL_PROGRAMME.get(m) == key for m in _manual_ids(row))
    return row["category"] == key


def faq_item_html(v, row, lang):
    """An open FAQ answer: the answer, then its F-ID, programmes and
    clauses, then the other language's text behind a pill."""
    import faq
    cls = "bfa-answer" if v["lang_used"] == "bn" else "bfa-faq-en"
    parts = [answer_html(v["answer"], f"{cls} bfa-faq-body")]
    if v["fell_back"]:
        parts.append(f'<p class="bfa-note">{esc(t("faq_en_pending", lang))}'
                     '</p>')
    chips = "".join(f'<span class="bfa-chip">{esc(c)}</span>'
                    for c in v["cites"])
    parts.append('<div class="bfa-faq-meta">'
                 f'<span class="bfa-fid">{esc(v["id"])}</span>'
                 + programme_marks(_manual_ids(row), lang)
                 + chips + '</div>')
    # THE OTHER LANGUAGE, only where a person approved it: Bengali always,
    # English only with its own approval (faq.view's rule).
    other = None
    if v["lang_used"] == "en":
        other = (row["question_bn"], row["answer_bn"], "bn")
    elif faq.approved(row, "en") and row["answer_en"]:
        other = (row["question_en"], row["answer_en"], "en")
    if other:
        q, a, ol = other
        ocls = "bfa-answer" if ol == "bn" else "bfa-faq-en"
        parts.append(
            '<details class="bfa-other">'
            f'<summary>{esc(t("faq_other_lang", lang))}</summary>'
            f'<p class="bfa-faq-q {ol}" lang="{ol}">{esc(q)}</p>'
            + answer_html(a, f"{ocls} bfa-faq-body") + '</details>')
    return "".join(parts)


def faq_end(lang):
    """The dark panel at the end of the list: not here? ask."""
    with st.container(key="faq_more"):
        st.markdown(f'<h2 class="bfa-h2">{esc(t("faq_more_head", lang))}</h2>'
                    f'<p>{esc(t("faq_more_body", lang))}</p>',
                    unsafe_allow_html=True)
        st.button(t("faq_more_button", lang), key="faq_more_ask",
                  on_click=goto, args=("tab_ask", lang), type="primary")


# ----------------------------------------------------------------- quiz
def _quiz_pick(qid, option):
    answers = st.session_state.setdefault("quiz_answers", {})
    answers.setdefault(qid, option)          # the first pick stands


def _quiz_next():
    st.session_state["quiz_pos"] = st.session_state.get("quiz_pos", 0) + 1


def _quiz_restart():
    """A new round: the next run draws again, through quiz_app.draw."""
    for k in ("quiz_ids", "quiz_answers", "quiz_pos"):
        st.session_state.pop(k, None)


def _tile_html(option, state, lang):
    """One answered tile. The state is in WORDS as well as colour: the
    words are what a reader without the colour reads. -> html"""
    # A right pick: one tag, "✓ Right answer" (the verdict says it was yours).
    tag = {"right": "quiz_right_answer", "wrong": "quiz_your_answer",
           "both": "quiz_right_answer"}.get(state)
    tick = ('<span class="tick" aria-hidden="true">✓</span>'
            if state in ("right", "both") else "")
    word = f'<span class="tag">{tick}{esc(t(tag, lang))}</span>' if tag else ""
    return (f'<div class="qz-tile {state}">{word}'
            f'<span class="qz-opt" lang="bn">{esc(option)}</span></div>')


def quiz_round(chosen, qs, lang):
    """SURFACE 3, one question at a time. Left: the question and four
    tiles; after an answer, the tiles say which was yours and which was
    right, then the explanation and the clause. Right: the score so far,
    one mark per question, and a new round.

    THE QUIZ'S RULES ARE quiz_app's, untouched: the draw (one per session,
    quiz_app.draw), what ships (quiz_app.shippable) and the score -- an
    answer is right when it equals the question's `correct`, the same
    comparison the one-submit form made."""
    import quiz_app
    answers = st.session_state.setdefault("quiz_answers", {})
    pos = min(st.session_state.get("quiz_pos", 0), len(chosen))
    marks, right = [], 0
    for i, q in enumerate(chosen):
        got = answers.get(q["id"])
        ok = got is not None and got == q["correct"]
        right += ok
        marks.append("right" if ok else "wrong" if got is not None
                     else "now" if i == pos else "todo")
    done = sum(1 for q in chosen if q["id"] in answers)

    left, side = st.columns([8, 4], gap="large")
    with left:
        if pos >= len(chosen):
            st.markdown(
                '<div class="qz-card qz-done">'
                f'<p class="bfa-kicker">{esc(t("quiz_round_over", lang))}</p>'
                f'<p class="qz-q">{esc(t("quiz_done", lang, score=right, n=len(chosen)))}'
                '</p></div>', unsafe_allow_html=True)
        else:
            _quiz_question(chosen[pos], pos, len(chosen), answers, lang)
    with side:
        _quiz_side(chosen, qs, marks, right, done, lang, quiz_app)


def _quiz_question(q, pos, total, answers, lang):
    got = answers.get(q["id"])
    st.markdown(
        '<div class="qz-card">'
        f'<p class="qz-num">{esc(t("quiz_q_of", lang, i=pos + 1, n=total))}'
        f'</p><p class="qz-q" lang="bn">{esc(q["question_bn"])}</p></div>',
        unsafe_allow_html=True)
    if got is None:
        with st.container(key="qz_tiles"):
            opts = list(q["options"])
            for row in (opts[:2], opts[2:4]):
                for col, opt in zip(st.columns(2, gap="small"), row):
                    i = opts.index(opt)
                    col.button(md_label(opt), key=f"qz_opt_{q['id']}_{i}",
                               on_click=_quiz_pick, args=(q["id"], opt),
                               width="stretch")
        return
    ok = got == q["correct"]
    tiles = []
    for opt in q["options"]:
        state = ("both" if opt == got and ok else "right"
                 if opt == q["correct"] else "wrong" if opt == got else "")
        tiles.append(_tile_html(opt, state, lang))
    st.markdown('<div class="qz-grid">' + "".join(tiles) + '</div>',
                unsafe_allow_html=True)
    correct = f'<span class="bn" lang="bn">{esc(q["correct"])}</span>'
    verdict = _mark("x", correct, "quiz_got_it" if ok else "quiz_not_this_time",
                    lang)
    # The clause it comes from, in the INTERFACE language, opening on the
    # clause's text: "Read Progoti §3.3.3". The programme stays in the name:
    # both manuals number their clauses alike.
    import faq
    prog = MANUAL_PROGRAMME.get(q["manual_id"])
    if prog and q.get("clause"):
        cite = t("quiz_read_clause", lang, prog=t(f"prog_{prog}", lang),
                 clause=_app().n(q["clause"], lang))
    else:
        cite = (faq.cite_text(f'{q["manual_id"]} §{q["clause"]}', lang)
                if q.get("clause") else _manual_name(q["manual_id"], lang))
    text = chunk_texts().get(q.get("chunk_id"), ([], ""))[1]
    clause = (f'<details class="bfa-whole qz-clause"><summary>'
              f'{esc(cite)}</summary>'
              f'<div class="bfa-excerpt" lang="bn">{esc(text)}</div>'
              '</details>' if text else
              f'<p class="qz-cite">{esc(cite)}</p>')
    st.markdown(
        f'<div class="qz-fb {"right" if ok else "wrong"}">'
        f'<p class="qz-verdict">{verdict}</p>'
        + answer_html(q["explanation"], "qz-exp") + clause + '</div>',
        unsafe_allow_html=True)
    last = pos + 1 >= total
    st.button(t("quiz_finish" if last else "quiz_next", lang),
              key="qz_next", on_click=_quiz_next, type="primary")


def _quiz_side(chosen, qs, marks, right, done, lang, quiz_app):
    app = _app()
    score = (t("quiz_so_far", lang, score=right, n=done) if done
             else f"{app.n(0, lang)} / {app.n(len(chosen), lang)}")
    dots = "".join(
        f'<li class="qz-mark {m}" title="{esc(t(f"quiz_mark_{m}", lang, i=i + 1))}">'
        f'<span class="vh">{esc(t(f"quiz_mark_{m}", lang, i=i + 1))}</span></li>'
        for i, m in enumerate(marks))
    legend = "".join(
        f'<li><span class="qz-mark {m}" aria-hidden="true"></span>'
        f'{esc(t(f"quiz_legend_{m}", lang))}</li>'
        for m in ("right", "wrong", "now", "todo"))
    notes = [esc(t("quiz_intro_dev" if app.DEV else "quiz_intro", lang,
                   n=len(chosen), total=len(qs),
                   cap=quiz_app.MAX_SAME_ANSWER))]
    if len(chosen) < quiz_app.N_PER_SESSION:
        notes.append("<b>" + esc(t("quiz_short_head", lang, n=len(chosen),
                                   want=quiz_app.N_PER_SESSION)) + "</b> "
                     + (esc(t("quiz_short_body", lang,
                              cap=quiz_app.MAX_SAME_ANSWER, total=len(qs),
                              capacity=quiz_app.answer_capacity(qs)))
                        if app.DEV else ""))
    with st.container(key="qz_side"):
        st.markdown(
            f'<p class="bfa-kicker">{esc(t("quiz_side_head", lang))}</p>'
            f'<p class="qz-score">{esc(score)}</p>'
            f'<ol class="qz-marks">{dots}</ol>'
            f'<ul class="qz-legend">{legend}</ul>'
            + "".join(f'<p class="qz-note">{x}</p>' for x in notes),
            unsafe_allow_html=True)
        st.button(t("quiz_new_round", lang), key="qz_restart",
                  on_click=_quiz_restart)
