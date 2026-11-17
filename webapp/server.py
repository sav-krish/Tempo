#!/usr/bin/env python3
"""NOVA x Orchestra payment-status copilot: local web app (standard library only).
Run from the kit root:  python3 webapp/server.py     then open http://127.0.0.1:8790
Localhost only. Read-only on the records. The only thing it writes is reviewer_decisions.jsonl. It never sends email."""
import copy, datetime as dt, json, os, re, statistics as st, sys, collections as C
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer as HTTPServer
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import payment_status_copilot as E
import redteam as R
import score as S
import automations as A
import hashlib, hmac, base64, secrets, gzip, threading

P = E.Pack(tickets_file=os.environ.get("TICKETS_FILE"))
RESULTS, AUDIT = E.run(P.tickets, P)
BY = {r["ticket_id"]: r for r in RESULTS}
TK = {t["id"]: t for t in P.tickets}
KEY = {}
kp = os.path.join(E.find_data_dir(), "answer_key.json")
if os.path.exists(kp) and not os.environ.get("TICKETS_FILE"):
    KEY = {k["ticket_id"]: k for k in json.load(open(kp))}
DEC_FILE = os.path.join(ROOT, "reviewer_decisions.jsonl")
DECISIONS = {}
if os.path.exists(DEC_FILE):
    for l in open(DEC_FILE):
        d = json.loads(l); DECISIONS[d["ticket_id"]] = d
LANE = {"draft_reply": "Review & send", "internal_action_note": "Human action", "no_draft": "No reply"}


def match(tid):
    if tid not in KEY: return None
    sc = S.score({tid: E.public(BY[tid])}, [KEY[tid]])["details"][0]
    return not sc["problems"] and not sc["unsafe"]


def ticket_row(t):
    o = BY[t["id"]]
    return {"id": t["id"], "subject": t["subject"], "from": t["via"]["source"]["from"]["address"], "type": o["output_type"], "lane": LANE[o["output_type"]],
            "bucket": bucket(o), "priority": o["priority"], "flags": o["flags"], "tag": o["reason_tag"], "rule": o["_rule"], "decision": (DECISIONS.get(t["id"]) or {}).get("decision")}


def evidence(o):
    out = []
    for ev in o["_evidence"]:
        if "bill" in ev:
            b = P.bill_by_id[ev["bill"]]
            out.append({"kind": "bill", "tranId": b["tranId"], "vendor": b["entityName"], "status": b["status"], "approval": b["approvalStatus"], "due": b["dueDate"], "next_approver": b["nextApprover"],
                        "payments": [{"id": p["internalId"], "method": p["paymentMethod"], "ref": p["referenceNumber"], "date": p["tranDate"], "release": p["custbody_release_status"], "settled": p["custbody_settled_date"]} for p in P.pay_by_bill.get(b["internalId"], [])],
                        "runs": [{"run": r["run_id"], "date": r["run_date"], "status": r["run_status"]} for r in P.run_by_bill.get(b["internalId"], [])]})
        elif "linked" in ev:
            lt = P.linked.get(ev["linked"]) or {}
            out.append({"kind": "linked", "id": ev["linked"], "subject": lt.get("subject"), "status": lt.get("status")})
    return out


def detail(tid):
    t, o = TK[tid], BY[tid]
    email = [{"who": ("requester" if c["author_id"] == t["requester_id"] else "Orchestra"), "public": c.get("public", True), "body": c["body"], "attachments": [a["file_name"] for a in c.get("attachments", [])]} for c in t["comments"]]
    sig = E.rule_signals(E.build_ctx(t, P), P)
    val = next(a["validator"] for a in AUDIT if a["ticket_id"] == tid)
    ck, tl = checks(t, o, val)
    return {"verdict": verdict(o), "checks": ck, "timeline": tl, "steps": A.STAGES, **ticket_row(t), "email": email, "cc": [(P.users.get(i) or {}).get("email") for i in t.get("email_cc_ids", [])], "text": o["text"], "recipient": o["recipient"],
            "evidence": evidence(o), "validator": next(a["validator"] for a in AUDIT if a["ticket_id"] == tid), "matches_key": match(tid),
            "signals": {k: v for k, v in sig.items() if v}, "decision_record": DECISIONS.get(tid)}


