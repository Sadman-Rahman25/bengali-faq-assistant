"""The forbidden-figure data, raw or hashed, and the one way to read it.

WHAT IT IS. out/forbidden.json (forbidden_build.py) lists, per clause, the
figures an answer about that clause must not quote: bare values, and under
`_units` the clause's own "value unit" pairs. gold_eval.forbidden_violations
reads it for metric 4, and generate.post_filter reads it to discard a live
answer that quotes one.

WHY A HASHED COPY. The raw file holds figures from the manuals, and manual
text stays out of git (.gitignore: out/, data/processed/). So the deployed
app had no copy at all: on Streamlit Cloud the post-filter ran with an empty
list and reported "filter_fired: false", the same as a filter that checked
and found nothing (QA hunt 2026-11-24, BUG-03). The deploy bundle now carries
deploy/out/forbidden.hashed.json: the same shape, every value and pair
replaced by sha256(salt + text). An answer's figures are hashed the same way
before the lookup, so matching is unchanged and no figure is committed.

WHAT A HASH DOES NOT DO. These are short numbers; anyone with the file and
the salt can recover them by trying every number. The hashes keep the
figures out of the repository's text, where a search or a casual read would
find them -- they are not encryption.

MISSING DATA IS AN ERROR, never an empty list. load() returns None when
neither file exists, and the callers refuse: the app answers nothing,
gold_eval and generate --score exit non-zero. armed_but_missing() catches the
quieter case -- a gold question armed with a clause the data does not hold.

Convention 1: nothing here runs on import.
"""
import hashlib
import json
from pathlib import Path

RAW = Path("out/forbidden.json")
HASHED = Path("out/forbidden.hashed.json")
ALGO = "sha256"


def _h(salt, text):
    return hashlib.sha256((salt + str(text)).encode("utf-8")).hexdigest()


def key(store, text):
    """The form `text` takes in `store`: itself, or its hash. Both the
    clause's lists and an answer's figures go through this."""
    meta = (store or {}).get("_hashed")
    return _h(meta["salt"], text) if meta else str(text)


def is_hashed(store):
    return bool((store or {}).get("_hashed"))


def hashed(raw, salt):
    """The hashed copy of a raw store. Clause lists and `_units` are hashed;
    provenance and notes are dropped. Raises on `_roles` with content: the
    role check matches role names as patterns and cannot run on hashes."""
    if any((raw.get("_roles") or {}).values()):
        raise ValueError("forbidden.json carries _roles; the role check "
                         "cannot run on hashes -- extend forbidden_store")
    out = {"_hashed": {"algo": ALGO, "salt": salt,
                       "note": "sha256(salt + figure); _units hold quantity tokens; "
                               "see forbidden_store.py"}}
    for k, v in raw.items():
        if not k.startswith("_"):
            out[k] = sorted(_h(salt, x) for x in v)
    out["_units"] = {c: sorted(_h(salt, t) for t in quantity_tokens(pairs))
                     for c, pairs in (raw.get("_units") or {}).items()}
    out["_roles"] = {}
    return out


def quantity_tokens(pairs):
    """The clause's "value unit" pairs as quantities (bn_shared.quantities_in):
    what both the raw and the hashed lookup compare (BUG-08). -> set"""
    from bn_shared import quantities_in
    return {t for p in pairs for t, _span in quantities_in(p)}


def load(root=".", raw=None, hashed_path=None):
    """The store the app and the evaluation use. -> dict, or None if missing.

    The raw file wins where it exists (a developer's machine, where
    forbidden_build.py writes it); the hashed copy otherwise (Streamlit
    Cloud, where deploy_data.install puts it)."""
    root = Path(root)
    for p in (raw or root / RAW, hashed_path or root / HASHED):
        p = Path(p)
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    return None


def armed_but_missing(question, store):
    """Clauses a gold question is armed with that `store` does not hold. A
    non-empty answer means the filter would silently pass the question."""
    return [c for c in (question or {}).get("forbidden_numbers_from_clause")
            or [] if c not in (store or {})]
