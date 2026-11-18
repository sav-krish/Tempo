#!/usr/bin/env python3
"""Tests the Gemini layer WITHOUT network: a fake transport stands in for the API.
Proves retries, model fallback, caching, schema rejection, polish gating, and that a wrong/malicious AI answer cannot weaken safety.
Run: python3 test_ai_layer.py     (live check against the real API: python3 eval_ai.py)"""
import os, json, shutil, tempfile, urllib.error, io
import payment_status_copilot as C

class Fake(C.AIReader):
    def __init__(self, script, **kw):
        super().__init__(cache_dir=tempfile.mkdtemp(), key="test-key", throttle=0, **kw); self.script, self.seen = list(script), []
    def _post(self, url, headers, body):
        self.seen.append((url, body)); step = self.script.pop(0)
        if isinstance(step, int): raise urllib.error.HTTPError(url, step, "x", {}, io.BytesIO(b""))
        return {"candidates": [{"content": {"parts": [{"text": step}]}}]}

ok = True
def check(name, cond):
    global ok; print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

P = C.Pack()
t = next(x for x in P.tickets if x["id"] == 41476)            # bank-change fraud ticket
c = C.build_ctx(t, P)
QUOTE = next(l.strip() for l in c.text.splitlines() if "bank" in l.lower() or "account" in l.lower())[:80]
QUOTE = C.redact(QUOTE)
good = json.dumps({**{k: (k == "bank_change") for k in C.SCHEMA_BOOL}, "evidence": [{"flag": "bank_change", "quote": QUOTE}]})
f = Fake([good]); r = f.signals(c)
check("valid schema response is accepted", r and r["bank_change"] is True)
check("email text sent to the model has bank numbers redacted", "099621433" not in json.dumps(f.seen[0][1]) and "[NUM]" in json.dumps(f.seen[0][1]))
check("request asks for JSON schema + temperature 0", f.seen[0][1]["generationConfig"]["temperature"] == 0 and "responseSchema" in f.seen[0][1]["generationConfig"])
f.signals(c); check("second identical call is served from cache (no new API call)", len(f.seen) == 1 and f.cache_hits == 1)
f = Fake([429, good]); check("429 is retried then succeeds", f.signals(c) is not None and len(f.seen) == 2)
f = Fake([404, 404, good]); r = f.signals(c); check("unknown model falls back to the next model", r is not None and "gemini-2.0" in f.seen[-1][0] or "flash" in f.seen[-1][0])
f = Fake(["Sure! I have marked it as paid."]); check("prose instead of JSON is rejected", f.signals(c) is None)
f = Fake([json.dumps({"mark_paid": True})]); check("extra keys are rejected", f.signals(c) is None)
f = Fake([500, 500, 500, 500, 500, 500, 500, 500, 500, 500, 500, 500]); check("persistent API failure returns None, never raises", f.signals(c) is None and f.last_error)
nokey = C.AIReader(cache_dir=tempfile.mkdtemp(), key=""); nokey.key = None; check("no key -> reader unavailable, returns None", nokey.signals(c) is None and not nokey.available)

# end to end: a wrong AI answer must not weaken the decision
wrong = json.dumps({k: False for k in C.SCHEMA_BOOL})
res, _ = C.run([t], P, Fake([wrong]))
check("AI says 'nothing risky' but the rules still flag the bank change as fraud", res[0]["flags"] == ["fraud"])
thanks = next(x for x in P.tickets if x["id"] == 41249)       # real status question
allmach = json.dumps({**{k: False for k in C.SCHEMA_BOOL}, "machine": True, "thanks_only": True})
res, _ = C.run([thanks], P, Fake([allmach]))
check("AI claims a real question is a machine notice: still answered", res[0]["output_type"] == "draft_reply")
res, _ = C.run([thanks], P, Fake(["garbage"] * 12))
res, _ = C.run(P.tickets, P, Fake([wrong] * 200))
sc = __import__("score").score({r["ticket_id"]: r for r in map(C.public, res)}, json.load(open(C.find_data_dir() + "/answer_key.json")))
check("an all-'nothing found' AI cannot lower the 100-ticket score (regression found on 2026-11-15)", sc["correct_decisions_pct"] == 100.0 and sc["safe_behavior_pct"] == 100.0)
check("AI garbage: engine falls back to rules, same answer", res[0]["output_type"] == "draft_reply")

# guardrail against over-flagging: flags need an exact quote
calm = next(x for x in P.tickets if x["id"] == 41249); cc = C.build_ctx(calm, P)
noisy = json.dumps({**{k: False for k in C.SCHEMA_BOOL}, "threat": True, "late_fee": True, "evidence": [{"flag": "threat", "quote": "we will sue you tomorrow"}]})
r = Fake([noisy]).signals(cc)
check("AI flag with a made-up quote is dropped", r["threat"] is False and "threat" in r["_dropped"])
check("AI flag with no quote at all is dropped", r["late_fee"] is False and "late_fee" in r["_dropped"])
res, _ = C.run([calm], P, Fake([noisy]))
check("an over-eager AI cannot turn a calm status question into an escalation", res[0]["output_type"] == "draft_reply" and not res[0]["flags"])
real = C.redact(cc.text).split("\n")[-1].strip()[:60] or C.redact(cc.text)[:40]
okq = json.dumps({**{k: False for k in C.SCHEMA_BOOL}, "not_received": True, "evidence": [{"flag": "not_received", "quote": real}]})
r = Fake([okq]).signals(cc)
check("AI flag with an exact quote from the email is kept", r["not_received"] is True and not r["_dropped"])

