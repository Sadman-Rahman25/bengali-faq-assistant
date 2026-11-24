"""The offline tools score the app's index, and never a stale one (QA hunt
2026-11-24, BUG-23).

THE DEFECT. retrieve.INDEX_DIR defaulted to out/index -- the LaBSE index the
app stopped serving -- and retrieve.Index loaded whatever it was given. That
index no longer matched the corpus (16 chunks missing, 10 dead rows, 53
changed texts), out/index_bge_m3 loaded despite its STALE.txt, and
retrieval_eval checked out/index for existence and then loaded whatever
BFA_INDEX_DIR named. Evaluation runs could score an index nobody serves.

WHAT IS CHECKED
  - retrieve's default is the app's index, and that index describes the
    current corpus;
  - Index() refuses an index marked STALE.txt, and one whose vectors and
    meta rows disagree;
  - retrieval_eval refuses to score an index that does not describe the
    corpus (before any embedding).

CONVENTION 3. The canary changes one chunk's text in a copy of the live
index's meta and requires corpus_problems() to name it.

Fixture indexes are built in temp dirs; nothing is embedded or called.

Runs standalone (python tests/test_index_freshness.py) or under pytest.
"""
import contextlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import embed  # noqa: E402
import retrieve  # noqa: E402


def setup_module(_module):
    os.chdir(ROOT)


@contextlib.contextmanager
def _set(obj, **values):
    saved = {k: getattr(obj, k) for k in values}
    for k, v in values.items():
        setattr(obj, k, v)
    try:
        yield
    finally:
        for k, v in saved.items():
            setattr(obj, k, v)


def _fixture(n_vectors, n_rows, stale=False):
    import faiss
    import numpy as np
    d = Path(tempfile.mkdtemp())
    (d / "model.json").write_text(json.dumps(
        {"model": "gemini-embedding-001", "normaliser": "x"}), encoding="utf-8")
    (d / "meta.jsonl").write_text("".join(
        json.dumps({"chunk_id": "fx_%d" % i, "manual_id": "fx",
                    "index_text": "t", "display_text": "t",
                    "heading_path": []}) + "\n"
        for i in range(n_rows)), encoding="utf-8")
    ix = faiss.IndexFlatIP(4)
    ix.add(np.eye(n_vectors, 4, dtype="float32"))
    faiss.write_index(ix, str(d / "dense.faiss"))
    if stale:
        (d / "STALE.txt").write_text("STALE -- test fixture\n", encoding="utf-8")
    return d


def test_the_default_is_the_apps_index():
    if os.environ.get("BFA_INDEX_DIR"):
        print("    (skipped: BFA_INDEX_DIR is set)")
        return
    import app
    assert Path(retrieve.INDEX_DIR).as_posix() == Path(app.INDEX_DIR).as_posix()


def test_the_apps_index_describes_the_corpus():
    d = Path(retrieve.INDEX_DIR)
    meta = [json.loads(l) for l in (d / "meta.jsonl").read_text(
        encoding="utf-8").splitlines() if l.strip()]
    assert retrieve.corpus_problems(meta, embed.load_corpus()) == []


def _refused(d):
    try:
        retrieve.Index(d)
        return None
    except retrieve.IndexStale as e:
        return str(e)


def test_an_index_marked_stale_is_refused():
    d = _fixture(3, 3, stale=True)
    try:
        assert _refused(d) and "stale" in _refused(d)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_vectors_and_rows_that_disagree_are_refused():
    d = _fixture(3, 2)
    try:
        assert _refused(d) and "3 vectors but 2" in _refused(d)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_retrieval_eval_refuses_an_index_that_does_not_match():
    import retrieval_eval
    d = _fixture(3, 3)
    try:
        with _set(retrieve, INDEX_DIR=d), \
                _set(sys, argv=["retrieval_eval.py", "--out",
                                str(d / "r.json")]), \
                contextlib.redirect_stdout(open(os.devnull, "w",
                                                encoding="utf-8")):
            code = retrieval_eval.main()
        assert code == 2 and not (d / "r.json").exists()
    finally:
        shutil.rmtree(d, ignore_errors=True)


def canary():
    d = Path(retrieve.INDEX_DIR)
    meta = [json.loads(l) for l in (d / "meta.jsonl").read_text(
        encoding="utf-8").splitlines() if l.strip()]
    meta[0] = dict(meta[0], display_text=meta[0]["display_text"] + " x")
    bad = retrieve.corpus_problems(meta, embed.load_corpus())
    hit = any(meta[0]["chunk_id"] in b and "changed" in b for b in bad)
    print("  canary changed_text  %s  [%s]"
          % (bad, "DETECTED" if hit else "MISSED"))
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
