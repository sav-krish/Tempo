#!/usr/bin/env python3
"""Every email Tempo puts under "Ready to send" must read like a professional sent it: one greeting, one thank-you,
at most one apology, one offer of help, one sign-off, no sentence twice. Gemini's wording that breaks this is thrown
away and the standard wording is used. Run: python3 test_email_style.py"""
import os, json, tempfile, importlib.util, io, urllib.error
os.environ.update({"STATE_DIR": tempfile.mkdtemp(), "SECRET": "x"}); os.environ.pop("GEMINI_API_KEY", None)
import payment_status_copilot as C

ok = True
def check(name, cond, detail=""):
    global ok; print(("PASS " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else "")); ok &= bool(cond)

class Fake(C.AIReader):
    """Stands in for Gemini: returns whatever text the test gives it."""
    def __init__(self, script):
        super().__init__(cache_dir=tempfile.mkdtemp(), key="test-key", throttle=0); self.script = list(script)
    def _post(self, url, headers, body):
        return {"candidates": [{"content": {"parts": [{"text": self.script.pop(0)}]}}]}

P = C.Pack(); res, _ = C.run(P.tickets, P)
drafts = [o for o in res if o["output_type"] == "draft_reply" and o.get("text")]
t = next(o for o in drafts if "paid on" in o["text"]); draft = t["text"]
fact = next(l for l in draft.splitlines() if "Invoice" in l and "paid" in l).replace("Thank you for your message. ", "")

# The exact problem: Gemini adds a second thank-you to a draft that already thanks the sender.
double = draft.replace("Please let us know if you have any questions.", "Thank you for your patience. Please let us know if you have any questions.")
check("a reply that says thank you twice is caught", "thanks the sender more than once" in C.check_style(double))
check("…so the fact checker rejects Gemini's version", "thanks the sender more than once" in C.check_polish(draft, double))
r = C.ai_assist(Fake([json.dumps({**{k: False for k in C.SCHEMA_BOOL}, "summary": "Asks if an invoice is paid.", "evidence": [], "reply": double})]), C.build_ctx(next(x for x in P.tickets if x["id"] == t["ticket_id"]), P), draft)
check("Gemini's double-thank-you reply is not offered; the standard wording is used", r["reply"] is None and any("thank" in p for p in r["problems"]))
f = Fake([double]); check("the same goes for the vendor-update rewrite", f.polish(draft) is None)

good = draft.replace("Thank you for your message.", "Thank you for checking in.")
check("a clean rewrite with one thank-you is accepted", C.check_polish(draft, good) == [])
r = C.ai_assist(Fake([json.dumps({**{k: False for k in C.SCHEMA_BOOL}, "summary": "Asks if an invoice is paid.", "evidence": [], "reply": good})]), C.build_ctx(next(x for x in P.tickets if x["id"] == t["ticket_id"]), P), draft)
check("…and offered as Gemini's version", r["reply"] == good)

# Other ways an email stops making sense.
check("a repeated sentence is caught", "repeats a sentence" in C.check_style("Hello Ana,\n\nWe are checking this invoice now.\nWe are checking this invoice now.\n\nKind regards,\nAccounts Payable"))
check("two sign-offs are caught", "signs off more than once" in C.check_style("Hello Ana,\n\nIt is scheduled.\n\nBest regards,\nKind regards,\nAccounts Payable"))
check("two apologies are caught", "apologises more than once" in C.check_style("Hello Ana,\n\nSorry for the delay. We apologise for any trouble.\n\nKind regards,\nAccounts Payable"))
check("two offers of help are caught", "offers help more than once" in C.check_style("Hello Ana,\n\nIt is paid. Let us know if you need anything.\nFeel free to reach out with questions.\n\nKind regards,\nAccounts Payable"))
check("gushing exclamation marks are caught", "too many exclamation marks" in C.check_style("Hello Ana,\n\nGreat news! It is paid!\n\nKind regards,\nAccounts Payable"))
check("one offer phrased two ways in one sentence is fine", C.check_style("Hello Ana,\n\nIt is paid.\n\nPlease let us know if you have any questions.\n\nKind regards,\nAccounts Payable") == [])

spec = importlib.util.spec_from_file_location("srv", os.path.join(os.path.dirname(os.path.abspath(__file__)), "webapp", "server.py")); S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
# A person editing a reply gets the same check when they approve it.
tk = next(x for x in S.P.tickets if S.BY[x["id"]]["output_type"] == "draft_reply" and not S.E.build_ctx(x, S.P).emp)
base = S.BY[tk["id"]]["text"]
d1, p1 = S.approve_reply(tk["id"], base.replace("\n\nKind regards", "\n\nThank you so much for your patience.\n\nKind regards"), "edited", {"name": "Test"})
check("an edited reply that thanks twice is held back with a clear reason", d1 is None and any("thanks the sender more than once" in x for x in p1), str(p1))
d2, p2 = S.approve_reply(tk["id"], base, "edited", {"name": "Test"})
check("the clean reply goes through", d2 is not None, str(p2))

# Every standard email Tempo writes passes.
check(f"all {len(drafts)} standard replies in the inbox read cleanly", not [o["ticket_id"] for o in drafts if C.check_style(o["text"])])
bad = [b["tranId"] for b in S.P.bills if S.A.stage_of(b, S.P) is not None and C.check_style(S.notice_core(b, S.A.KEYS[S.A.stage_of(b, S.P)])[0])]
check("every vendor update email reads cleanly", not bad, str(bad[:5]))
check("the documents request reads cleanly", C.check_style(S.DOC.request_text("Acme", [{"name": "Form W-9", "why": "Needed for US tax reporting."}], "https://x", True)) == [])

print("\nALL PASS" if ok else "\nSOME FAILED"); raise SystemExit(0 if ok else 1)
