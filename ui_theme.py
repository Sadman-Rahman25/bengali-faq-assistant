"""ui_theme.py -- Direction B: the colours, the fonts and the page's <style>.

ONE PLACE TO CORRECT. Every colour the page uses is a ROLE here, per theme;
assets/theme.css names roles only (var(--ink)) and never a hex. The app's
own Light/Dark switch picks the theme, per session, by binding the roles in
a :root block -- Streamlit's server theme (.streamlit/config.toml) is shared
by every session and cannot follow one viewer's switch.

THE VALUES ARE THE DIRECTION B BRIEF'S (2026-11-24), not derived here. The
brand book's own codes among them: #EC008C (magenta), #4D4F53 (grey),
#80379B (purple, the Dabi mark) and #007161 (teal, the Progoti mark).
#B8006B is BRAND.md 3.3's approved text tint. The dark theme is the
brief's and, like the old one, needs brand-team approval.

CONTRAST. Every pair in TEXT_PAIRS must reach 4.5:1 in both themes;
tests/test_theme_tokens.py measures them, and tests/test_button_contrast.py
measures the rendered page in a real browser.

Importing this module reads no file and writes none (Convention 1).
"""
from pathlib import Path

CSS_PATH = Path("assets/theme.css")

# ------------------------------------------------------------------ colours
THEMES = {
    "light": {
        "bg": "#FFFFFF",          # the page
        "card": "#FFFFFF",        # white cards: question, answer, FAQ open
        "ink": "#231F20",         # text
        "muted": "#4D4F53",       # supporting text
        "surface": "#F5F2F6",     # the grey panels: "In the manual"
        "surface-2": "#F3F0F4",   # closed FAQ rows, chips, quiz tiles
        "tint": "#FBEFF6",        # magenta tint: active pill, feedback
        "line": "#E3E0E4",
        "brand": "#EC008C",       # logo, focus ring, small accents -- never
                                  # small text: 4.25:1 on white
        "accent": "#B8006B",      # links and magenta text
        "band": "#B8006B",        # the top band
        "on-band": "#FFFFFF",
        "band-illus": "#FBDDEE",  # the illustration, on the band
        "stitch": "#FFFFFF",      # the stitch, on the band ...
        "stitch-op": ".55",       # ... at this opacity
        "btn": "#B8006B", "btn-ink": "#FFFFFF",
        "nav": "#FBEFF6", "nav-ink": "#B8006B",   # the active tab pill
        "logo": "#EC008C",        # magenta on white (BRAND.md 2.4)
        "dabi": "#80379B", "progoti": "#007161",  # programme marks
        "pill": "#FFF1D6", "pill-ink": "#6B4100",  # "From the product list"
        "inverse": "#231F20", "inverse-ink": "#FFFFFF",  # the dark panel
        "inverse-line": "#231F20",
        "next": "#231F20", "next-ink": "#FFFFFF",  # the quiz's Next button
        "right": "#B8006B", "right-ink": "#FFFFFF",  # quiz: the right tile
        "wrong": "#231F20", "wrong-ink": "#FFFFFF",  # quiz: your wrong tile
        "shadow": "0 12px 32px rgba(35, 31, 32, .12)",
        # Status: active teal, suspended brick red (BRAND.md 3.2, 3.3).
        "ok": "#E4F2EE", "ok-ink": "#00594C",
        "risk": "#F8E6E6", "risk-ink": "#A41E22",
    },
    "dark": {
        "bg": "#1A151C",
        "card": "#241E27",
        "ink": "#F4EEF3",
        "muted": "#B8AEBB",
        "surface": "#241E27",
        "surface-2": "#2A232D",
        "tint": "#3A1830",
        "line": "#342C37",
        "brand": "#FF8CCB",
        "accent": "#FF8CCB",
        "band": "#4A0A2E",
        "on-band": "#FFFFFF",
        "band-illus": "#FBDDEE",
        "stitch": "#FFFFFF",
        "stitch-op": ".55",
        "btn": "#D1007E", "btn-ink": "#FFFFFF",
        "nav": "#3A1830", "nav-ink": "#FF8CCB",
        "logo": "#FFFFFF",        # white, reversed out (BRAND.md 2.4)
        "dabi": "#B275C9", "progoti": "#007161",
        "pill": "#3D2E10", "pill-ink": "#FFD48A",
        "inverse": "#120E14", "inverse-ink": "#F4EEF3",
        "inverse-line": "#342C37",
        # Next: #120E14 on the #1A151C page all but vanished; the button
        # magenta, as every main action in dark mode.
        "next": "#D1007E", "next-ink": "#FFFFFF",
        "right": "#D1007E", "right-ink": "#FFFFFF",
        "wrong": "#120E14", "wrong-ink": "#F4EEF3",
        "shadow": "0 12px 32px rgba(0, 0, 0, .45)",
        "ok": "#00594C", "ok-ink": "#E4F2EE",
        "risk": "#A41E22", "risk-ink": "#F8E6E6",
    },
}
DEFAULT_THEME = "light"


