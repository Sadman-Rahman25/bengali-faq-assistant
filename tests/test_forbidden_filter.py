"""The forbidden-figure filter ships with the app, and nothing runs without it
(QA hunt 2026-11-24, BUG-03).

THE DEFECT. out/forbidden.json is gitignored and was not in the deploy
bundle, and every reader treated a missing file as {}. On Streamlit Cloud the
post-filter -- the guarantee that a clause figure the model must not quote
never reaches the page -- passed every answer and logged "filter_fired:
false", the same as a filter that had checked. gold_eval, run as its usage
line showed, scored G-209 quoting the §7.1 decoy as violation-free.

WHAT IS CHECKED
  - the bundle carries the figures as hashes (no raw figure), built from the
    current out/forbidden.json, and install() puts them in place on a fresh
    checkout;
  - hashed and raw stores judge answers identically;
  - the app refuses -- no embedder, no model -- when the data is missing or
    lacks a clause a gold question is armed with, and with only the hashed
    copy (the Cloud case) it still discards a forbidden figure;
  - gold_eval and generate --score refuse without the data.

CONVENTION 3. The canary is the defect: answer_violations with {} -- what a
missing file used to become -- passes the decoy that the real store catches.

Answers quoting a figure are built from the raw store's own "value unit"
pairs, never typed; tests that need the raw store say so and skip without it
(a fresh clone has only the hashes).

Runs standalone (python tests/test_forbidden_filter.py) or under pytest.
"""
import contextlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import deploy_data  # noqa: E402
import forbidden_store  # noqa: E402
import generate  # noqa: E402
import gold_eval  # noqa: E402


def setup_module(_module):
    os.chdir(ROOT)


def _raw():
    p = ROOT / forbidden_store.RAW
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _bundle_store():
    return json.loads((ROOT / deploy_data.BUNDLE / deploy_data.FORBIDDEN)
                      .read_text(encoding="utf-8"))


def _armed_gold():
    """The first gold question armed with forbidden figures, and its clause."""
    g = yaml.safe_load((ROOT / "gold/bootstrap.yaml").read_text(encoding="utf-8"))
    q = next(q for q in g["questions"] if q.get("forbidden_numbers_from_clause"))
    return q, q["forbidden_numbers_from_clause"][0]


def _decoy(raw, clause):
    """An answer quoting the clause's first figure, sliced from the store."""
    return raw["_units"][clause][0]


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


def test_bundle_carries_current_hashes_not_figures():
    store = _bundle_store()
    assert forbidden_store.is_hashed(store)
    assert deploy_data.FORBIDDEN in deploy_data.files()
    assert deploy_data.forbidden_problems() == []


def test_a_fresh_checkout_gets_the_hashes():
    tmp = Path(tempfile.mkdtemp())
    try:
        shutil.copytree(ROOT / deploy_data.BUNDLE, tmp / "deploy")
        done = deploy_data.install(tmp)
        assert deploy_data.FORBIDDEN in done
        store = forbidden_store.load(tmp)
        assert store is not None and forbidden_store.is_hashed(store)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_hashed_and_raw_judge_alike():
    raw = _raw()
    if raw is None:
        print("    (skipped: no local out/forbidden.json)")
        return
    h = _bundle_store()
    for clause, pairs in raw["_units"].items():
        for pair in pairs:
            for text in (pair, "x " + pair + " y", pair.split(" ")[0]):
                assert (gold_eval.forbidden_violations(clause, text, raw)
                        == gold_eval.forbidden_violations(clause, text, h)), \
                    (clause, text)


class _Ix:
    cfg = {"model": "none"}
    model = None

    def __init__(self, calls):
        self.calls = calls

    def query_vector(self, q):
        self.calls.append("embed")
        return None

    def search(self, q, k=10, qv=None, **kw):
        self.calls.append("search")
        return [{"chunk_id": "dabi_2025_0011", "manual_id": "dabi_2025",
                 "clause": "7.1", "fused_score": 0.99, "display_text": "x",
                 "heading_path": []}]