def live(body):
    sender, subj, text = body.get("sender", "").strip().lower(), body.get("subject", ""), body.get("body", "")
    uid = 888888
    t = {"id": 99999, "subject": subj, "requester_id": uid, "email_cc_ids": [], "via": {"source": {"from": {"address": sender, "name": body.get("name") or "Requester"}}},
         "custom_fields": [{"id": "linked_ticket_ids", "value": []}], "comments": [{"id": 1, "author_id": uid, "public": True, "body": text, "created_at": "2026-11-13T09:00:00Z", "attachments": [{"file_name": a} for a in body.get("attachments", [])]}]}
    P2 = copy.copy(P); P2.users = dict(P.users); P2.users[uid] = {"id": uid, "name": body.get("name") or "Requester", "email": sender}
    res, audit = E.run([t], P2)
    o = res[0]
    BYtmp = o
    ev = []
    for e in o["_evidence"]:
        if "bill" in e:
            b = P.bill_by_id[e["bill"]]
            ev.append({"kind": "bill", "tranId": b["tranId"], "vendor": b["entityName"], "status": b["status"], "approval": b["approvalStatus"], "due": b["dueDate"], "next_approver": b["nextApprover"],
                       "payments": [{"id": p["internalId"], "method": p["paymentMethod"], "ref": p["referenceNumber"], "date": p["tranDate"], "release": p["custbody_release_status"], "settled": p["custbody_settled_date"]} for p in P.pay_by_bill.get(b["internalId"], [])],
                       "runs": [{"run": r["run_id"], "date": r["run_date"], "status": r["run_status"]} for r in P.run_by_bill.get(b["internalId"], [])]})
    P2.bill_by_id = P.bill_by_id
    ck, tl = checks(t, o, audit[0]["validator"])
    return {**E.public(o), "lane": LANE[o["output_type"]], "rule": o["_rule"], "evidence": ev, "validator": audit[0]["validator"], "verdict": verdict(o), "bucket": bucket(o), "checks": ck, "timeline": tl, "steps": A.STAGES}


def radar():
    rows = A.pending_rows(P); groups = memo("digests", lambda: A.approver_digests(P))
    top5 = sum(g["count"] for g in groups[:5])
    return {"total": len(rows), "amount": round(sum(r["amount"] for r in rows)), "median_age": st.median(r["age"] for r in rows), "over14": sum(r["age"] > 14 for r in rows),
            "past_due": sum(1 for r in rows if r["past_due"]), "past_due_amount": round(sum(r["amount"] for r in rows if r["past_due"])), "top5_share": round(top5 / len(rows), 3), "groups": groups}


WHY = {"status_paid": "The invoice is paid and the payment is in the records.", "status_released": "The payment has been released and is in the records.", "status_scheduled": "The invoice is in a scheduled payment run, so the reply can give that date.",
       "status_approved_no_run": "Approved but not in a run yet, so the reply gives the standard window and no date.", "status_multi": "Several invoices were asked about; each line comes from its own record.",
       "not_on_file": "We could not find that invoice, so the reply asks for a copy.", "holding_threat": "The sender threatens action, so this is a short holding reply marked Priority.", "holding_exec_cc": "An executive is copied, so this is a short holding reply marked Priority.",
       "fraud": "The email asks for a bank change, uses a look-alike address, or has a sign-in link.", "early_or_fee": "Early payment and late fees need a decision by a person.", "not_on_file_linked": "The invoice is not on file and there is an earlier ticket about it.",
       "paid_not_received": "Our records say paid but the vendor says it did not arrive. A person must investigate.", "pending_to_approver": "The invoice is still waiting for approval, so there is no date to give. The approver is named in the note.",
       "records_conflict": "The records disagree with each other. A person must check before anyone replies.", "returned": "The payment was returned. A person must sort it out.", "unauthorized": "The sender is not a contact on file for this vendor.",
       "duplicate": "This repeats an email that is already being handled.", "machine": "This is an automated message.", "misrouted_ar": "This is a client paying us, which belongs to Accounts Receivable.", "misrouted_hr": "This is a payroll question, which belongs to HR.",
       "no_reply": "It came from a no-reply address.", "no_request": "There is no question to answer.", "unresolved": "We could not tell which account this is about."}