def _over(top, below, alpha):
    """`top` at `alpha` opacity over `below`, as one solid colour. -> hex"""
    return "#" + "".join(
        f"{round(alpha * int(top[i:i + 2], 16) + (1 - alpha) * int(below[i:i + 2], 16)):02X}"
        for i in (1, 3, 5))


# The switches' pill on the band: white at 14%, composited here -- the band
# behind it is flat -- so the contrast tests measure the colour shown.
for _roles in THEMES.values():
    _roles["band-glass"] = _over(_roles["on-band"], _roles["band"], .14)

# THE TWO HEADERS. "band": the deep-magenta band (Ask before a question, the
# FAQ) -- white logo, white tabs with a 3px white underline. "bar": the
# white top bar (an answer, the quiz) -- magenta logo, tabs as pills, the
# active pill the magenta tint. Values are other roles, so both themes and
# both views come from one table.
VIEWS = {
    "band": {
        "top-bg": "var(--band)", "top-ink": "var(--on-band)",
        "top-logo": "var(--on-band)", "top-rule": "var(--band)",
        "tab-ink": "var(--on-band)", "tab-on-ink": "var(--on-band)",
        "tab-on-bg": "var(--band)", "tab-line": "var(--on-band)",
        # The switches (the mockup): a glass pill, white text; the chosen
        # language a white segment in magenta, in both themes.
        "seg-bg": "var(--band-glass)", "seg-ink": "var(--on-band)",
        "seg-on-bg": "#FFFFFF", "seg-on-ink": "#B8006B",
    },
    "bar": {
        "top-bg": "var(--bg)", "top-ink": "var(--ink)",
        "top-logo": "var(--logo)", "top-rule": "var(--line)",
        "tab-ink": "var(--muted)", "tab-on-ink": "var(--nav-ink)",
        "tab-on-bg": "var(--nav)", "tab-line": "transparent",
        # A grey pill, muted text; the chosen language a white segment in
        # dark text, in both themes.
        "seg-bg": "var(--surface-2)", "seg-ink": "var(--muted)",
        "seg-on-bg": "#FFFFFF", "seg-on-ink": "#231F20",
    },
}

# Every role pair that carries text: (text role, background role). Measured
# by tests/test_theme_tokens.py in both themes, 4.5:1 or it fails.
TEXT_PAIRS = (
    ("ink", "bg"), ("ink", "card"), ("ink", "surface"), ("ink", "surface-2"),
    ("ink", "tint"),
    ("muted", "bg"), ("muted", "card"), ("muted", "surface"),
    ("muted", "surface-2"), ("muted", "tint"),
    ("accent", "bg"), ("accent", "card"), ("accent", "surface"),
    ("accent", "surface-2"), ("accent", "tint"),
    ("on-band", "band"), ("btn-ink", "btn"), ("nav-ink", "nav"),
    ("pill-ink", "pill"), ("inverse-ink", "inverse"), ("next-ink", "next"),
    ("right-ink", "right"), ("wrong-ink", "wrong"),
    ("ok-ink", "ok"), ("risk-ink", "risk"),
)
# The same, for the header roles, in each view.
VIEW_PAIRS = (("top-ink", "top-bg"), ("tab-ink", "top-bg"),
              ("tab-on-ink", "tab-on-bg"), ("seg-ink", "seg-bg"),
              ("seg-on-ink", "seg-on-bg"))


def resolve(theme, view, role):
    """A role's colour in one theme and view, following var() references.
    -> '#RRGGBB'"""
    roles = dict(THEMES[theme], **VIEWS[view])
    v = roles[role]
    while v.startswith("var(--"):
        v = roles[v[6:-1]]
    return v