def _ask(question, raw_path, hashed_path, answer_text="(মডেলের উত্তর)"):
    """app.ask with the index, guard, budget and model stubbed and every
    output file in a temp dir. -> (result, calls)"""
    import app
    calls = []
    tmp = Path(tempfile.mkdtemp())

    def answer_one(row, floor, **kw):
        calls.append("model")
        return ({"id": row["question_id"], "answer": answer_text,
                 "citations": []}, {"floor_fired": False})
    try:
        with _set(app, index=lambda: _Ix(calls), OUT=tmp,
                  DEMO_META=tmp / "m.jsonl", DEMO_ANSWERS=tmp / "a.jsonl",
                  DEMO_RETRIEVED=tmp / "r.jsonl",
                  FORBIDDEN_NUMBERS=Path(raw_path)), \
                _set(forbidden_store, HASHED=Path(hashed_path)), \
                _set(generate, answer_one=answer_one,
                     check_corpus_guard=lambda *a, **k: "stub",
                     tpd_preflight=lambda *a, **k: (True, "ok")):
            return app.ask(question), calls
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_the_app_refuses_without_the_data():
    q, _clause = _armed_gold()
    tmp = Path(tempfile.mkdtemp())
    try:
        res, calls = _ask(q["question_bn"], tmp / "no.json", tmp / "no2.json")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    assert res.get("unprotected") and res.get("error"), res
    assert calls == [], "the embedder or model was called: %s" % calls


def test_the_app_refuses_when_an_armed_clause_is_missing():
    q, clause = _armed_gold()
    store = _bundle_store()
    del store[clause]
    tmp = Path(tempfile.mkdtemp())
    try:
        (tmp / "h.json").write_text(json.dumps(store), encoding="utf-8")
        res, calls = _ask(q["question_bn"], tmp / "no.json", tmp / "h.json")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    assert res.get("unprotected") and clause in res["error"], res
    assert calls == []


def test_with_only_the_hashes_a_forbidden_figure_is_still_discarded():
    raw = _raw()
    if raw is None:
        print("    (skipped: no local out/forbidden.json to build a decoy)")
        return
    q, clause = _armed_gold()
    tmp = Path(tempfile.mkdtemp())
    try:
        res, calls = _ask(q["question_bn"], tmp / "no.json",
                          ROOT / deploy_data.BUNDLE / deploy_data.FORBIDDEN,
                          answer_text=_decoy(raw, clause))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    assert "model" in calls
    assert res["meta"].get("filter_fired") is True, res["meta"]
    assert res["answer"]["answer"] == generate.FILTERED_TEXT


def test_gold_eval_and_score_refuse_without_the_data():
    q, _clause = _armed_gold()
    tmp = Path(tempfile.mkdtemp())
    try:
        ans = tmp / "a.jsonl"
        ans.write_text(json.dumps({"id": q["id"], "answer": "x",
                                   "citations": []}) + "\n", encoding="utf-8")
        argv = ["gold_eval.py", "--answers", str(ans), "--out",
                str(tmp / "r.json"), "--forbidden-numbers",
                str(tmp / "missing.json")]
        with _set(sys, argv=argv):
            assert gold_eval.main() == 2
        code, rows = generate.score("gold/bootstrap.yaml", str(ans),
                                    str(tmp / "missing.json"), None)
        assert code == 2 and rows == []
        assert not (tmp / "r.json").exists()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def canary():
    raw = _raw()
    if raw is None:
        print("  canary empty_store_passes_decoy  SKIPPED -- no local "
              "out/forbidden.json")
        return True
    q, clause = _armed_gold()
    decoy = _decoy(raw, clause)
    empty = gold_eval.answer_violations(q, decoy, {})
    real = gold_eval.answer_violations(q, decoy, raw)
    hit = not empty and bool(real)
    print("  canary empty_store_passes_decoy  {}=%s real=%s  [%s]"
          % (empty, real, "DETECTED" if hit else "MISSED"))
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