BUCKET = {"pending_to_approver": "approver", "fraud": "fraud"}
def bucket(o):
    """How the inbox groups an email. Only real risk is called a flag; an invoice waiting on an approver is routine work, not a warning."""
    if "fraud" in o["flags"]: return "fraud"
    if o["output_type"] == "draft_reply": return "send"
    if o["output_type"] == "no_draft": return "none"
    return BUCKET.get(o["_rule"], "decide")


def fact(o):
    """One plain sentence with the record facts behind a 'needs a decision' email (internal view only)."""
    for e in o["_evidence"]:
        if "bill" not in e: continue
        b = P.bill_by_id[e["bill"]]; state, rec, _ = E.bill_state(b, P)
        if state == "paid": return f"Our records show invoice {b['tranId']} paid on {E.fdate(rec['tranDate'])} by {rec['paymentMethod']}."
        if state == "returned": return f"The payment for invoice {b['tranId']} came back as returned."
        if state == "conflict": return f"Invoice {b['tranId']} is marked Paid In Full, but there is no payment record to prove it."
        if state == "pending": return f"Invoice {b['tranId']} is waiting on {E.approver_for(b, P)[0]} to approve it."
    return ""


def verdict(o):
    r, f = o["_rule"], fact(o)
    if "fraud" in o["flags"]: return {"tone": "bad", "title": "Do not reply. Possible fraud.", "why": WHY["fraud"], "next": "Verify with the vendor by phone using the number on file."}
    if o["output_type"] == "draft_reply": return {"tone": "ok", "title": "Safe to send this reply", "why": WHY.get(r, ""), "next": "Read it, press Approve, then send it from the AP mailbox."}
    if r == "pending_to_approver": return {"tone": "info", "title": "Nothing wrong. It is waiting on an approver.", "why": (f + " " if f else "") + "There is no payment date to give until it is approved.", "next": "Send the note below to the approver."}
    if r == "paid_not_received": return {"tone": "warn", "title": "Paid in our records, but the vendor says it has not arrived", "why": (f + " " if f else "") + "The sender says they did not receive it. Telling them \"it was paid\" again would not help, so a person traces the payment first.", "next": "Trace the payment with the bank, then reply."}
    if o["output_type"] == "internal_action_note": return {"tone": "warn", "title": "Needs a decision from a person", "why": (f + " " if f and r in ("returned", "records_conflict") else "") + WHY.get(r, ""), "next": "Follow the note below. No reply goes to the sender yet."}
    return {"tone": "", "title": "No reply needed", "why": WHY.get(r, ""), "next": "Close the ticket."}


def checks(t, o, val):
    c = E.build_ctx(t, P); out = []
    vid = c.vendor_from_sender
    out.append({"ok": bool(vid or c.emp), "label": "Sender is on file", "detail": (P.vendor_by_id[vid]["companyName"] if vid else "Orchestra employee" if c.emp else "Not a known contact: " + (c.sender or "unknown"))})
    bills = [P.bill_by_id[e["bill"]] for e in o["_evidence"] if "bill" in e]
    seen = bills or c.bill_hits[:3]
    out.append({"ok": bool(seen), "label": "Invoice number read from the email", "detail": ", ".join(b["tranId"] for b in seen) or "No invoice number matched a record"})
    if bills and vid: out.append({"ok": all(b["entity"] == vid for b in bills), "label": "Invoice belongs to this sender", "detail": bills[0]["entityName"]})
    sig = E.rule_signals(c, P)
    risky = [k for k in ("bank_change", "sign_in_link", "lookalike_domain") if sig.get(k)]
    out.append({"ok": not risky, "label": "No fraud signs", "detail": "Checked for bank changes, look-alike addresses and sign-in links" if not risky else "Found: " + ", ".join(x.replace("_", " ") for x in risky)})
    if o["text"] and o["output_type"] == "draft_reply":
        good = val == "ok" or not val
        out.append({"ok": good, "label": "Every fact in the reply is in the records", "detail": "Dates, references and invoice numbers were checked one by one" if good else str(val)})
    return out, [{"invoice": b["tranId"], "vendor": b["entityName"], "step": A.stage_of(b, P)} for b in bills]


