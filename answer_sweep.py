"""answer_sweep.py -- real questions through the live answer path, every
answer checked (2026-11-29).

    python answer_sweep.py run [--only L-01 Q-042] [--variants bn en]
    python answer_sweep.py check          # the table of problems
    python answer_sweep.py fixture        # the gate's saved answers

THE QUESTIONS: data/eval/sweep_questions.csv -- every match_tests.csv
question, the fourteen listed on 2026-11-29, and one question on each quiz
item's topic -- each in Bangla, Banglish and English. Bangla and Banglish
are asked with the interface in Bangla, English with it in English.

THE LIVE PATH, AT REAL COST: app.ask() as the page calls it -- the reviewed
FAQ first, then retrieval, the model, the post-filter and the clean-up. One
Gemini embedding per question (1,000 a day on the free tier) and, when no
reviewed answer matches, one Groq call (~4,200 tokens of 200,000 a day).
So `run` stops calling the model at --reserve of the day's token budget and
stops embedding at --embed-left items, leaving the rest of the day for the
people using the app; what it skips it does not save, and the next run
picks it up. Never run it under the test keys: it needs the real ones.

Answers go to design/answer_sweep.jsonl, outside git: they hold manual text.
"""
import argparse
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
QUESTIONS = ROOT / "data/eval/sweep_questions.csv"
SAVED = ROOT / "design/answer_sweep.jsonl"
REPORT = ROOT / "design/answer_sweep_report.json"
FIXTURE = ROOT / "tests/fixtures/answer_sweep_sample.jsonl"
VARIANTS = ("bn", "banglish", "en")
# the model budget goes first to: X-01/X-02 (the regular-savings answer,
# before and after), the listed fourteen, the quiz, then match_tests
ORDER = ("extra", "listed", "quiz", "match_tests")
# Groq's free tier also counts 8,000 tokens a MINUTE; one answer is ~3,500
PACE_S = 30


class Reserve(Exception):
    pass


def questions(only=None):
    rows = list(csv.DictReader(QUESTIONS.open(encoding="utf-8")))
    rows.sort(key=lambda r: ORDER.index(r["source"].split(":")[0]))
    return [r for r in rows if not only or r["id"] in only]


def saved():
    """{(id, variant): latest record}"""
    out = {}
    if SAVED.exists():
        for ln in SAVED.open(encoding="utf-8"):
            if ln.strip():
                r = json.loads(ln)
                out[(r["id"], r["variant"])] = r
    return out


def _embed_used():
    import generate
    day = generate.ledger_read().get(generate._today(), {})
    return (day.get("gemini-embed") or {}).get("items", 0)


def _chunks(ids):
    """The chunks by id, in the shape retrieve.search returns."""
    import app
    import ui_parts
    t, rows = ui_parts.chunk_texts(), app.manifest()[0]
    return [{"chunk_id": c, "heading_path": t[c][0], "display_text": t[c][1],
             "manual_id": (rows.get(c) or {}).get("manual_id"),
             "clause": (rows.get(c) or {}).get("clause") or ""}
            for c in ids if c in t]


def _texts(ids):
    """The context text of these chunks, as the clean-up read it."""
    import generate
    return generate.context_text(_chunks(ids))


def _recleaned(rec):
    """A generated answer as the page shows it NOW, with today's code and
    the saved model text. No call is made."""
    import app
    import generate
    chunks = _chunks(rec["retrieved"])
    if rec["kind"] == "floor":           # below the floor: never a call
        top = rec.get("top_fused") or 0.0
        ans, _m = generate.answer_one(
            {"question_id": rec["id"], "question_bn": rec["question"],
             "answer_lang": rec["lang"],
             "chunks": [dict(c, fused_score=top) for c in chunks]}, app.FLOOR)
        return app.display_answer(ans["answer"], chunks, rec["lang"])
    # the answer the page got -- after the registry's rules and the
    # programme line, which may replace the model's text outright -- with
    # today's clean-up, and its status note out, as the page draws it
    import ui_parts
    final = _final_answer(rec["demo_id"])
    out, _m = generate.clean_answer(final, rec["citations"], chunks,
                                    rec["question"], rec["lang"])
    note = ui_parts.status_note(rec["question"], out)
    return app.display_answer(ui_parts.without_note(out, note), chunks,
                              rec["lang"])


