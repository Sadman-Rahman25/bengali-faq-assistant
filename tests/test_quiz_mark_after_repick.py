"""--mark-reviewed never stamps a version nobody read (QA hunt 2026-11-24,
BUG-27).

THE DEFECT. quiz_recheck.main swapped step 2's re-picked distractors into
the questions BEFORE fingerprinting the --mark-reviewed ids, so a question
whose options the same run changed shipped as "reviewed" with a distractor
no person had seen.

WHAT IS CHECKED, on a temp copy of the bank: Q-020 gets an implausible
figure distractor (the version the reviewer reads) and loses its earlier
review; `--write --mark-reviewed Q-020,Q-022` re-picks Q-020, leaves it
unmarked and says so, and still marks Q-022. quiz_recheck blocks sockets
and model imports itself.

CONVENTION 3. The canary stamps the re-picked Q-020 the old way and must
see it ship as reviewed.
"""
import contextlib
import io
import shutil
import socket
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import quiz_recheck as qr  # noqa: E402

IMPLAUSIBLE = "৯৯৯ টাকা"     # 999 taka
_RUN = {}


def _run():
    if _RUN:
        return _RUN
    tmp = Path(tempfile.mkdtemp(prefix="quiz_mark_"))
    real = qr.BANK, qr.UNREAD
    # main() goes offline for the whole PROCESS (an import blocker on
    # sys.meta_path, socket patched) -- right for the CLI, a leak into every
    # later test here. Undone in the finally.
    hooks = sys.meta_path[:]
    sock = {n: getattr(socket, n) for n in ("create_connection", "getaddrinfo")}
    conn = (socket.socket.connect, socket.socket.connect_ex)
    try:
        doc = yaml.safe_load((ROOT / "quiz/bank_validated.yaml")
                             .read_text(encoding="utf-8"))
        q = next(x for x in doc["questions"] if x["id"] == "Q-020")
        doc["meta"]["review_state"]["reviewed"].pop("Q-020", None)
        slot = next(i for i, o in enumerate(q["options"]) if o != q["correct"])
        q["options"][slot] = IMPLAUSIBLE
        bank = tmp / "bank_validated.yaml"
        bank.write_text(yaml.safe_dump(doc, allow_unicode=True,
                                       sort_keys=False), encoding="utf-8")
        qr.BANK, qr.UNREAD = bank, tmp / "quiz_unread.csv"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = qr.main(["--write", "--mark-reviewed", "Q-020,Q-022",
                          "--by", "Pilot review", "--date", "2026-11-24"])
        after = yaml.safe_load(bank.read_text(encoding="utf-8"))
        _RUN.update(rc=rc, out=out.getvalue(), after=after,
                    shown=list(q["options"]))
    finally:
        qr.BANK, qr.UNREAD = real
        sys.meta_path[:] = hooks
        for n, f in sock.items():
            setattr(socket, n, f)
        socket.socket.connect, socket.socket.connect_ex = conn
        shutil.rmtree(tmp, ignore_errors=True)
    return _RUN


def test_main_leaves_the_process_as_it_found_it():
    _run()
    assert not any(type(h).__name__ == "_NoModels" for h in sys.meta_path)
    assert socket.getaddrinfo is not qr._no_network


def _q(doc, qid):
    return next(x for x in doc["questions"] if x["id"] == qid)


def test_a_question_this_run_changed_is_not_marked():
    r = _run()
    assert r["rc"] == 0, r["out"][-800:]
    a = _q(r["after"], "Q-020")
    assert a["options"] != r["shown"]          # the run did re-pick it
    state = r["after"]["meta"]["review_state"]
    assert "Q-020" not in state["reviewed"]
    assert qr.review_status(a, state, qr.chunk_hashes()) != "reviewed"
    assert "NOT MARKED -- Q-020" in r["out"]


def test_the_other_ids_are_still_marked():
    state = _run()["after"]["meta"]["review_state"]
    assert state["reviewed"]["Q-022"]["date"] == "2026-11-24"


def canary():
    r = _run()
    a = _q(r["after"], "Q-020")
    hashes = qr.chunk_hashes()
    old = {"reviewed": {"Q-020": {"fingerprint": qr.fingerprint(a, hashes)}},
           "checked": {}}
    hit = qr.review_status(a, old, hashes) == "reviewed"
    print("  canary mark_after_repick  old stamp ships the re-pick as "
          "reviewed: %s  [%s]" % (hit, "DETECTED" if hit else "MISSED"))
    return hit


def test_canary_fires():
    assert canary()


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("  PASS", name)
            except AssertionError as e:
                fails += 1
                print("  FAIL", name, "--", e)
    sys.exit(1 if fails else 0)