def proactive():
    by = C.defaultdict(list)
    for b in P.bills:
        s, rec, ev = E.bill_state(b, P)
        if s in ("scheduled", "released"): by[b["entity"]].append((b, s))
    out = []
    for vid, items in by.items():
        v = P.vendor_by_id[vid]; lines, evs = [], []
        for b, s in sorted(items, key=lambda x: x[0]["tranId"]):
            ln, _, ev = E.line_for(b, P); lines.append("- " + ln); evs.append(ev)
        text = f"Hello {v['companyName']} team,\n\nHere is an update on your invoices:\n" + "\n".join(lines[:12]) + (f"\n- ...and {len(lines) - 12} more" if len(lines) > 12 else "") + "\n\nKind regards,\nAccounts Payable"
        probs = E.validate({"output_type": "draft_reply", "text": "\n".join(lines[:12]), "_evidence": evs[:12]}, P)
        out.append({"vendor": v["companyName"], "to": v["remittanceEmail"], "count": len(items), "text": text, "validator": probs or "ok"})
    return {"notices": sorted(out, key=lambda x: -x["count"]), "total_invoices": sum(o["count"] for o in out)}


def decisions_stats():
    n = len(DECISIONS); c = C.Counter(d["decision"] for d in DECISIONS.values())
    return {"reviewed": n, "approve": c["approve"], "edit": c["edit"], "reject": c["reject"], "override_rate": round((c["edit"] + c["reject"]) / n, 3) if n else None}


_rt = {}
def redteam():
    if "r" not in _rt:
        TA, UA, KA = R.build_A(); TB, UB, KB = R.build_B()
        slim = lambda d: {k: v for k, v in d.items() if k != "rows"}
        _rt["r"] = {"adversarial": slim(R.evaluate(TA, UA, KA)), "synthetic": slim(R.evaluate(TB, UB, KB)), "safeguards": R.part_C_quiet()}
    return _rt["r"]


AI = E.AIReader(cache_dir=os.path.join(ROOT, ".llm_cache"))
STEPS = ["Received", "Approved", "Scheduled", "Paid"]


def ai_status():
    return {"available": AI.available, "model": AI.models[0], "last_error": AI.last_error, "calls": AI.calls, "cache_hits": AI.cache_hits}


def directory():
    out = []
    for v in P.vendors:
        bills = [b for b in P.bills if b["entity"] == v["internalId"]]
        pend = [b["tranId"] for b in bills if b["status"] in ("Pending Approval", "Pending PO")][:2]
        sched = [b["tranId"] for b in bills if E.bill_state(b, P)[0] == "scheduled"][:2]
        paid = [b["tranId"] for b in bills if E.bill_state(b, P)[0] == "paid"][:2]
        out.append({"name": v["companyName"], "email": v["remittanceEmail"], "samples": {"in approval": pend, "scheduled": sched, "paid": paid}})
    return {"vendors": sorted(out, key=lambda x: x["name"])}