def _final_answer(demo_id):
    for ln in (ROOT / "out/demo_answers.jsonl").open(encoding="utf-8"):
        r = json.loads(ln)
        if r["id"] == demo_id:
            return r["answer"]
    raise KeyError(demo_id)


def record(row, variant, ui, q, result):
    """What the page shows for one question, in the form check() reads."""
    import app
    import ui_parts
    rec = {"id": row["id"], "source": row["source"], "expect": row["expect"],
           "variant": variant, "ui_lang": ui, "question": q,
           "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "demo_id": result.get("id")}
    meta = result.get("meta") or {}
    chunks = result.get("chunks") or []
    rec["retrieved"] = [c["chunk_id"] for c in chunks]
    rec["top_fused"] = chunks[0]["fused_score"] if chunks else None
    if result.get("faq"):
        v = result["faq"]["view"]
        rec.update(kind="faq", faq_id=v["id"], lang=v["lang_used"],
                   shown=v["answer"], shown_ids=ui_parts.cited_chunk_ids(result))
        return rec
    if result.get("error") or result.get("limit") or result.get("infra") \
            or result.get("unprotected"):
        rec.update(kind="error", error=str(result.get("error")
                                           or result.get("infra"))[:300])
        return rec
    answer = result["answer"]
    lang = meta.get("answer_lang") or app.faqmatch.answer_lang(q, ui)
    note = ui_parts.status_note(q, answer["answer"])
    shown = app.display_answer(ui_parts.without_note(answer["answer"], note),
                               chunks, lang)
    raw = meta.get("raw_answer")
    rec.update(
        kind=("model" if meta.get("model") else
              "floor" if meta.get("floor_fired") else "registry"),
        lang=lang, shown=shown, note=note or "",
        raw_shown=(app.display_answer(raw, chunks, "bn") if raw else shown),
        citations=answer.get("citations") or [],
        shown_ids=ui_parts.cited_chunk_ids(result),
        meta={k: meta.get(k) for k in (
            "model", "finish_reason", "output_tokens", "prompt_tokens",
            "max_tokens", "floor_fired", "filter_fired", "clean_changes",
            "answer_lang")})
    return rec


def run(args):
    import app
    import generate
    todo = [(r, v) for r in questions(args.only) for v in args.variants
            if (r["id"], v) not in saved()
            or saved()[(r["id"], v)]["kind"] == "error"]
    limit = generate.TPD_LIMIT[app.PROVIDER]
    real_answer_one = generate.answer_one

    def answer_one(row, floor, **kw):
        used = generate.ledger_used(app.PROVIDER, app.MODEL)
        chunks = row.get("chunks") or []
        if chunks and chunks[0]["fused_score"] >= floor \
                and used >= args.reserve * limit:
            raise Reserve(f"{used:,} of {limit:,} tokens used today")
        return real_answer_one(row, floor, **kw)
    generate.answer_one = answer_one
    # wait out a per-minute refusal instead of saving it as an error (the
    # page gives up after 10s: an officer is waiting; the sweep is not)
    app.RATE_LIMIT_WAIT_S = 90
    SAVED.parent.mkdir(parents=True, exist_ok=True)
    done = skipped = 0
    for row, variant in todo:
        if _embed_used() >= 1000 - args.embed_left:
            print(f"stopped: {_embed_used()} embeddings used today")
            break
        ui = "en" if variant == "en" else "bn"
        q = row[variant]
        app.current_lang = lambda ui=ui: ui
        try:
            result = app.ask(q)
        except Reserve as exc:
            skipped += 1
            print(f"  skip {row['id']} {variant}: model reserve ({exc})")
            continue
        rec = record(row, variant, ui, q, result)
        with SAVED.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        done += 1
        print(f"  {row['id']} {variant:<8} {rec['kind']:<8} "
              f"{(rec.get('shown') or rec.get('error') or '')[:70]!r}",
              flush=True)
        if rec["kind"] == "model":
            time.sleep(PACE_S)
    print(f"{done} saved, {skipped} left for another day; "
          f"{generate.ledger_used(app.PROVIDER, app.MODEL):,} tokens and "
          f"{_embed_used()} embeddings used today")


def _history():
    """The live app's own answers before this sweep -- the old prompt, no
    clean-up -- with the clauses they cite. -> [record]"""
    import app
    import faqmatch
    import ui_parts
    mine = {r.get("demo_id") for r in saved().values()}
    metas = {}
    for ln in (ROOT / "out/demo_meta.jsonl").open(encoding="utf-8"):
        m = json.loads(ln)
        metas[m["id"]] = m
    out = []
    for ln in (ROOT / "out/demo_answers.jsonl").open(encoding="utf-8"):
        a = json.loads(ln)
        m = metas.get(a["id"]) or {}
        if a["id"] in mine or not m.get("model") or m.get("raw_answer") \
                or m.get("clean_changes") is not None:
            continue
        q = m.get("question_bn") or ""
        ids = list(dict.fromkeys(c for cite in a.get("citations") or []
                                 for c in ui_parts._clause_chunks(cite)))
        lang = faqmatch.answer_lang(q, "bn")
        out.append({"id": a["id"], "variant": "history", "kind": "model",
                    "demo_id": a["id"], "citations": a.get("citations") or [],
                    "question": q, "lang": lang, "ui_lang": None,
                    "shown": app.display_answer(a["answer"], [], "bn"),
                    "shown_ids": ids, "retrieved": ids,
                    "meta": {k: m.get(k) for k in ("model", "finish_reason",
                                                   "output_tokens",
                                                   "max_tokens")}})
    return out


def _relevant(rec):
    """A relevant clause was found: the question has a reviewed answer, or
    the quiz item's own clause was retrieved, or retrieval scored high."""
    if rec.get("expect") and rec["expect"] != "none":
        return True
    if rec.get("source") == "quiz":
        import yaml
        bank = {q["id"]: q for q in yaml.safe_load(
            (ROOT / "quiz/bank_validated.yaml").read_text(
                encoding="utf-8"))["questions"]}
        return bank.get(rec["id"], {}).get("chunk_id") in rec["retrieved"]
    return (rec.get("top_fused") or 0) >= 0.62


def audit(rec, text):
    import answer_audit
    own = rec["kind"] == "faq"
    return answer_audit.problems(
        text, rec["lang"], ui_lang=rec.get("ui_lang"),
        clauses=_texts(rec.get("retrieved") or []),
        shown=None if rec["kind"] in ("floor", "registry", "faq")
        else _texts(rec.get("shown_ids") or []),
        own=own, meta=rec.get("meta") if rec["kind"] == "model" else None,
        relevant=_relevant(rec) if rec["kind"] in ("model", "floor") else None)


def check(args):
    """The problems in every saved answer, by check: the live app's answers
    before this work (old prompt, no clean-up), today's model answers as the
    model gave them and as the page shows them now, and the reviewed FAQ
    answers the sweep reached (one count per answer and language; they
    change only with the reviewer's OK)."""
    import answer_audit
    recs = [r for r in saved().values() if r["kind"] != "error"]
    errors = [r for r in saved().values() if r["kind"] == "error"]
    hist = _history()
    cols = {k: {} for k in ("history", "before", "after", "faq")}
    detail = []

    def count(col, rid, kind, problems):
        for c, d in problems:
            cols[col][c] = cols[col].get(c, 0) + 1
            if col in ("history", "after", "faq"):
                detail.append((kind, rid, c, d))
    for r in hist:
        count("history", r["id"], "history", audit(r, r["shown"]))
    faq_seen = set()
    for r in recs:
        rid = f'{r["id"]}/{r["variant"]}'
        if r["kind"] == "faq":
            key = (r["faq_id"], r["lang"])
            if key not in faq_seen:
                faq_seen.add(key)
                count("faq", f'{r["faq_id"]}/{r["lang"]} ({rid})', "faq",
                      audit(r, r["shown"]))
            continue
        count("before", rid, r["kind"], audit(r, r.get("raw_shown")
                                              or r["shown"]))
        count("after", rid, r["kind"], audit(r, _recleaned(r)))
    kinds = {}
    for r in recs:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    gen = sum(1 for r in recs if r["kind"] != "faq")
    print(f"saved answers: {len(recs)} {kinds}; errors {len(errors)}; "
          f"the live app's earlier answers: {len(hist)}; reviewed FAQ "
          f"answers reached: {len(faq_seen)}")
    print(f"{'check':<22}{'earlier':>8}{'raw':>6}{'shown':>7}{'FAQ':>6}")
    print(f"{'(answers)':<22}{len(hist):>8}{gen:>6}{gen:>7}"
          f"{len(faq_seen):>6}")
    for c in answer_audit.CHECKS:
        print(f"{c:<22}" + "".join(f"{cols[k].get(c, 0):>{w}}" for k, w in (
            ("history", 8), ("before", 6), ("after", 7), ("faq", 6))))
    REPORT.write_text(json.dumps({"counts": cols, "kinds": kinds,
                                  "n": len(recs), "history": len(hist),
                                  "detail": detail}, ensure_ascii=False,
                                 indent=1), encoding="utf-8")
    print(f"detail: {REPORT}")


def own_items():
    """Our own text, every piece the page can show: (source, id, lang,
    text, cited clauses or None). Reviewed text is listed, never changed."""
    import faq
    import registry
    import ui_parts
    import ui_strings
    import yaml
    out = []
    for key, v in ui_strings.STRINGS.items():
        out += [("ui", key, lg, v[lg], None) for lg in ("bn", "en")
                if isinstance(v.get(lg), str) and v[lg].strip()]
    for r in faq.load():
        ids = [c for cite in faq.cite_list(r)
               for c in ui_parts._clause_chunks(cite)[:1]]
        for f, lg in (("question_bn", "bn"), ("answer_bn", "bn"),
                      ("question_en", "en"), ("answer_en", "en")):
            if (r.get(f) or "").strip():
                out.append(("faq", f'{r["id"]}/{f}', lg, r[f],
                            ids if f.startswith("answer") else None))
    bank = yaml.safe_load((ROOT / "quiz/bank_validated.yaml").read_text(
        encoding="utf-8"))["questions"]
    for q in bank:
        for f, lg in (("question_bn", "bn"), ("explanation", "bn"),
                      ("question_en", "en"), ("explanation_en", "en")):
            if (q.get(f) or "").strip():
                out.append(("quiz", f'{q["id"]}/{f}', lg, q[f], None))
        for f, lg in (("options", "bn"), ("options_en", "en")):
            for i, o in enumerate(q.get(f) or []):
                out.append(("quiz", f'{q["id"]}/{f}[{i}]', lg, str(o), None))
    for p in registry.load().products:
        for f, lg in (("status_line_bn", "bn"), ("status_line_en", "en"),
                      ("status_note_bn", "bn"), ("status_note_en", "en")):
            if (p.get(f) or "").strip():
                src = "sadhin_note" if f.startswith("status_note") else "status"
                out.append((src, f'{p["product_id"]}/{f}', lg, p[f], None))
    return out


# UI strings that show the OTHER language on purpose: the language switch,
# "read in English", and the typed examples in every language officers ask
OTHER_LANG = {"lang_en", "lang_bn", "faq_other_lang", "talk_ex_english",
              "talk_ex_banglish", "talk_ex_bangla", "input_placeholder"}


def own(args):
    """The checks on our own text. -> prints every problem with its item"""
    import answer_audit
    n, found = 0, []
    for src, iid, lg, text, ids in own_items():
        n += 1
        for c, d in answer_audit.problems(
                text, lg, own=True,
                shown=_texts(ids) if ids else None):
            if src == "ui" and c == "mixed_language" and iid in OTHER_LANG:
                continue
            found.append((src, iid, c, d, text))
    by = {}
    for f in found:
        by.setdefault((f[0], f[2]), []).append(f)
    print(f"{n} pieces of our own text checked; {len(found)} problems")
    for (src, c), fs in sorted(by.items()):
        print(f"== {src} / {c}: {len(fs)}")
        for _s, iid, _c, d, text in fs:
            print(f"   {iid}: {d}   | {text[:90]!r}")
    out = ROOT / "design/own_text_problems.json"
    out.write_text(json.dumps(found, ensure_ascii=False, indent=1),
                   encoding="utf-8")


def clause_stub(text):
    """What the checks read from clauses, without the clauses: the লক্ষ/লাখ
    word, the Latin words, every figure as a plain number. The manuals stay
    out of git (.gitignore); this is enough for clean() and problems()."""
    import re
    import answer_clean as ac
    word = ac.lakh_word(text)
    latin = sorted(set(w.lower() for w in re.findall(r"[A-Za-z]+", text)))
    nums = sorted(ac.values(text))
    return (f"{word} | " + " ".join(latin) + " | "
            + " ; ".join(str(int(v)) if v == int(v)
                         else ("%.6f" % v).rstrip("0") for v in nums))


def fixture(args):
    """The model's answers as given (raw), with what the checks need from
    the clauses (clause_stub), and the problems each still has after the
    clean-up -- for tests/test_answer_audit.py, which re-runs both without
    calling anything. Today's answers, and the live app's earlier ones
    (old prompt): those carry the ₹, arrows and decimal lakh the clean-up
    must remove, so the gate can fail."""
    import answer_audit
    import answer_clean as ac
    keep = []
    for r in list(saved().values()) + _history():
        if r["kind"] != "model":
            continue
        raw = _raw_answer(r["demo_id"])
        if raw is None:
            continue
        clauses = clause_stub(_texts(r["retrieved"]))
        shown = clause_stub(_texts(r["shown_ids"])) if r["shown_ids"] else ""
        cite = (r["citations"] or [""])[0]
        out = ac.clean(raw, r["lang"], clauses, cite)[0]
        rec = {"id": f'{r["id"]}/{r["variant"]}', "lang": r["lang"],
               "ui_lang": r["ui_lang"], "question": r["question"],
               "raw": raw, "cite": cite,
               "clauses": clauses, "shown": shown,
               "meta": r["meta"], "relevant": _relevant(r)}
        rec["known"] = sorted({c for c, _d in answer_audit.problems(
            out, r["lang"], ui_lang=r["ui_lang"], clauses=clauses,
            shown=shown, meta=r["meta"], relevant=rec["relevant"])})
        keep.append(rec)
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    with FIXTURE.open("w", encoding="utf-8", newline="\n") as fh:
        for k in keep:
            fh.write(json.dumps(k, ensure_ascii=False) + "\n")
    print(f"{len(keep)} answers -> {FIXTURE}")


def _raw_answer(demo_id):
    """The model's text before the clean-up, from the demo log's meta row
    (raw_answer), or the answer itself when the clean-up changed nothing."""
    for path, field in (("out/demo_meta.jsonl", "raw_answer"),
                        ("out/demo_answers.jsonl", "answer")):
        for ln in (ROOT / path).open(encoding="utf-8"):
            r = json.loads(ln)
            if r["id"] == demo_id and r.get(field):
                return r[field]
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("run", "check", "own", "fixture"))
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--variants", nargs="*", default=list(VARIANTS),
                    choices=VARIANTS)
    ap.add_argument("--reserve", type=float, default=0.8,
                    help="stop calling the model at this share of the day's "
                         "token budget (default 0.8)")
    ap.add_argument("--embed-left", type=int, default=150,
                    help="embeddings to leave for the day (default 150)")
    args = ap.parse_args(argv)
    import os
    os.chdir(ROOT)
    {"run": run, "check": check, "own": own, "fixture": fixture}[args.cmd](args)
    return 0


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
