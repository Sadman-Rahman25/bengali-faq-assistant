"""The deploy bundle: the runtime data git otherwise ignores, without the
chunks redact.py withholds.

    python deploy_data.py --build      # deploy/ from the local artefacts
    python deploy_data.py --forbidden  # only the forbidden-figure hashes
    python deploy_data.py --check      # the bundle, and every tracked file

WHAT IS IN IT. The three manuals' final chunk files (the registry reads them
at question time), the live index (out/index_gemini_v2), the FAQ
questions' vectors (out/faq_match), so a deployed app embeds nothing at
startup -- only each officer's question -- and the post-filter's forbidden
figures as hashes (out/forbidden.hashed.json, see forbidden_store.py).
Without that last file the deployed app had no forbidden figures at all and
the post-filter passed everything (QA hunt 2026-11-24, BUG-03); the app now
refuses to answer when it is missing. Everything else the app reads is
tracked already: the manifest, the registry, the FAQ, the quiz bank, gold,
the assets.

WHY A BUNDLE, NOT THE FILES THEMSELVES. The local corpus keeps
livestock_grow_2026_0032 on purpose -- redact.py excludes it from retrieval
rather than deleting it, so chunk counts, twins and gold refs stay put, and
its canary reads the real chunk. A deployed file must not hold it at all:
two staff members' personal mobile numbers. So the deployed copies are a
build product, scrubbed, at their own paths under deploy/, and the local
pipeline is untouched -- rerunning it cannot put the numbers back into a
tracked file.

HOW THE APP GETS THEM. install() copies each group of bundle files to its
usual path when NONE of that group is there -- on Streamlit Cloud, a fresh
checkout. Locally the paths are full and it does nothing. Never overwrites.

THE INDEX LOSES ONE ROW AND NOTHING ELSE. Every kept vector is copied, not
re-embedded, and --build checks each is identical to the local one. What
that does to retrieval is measured, not assumed, on the 152 cached test
questions (data/faq/match_tests.csv). Measured 2026-11-02: the same text at
every rank for all 152, but in 75 a Dabi/Progoti twin -- byte-identical
body, its own manual's heading -- is cited from the other manual. Twins
score identically, and retrieve.search ranks with numpy's default argsort,
which does not keep ties in a fixed order: which twin comes first depends
on the array, and the array is one row shorter. Not a change in what is
found; a change in which copy is cited, in either direction (local 219
Progoti / 153 Dabi citations across those 75, bundle 215 / 157). Since
2026-11-24 (BUG-40) search sorts stably, so ties keep row order and both
cite the same twin; BUNDLE.json's figures are from before that. --check
fails if any question's retrieved TEXT differs.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import redact

BUNDLE = Path("deploy")
MANIFEST = BUNDLE / "BUNDLE.json"
# The app's default index (app.INDEX_DIR). Named here, not imported:
# importing app imports streamlit. tests/test_deploy.py checks they agree.
INDEX = "out/index_gemini_v2"
CHUNKS = ["data/processed/chunks_dabi_2025_final.jsonl",
          "data/processed/chunks_progoti_final.jsonl",
          "data/processed/chunks_livestock_grow_2026_final.jsonl"]
FAQ_VECTORS = "out/faq_match/faq_questions.gemini-embedding-001.npz"
# forbidden_store.HASHED, named here for the same reason as INDEX
FORBIDDEN = "out/forbidden.hashed.json"
# Installed together or not at all: an index whose meta and vectors came
# from two different builds would cite the wrong chunk for every score.
GROUPS = {"chunks": CHUNKS,
          "index": [f"{INDEX}/meta.jsonl", f"{INDEX}/dense.faiss",
                    f"{INDEX}/model.json"],
          "faq": [FAQ_VECTORS],
          "forbidden": [FORBIDDEN]}
TEXT_SUFFIXES = {".py", ".md", ".csv", ".json", ".jsonl", ".yaml", ".yml",
                 ".toml", ".txt", ".sh", ".html", ".example"}


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def files():
    return [p for g in GROUPS.values() for p in g]


# --------------------------------------------------------------- install
def install(root="."):
    """Copy each bundle group into place where it is not there already.
    -> [installed path]. Called by app.main(); a no-op on a machine that
    has built the corpus.

    ONE INSTALL AT A TIME, EACH FILE WHOLE. On a fresh container every
    session's first run calls this. It used to copy file by file into place,
    unlocked, and skip a group as soon as any one of its files existed: a
    second session starting mid-copy returned while dense.faiss and
    model.json were still missing, and that partial group was never
    completed (QA hunt 2026-11-24, BUG-14). Now it runs under
    shared_files.locked, every file is written atomically, and a group an
    interrupted install left partial -- every present file byte-identical to
    the bundle's -- is completed. A group holding any other file is a local
    build: still never overwritten, never mixed with the bundle."""
    import shared_files
    root = Path(root)
    done = []
    with shared_files.locked(root / "out" / "deploy_install"):
        for group in GROUPS.values():
            present = [p for p in group if (root / p).exists()]
            if len(present) == len(group):
                continue
            if not all((root / BUNDLE / p).exists() for p in group):
                continue
            if any(_sha(root / p) != _sha(root / BUNDLE / p) for p in present):
                continue
            for p in group:
                if (root / p).exists():
                    continue
                shared_files.atomic_write_bytes(
                    root / p, (root / BUNDLE / p).read_bytes())
                done.append(p)
    return done


# ----------------------------------------------------------------- build
def _scrub_jsonl(src, dst):
    """Copy a JSONL file line for line, dropping withheld chunks. Kept lines
    are copied as bytes, never re-serialised, each ended with LF: the
    repository stores text as LF (.gitattributes), so a CRLF file written
    on Windows would come out of a checkout with other bytes than the ones
    BUNDLE.json hashed. -> (kept, dropped ids)"""
    kept, dropped, out = [], [], []
    for line in Path(src).read_bytes().splitlines(keepends=True):
        if not line.strip():
            continue
        cid = json.loads(line)["chunk_id"]
        if redact.is_excluded(cid):
            dropped.append(cid)
        else:
            kept.append(cid)
            out.append(line.rstrip(b"\r\n") + b"\n")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(b"".join(out))
    return kept, dropped


def build_forbidden(root="."):
    """deploy/out/forbidden.hashed.json from out/forbidden.json, keyed with
    FORBIDDEN_FIGURES_KEY (.env) -- the key the deployed app must hold in
    st.secrets. HMAC is deterministic, so a rebuild of unchanged figures
    under the same key writes the same bytes. -> the hashed store"""
    import forbidden_store
    root = Path(root)
    raw = json.loads((root / forbidden_store.RAW).read_text(encoding="utf-8"))
    dst = root / BUNDLE / FORBIDDEN
    k = forbidden_store.secret()
    if not k:
        raise SystemExit("%s is not set: put it in .env (and the same value "
                         "in the app's Secrets) before building"
                         % forbidden_store.KEY_ENV)
    store = forbidden_store.hashed(raw, k)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(store, ensure_ascii=False, indent=1,
                              sort_keys=True) + "\n",
                   encoding="utf-8", newline="\n")
    return store


def _manifest_entry(p, source):
    return {"sha256": _sha(BUNDLE / p), "bytes": (BUNDLE / p).stat().st_size,
            "source_sha256": _sha(source)}


def build_forbidden_only():
    """--forbidden: rebuild the hashes and their BUNDLE.json entry, nothing
    else -- no index or chunk is copied again."""
    import forbidden_store
    build_forbidden()
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    m["files"][FORBIDDEN] = _manifest_entry(FORBIDDEN, forbidden_store.RAW)
    MANIFEST.write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8", newline="\n")
    return m["files"][FORBIDDEN]


def build():
    import faiss
    import numpy as np
    report = {"built": date.today().isoformat(), "files": {},
              "excluded": sorted(redact.EXCLUDED_CHUNKS)}
    for p in CHUNKS:
        kept, dropped = _scrub_jsonl(p, BUNDLE / p)
        report["files"][p] = {"rows": len(kept), "dropped": dropped}
    # the index: meta rows and vectors, the same rows dropped from both
    keep_ids, dropped = _scrub_jsonl(f"{INDEX}/meta.jsonl",
                                     BUNDLE / INDEX / "meta.jsonl")
    src = faiss.read_index(f"{INDEX}/dense.faiss")
    D = src.reconstruct_n(0, src.ntotal)
    ids = [json.loads(l)["chunk_id"] for l in
           Path(f"{INDEX}/meta.jsonl").read_text(encoding="utf-8").splitlines()
           if l.strip()]
    assert len(ids) == src.ntotal, "local index: meta and vectors disagree"
    rows = [i for i, c in enumerate(ids) if not redact.is_excluded(c)]
    K = np.ascontiguousarray(D[rows])
    ix = faiss.IndexFlatIP(src.d)
    ix.add(K)
    faiss.write_index(ix, str(BUNDLE / INDEX / "dense.faiss"))
    back = ix.reconstruct_n(0, ix.ntotal)
    assert np.array_equal(back, D[rows]), "a kept vector changed"
    shutil.copyfile(f"{INDEX}/model.json", BUNDLE / INDEX / "model.json")
    report["files"][f"{INDEX}/meta.jsonl"] = {"rows": len(keep_ids),
                                              "dropped": dropped}
    report["files"][f"{INDEX}/dense.faiss"] = {"rows": int(ix.ntotal),
                                               "vectors_identical": True}
    (BUNDLE / FAQ_VECTORS).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FAQ_VECTORS, BUNDLE / FAQ_VECTORS)
    import forbidden_store
    build_forbidden()
    for p in files():
        report["files"].setdefault(p, {})
        report["files"][p].update(_manifest_entry(
            p, forbidden_store.RAW if p == FORBIDDEN else p))
    report["retrieval"] = retrieval_effect()
    MANIFEST.write_text(json.dumps(report, ensure_ascii=False, indent=1)
                        + "\n", encoding="utf-8", newline="\n")
    return report


def retrieval_effect(k=5):
    """Top-k on the local index vs the bundle's, for the 152 test questions
    whose query vectors are cached (faqmatch). No embedding call: each
    search is given its vector. -> {"questions", "same_top_k", "differ"}"""
    import csv
    import io
    import faqmatch
    import retrieve
    tests = [r["query"] for r in csv.DictReader(
        io.open(faqmatch.TESTS, encoding="utf-8"))]
    try:
        V = faqmatch.encode(None, tests, "match_tests")
    except Exception as e:                       # noqa: BLE001 -- uncached
        return {"skipped": f"no cached query vectors ({type(e).__name__})"}
    a, b = retrieve.Index(Path(INDEX)), retrieve.Index(BUNDLE / INDEX)
    # a twin is its dup_group: same body, so the same text retrieved
    text = {m["chunk_id"]: m.get("dup_group") or m["chunk_id"]
            for m in a.meta}
    differ = []
    for q, v in zip(tests, V):
        ta = [h["chunk_id"] for h in a.search(q, k=k, qv=v)]
        tb = [h["chunk_id"] for h in b.search(q, k=k, qv=v)]
        if ta != tb:
            differ.append({"query": q, "local": ta, "bundle": tb,
                           "same_text": ([text[c] for c in ta]
                                         == [text[c] for c in tb])})
    return {"questions": len(tests), "k": k,
            "same_top_k": len(tests) - len(differ),
            "twin_cited_instead": sum(d["same_text"] for d in differ),
            "text_differs": sum(not d["same_text"] for d in differ),
            "differ": differ}


# ----------------------------------------------------------------- check
def _tracked():
    out = subprocess.run(["git", "ls-files"], capture_output=True,
                         text=True, check=True).stdout.splitlines()
    return [p for p in out if Path(p).suffix in TEXT_SUFFIXES
            and Path(p).exists()]


def problems(bundle=BUNDLE, spans=None, tracked=None):
    """Everything wrong with the bundle and the tracked files. -> [str]

    `spans` are the withheld number strings, read from the LOCAL corpus
    (redact.personal_spans); none are stored anywhere. Without a local
    corpus only the id checks run, and the result says so."""
    import faiss
    bad = []
    spans = redact.personal_spans() if spans is None else spans
    if not spans:
        bad.append("no local corpus: the withheld numbers could not be "
                   "searched for (the id checks still ran)")
    m = json.loads((bundle / "BUNDLE.json").read_text(encoding="utf-8"))
    for p in files():
        f = bundle / p
        if not f.exists():
            bad.append(f"{p}: missing from the bundle")
            continue
        if _sha(f) != m["files"][p]["sha256"]:
            bad.append(f"{p}: does not match BUNDLE.json")
        if f.suffix == ".jsonl":
            text = f.read_text(encoding="utf-8")
            for cid in redact.EXCLUDED_CHUNKS:
                if cid in text:
                    bad.append(f"{p}: holds {cid}")
            if any(s in text for s in spans):
                bad.append(f"{p}: holds a withheld number")
    if m.get("retrieval", {}).get("text_differs"):
        bad.append(f"retrieval: {m['retrieval']['text_differs']} test "
                   f"question(s) retrieve different text from the bundle")
    bad += forbidden_problems(bundle)
    meta = bundle / INDEX / "meta.jsonl"
    if meta.exists() and (bundle / INDEX / "dense.faiss").exists():
        n = sum(1 for l in meta.read_text(encoding="utf-8").splitlines()
                if l.strip())
        ix = faiss.read_index(str(bundle / INDEX / "dense.faiss"))
        if ix.ntotal != n:
            bad.append(f"index: {n} meta rows but {ix.ntotal} vectors")
    for p in (tracked if tracked is not None else _tracked()):
        text = Path(p).read_text(encoding="utf-8", errors="replace")
        if any(s in text for s in spans):
            bad.append(f"{p} (tracked): holds a withheld number")
    return bad


def forbidden_problems(bundle=BUNDLE, raw_path=None):
    """The bundle's forbidden-figure hashes: present, hashed (no raw figure
    in a tracked file), openable with FORBIDDEN_FIGURES_KEY, and -- where
    the local raw file exists -- built from it as it stands now. -> [str]"""
    import forbidden_store
    f = bundle / FORBIDDEN
    if not f.exists():
        return []           # reported as missing by problems()
    store = json.loads(f.read_text(encoding="utf-8"))
    if not forbidden_store.is_hashed(store):
        return [f"{FORBIDDEN}: holds raw figures, not hashes"]
    why = forbidden_store.problem(store)
    if why:
        return [f"{FORBIDDEN}: {why}"]
    raw_p = Path(raw_path or forbidden_store.RAW)
    if not raw_p.exists():
        return []
    raw = json.loads(raw_p.read_text(encoding="utf-8"))
    bad = []
    text = f.read_text(encoding="utf-8")
    plain = [x for k, v in raw.items() if not k.startswith("_") for x in v]
    plain += [x for v in (raw.get("_units") or {}).values() for x in v]
    if any(json.dumps(x, ensure_ascii=False) in text for x in plain):
        bad.append(f"{FORBIDDEN}: holds a raw figure")
    if forbidden_store.hashed(raw, forbidden_store.secret()) != store:
        bad.append(f"{FORBIDDEN}: stale -- {raw_p} changed since it was "
                   f"built; run deploy_data.py --forbidden")
    return bad


def canary_forbidden():
    """Convention 3 for forbidden_problems: the raw file copied into the
    bundle in place of the hashes, and a stale build, must both be caught."""
    import tempfile
    import forbidden_store
    if not Path(forbidden_store.RAW).exists():
        print("  canary deploy_forbidden    SKIPPED -- no local forbidden.json")
        return True
    tmp = Path(tempfile.mkdtemp())
    env = forbidden_store.KEY_ENV
    forbidden_store.secret()        # .env loaded BEFORE saving, or it is lost
    saved = os.environ.get(env)
    try:
        (tmp / FORBIDDEN).parent.mkdir(parents=True)
        shutil.copyfile(forbidden_store.RAW, tmp / FORBIDDEN)
        raw_caught = any("raw figures" in b for b in forbidden_problems(tmp))
        os.environ[env] = "canary key"
        stale = forbidden_store.hashed(
            json.loads(Path(forbidden_store.RAW).read_text(encoding="utf-8")),
            "canary key")
        clause = next(k for k in stale if not k.startswith("_"))
        stale[clause] = stale[clause][1:]
        (tmp / FORBIDDEN).write_text(json.dumps(stale), encoding="utf-8")
        stale_caught = any("stale" in b for b in forbidden_problems(tmp))
        os.environ[env] = "another key"
        key_caught = any("does not match" in b for b in forbidden_problems(tmp))
    finally:
        if saved is None:
            os.environ.pop(env, None)
        else:
            os.environ[env] = saved
        shutil.rmtree(tmp, ignore_errors=True)
    caught = raw_caught and stale_caught and key_caught
    print(f"  canary deploy_forbidden    raw copy: "
          f"{'CAUGHT' if raw_caught else 'MISSED'}, stale hashes: "
          f"{'CAUGHT' if stale_caught else 'MISSED'}, wrong key: "
          f"{'CAUGHT' if key_caught else 'MISSED'}")
    return caught


def canary():
    """Convention 3: the check must catch the withheld chunk if it is put
    back. Copies the bundle, appends the REAL chunk row from the local
    corpus, and expects problems() to name it. -> True if caught."""
    import tempfile
    if not canary_forbidden():
        return False
    src = Path(redact.PROCESSED) / "chunks_livestock_grow_2026_final.jsonl"
    if not src.exists():
        print("  canary deploy_scrub        SKIPPED -- no local corpus")
        return True
    row = next(l for l in src.read_text(encoding="utf-8").splitlines()
               if '"livestock_grow_2026_0032"' in l)
    tmp = Path(tempfile.mkdtemp())
    try:
        shutil.copytree(BUNDLE, tmp / "deploy")
        f = tmp / "deploy" / CHUNKS[2]
        f.write_text(f.read_text(encoding="utf-8") + row + "\n",
                     encoding="utf-8")
        found = problems(tmp / "deploy", tracked=[])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    caught = (any("holds livestock_grow_2026_0032" in b for b in found)
              and any("withheld number" in b for b in found))
    print(f"  canary deploy_scrub        the withheld chunk, put back: "
          f"{'CAUGHT' if caught else 'MISSED'}")
    return caught


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--forbidden", action="store_true",
                    help="rebuild only the forbidden-figure hashes")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    if args.forbidden and not args.build:
        e = build_forbidden_only()
        print(f"  {FORBIDDEN}: {e['bytes']:,} bytes")
        args.check = True
    if args.build:
        rep = build()
        for p, r in rep["files"].items():
            print(f"  {p}: {r.get('rows', '-')} rows, {r['bytes']:,} bytes"
                  + (f", dropped {r['dropped']}" if r.get("dropped") else ""))
        e = rep["retrieval"]
        print(f"  retrieval: {e}" if "skipped" in e else
              f"  retrieval, top-{e['k']} on {e['questions']} questions: "
              f"{e['same_top_k']} identical; {e['twin_cited_instead']} cite "
              f"an identical twin from the other manual; "
              f"{e['text_differs']} retrieve different text")
    if args.check or args.build:
        if not canary():
            return 1
        bad = problems()
        for b in bad:
            print("  PROBLEM", b)
        total = sum((BUNDLE / p).stat().st_size for p in files())
        print(f"bundle: {len(files())} files, {total / 1e6:.1f} MB; "
              f"{'clean' if not bad else f'{len(bad)} problem(s)'}")
        return 1 if bad else 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