# -------------------------------------------------------------------- fonts
# PILOT FONTS, PENDING BRAC COMMUNICATIONS APPROVAL (docs/BRAND.md 4.2).
# The brand fonts are Helvetica Neue and Kohinoor Bangla; neither has a web
# licence on this machine. FONT_SET = "brand" puts the brand stacks back in
# one line, and loads nothing from Google.
#
# THE ORDER IS THE MECHANISM. Neither Latin face has Bengali glyphs, so the
# browser falls through to Hind Siliguri per character: one stack serves a
# mixed English/Bangla line.
FONT_SET = "pilot"
FONTS = {
    "pilot": {
        "head": ('"Bricolage Grotesque", "Hind Siliguri", Arial, '
                 'sans-serif'),
        "text": '"Anek Latin", "Hind Siliguri", Arial, sans-serif',
        "import": ("https://fonts.googleapis.com/css2"
                   "?family=Anek+Latin:wght@400;500;600;700"
                   "&family=Bricolage+Grotesque:wght@700;800"
                   "&family=Hind+Siliguri:wght@400;500;600;700"
                   "&display=swap"),
    },
    "brand": {
        "head": '"Helvetica Neue", Arial, "Kohinoor Bangla", sans-serif',
        "text": '"Helvetica Neue", Arial, "Kohinoor Bangla", sans-serif',
        "import": "",
    },
}

# Per interface language. Bengali sits larger than Latin at the same point
# size and needs more leading: its matras and descenders collide at a
# leading Latin handles comfortably (BRAND.md 4: 1.4 body, 1.0-1.25 heads).
#
# THE BIG HEADING: about 88px on a desktop in English, as briefed; Bangla at
# a smaller size and a lighter weight reads as the same size, and wraps at
# a word, never inside one. 34-42px on a phone. `brand-w` is the room the
# logo and the app's name take on the tab row's left end.
TYPE = {
    "en": {"chrome": "15px", "small": "13px", "leading": "1.45",
           "head-leading": "1.0", "h2-leading": "1.15",
           "h1": "88px", "h1-md": "68px", "h1-sm": "42px",
           "h1-weight": "800", "h1-track": "-0.02em", "brand-w": "310px"},
    "bn": {"chrome": "16px", "small": "14px", "leading": "1.65",
           "head-leading": "1.3", "h2-leading": "1.35",
           "h1": "72px", "h1-md": "56px", "h1-sm": "34px",
           "h1-weight": "700", "h1-track": "0", "brand-w": "380px"},
}


def luminance(hex_colour):
    """WCAG 2.x relative luminance of '#RRGGBB'. -> float"""
    h = hex_colour.lstrip("#")
    out = []
    for i in (0, 2, 4):
        v = int(h[i:i + 2], 16) / 255
        out.append(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
    return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]


def contrast(a, b):
    """WCAG 2.x contrast ratio of two '#RRGGBB' colours. -> float"""
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def root_vars(theme, lang, view="band"):
    """The :root block binding theme.css's roles to one theme, one
    interface language and one header view. -> str"""
    fonts = FONTS[FONT_SET]
    roles = dict(THEMES[theme])
    roles.update(VIEWS[view])
    roles.update(TYPE[lang])
    roles["font-head"] = fonts["head"]
    roles["font-text"] = fonts["text"]
    body = " ".join(f"--{k}: {v};" for k, v in roles.items())
    # color-scheme: the scrollbars, autofill and caret follow the theme.
    scheme = "dark" if theme == "dark" else "light"
    return f":root {{ {body} color-scheme: {scheme}; }}"


def css():
    """assets/theme.css as it is on disk now. Read on every run (it is
    small), so a change shows on the next rerun without a restart."""
    return CSS_PATH.read_text(encoding="utf-8")


def page_style(theme, lang, view):
    """The page's <style> block. -> str

    THE @import COMES FIRST. CSS ignores an @import that follows any other
    rule, so it cannot sit inside theme.css after the :root block.
    `view` is "band" (the magenta band: Ask before a question, the FAQ) or
    "bar" (the white top bar: an answer, the quiz); it only selects which
    of theme.css's two header styles applies."""
    imp = FONTS[FONT_SET]["import"]
    # NOT html-escaped: a <style> element's text is never entity-decoded,
    # so "&amp;" would reach the URL and Google would drop every family
    # after the first. The URL is a constant of this file.
    head = f"@import url('{imp}');\n" if imp else ""
    return (f"<style>{head}{root_vars(theme, lang, view)}\n{css()}</style>")