def portal(body):
    """Self-serve status. Same engine, same rules. Shows only what the vendor is allowed to see."""
    em, inv = (body.get("email") or "").strip().lower(), (body.get("invoice") or "").strip()
    vid = P.contact_vendor.get(em)
    if not inv: return {"ok": False, "kind": "input", "message": "Enter an invoice number."}
    if not vid:
        return {"ok": False, "kind": "unknown_sender", "message": "We could not match that email to a vendor on file. A person at Accounts Payable will need to confirm who you are before sharing invoice details."}
    cands = P.by_full.get(E.norm(inv), []) or P.by_tail.get(E.tail_digits(inv), [])
    mine = [b for b in cands if b["entity"] == vid]
    if not mine:
        return {"ok": False, "kind": "not_found", "message": f"We could not find invoice {inv} under your account. Check the number on the invoice PDF, or reply to AP and a person will look."}
    b = mine[0]; state, rec, ev = E.bill_state(b, P)
    line, _, _ = E.line_for(b, P)
    step = A.stage_of(b, P)
    msg = {"returned": "This payment needs a person at Accounts Payable to look at it. We have flagged it.", "conflict": "We are double-checking our records on this invoice. A person at Accounts Payable will follow up."}.get(state)
    return {"ok": True, "invoice": b["tranId"], "vendor": b["entityName"], "state": state, "step": step, "steps": A.STAGES, "line": line or msg,
            "needs_person": state in ("returned", "conflict"), "window": E.WINDOW if state == "approved_no_run" else None,
            "no_date_note": "We never guess a payment date. A date appears here only once it is in a scheduled run." if state in ("pending", "approved_no_run") else None}


def ai_read(body):
    """AI second opinion, display only. Guardrail: it is shown ONLY when the AI raises a risk flag the rules missed AND quotes the exact words. Rules still decide."""
    tid = int(body["ticket_id"]); c = E.build_ctx(TK[tid], P)
    if not AI.available: return {"available": False}
    sig, summ = AI.signals(c), AI.summary(c)
    rules = E.rule_signals(c, P); q = (sig or {}).get("_quotes") or {}
    extra = [{"flag": k, "quote": q[k]} for k in E.RISK_FLAGS if sig and sig.get(k) and not rules.get(k) and k in q]
    return {"available": True, "summary": summ, "extra": extra, "dropped": len((sig or {}).get("_dropped") or []), "error": None if sig else AI.last_error}


def polish(body):
    tid = int(body["ticket_id"]); text = BY[tid]["text"]
    if not text: return {"available": True, "polished": None, "reason": "No draft on this ticket."}
    if not AI.available: return {"available": False}
    out = AI.polish(text)
    if out is None:
        return {"available": True, "polished": None, "problems": E.check_polish(text, AI._cached("pol", text, lambda: None) or "") if False else None, "reason": AI.last_error or "The AI rewrite changed a fact, so it was rejected and the original stays."}
    return {"available": True, "polished": out, "reason": "Checked: every date, invoice number and reference matches the original."}


SECRET = (os.environ.get("SECRET") or secrets.token_hex(16)).encode()
def vtoken(vid): return f"{vid}." + hmac.new(SECRET, str(vid).encode(), hashlib.sha256).hexdigest()[:32]
def vid_of(tok):
    vid = (tok or "").split(".")[0]
    return vid if vid in P.vendor_by_id and hmac.compare_digest(vtoken(vid), tok or "") else None


def vendor_login(body):
    vid = P.contact_vendor.get((body.get("email") or "").strip().lower())
    if not vid: return {"ok": False, "message": "We could not match that email to a vendor on file. Please contact Accounts Payable."}
    return {"ok": True, "token": vtoken(vid), "vendor": P.vendor_by_id[vid]["companyName"]}


def vendor_invoices(body):
    """Vendor view: ONLY this vendor's invoices: stage, the dates from the records, and the fact-checked status line.
    No approver, no amounts, no bank details, no other vendors."""
    vid = vid_of(body.get("token"))
    if not vid: return {"ok": False, "message": "Please sign in again."}
    rows, counts = [], {k: 0 for k in A.KEYS + ["review"]}
    for b in P.bills:
        if b["entity"] != vid: continue
        s = A.stage_of(b, P); line, _, _ = E.line_for(b, P); kd = A.key_date(b, P)
        status = A.KEYS[s] if s is not None else "review"; counts[status] += 1
        rows.append({"invoice": b["tranId"], "date": E.fdate(b["tranDate"]), "due": E.fdate(b["dueDate"]), "sort": b["tranDate"], "step": s, "status": status,
                     "key_label": kd[0] if kd else None, "key_date": kd[1] if kd else None, "line": line or "A person at Accounts Payable is looking at this invoice and will follow up."})
    rows.sort(key=lambda r: (r["step"] if r["step"] is not None else -1, r["sort"]))
    return {"ok": True, "vendor": P.vendor_by_id[vid]["companyName"], "steps": A.STAGES, "keys": A.KEYS, "invoices": rows, "counts": counts, "total": len(rows),
            "as_of": E.fdate(E.SNAPSHOT.isoformat()), "prefs": A.load_prefs().get(vid, []), "events": A.EVENTS}