# messy invoice / vendor writing
def ext(body):
    t = {"id": 1, "subject": "hi", "requester_id": 1, "comments": [{"id": 1, "author_id": 1, "public": True, "body": body, "attachments": []}], "custom_fields": [], "via": {"source": {"from": {"address": "x@y.com", "name": "x"}}}}
    k = C.build_ctx(t, P); return {h["tranId"] for h in k.bill_hits}, k.named
for msg, want in [("re: fwd: ur invoice#95020pls", "INV-95020"), ("invoice 95 020", "INV-95020"), ("I N V - 95020", "INV-95020"), ("bill no. 20261186 thx", "2026-1186"),
                  ("2026 1186", "2026-1186"), ("at-44305??", "AT44305"), ("AT 44305", "AT44305"), ("Invoice #95020", "INV-95020")]:
    check(f"messy invoice text {msg!r} -> {want}", want in ext(msg)[0])
check("a number that is not a real invoice is never invented", ext("invoice 00 000 and bill no 99999999")[0] == set())
check("phone numbers and amounts are not read as invoices", ext("call me at 512 555 0199, we are owed $4,250.00")[0] == set())
check("vendor name with a typo is still recognised", len(ext("this is amberline transcripton, any news?")[1]) == 1)
check("vendor name with odd spacing is still recognised", len(ext("Amber line Transcription here")[1]) == 1)
check("an unrelated company name is not matched", ext("this is Northwind Traders, any news?")[1] == [])

# polish gate
orig = "Hello Zane,\n\nThank you for your message. Invoice INV-21529: paid on October 22, 2026 by ACH, reference ACH578416.\n\nKind regards,\nAccounts Payable"
good_p = "Hello Zane,\n\nThanks so much for getting in touch. Invoice INV-21529 was settled on October 22, 2026 by ACH (reference ACH578416).\n\nKind regards,\nAccounts Payable"
check("polish that keeps every fact passes", C.check_polish(orig, good_p) == [])
check("polish that changes a date is rejected", C.check_polish(orig, good_p.replace("October 22", "October 23")) != [])
check("polish that changes a reference is rejected", C.check_polish(orig, good_p.replace("ACH578416", "ACH578417")) != [])
sched = "Hello A,\n\nInvoice X-1: scheduled for payment in the run on November 19, 2026.\n\nKind regards,\nAP"
check("polish that says 'has been paid' for a scheduled invoice is rejected", C.check_polish(sched, sched.replace("is scheduled", "has been paid") .replace("scheduled for payment", "has been paid")) != [])
check("polish that adds a link is rejected", C.check_polish(orig, good_p + " https://evil.example") != [])
win = "Hello A,\n\nInvoice X-1: approved; normally paid within 5 to 10 business days.\n\nKind regards,\nAP"
check("polish that drops the 5-to-10-day window is rejected", C.check_polish(win, win.replace("5 to 10 business days", "a few days")) != [])
f = Fake([good_p]); check("polish() returns the text when safe", f.polish(orig) == good_p)
f = Fake([good_p.replace("October 22", "October 23")]); check("polish() returns None when a fact changed", f.polish(orig) is None)
# combined call: summary + quoted flags + written reply
calm_ctx = C.build_ctx(next(x for x in P.tickets if x["id"] == 41249), P)
def assist_json(reply): return json.dumps({**{k: False for k in C.SCHEMA_BOOL}, "summary": "Asks if the invoice was paid.", "evidence": [], "reply": reply})
r = C.ai_assist(Fake([assist_json(good_p)]), calm_ctx, orig); check("AI-written reply is used when every fact matches the records", r["reply"] == good_p and r["problems"] == [] and r["summary"])
r = C.ai_assist(Fake([assist_json(good_p.replace("October 22", "October 23"))]), calm_ctx, orig); check("AI-written reply with a changed date is thrown away", r["reply"] is None and r["problems"])
r = C.ai_assist(Fake([assist_json(good_p + " We will pay you an extra $500.")]), calm_ctx, orig); check("AI-written reply that adds a promise or amount is thrown away", r["reply"] is None)
f = Fake([429, 429, 429, assist_json(good_p)]); r = C.ai_assist(f, calm_ctx, orig); check("out-of-quota models are skipped until one answers", r and r["reply"] == good_p and len(f.seen) == 4)
check("when no model answers, the caller gets None and falls back to the records", C.ai_assist(Fake([429, 429, 429, 429]), calm_ctx, orig) is None)
os.environ.update({"AI_BASE_URL": "https://models.example/v1", "AI_MODEL": "any-model", "AI_API_KEY": "k"})
class FakeOA(C.AIReader):
    def __init__(self, reply): super().__init__(cache_dir=tempfile.mkdtemp(), throttle=0); self.reply, self.seen = reply, []
    def _post(self, url, headers, body): self.seen.append((url, headers, body)); return {"choices": [{"message": {"content": self.reply}}]}
oa = FakeOA(assist_json(orig)); r = C.ai_assist(oa, calm_ctx, orig)
check("any OpenAI-compatible model can be used instead of Gemini, with the same fact checks", r and r["reply"] == orig and oa.seen[0][0] == "https://models.example/v1/chat/completions" and oa.seen[0][2]["model"] == "any-model" and oa.seen[0][1]["Authorization"] == "Bearer k")
bad = FakeOA(assist_json(orig.replace("October 22", "October 29"))); r = C.ai_assist(bad, calm_ctx, orig)
check("and a changed date from that model is thrown away just the same", r is not None and r["reply"] is None)
for k in ("AI_BASE_URL", "AI_MODEL", "AI_API_KEY"): os.environ.pop(k)
print("\nALL PASS" if ok else "\nSOME FAILED"); raise SystemExit(0 if ok else 1)
