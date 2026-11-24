"""generate._groq_complete, driven through the real groq SDK -- offline.

The SDK's HTTP client is given an httpx.MockTransport, so every request is
answered in this process: no key is used, no byte leaves the machine. The
token ledger is replaced so nothing is written to out/.

WHY THROUGH THE SDK. tests/test_answer_guards.py stubs complete() and so
never runs the backend's own exception handling -- which is where BUG-07
lived (QA hunt 2026-11-24): gpt-oss spends all 1,024 output tokens on
reasoning and returns no text, _groq_complete raises ReplyTruncated, and its
own `except Exception` swallowed that into "every model failed". The retry
at LENGTH_RETRY_TOKENS never ran; the officer got an error card, and the
billed tokens never reached the ledger.

CONVENTION 3. The canary proves the mock really truncates at the cap -- a
single complete() at 1,024 must raise ReplyTruncated -- so the retry tests
cannot pass on a path where nothing was ever cut off.

Runs standalone (python tests/test_groq_backend.py) or under pytest.
"""
import contextlib
import json
import sys
from pathlib import Path

import httpx
from groq import Groq

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import generate as G  # noqa: E402

GOOD = "The answer.\nCITATIONS: progoti §2.1.2"
PIN = "openai/gpt-oss-120b"


def _completion(model, content, ct, finish="stop"):
    return {"id": "x", "object": "chat.completion", "created": 0,
            "model": model,
            "choices": [{"index": 0, "finish_reason": finish,
                         "message": {"role": "assistant", "content": content}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": ct,
                      "total_tokens": 100 + ct}}


def reasoning_eats_1024(request):
    """At max_tokens <= 1024 the reply is empty with every token spent, as
    gpt-oss returns it; above that, a real answer."""
    body = json.loads(request.content)
    if body["max_tokens"] <= 1024:
        return httpx.Response(200, json=_completion(
            body["model"], "", body["max_tokens"]))
    return httpx.Response(200, json=_completion(body["model"], GOOD, 60))


@contextlib.contextmanager
def offline_groq(handler, pin=PIN):
    """generate configured for groq with a client over `handler`; the ledger
    collected in a list. Restores generate's state on exit. -> (seen, ledger)"""
    seen, ledger = [], []

    def recording(request):
        body = json.loads(request.content)
        seen.append((body["model"], body["max_tokens"]))
        return handler(request)
    client = Groq(api_key="test-not-a-key", max_retries=0,
                  http_client=httpx.Client(
                      transport=httpx.MockTransport(recording)))
    saved_state = dict(G._STATE)
    saved_cache = dict(G._STATE["cache"])
    saved_ledger, saved_key = G.ledger_add, G.load_key
    G.configure("groq", pin)
    G._STATE["cache"]["groq"] = {"client": client}
    G.ledger_add = lambda provider, model, n: ledger.append((model, n)) or n
    G.load_key = lambda provider: "test-not-a-key"
    try:
        yield seen, ledger
    finally:
        G._STATE.clear()
        G._STATE.update(saved_state)
        G._STATE["cache"] = saved_cache
        G.ledger_add, G.load_key = saved_ledger, saved_key


def test_truncated_reasoning_is_retried_at_the_higher_limit():
    with offline_groq(reasoning_eats_1024) as (seen, _ledger):
        text, meta = G.complete_guarded("system", "user")
    assert text == GOOD, (text, seen)
    assert meta["guard"] == ["length"] and meta["attempts"] == 2, meta
    assert seen == [(PIN, 1024), (PIN, G.LENGTH_RETRY_TOKENS)], seen


def test_unpinned_retries_the_same_model_instead_of_falling_through():
    with offline_groq(reasoning_eats_1024, pin=None) as (seen, _ledger):
        text, _meta = G.complete_guarded("system", "user")
    assert text == GOOD
    first = G.GROQ_PREFERENCE[0]
    assert seen == [(first, 1024), (first, G.LENGTH_RETRY_TOKENS)], seen


def test_the_truncated_attempt_is_billed_and_counted():
    with offline_groq(reasoning_eats_1024) as (_seen, ledger):
        _text, meta = G.complete_guarded("system", "user")
    assert ledger == [(PIN, 100 + 1024), (PIN, 100 + 60)], ledger
    assert meta["output_tokens"] == 1024 + 60, meta


def canary():
    with offline_groq(reasoning_eats_1024) as (seen, ledger):
        try:
            G.complete("system", "user", max_tokens=1024)
            raised = False
        except G.ReplyTruncated as e:
            raised = getattr(e, "meta", {}).get("output_tokens") == 1024
    hit = raised and seen == [(PIN, 1024)] and ledger == [(PIN, 1124)]
    print("  canary reasoning_truncation  ReplyTruncated with tokens=%s "
          "requests=%s  [%s]" % (raised, seen, "DETECTED" if hit else "MISSED"))
    return hit


def test_canary_fires():
    assert canary()


def main():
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
    sys.exit(main())