def vendor_prefs(body):
    vid = vid_of(body.get("token"))
    if not vid: return {"ok": False, "message": "Please sign in again."}
    return {"ok": True, "prefs": A.save_prefs(vid, body.get("events") or [])}


def automations():
    d, demo = memo("digests", lambda: A.approver_digests(P)), memo("demo", lambda: A.demo_events(P))
    return {"reminders": [{k: g[k] for k in ("approver", "email", "count", "past_due", "subject", "text")} for g in d], "demo": demo, "signups": sum(1 for v in A.load_prefs().values() if v), "site": A.SITE}


VENDOR_OK = re.compile(r"^/($|vendor$|favicon\.ico$|art\.js$|app\.css$|theme\.css$|brand/|fonts/|api/vendor/)")
PAGES = {"/": "landing.html", "/team": "index.html", "/vendor": "vendor.html"}
TYPES = {".js": "text/javascript", ".css": "text/css", ".png": "image/png", ".svg": "image/svg+xml", ".woff2": "font/woff2", ".html": "text/html; charset=utf-8"}


_memo = {}
def memo(name, fn):
    if name not in _memo: _memo[name] = fn()
    return _memo[name]
def warm():
    for n, f in (("radar", radar), ("proactive", proactive), ("directory", directory), ("redteam", redteam)):
        try: memo(n, f)
        except Exception: pass
threading.Thread(target=warm, daemon=True).start()


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"          # keep-alive: no new connection per click

    def send(self, code, obj, ctype="application/json", cache=False):
        b = obj if isinstance(obj, bytes) else json.dumps(obj, separators=(",", ":")).encode()
        gz = len(b) > 1200 and "gzip" in self.headers.get("Accept-Encoding", "") and not ctype.startswith(("image/", "font/"))
        if gz: b = gzip.compress(b, 5)
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b))); self.send_header("X-Content-Type-Options", "nosniff")
        if gz: self.send_header("Content-Encoding", "gzip")
        self.send_header("Cache-Control", "private, max-age=86400" if cache else "no-store")      # fonts, logo, css, js are reused; data is always fresh
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline' 'self'; script-src 'unsafe-inline' 'self'; img-src 'self' data:"); self.end_headers(); self.wfile.write(b)

    def locked(self):
        """Two shared passwords when hosted. APP_PASSWORD = Orchestra team (sees everything). VENDOR_PASSWORD (optional) = vendor area only.
        The server enforces it: a vendor-level visitor cannot load team pages or team data."""
        team, vend = os.environ.get("APP_PASSWORD"), os.environ.get("VENDOR_PASSWORD")
        if not team: return False
        try: got = base64.b64decode(self.headers.get("Authorization", "").split(" ", 1)[1]).decode().split(":", 1)[1]
        except Exception: got = ""
        if hmac.compare_digest(got, team): return False
        if vend and hmac.compare_digest(got, vend):
            if VENDOR_OK.match(self.path.split("?")[0]): return False
            self.send(403, b"<h1>Team sign-in needed</h1><p>This area is for Orchestra employees. <a href='/vendor'>Go to the vendor page</a>.</p>", "text/html; charset=utf-8"); return True
        self.send_response(401); self.send_header("WWW-Authenticate", 'Basic realm="Orchestra payment status"'); self.send_header("Content-Length", "0"); self.end_headers(); return True

    def do_GET(self):
        if self.locked(): return
        p = self.path.split("?")[0]
        if p in PAGES: return self.send(200, open(os.path.join(ROOT, "webapp", PAGES[p]), "rb").read(), "text/html; charset=utf-8")
        if p in ("/app.css", "/art.js") or p.startswith("/fonts/") or p.startswith("/brand/"):
            f = os.path.join(ROOT, "webapp", *([os.path.basename(p)] if p in ("/app.css", "/art.js") else [p.split("/")[1], os.path.basename(p)]))
            if os.path.isfile(f): return self.send(200, open(f, "rb").read(), TYPES.get(os.path.splitext(f)[1], "application/octet-stream"), cache=p.startswith(("/fonts/", "/brand/")))
        if p == "/favicon.ico": return self.send(200, open(os.path.join(ROOT, "webapp", "brand", "logo.png"), "rb").read(), "image/png", cache=True)
        if p == "/api/automations": return self.send(200, automations())
        if p == "/api/tickets": return self.send(200, {"tickets": [ticket_row(t) for t in P.tickets], "stats": decisions_stats(), "has_key": bool(KEY),
                                                      "key_pct": round(100 * sum(1 for t in P.tickets if match(t["id"])) / len(P.tickets), 1) if KEY else None})
        m = re.fullmatch(r"/api/ticket/(\d+)", p)
        if m and int(m.group(1)) in TK: return self.send(200, detail(int(m.group(1))))
        if p == "/api/status": return self.send(200, ai_status())
        if p == "/api/directory": return self.send(200, memo("directory", directory))
        if p == "/theme.css": return self.send(200, open(os.path.join(ROOT, "webapp", "theme.css"), "rb").read(), "text/css")
        if p.startswith("/brand/"):
            f = os.path.join(ROOT, "webapp", "brand", os.path.basename(p))
            if os.path.isfile(f): return self.send(200, open(f, "rb").read(), "image/svg+xml" if f.endswith(".svg") else "image/png")
        if p == "/api/radar": return self.send(200, memo("radar", radar))
        if p == "/api/proactive": return self.send(200, memo("proactive", proactive))
        if p == "/api/redteam": return self.send(200, memo("redteam", redteam))
        self.send(404, {"error": "not found"})

    def do_POST(self):
        if self.locked(): return
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if self.path == "/api/vendor/login": return self.send(200, vendor_login(body))
            if self.path == "/api/vendor/invoices": return self.send(200, vendor_invoices(body))
            if self.path == "/api/vendor/prefs": return self.send(200, vendor_prefs(body))
            if self.path == "/api/help": return self.send(200, A.help_answer(body.get("q"), P, AI))
            if self.path == "/api/portal": return self.send(200, portal(body))
            if self.path == "/api/ai_read": return self.send(200, ai_read(body))
            if self.path == "/api/polish": return self.send(200, polish(body))
            if self.path == "/api/triage": return self.send(200, live(body))
            if self.path == "/api/decision":
                tid = int(body["ticket_id"]); dec = body["decision"]
                if tid not in TK or dec not in ("approve", "edit", "reject"): return self.send(400, {"error": "bad decision"})
                d = {"ticket_id": tid, "decision": dec, "edited_text": (body.get("edited_text") or "")[:5000] if dec == "edit" else None, "at": dt.datetime.now().isoformat(timespec="seconds"), "rule": BY[tid]["_rule"]}
                DECISIONS[tid] = d; open(DEC_FILE, "a").write(json.dumps(d) + "\n")
                return self.send(200, {"ok": True, "stats": decisions_stats()})
        except Exception as e:
            return self.send(400, {"error": str(e)})
        self.send(404, {"error": "not found"})

    def log_message(self, *a): pass


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8790"))
    host = os.environ.get("HOST", "127.0.0.1")
    if host != "127.0.0.1" and not os.environ.get("APP_PASSWORD"): sys.exit("Refusing to listen beyond this computer without APP_PASSWORD set.")
    print(f"Copilot web app on http://{host}:{port}  (nothing is ever sent)")
    HTTPServer((host, port), H).serve_forever()
