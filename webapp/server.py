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


# ----------------------------------------------------------------------------- activity log: who did what, for security reviews
ACT_FILE = os.path.join(os.environ.get("STATE_DIR", os.path.join(ROOT, ".state")), "activity.jsonl")
ACTIVITY = []
if os.path.exists(ACT_FILE): ACTIVITY = [json.loads(l) for l in open(ACT_FILE) if l.strip()][-1000:]


def log(who, action, detail=""):
    e = {"at": dt.datetime.now().isoformat(timespec="seconds").replace("T", " "), "who": (who or {}).get("name") or (who or {}).get("email") or "Someone", "role": (who or {}).get("role", ""), "action": action, "detail": str(detail)[:300]}
    ACTIVITY.append(e)
    try: os.makedirs(os.path.dirname(ACT_FILE), exist_ok=True); open(ACT_FILE, "a").write(json.dumps(e) + "\n")
    except Exception: pass


def match(tid):
    if tid not in KEY: return None
    sc = S.score({tid: E.public(BY[tid])}, [KEY[tid]])["details"][0]
    return not sc["problems"] and not sc["unsafe"]


# ----------------------------------------------------------------------------- who handles each email
# Seniors take the emails that need judgement or diplomacy (fraud, threats, an executive copied, money that went missing).
# Routine work is shared out so the AP specialists carry the same load. Emails that need no reply, or that Tempo answered, sit with Tempo.
RULES = json.load(open(os.path.join(ROOT, "webapp", "rules.json")))           # Orchestra's rules, kept outside the code so they move with them
SENIOR_RULES = set(RULES["needs_senior"])
SENIOR_TITLE = re.compile(RULES["senior_titles"], re.I)
OWNER_FILE = os.path.join(A.STATE_DIR, "owners.json")


def team():
    fin = [e for e in P.employees if e.get("department") == "Finance" and str(e.get("isInactive", "")).upper() not in ("T", "TRUE")]
    who = lambda e: {"email": e["email"].lower(), "name": f"{e['firstName']} {e['lastName']}", "title": e.get("title", "")}
    seniors = [who(e) for e in fin if SENIOR_TITLE.search(e.get("title", ""))]
    staff = [who(e) for e in fin if not SENIOR_TITLE.search(e.get("title", ""))] or seniors
    return seniors or staff, staff


def owners():
    def build():
        seniors, staff = team(); load = C.Counter(); out = {}
        try: fixed = json.load(open(OWNER_FILE))
        except Exception: fixed = {}
        people = {p["email"]: p for p in seniors + staff}
        for t in sorted(P.tickets, key=lambda t: t["id"]):
            o = BY[t["id"]]; tid = t["id"]
            if str(tid) in fixed and fixed[str(tid)] in people: p = people[fixed[str(tid)]]
            elif bucket(o) == "none" or any(x.get("ticket_id") == tid and x.get("auto") for x in APPROVED_REPLIES): out[tid] = {"email": "", "name": "Tempo", "why": "No person needed"}; continue
            else:
                pool, why = (seniors, "Needs senior judgement") if (o["_rule"] in SENIOR_RULES or "fraud" in o["flags"]) else (staff, "Routine, shared evenly")
                p = min(pool, key=lambda x: load[x["email"]])
            gone = away_now().get(p["email"])
            if gone and gone.get("cover") in people:                       # out of office: the colleague covering picks it up
                cov = people[gone["cover"]]; load[p["email"]] += 1          # shared out as if they were in, so the cover takes exactly their usual share
                out[tid] = {**cov, "why": f"Covering for {p['name']} until {E.fdate(gone['until'])}", "away": p["email"]}; continue
            load[p["email"]] += 1; out[tid] = {**p, "why": "Assigned by hand" if str(tid) in fixed else why}
        return out
    return memo("owners", build)


# ----------------------------------------------------------------------------- the safety net: nothing falls through the cracks
# Ray: delays with existing vendors are "almost entirely administrative": someone is on vacation, a ticket fell out of the queue,
# or person A asked person B on Slack and B never got back. Tempo looks for exactly those, every time the page opens.
AWAY_FILE = os.path.join(A.STATE_DIR, "away.json")
try: AWAY = json.load(open(AWAY_FILE))
except Exception: AWAY = {}
APPROVAL_SLA = int(RULES.get("approval_sla_days", 14))
def _today(): return max(dt.date.today(), E.SNAPSHOT)
def away_now():
    t = _today().isoformat()
    return {e: a for e, a in AWAY.items() if a.get("until", "") >= t}


def set_away(body, who):
    """Mark someone in Finance as away until a date, with a colleague covering. Their emails move to the colleague at once."""
    if not who or who["role"] != "ap": return {"ok": False, "message": "Only Finance can set cover."}
    seniors, staff = team(); ppl = {p["email"]: p for p in seniors + staff}
    em, cov = str(body.get("email") or "").lower(), str(body.get("cover") or "").lower()
    if em not in ppl: return {"ok": False, "message": "Pick someone on the Finance team."}
    if body.get("back"): AWAY.pop(em, None); log(who, "Marked back", ppl[em]["name"])
    else:
        try: until = dt.date.fromisoformat(str(body.get("until")))
        except ValueError: return {"ok": False, "message": "Pick the date they are back."}
        if until < _today(): return {"ok": False, "message": "Pick a date from today on."}
        if cov not in ppl or cov == em: return {"ok": False, "message": "Pick a colleague to cover."}
        AWAY[em] = {"until": until.isoformat(), "cover": cov}; log(who, "Set cover", f"{ppl[em]['name']} away until {until}, {ppl[cov]['name']} covering")
    os.makedirs(A.STATE_DIR, exist_ok=True); json.dump(AWAY, open(AWAY_FILE, "w")); _memo.pop("owners", None)
    return {"ok": True, **safety()}


def _hours_since(iso):
    try: d = dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError: return 0
    return max(0, (dt.datetime.now(dt.timezone.utc) - (d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc))).total_seconds() / 3600)


def safety():
    own = owners(); sent = {x.get("ticket_id") for x in APPROVED_REPLIES if x.get("sent_at")}
    # 1. Vendors asking again about an invoice that is still not paid: a follow-up in the same email, or another email.
    asks = C.defaultdict(lambda: {"n": 0, "tickets": []})
    for t in P.tickets:                                              # new emails join this list too
        o = BY.get(t["id"])
        if not o: continue
        n = max(1, sum(1 for c in t.get("comments") or [] if c.get("public") and c.get("author_id") == t.get("requester_id")))
        for e in o["_evidence"]:
            if "bill" in e: a = asks[e["bill"]]; a["n"] += n; a["tickets"].append(t["id"])
    again = []
    for bid, a in asks.items():
        b = P.bill_by_id.get(bid); st = A.stage_of(b, P) if b else None
        if not b or a["n"] < 2 or st == 4: continue
        tid = max(a["tickets"]); again.append({"invoice": b["tranId"], "vendor": b["entityName"], "times": a["n"], "stage": A.STAGES[st] if st is not None else "Needs a person",
                                               "ticket": tid, "replied": tid in sent, "owner": own.get(tid, {}).get("name", "")})
    again.sort(key=lambda x: (x["replied"], -x["times"]))
    # 2. Emails that need a reply or a decision and have had none.
    waiting = []
    for t in P.tickets:
        o = BY[t["id"]]
        if bucket(o) == "none" or t["id"] in sent or t["id"] in DECISIONS: continue
        waiting.append({"ticket": t["id"], "subject": t["subject"], "hours": round(_hours_since(t.get("created_at"))), "kind": BK_LABEL.get(bucket(o), ""), "owner": own.get(t["id"], {}).get("name", "")})
    waiting.sort(key=lambda x: -x["hours"])
    # 3. Threads where someone was asked and has not answered.
    owed = []
    for th in THREADS:
        w = waiting_on(th)
        if w: owed.append({"id": th["id"], "label": th["topic"].get("label") or "Conversation", "names": w["names"], "hours": w["hours"]})
    owed.sort(key=lambda x: -x["hours"])
    # 4. Approvals past the deadline, by approver.
    late = C.defaultdict(list)
    for r in A.pending_rows(P):
        if r["age"] > APPROVAL_SLA and r["id"] not in APPROVED: late[(r["approver"], r["email"])].append(r)
    overdue = sorted(({"approver": k[0], "email": k[1], "count": len(v), "oldest": max(x["age"] for x in v), "amount": round(sum(x["amount"] for x in v)),
                       "invoice": max(v, key=lambda x: x["age"])["bill"], "bill_id": max(v, key=lambda x: x["age"])["id"], "delegate_for": v[0]["delegate_for"]} for k, v in late.items()),
                     key=lambda x: (-x["count"], -x["oldest"]))
    # 5. Who is away, and what moved to their cover.
    seniors, staff = team(); ppl = {p["email"]: p for p in seniors + staff}
    away = [{"email": e, "name": ppl[e]["name"], "until": E.fdate(a["until"]), "cover": ppl.get(a["cover"], {}).get("name", a["cover"]), "moved": sum(1 for x in own.values() if x.get("away") == e)}
            for e, a in away_now().items() if e in ppl]
    return {"again": again[:12], "again_total": len(again), "waiting": waiting[:8], "waiting_total": len(waiting), "owed": owed[:10], "overdue": overdue[:10],
            "overdue_total": sum(x["count"] for x in overdue), "sla": APPROVAL_SLA, "away": away, "team": [{"email": p["email"], "name": p["name"]} for p in seniors + staff],
            "count": len(again) + len(owed) + len(overdue)}


def escalate(body, who):
    """One click: open a thread on the oldest overdue invoice with the approver and the senior on duty, and remind the approver."""
    if not who or who["role"] != "ap": return {"ok": False}
    em = str(body.get("email") or "").lower()
    rows = [r for r in A.pending_rows(P) if r["email"].lower() == em and r["age"] > APPROVAL_SLA and r["id"] not in APPROVED]
    if not rows: return {"ok": False, "message": "Nothing overdue for this approver any more."}
    old = max(rows, key=lambda r: r["age"]); seniors, _ = team(); sen = next((p for p in seniors if p["email"] != who.get("email")), None)
    text = (f"@{rows[0]['approver']} {len(rows)} invoice{'s have' if len(rows) > 1 else ' has'} waited more than {APPROVAL_SLA} days for your approval "
            f"(oldest: {old['bill']}, {old['age']} days). Could you approve today, or tell us who can? They are all under My approvals."
            + (f" @{sen['name']} for visibility." if sen else ""))
    r = thread_new({"kind": "invoice", "ref": old["bill"], "text": text}, who)
    log(who, "Escalated approvals", f"{rows[0]['approver']}: {len(rows)} overdue")
    return {"ok": r.get("ok", False), "thread": r.get("id"), "message": f"Sent to {rows[0]['approver']}" + (f" and {sen['name']}" if sen else "") + ". It is in Threads, and in Slack when connected."}


def set_owner(body, who):
    if not who or who["role"] != "ap": return {"ok": False}
    try: fixed = json.load(open(OWNER_FILE))
    except Exception: fixed = {}
    fixed[str(int(body["ticket_id"]))] = (body.get("email") or "").lower(); log(who, "Reassigned an email", f"#{body['ticket_id']} to {body.get('email')}")
    os.makedirs(A.STATE_DIR, exist_ok=True); json.dump(fixed, open(OWNER_FILE, "w")); _memo.pop("owners", None)
    return {"ok": True, "owner": owners().get(int(body["ticket_id"]))}


def workload():
    seniors, staff = team(); c = C.Counter(o["name"] for o in owners().values())
    ppl = {p["email"]: p for p in seniors + staff}.values()
    return [{"name": p["name"], "email": p["email"], "title": p["title"], "count": c[p["name"]]} for p in ppl] + [{"name": "Tempo", "email": "", "title": "No person needed", "count": c["Tempo"]}]


def ticket_row(t):
    o = BY[t["id"]]
    return {"id": t["id"], "subject": t["subject"], "from": t["via"]["source"]["from"]["address"], "type": o["output_type"], "lane": LANE[o["output_type"]],
            "bucket": bucket(o), "new": t["id"] in NEW, "category": CATEGORY.get(o["_rule"], o["_rule"]), "priority": o["priority"], "flags": o["flags"], "tag": o["reason_tag"], "rule": o["_rule"], "decision": (DECISIONS.get(t["id"]) or {}).get("decision"), "owner": owners().get(t["id"])}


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
    doc_override(TK[tid]); t, o = TK[tid], BY[tid]
    email = [{"who": ("requester" if c["author_id"] == t["requester_id"] else "Orchestra"), "public": c.get("public", True), "body": c["body"], "attachments": [a["file_name"] for a in c.get("attachments", [])]} for c in t["comments"]]
    sig = E.rule_signals(E.build_ctx(t, P), P)
    val = next(a["validator"] for a in AUDIT if a["ticket_id"] == tid)
    ck, tl = checks(t, o, val)
    return {"verdict": verdict(o), "checks": ck, "timeline": tl, "steps": A.STAGES, **ticket_row(t), "email": email, "cc": [(P.users.get(i) or {}).get("email") for i in t.get("email_cc_ids", [])], "text": o["text"], "recipient": o["recipient"],
            "evidence": evidence(o), "validator": next(a["validator"] for a in AUDIT if a["ticket_id"] == tid), "matches_key": match(tid),
            "signals": {k: v for k, v in sig.items() if v}, "decision_record": DECISIONS.get(tid), "owner": owners().get(tid),
            "files": [{"name": n, "size": len(b)} for n, b in reply_files(tid)] if o["output_type"] == "draft_reply" else [],
            "docs": doc_status(E.build_ctx(t, P).vendor_from_sender) if DOC.is_doc_email(t["subject"] + " " + " ".join(c["body"] for c in t["comments"])) and E.build_ctx(t, P).vendor_from_sender else None}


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
    for g in groups: g["median_wait"] = st.median([b["age"] for b in g["bills"]])
    top5 = sum(g["count"] for g in groups[:5])
    return {"calendar": payment_calendar(), "total": len(rows), "amount": round(sum(r["amount"] for r in rows)), "median_age": st.median(r["age"] for r in rows), "over14": sum(r["age"] > 14 for r in rows),
            "past_due": sum(1 for r in rows if r["past_due"]), "past_due_amount": round(sum(r["amount"] for r in rows if r["past_due"])), "top5_share": round(top5 / len(rows), 3), "groups": groups}


WHY = {"status_paid": "The invoice is paid and the payment is in the records.", "status_released": "The payment has been released and is in the records.", "status_scheduled": "The invoice is in a scheduled payment run, so the reply can give that date.",
       "status_approved_no_run": "Approved but not in a run yet, so the reply gives the standard window and no date.", "status_multi": "Several invoices were asked about; each line comes from its own record.",
       "not_on_file": "We could not find that invoice, so the reply asks for a copy.", "holding_threat": "The sender threatens action, so this is a short holding reply marked Priority.", "holding_exec_cc": "An executive is copied, so this is a short holding reply marked Priority.",
       "fraud": "The email asks for a bank change, uses a look-alike address, or has a sign-in link.", "early_or_fee": "Early payment and late fees need a decision by a person.", "not_on_file_linked": "The invoice is not on file and there is an earlier ticket about it.",
       "paid_not_received": "Our records say paid but the vendor says it did not arrive. A person must investigate.", "pending_to_approver": "The invoice is still waiting for approval, so there is no date to give. The approver is named in the note.",
       "records_conflict": "The records disagree with each other. A person must check before anyone replies.", "returned": "The payment was returned. A person must sort it out.", "unauthorized": "The sender is not a contact on file for this vendor.",
       "duplicate": "This repeats an email that is already being handled.", "machine": "This is an automated message.", "misrouted_ar": "This is a client paying us, which belongs to Accounts Receivable.", "misrouted_hr": "This is a payroll question, which belongs to HR.",
       "no_reply": "It came from a no-reply address.", "documents": "They are asking what paperwork we need. The reply lists exactly what is still missing for this vendor.", "no_request": "There is no question to answer.", "unresolved": "We could not tell which account this is about."}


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
    if o["output_type"] == "draft_reply": return {"tone": "ok", "title": "Safe to send this reply", "why": WHY.get(r, ""), "next": "Read it, then press Approve and send. It goes back to the sender in their own thread."}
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
    return {"available": AI.available, "model": AI.model_used or AI.models[0], "last_error": AI.last_error, "calls": AI.calls, "cache_hits": AI.cache_hits}


def directory():
    out = []
    for v in P.vendors:
        bills = [b for b in P.bills if b["entity"] == v["internalId"]]
        pend = [b["tranId"] for b in bills if b["status"] in ("Pending Approval", "Pending PO")][:2]
        sched = [b["tranId"] for b in bills if E.bill_state(b, P)[0] == "scheduled"][:2]
        paid = [b["tranId"] for b in bills if E.bill_state(b, P)[0] == "paid"][:2]
        out.append({"id": v["internalId"], "name": v["companyName"], "email": v["remittanceEmail"], "samples": {"in approval": pend, "scheduled": sched, "paid": paid}})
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


def ai_assist(body):
    """Everything the AI adds to one email: its summary, any risk it spotted (with the exact quote), and its written reply (fact-checked)."""
    tid = int(body["ticket_id"]); c, o = E.build_ctx(TK[tid], P), BY[tid]
    if not AI.available: return {"available": False, "error": "No Gemini key is set on the server."}
    r = E.ai_assist(AI, c, o["text"] if o["output_type"] == "draft_reply" else "")
    if not r: return {"available": True, "ok": False, "error": AI.last_error or "The AI did not answer."}
    rules, sig = E.rule_signals(c, P), r["signals"] or {}
    q = sig.get("_quotes") or {}
    extra = [{"flag": k, "quote": q[k]} for k in E.RISK_FLAGS if sig.get(k) and not rules.get(k) and k in q]
    seen = [{"flag": k, "quote": q.get(k)} for k in E.RISK_FLAGS if sig.get(k) and rules.get(k)]
    return {"available": True, "ok": True, "model": r["model"], "summary": r["summary"], "extra": extra, "confirmed": seen, "agree": not extra,
            "reply": r["reply"], "problems": r["problems"], "is_reply": o["output_type"] == "draft_reply", "same": bool(r["reply"]) and r["reply"].strip() == (o["text"] or "").strip()}


def ai_test():
    import time
    if not AI.available: return {"ok": False, "error": "No Gemini key is set on the server (GEMINI_API_KEY)."}
    AI._down_until = 0; t = time.time(); out = AI._generate("Reply with the single word OK.", None, 20)
    return {"ok": bool(out), "model": AI.model_used, "seconds": round(time.time() - t, 1), "error": None if out else AI.last_error, "calls": AI.calls, "cache_hits": AI.cache_hits}


# The outbox. A person approves a message, then a person presses Send. Tempo never sends anything by itself.
# Sending always delivers the message inside Tempo (the vendor sees it under Messages). It also goes out by email when mail settings are present:
#   SMTP_HOST, SMTP_PORT (587), SMTP_USER, SMTP_PASS, MAIL_FROM, and optionally MAIL_TEST_TO (send every email to this one address instead; use it for demos,
#   because the sample data only has made-up ".example" addresses that cannot receive mail).
import smtplib, ssl, uuid
from email.message import EmailMessage
SENT_FILE = os.path.join(A.STATE_DIR, "approved_replies.jsonl")
APPROVED_REPLIES = []
if os.path.exists(SENT_FILE): APPROVED_REPLIES = [json.loads(l) for l in open(SENT_FILE) if l.strip()]
for _e in APPROVED_REPLIES: _e.setdefault("id", uuid.uuid4().hex[:12])
MAIL_ON = bool(os.environ.get("SMTP_HOST") and os.environ.get("MAIL_FROM"))


def save_outbox():
    os.makedirs(A.STATE_DIR, exist_ok=True)
    open(SENT_FILE, "w").write("".join(json.dumps(x) + "\n" for x in APPROVED_REPLIES))


def email_out(to, subject, text, files=()):
    """Returns a short plain sentence about what happened to the email part. Never raises."""
    test_to = os.environ.get("MAIL_TEST_TO")
    if not MAIL_ON: return "Email is not connected, so it was delivered inside Tempo only."
    if to.lower().endswith(".example") and not test_to: return "This is a sample address that cannot receive email, so it was delivered inside Tempo only."
    try:
        m = EmailMessage(); m["From"] = os.environ["MAIL_FROM"]; m["To"] = test_to or to; m["Subject"] = subject
        m.set_content((f"[Demo: this would go to {to}]\n\n" if test_to else "") + text)
        for name, data in files:
            mt = "application/pdf" if name.endswith(".pdf") else "text/csv"; m.add_attachment(data, maintype=mt.split("/")[0], subtype=mt.split("/")[1], filename=name)
        with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", "587")), timeout=20) as srv:
            srv.starttls(context=ssl.create_default_context())
            if os.environ.get("SMTP_USER"): srv.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASS", ""))
            srv.send_message(m)
        return f"Emailed to {test_to or to}."
    except Exception as e:
        return f"The email could not be sent ({type(e).__name__}); it was delivered inside Tempo only."


import files as FILES


def reply_files(tid):
    """Files the sender asked for (remittance advice, a list of open invoices), built from the records. Only for a vendor's own items."""
    t, o = TK.get(tid), BY.get(tid)
    if not t or not o: return []
    c = E.build_ctx(t, P); vid = c.vendor_from_sender
    if not vid: return []
    kinds = FILES.wanted(t["subject"] + " " + " ".join(x["body"] for x in t["comments"]))
    out = []
    if "remittance" in kinds:
        for e in o["_evidence"]:
            b = P.bill_by_id.get(e.get("bill"))
            if b and b["entity"] == vid:
                r = FILES.remittance(b, P)
                if r: out.append(r)
    if "open" in kinds: out.append(FILES.open_items(vid, P, A.stage_of, A.KEYS))
    return out


def track_lines(d):
    """Tracking links for the invoices a vendor message is about (at most three)."""
    if not d.get("vendor"): return ""
    bills = [d["bill"]] if d.get("bill") else [e["bill"] for e in (BY.get(d.get("ticket_id")) or {}).get("_evidence", []) if "bill" in e]
    bills = [x for x in dict.fromkeys(bills) if x in P.bill_by_id and P.bill_by_id[x]["entity"] == d["vendor"]][:3]
    return "".join(f"Track invoice {P.bill_by_id[x]['tranId']} (sign in to view): {track_url(x)}\n" for x in bills)


def footer(d):
    """Added when a reply goes out, after it was approved and fact-checked: whether it was automatic, tracking links, a yes/no feedback link, and the way to a person."""
    return ("\n\n--\n" + ("This reply was sent automatically from our payment records.\n" if d.get("auto") else "") + track_lines(d)
            + f"Was this helpful? Yes: {A.SITE}/f/{d['id']}/y   No: {A.SITE}/f/{d['id']}/n\nTo talk to a person, just reply to this email.")


def deliver(d):
    """Put the reply where the sender will see it. An email that came in through Zendesk is answered on that same Zendesk
    ticket, so it lands in the sender's inbox in the thread they started. Anything else goes out by email when mail is set up.
    The vendor also always sees it under Messages on their Tempo page."""
    t = TK.get(d.get("ticket_id")); files = reply_files(t["id"]) if t else []
    d["attached"] = [n for n, _ in files]
    text = d["text"] + (("\n\nAttached: " + ", ".join(d["attached"])) if files else "") + footer(d)
    send_mail = lambda: email_out(d["to"], d["subject"], text, files) if files else email_out(d["to"], d["subject"], text)
    if t and t.get("_source") == "zendesk" and ZD.on:
        try: return ZD.reply(t["id"], text, files)
        except Exception as e: return f"Zendesk did not take the reply ({type(e).__name__}); " + send_mail()
    return send_mail()


def send_message(mid, who):
    """A person presses Send on an approved message. Only Finance can."""
    d = next((x for x in APPROVED_REPLIES if x["id"] == mid), None)
    if not d or not who or who["role"] != "ap": return {"ok": False, "message": "That message cannot be sent."}
    if d.get("sent_at"): return {"ok": True, "already": True, **d}
    log(who, "Sent a reply", f"{d['subject']} to {d['to']}")
    d.update({"status": "Sent", "sent_at": dt.datetime.now().isoformat(timespec="minutes").replace("T", " "), "sent_by": who.get("name") or "Reviewer", "delivery": deliver(d)})
    if d.get("vendor") and text_vendor(d["vendor"], f"Orchestra AP replied to you: \"{d['subject'][:60]}\". It is in your email and at {A.SITE}/vendor", "reply"): d["delivery"] += " The vendor was also texted."
    save_outbox()
    return {"ok": True, **d}


def feedback(mid, vote, note=None):
    """The yes/no link at the bottom of a reply. A 'no' with a note becomes a ticket for a person."""
    d = next((x for x in APPROVED_REPLIES if x["id"] == mid and x.get("sent_at")), None)
    if not d: return None
    if vote in ("y", "n") and not d.get("feedback"): d.update({"feedback": vote, "feedback_at": _now()}); save_outbox()
    if note and not d.get("feedback_note"):
        d["feedback_note"] = note[:2000]; save_outbox()
        r = intake({"sender": d["to"], "subject": "Not helpful: " + d["subject"][:150], "body": f"They said our reply did not help. What they need: {note[:2000]}"})
        if r.get("ok"):
            _, staff = team(); fixed = _load(OWNER_FILE, {}); fixed[str(r["items"][0]["id"])] = staff[0]["email"] if staff else ""
            os.makedirs(A.STATE_DIR, exist_ok=True); json.dump(fixed, open(OWNER_FILE, "w")); _memo.pop("owners", None)
    return d


def feedback_page(d, vote, sent=False):
    head = '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Thank you · Orchestra</title><link rel="stylesheet" href="/theme.css"><link rel="stylesheet" href="/app.css"></head><body><main style="max-width:560px;padding-top:72px;text-align:center">'
    esc = lambda x: (x or "").replace("&", "&amp;").replace("<", "&lt;")
    if not d: body = "<h1>That link has expired</h1><p class='sub'>Reply to our email and a person will help.</p>"
    elif vote == "y": body = "<h1>Thank you</h1><p class='sub'>Glad it helped. You can check every invoice any time on <a class='lnk' href='/vendor'>your Tempo page</a>.</p>"
    elif sent: body = "<h1>Thank you</h1><p class='sub'>A person on our team has your note and will reply by email.</p>"
    else: body = (f"<h1>Sorry it did not help</h1><p class='sub'>Tell us what you needed about “{esc(d['subject'])}” and a person will reply.</p>"
                  f"<form method='post' class='card' style='text-align:left'><textarea name='note' required style='min-height:130px' aria-label='What you needed'></textarea><button class='btn' style='margin-top:12px'>Send to a person</button></form>")
    return (head + body + "</main></body></html>").encode()


def vendor_messages(vid):
    return [{"subject": x["subject"], "text": x["text"], "at": x["sent_at"], "attached": x.get("attached") or []} for x in reversed(APPROVED_REPLIES) if x.get("vendor") == vid and x.get("sent_at")][:30]


_VENDOR_WORDS = " ".join(v["companyName"] for v in P.vendors).lower()
STAFF_IDS = sorted({n for e in P.employees for n in (f"{e['firstName']} {e['lastName']}".lower(), e["email"].lower(), (e.get("delegateEmail") or "").lower(),
                    e["lastName"].lower() if e["lastName"].lower() not in _VENDOR_WORDS else "") if n}, key=len, reverse=True)
def staff_named(text):
    """Employee names or emails in a message. Vendors may see an invoice's status, never who at Orchestra is handling or approving it."""
    t = (text or "").lower()
    return [n for n in STAFF_IDS if re.search(r"(?<![\w.@-])" + re.escape(n) + r"(?![\w-])", t)]


def approve_reply(tid, text, source, who):
    """A human-edited reply goes through the same fact checker as a machine draft: no date, reference or bank wording that is not in the records."""
    o = BY[tid]; text = (text or o["text"] or "").strip()[:6000]
    if o["output_type"] != "draft_reply" or not text: return None, []
    probs = E.validate({**o, "text": text}, P) if text != o["text"] else []
    if text != o["text"]: probs = probs + [f"it {x}" for x in E.check_style(text)]          # an edited reply must still read like one professional email
    c = E.build_ctx(TK[tid], P); vend = c.vendor_from_sender or next((P.bill_by_id[e["bill"]]["entity"] for e in o["_evidence"] if "bill" in e), None)
    if not c.emp and staff_named(text):
        probs = probs + ["It names someone at Orchestra (" + ", ".join(staff_named(text)) + "). Vendors see the status, not who is handling it: sign it from Accounts Payable."]
    if probs: return None, probs
    d = {"id": uuid.uuid4().hex[:12], "ticket_id": tid, "vendor": vend if not c.emp else None, "to": o["recipient"], "subject": "Re: " + TK[tid]["subject"], "text": text, "source": source if source in ("gemini", "standard", "edited") else "standard",
         "by": (who or {}).get("name") or "Reviewer", "at": dt.datetime.now().isoformat(timespec="minutes").replace("T", " "), "status": "Approved, ready to send"}
    APPROVED_REPLIES[:] = [x for x in APPROVED_REPLIES if x.get("ticket_id") != tid or x.get("sent_at")] + [d]
    save_outbox()
    return d, []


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


# ----------------------------------------------------------------------------- sign-in (Supabase Auth)
# Supabase checks the email + password. This server then decides what that person may see from ITS OWN records:
#   Finance staff -> the whole workspace ("ap") | any other active employee -> only their own approvals ("employee") | a vendor's remittance contact -> only that vendor ("vendor")
import urllib.request, urllib.error, time
SB_URL, SB_PUB = os.environ.get("SUPABASE_URL", "").rstrip("/"), os.environ.get("SUPABASE_PUBLISHABLE_KEY", "")
# One shared demo password for every account on file (staff and vendors). Checked here, so it does not depend on Supabase's
# password rules. Change it with SIGNIN_PASSWORD; set SIGNIN_PASSWORD=off to use only each person's Supabase password.
# Everyone signs in to their OWN account (their own email on file: staff or vendor) with the password "Tempo".
# Supabase passwords still work too. SIGNIN_PASSWORD changes it, or =off to require each person's own password.
# The demo account (username Tempo, password Test) is separate, for testing.
SHARED_PW = os.environ.get("SIGNIN_PASSWORD", "Tempo")
SHARED_ON = SHARED_PW.lower() != "off"
DEMO_ON = os.environ.get("DEMO_LOGIN", "on").lower() != "off"
DEMO_STAFF = os.environ.get("DEMO_STAFF_EMAIL", "ulla.abernathy@orchestra-mock.example").lower()
DEMO_VENDOR = os.environ.get("DEMO_VENDOR_EMAIL", "accounts@amberlinetranscrip.example").lower()
DEMO_EMPLOYEE = os.environ.get("DEMO_EMPLOYEE_EMAIL", "ben.merriweather@orchestra-mock.example").lower()
# Three easy demo accounts, one per kind of user, all with the password "demo". They open the same records as the people they stand for.
DEMO_PW = os.environ.get("DEMO_PASSWORD_EASY", "demo").lower()
DEMO_USERS = {"finance": DEMO_STAFF, "employee": DEMO_EMPLOYEE, "vendor": DEMO_VENDOR}
ACCOUNTS_ON = bool(SB_URL and SB_PUB)            # individual accounts with their own passwords
AUTH_ON = ACCOUNTS_ON or ((SHARED_ON or DEMO_ON) and bool(os.environ.get("HOST") or os.environ.get("RENDER")))
SESSION_HOURS = 12
VENDOR_LOGIN = {k.lower(): v for k, v in P.contact_vendor.items() if k.lower() not in P.emp_by_email}      # every contact on file for a vendor may sign in


def identity(email):
    """Map a signed-in email to a role using the records. Returns None if the email has no place in Tempo."""
    email = (email or "").strip().lower()
    e = P.emp_by_email.get(email)
    if e and str(e.get("isInactive", "")).upper() not in ("T", "TRUE"):
        return {"role": "ap" if e.get("department") == "Finance" else "employee", "id": e["internalId"], "email": email, "name": f"{e['firstName']} {e['lastName']}", "title": e.get("title", "")}
    if email in VENDOR_LOGIN:
        v = P.vendor_by_id[VENDOR_LOGIN[email]]
        return {"role": "vendor", "id": v["internalId"], "email": email, "name": v["companyName"], "title": "Vendor"}
    return None


def sb_password_login(email, password):
    """Ask Supabase to verify the password. Overridable in tests. Returns the verified email or raises."""
    req = urllib.request.Request(f"{SB_URL}/auth/v1/token?grant_type=password", data=json.dumps({"email": email, "password": password}).encode(),
                                 headers={"apikey": SB_PUB, "Content-Type": "application/json"}, method="POST")
    return json.load(urllib.request.urlopen(req, timeout=15))["user"]["email"]


def make_session(who):
    body = base64.urlsafe_b64encode(json.dumps({**who, "exp": int(time.time()) + SESSION_HOURS * 3600}).encode()).decode()
    return body + "." + hmac.new(SECRET, body.encode(), hashlib.sha256).hexdigest()


def read_session(cookie):
    try:
        body, sig = cookie.rsplit(".", 1)
        if not hmac.compare_digest(sig, hmac.new(SECRET, body.encode(), hashlib.sha256).hexdigest()): return None
        d = json.loads(base64.urlsafe_b64decode(body))
        return d if d["exp"] > time.time() and identity(d["email"]) else None      # re-checked against the records on every request
    except Exception:
        return None


_tries = C.defaultdict(list)
def login(body, ip):
    now = time.time(); _tries[ip] = [t for t in _tries[ip] if now - t < 300]
    if len(_tries[ip]) >= 8: log({"name": (body.get("email") or "")[:80]}, "Sign-in blocked", "too many wrong passwords from one address"); return 429, {"ok": False, "message": "Too many wrong passwords. Wait a few minutes."}, None
    email, pw = (body.get("email") or "").strip().lower(), body.get("password") or ""
    def bad_pw(): _tries[ip].append(now); log({"name": email[:80]}, "Wrong password"); return 401, {"ok": False, "message": "That email and password do not match. Check the email is typed exactly as it is on file."}, None      # only wrong passwords count toward the limit
    if not email or not pw: return bad_pw()
    # Demo account for presentations: username "Tempo", password "Test", on either side of the sign-in page.
    # Staff side opens Finance as Ulla Abernathy; vendor side opens Amberline Transcription. DEMO_LOGIN=off turns it off.
    if DEMO_ON and email in DEMO_USERS:                     # finance / employee / vendor, password demo: works from either side of the sign-in page
        if pw.strip().lower() != DEMO_PW: return bad_pw()
        return finish_login(DEMO_USERS[email], {**body, "as": None})
    if DEMO_ON and email == "tempo":
        if pw.strip().lower() != "test": return bad_pw()
        return finish_login(DEMO_VENDOR if body.get("as") == "vendor" else DEMO_STAFF, body)
    if SHARED_ON and hmac.compare_digest(pw.strip().lower().encode(), SHARED_PW.lower().encode()):
        verified = email if identity(email) else None
        if not verified: return 403, {"ok": False, "message": "We could not find that email on file. Check it is typed exactly as Orchestra has it."}, None
        return finish_login(verified, body)
    if not ACCOUNTS_ON:
        if SHARED_ON: return bad_pw()
        return 503, {"ok": False, "message": "Personal accounts are not set up on this server yet. To try Tempo, use the demo account below."}, None
    try:
        try: verified = sb_password_login(email, pw).lower()
        except urllib.error.HTTPError as e:
            if e.code not in (400, 401, 403, 422) or pw == pw.strip(): raise
            verified = sb_password_login(email, pw.strip()).lower()          # a pasted password often carries a stray space
    except urllib.error.HTTPError as e: return bad_pw() if e.code in (400, 401, 403, 422) else (502, {"ok": False, "message": "Sign-in service is not responding. Try again."}, None)
    except Exception: return 502, {"ok": False, "message": "Sign-in service is not responding. Try again."}, None
    return finish_login(verified, body)


def finish_login(verified, body):
    who = identity(verified)
    if not who: return 403, {"ok": False, "message": "This account has no access to Tempo."}, None
    door = body.get("as")          # which side of the sign-in page they chose
    if door == "staff" and who["role"] == "vendor":
        return 403, {"ok": False, "switch": "vendor", "message": "Sorry, we couldn’t find you as Orchestra staff. Are you a vendor instead?"}, None
    if door == "vendor" and who["role"] != "vendor":
        return 403, {"ok": False, "switch": "staff", "message": "Sorry, we couldn’t find you as a vendor. Do you work at Orchestra instead?"}, None
    log(who, "Signed in")
    return 200, {"ok": True, "role": who["role"], "name": who["name"], "go": "/vendor" if who["role"] == "vendor" else "/team"}, make_session(who)


# Approvals made in Tempo. Tempo is the place approvals happen: there is no other finance system connected.
# The data pack files on disk are never rewritten. Each approval is a signed, timestamped line in Tempo's own log, and the
# running app treats that invoice as Approved everywhere (approver's list, Finance, the vendor's page, the email it relates to).
APPR_FILE = os.path.join(A.STATE_DIR, "approvals.jsonl")
APPROVED, ORIG, LIVE_OUTBOX = {}, {}, []
BILL_TICKETS = C.defaultdict(set)      # invoice id -> emails that mention it
MY_TICKETS = C.defaultdict(set)        # employee email -> emails that involve them


import documents as DOC
DOCS = DOC.Store(A.STATE_DIR)


# Records from other systems (contract management, CRM), pushed through the middleware: {"contracts": [{"vendor": "3000", "status": "Signed",
# "signed": "2026-02-01", "entity": "Orchestra Studio LLC", "source": "Ironclad"}]}. They answer "is the contract really signed?" without asking around.
CONTRACT_FILE = os.path.join(A.STATE_DIR, "contracts.json")
try: CONTRACTS = json.load(open(CONTRACT_FILE))
except Exception: CONTRACTS = {}


def save_contracts(rows):
    n = 0
    for r in rows or []:
        vid = str(r.get("vendor") or r.get("vendor_id") or "")
        if vid in P.vendor_by_id:
            CONTRACTS[vid] = {k: str(r.get(k) or "")[:120] for k in ("status", "signed", "entity", "source", "name")}; n += 1
    if n: os.makedirs(A.STATE_DIR, exist_ok=True); json.dump(CONTRACTS, open(CONTRACT_FILE, "w"))
    return n


def doc_status(vid):
    v = P.vendor_by_id.get(str(vid)) or {}
    st = {**DOCS.checklist(vid, v.get("isPerson") == "T"), "vendor": v.get("companyName", ""), "vendor_id": str(vid)}
    c = CONTRACTS.get(str(vid))
    st["checks"] = [{"name": "Contract signed", "source": (c or {}).get("source") or "contract system",
                     "state": "unknown" if not c else "accepted" if c["status"].lower() in ("signed", "executed", "active") else "missing",
                     "detail": (f"{c['status']}" + (f" on {E.fdate(c['signed'])}" if c.get("signed") and re.match(r"\d{4}-\d\d-\d\d", c["signed"]) else "") + (f" · contracting entity {c['entity']}" if c.get("entity") else "")) if c else "Not connected yet. Push contract records through the middleware to show it here."}]
    if c and st["checks"][0]["state"] == "missing": st["complete"] = False
    return st


def doc_override(t):
    """An email asking what paperwork we need, with no invoice in it, gets the vendor's document checklist as its reply,
    instead of 'we could not find that invoice'. The engine's own result is kept underneath for the record."""
    o = BY[t["id"]]
    if o.get("_rule") not in ("not_on_file", "no_request", "unresolved", "documents") or any("bill" in e for e in o["_evidence"]) or o["flags"]: return
    c = E.build_ctx(t, P)
    if not c.vendor_from_sender or not DOC.is_doc_email(t["subject"] + " " + " ".join(x["body"] for x in t["comments"])): return
    st = doc_status(c.vendor_from_sender); v = P.vendor_by_id[c.vendor_from_sender]
    BY[t["id"]] = {**o, "output_type": "draft_reply", "_rule": "documents", "_engine_rule": o.get("_engine_rule", o["_rule"]), "recipient": c.sender,
                   "text": DOC.request_text(v["companyName"], st["missing"], A.SITE, st["needs_profile"]) if (st["missing"] or st["needs_profile"]) else
                           f"Hello {v['companyName']} team,\n\nThank you for checking. We have everything we need on file to pay you.\n\nKind regards,\nAccounts Payable"}


def index_ticket(t):
    doc_override(t)
    c, o = E.build_ctx(t, P), BY[t["id"]]
    if c.emp: MY_TICKETS[c.sender].add(t["id"])
    for cc in c.cc_emails:
        if cc in P.emp_by_email: MY_TICKETS[cc].add(t["id"])
    for b in ([P.bill_by_id[e["bill"]] for e in o["_evidence"] if "bill" in e] or c.bill_hits):
        BILL_TICKETS[b["internalId"]].add(t["id"])
        if A.stage_of(b, P) == 0: MY_TICKETS[E.approver_for(b, P)[1].lower()].add(t["id"])


def recompute():
    """Run every ticket through the engine again and rebuild what depends on it. Used after a sync changes the records."""
    res, aud = E.run(P.tickets, P)
    RESULTS[:], AUDIT[:] = res, aud
    BY.clear(); BY.update({r["ticket_id"]: r for r in res}); TK.clear(); TK.update({t["id"]: t for t in P.tickets})
    BILL_TICKETS.clear(); MY_TICKETS.clear()
    for t in P.tickets: index_ticket(t)
    _memo.clear()


for _t in P.tickets: index_ticket(_t)


def set_approved(bid, on):
    """Flip one invoice between waiting and approved inside the running app, then refresh everything that depends on it."""
    b = P.bill_by_id[bid]
    if on and bid not in ORIG:
        ORIG[bid] = (b["status"], b["approvalStatus"])
        b["approvalStatus"] = "Approved"
        if b["status"] == "Pending Approval": b["status"] = "Open"       # a Pending PO invoice still needs its purchase order
    elif not on and bid in ORIG:
        b["status"], b["approvalStatus"] = ORIG.pop(bid)
    for k in ("digests", "radar", "demo", "proactive", "directory"): _memo.pop(k, None)
    for tid in BILL_TICKETS[bid]:                                          # the email about this invoice now gets a new answer
        res, aud = E.run([TK[tid]], P); BY[tid] = res[0]
        RESULTS[next(i for i, r in enumerate(RESULTS) if r["ticket_id"] == tid)] = res[0]
        AUDIT[next(i for i, r in enumerate(AUDIT) if r["ticket_id"] == tid)] = aud[0]


def my_group(who):
    return next((x for x in memo("digests", lambda: A.approver_digests(P)) if x["email"].lower() == who["email"]), None)


# ----------------------------------------------------------------------------- payment calendar: the next run, the cut-off to make it, and bank holidays
from zoneinfo import ZoneInfo


def payment_calendar(today=None):
    cfg = RULES["payment_cutoff"]; tz = ZoneInfo(cfg["timezone"]); now = dt.datetime.now(tz)
    today = today or max(now.date(), E.SNAPSHOT)
    hol = {dt.date.fromisoformat(h["date"]): h["name"] for h in RULES["bank_holidays"]}
    busy = lambda d: d.weekday() < 5 and d not in hol
    runs = sorted({dt.date.fromisoformat(r["run_date"]) for r in P.runs if r["run_status"] == "Scheduled"})
    hh, mm = map(int, cfg["time"].split(":")); nxt = None
    for run in runs:
        cut = run
        for _ in range(cfg["business_days_before_run"]):
            cut -= dt.timedelta(days=1)
            while not busy(cut): cut -= dt.timedelta(days=1)
        cutoff = dt.datetime(cut.year, cut.month, cut.day, hh, mm, tzinfo=tz)
        if cutoff > now: nxt = (run, cutoff); break
    soon = [(d, n) for d, n in sorted(hol.items()) if today <= d <= today + dt.timedelta(days=14)]
    fmt = lambda d: d.strftime("%A, %B ") + str(d.day)
    out = {"today": today.isoformat(), "holidays": [{"date": d.isoformat(), "name": n, "label": f"{fmt(d)} is {n}: banks are closed and no payments go out."} for d, n in soon]}
    if nxt:
        run, cutoff = nxt; left = cutoff - now
        out.update({"run": run.isoformat(), "run_label": fmt(run), "cutoff": cutoff.isoformat(), "cutoff_label": f"{fmt(cutoff.date())}, {cutoff.strftime('%-I:%M %p').lower()} {cfg['timezone_label']}",
                    "hours_left": round(left.total_seconds() / 3600, 1)})
    return out


def my_work(who):
    g = my_group(who)
    bills = [{**b, "approved": None} for b in (g["bills"] if g else [])] + [{**v["row"], "approved": v["at"][:16].replace("T", " ")} for v in APPROVED.values() if v["by"] == who["email"]]
    for b in bills: b["emails"] = len(BILL_TICKETS[b["id"]])
    left = [b for b in bills if not b["approved"]]
    team_ages = [r["age"] for r in A.pending_rows(P)]
    return {"calendar": payment_calendar(), "median_wait": st.median([b["age"] for b in left]) if left else 0, "team_median_wait": st.median(team_ages) if team_ages else 0,
            "name": who["name"], "title": who["title"], "emails": len(MY_TICKETS[who["email"]]), "total": len(bills), "count": len(left), "done": len(bills) - len(left), "past_due": sum(1 for b in left if b["past_due"]),
            "amount": round(sum(b["amount"] for b in left)), "oldest": max([b["age"] for b in left] or [0]), "bills": bills}


def my_approve(body, who):
    """An approver approves (or takes back) invoices that are waiting on THEM. Anything else in the request is ignored."""
    g = my_group(who); mine = {b["id"]: b for b in (g["bills"] if g else [])}
    undo = bool(body.get("undo")); os.makedirs(A.STATE_DIR, exist_ok=True); n = 0
    with open(APPR_FILE, "a") as f:
        for bid in (body.get("bills") or [])[:200]:
            if undo and bid in APPROVED and APPROVED[bid]["by"] == who["email"]:
                d = {"bill": bid, "by": who["email"], "undo": True, "at": dt.datetime.now().isoformat(timespec="seconds")}; APPROVED.pop(bid); set_approved(bid, False)
            elif not undo and bid in mine:
                d = {"bill": bid, "by": who["email"], "name": who["name"], "at": dt.datetime.now().isoformat(timespec="seconds"), "undo": False, "row": mine[bid]}; APPROVED[bid] = d; set_approved(bid, True)
                if NS.on:
                    try: d["netsuite"] = NS.approve(bid)
                    except Exception as e: d["netsuite"] = f"Not written to NetSuite yet ({type(e).__name__}); it is recorded in Tempo."
                b = P.bill_by_id[bid]
                if A.stage_of(b, P) == 1:
                    body_ = stage_text(b, "approved")
                    if body_: text_vendor(b["entity"], body_, "approved")
                if "approved" in A.load_prefs().get(str(b["entity"]), []) and A.stage_of(b, P) == 1:       # the vendor asked to hear about this stage
                    note = A.vendor_notice(b, P, "approved")
                    if note: LIVE_OUTBOX.insert(0, {**note, "status": "DRAFT - not sent", "at": d["at"][:16].replace("T", " ")})
            else: continue
            f.write(json.dumps(d) + "\n"); n += 1; log(who, "Took back an approval" if undo else "Approved an invoice", P.bill_by_id[bid]["tranId"])
    return {"ok": True, "changed": n, **my_work(who)}


def can_see_ticket(who, tid):
    return bool(who) and (who["role"] == "ap" or (who["role"] == "employee" and tid in MY_TICKETS[who["email"]]))


def my_tickets(who):
    rows = []
    for t in P.tickets:
        if t["id"] not in MY_TICKETS[who["email"]]: continue
        c = E.build_ctx(t, P)
        rows.append({**ticket_row(t), "mine": "You sent this" if c.sender == who["email"] else "You are copied" if who["email"] in c.cc_emails else "About an invoice on your list"})
    return {"tickets": rows}


def my_invoice(who, bid):
    """Everything an approver needs about ONE invoice that is, or was, waiting on them. Refused for any other invoice."""
    row = next((b for b in my_work(who)["bills"] if b["id"] == bid), None)
    if not row: return None
    b = P.bill_by_id[bid]; line, _, _ = E.line_for(b, P)
    tix = [{**ticket_row(TK[i]), "verdict": verdict(BY[i])["title"]} for i in sorted(BILL_TICKETS[bid]) if i in TK]
    return {**row, "invoice": b["tranId"], "date": E.fdate(b["tranDate"]), "step": A.stage_of(b, P), "steps": A.STAGES, "line": line, "po": b.get("poNumber") or "", "memo": b.get("memo") or "", "entity": b.get("subsidiary") or "", "status": b["status"], "tickets": tix,
            "needs_po": bool(row["approved"]) and b["status"] == "Pending PO",
            "why": (f"This invoice is {row['past_due']} days past its due date. " if row["past_due"] else f"This invoice has been waiting {row['age']} days. ") + ("The vendor has already emailed to ask about it. " if tix else "") + "Until you approve it, the payment cannot be scheduled and nobody can give the vendor a date."}


# ----------------------------------------------------------------------------- manual lookup (Finance)
# If someone doubts the AI's judgement, they search the records themselves and see everything the decision was based on.
CATEGORY = {"status_paid": "Payment status: paid", "status_released": "Payment status: sent", "status_scheduled": "Payment status: scheduled", "status_approved_no_run": "Payment status: approved",
            "status_multi": "Payment status: several invoices", "not_on_file": "Invoice not on file", "not_on_file_linked": "Invoice not on file (asked before)", "holding_threat": "Escalation: threat",
            "holding_exec_cc": "Escalation: executive copied", "fraud": "Possible fraud", "early_or_fee": "Early payment or late fee", "paid_not_received": "Paid, but not received",
            "pending_to_approver": "Waiting on approver", "records_conflict": "Records disagree", "returned": "Payment returned", "unauthorized": "Sender not authorised", "duplicate": "Duplicate",
            "machine": "Automated message", "misrouted_ar": "Wrong team: Accounts Receivable", "misrouted_hr": "Wrong team: payroll/HR", "documents": "Documents to get paid", "no_reply": "No-reply sender", "no_request": "No request", "unresolved": "Unknown account"}


def bill_card(b):
    state, rec, _ = E.bill_state(b, P); nm, em, inact = E.approver_for(b, P)
    line, _, _ = E.line_for(b, P); ap = APPROVED.get(b["internalId"])
    return {"id": b["internalId"], "invoice": b["tranId"], "vendor": b["entityName"], "vendor_id": b["entity"], "amount": float(b["userTotal"]), "currency": b.get("currency") or "",
            "date": E.fdate(b["tranDate"]), "due": E.fdate(b["dueDate"]), "status": b["status"], "approval": b["approvalStatus"], "po": b.get("poNumber") or "", "memo": b.get("memo") or "",
            "entity": b.get("subsidiary") or "", "approver": nm, "approver_email": em, "delegate_for": inact or "", "state": state, "step": A.stage_of(b, P), "steps": A.STAGES, "line": line,
            "approved_in_tempo": {"by": ap["name"], "at": ap["at"][:16].replace("T", " ")} if ap else None, "why": why_stage(b),
            "payments": [{"id": p["internalId"], "date": E.fdate(p["tranDate"]), "method": p["paymentMethod"], "ref": p["referenceNumber"], "release": p["custbody_release_status"],
                          "released": E.fdate(p["custbody_released_date"]) if p.get("custbody_released_date") else "", "settled": E.fdate(p["custbody_settled_date"]) if p.get("custbody_settled_date") else "",
                          "failure": p.get("custbody_failure_reason") or ""} for p in P.pay_by_bill.get(b["internalId"], [])],
            "runs": [{"run": r["run_id"], "date": E.fdate(r["run_date"]), "status": r["run_status"]} for r in P.run_by_bill.get(b["internalId"], [])],
            "emails": [{**ticket_row(TK[i]), "category": CATEGORY.get(BY[i]["_rule"], BY[i]["_rule"])} for i in sorted(BILL_TICKETS[b["internalId"]]) if i in TK]}


def lookup(q):
    """Search by invoice number (any messy form), vendor name, or a contact email. Read-only."""
    q = (q or "").strip()[:200]
    if len(q) < 2: return {"q": q, "bills": [], "vendors": []}
    t = {"id": 0, "subject": "", "comments": [], "custom_fields": []}
    hits = {}
    for c in E.invoice_candidates(t, q, P) | {E.norm(q)}:
        for b in P.by_full.get(c, []) + (P.by_tail.get(c, []) if c.isdigit() and len(c) >= 4 else []): hits[b["internalId"]] = b
    ql = q.lower(); vids = []
    if "@" in ql and ql in P.contact_vendor: vids.append(P.contact_vendor[ql])
    vids += [v["internalId"] for v in P.vendors if ql in v["companyName"].lower() and v["internalId"] not in vids]
    vids += [x for x in E.fuzzy_vendors(q, P) if x not in vids]
    vendors = []
    for vid in vids[:5]:
        v = P.vendor_by_id[vid]; mine = [b for b in P.bills if b["entity"] == vid]
        cnt = C.Counter((A.KEYS[s] if s is not None else "review") for s in (A.stage_of(b, P) for b in mine))
        vendors.append({"docs": doc_status(vid), "id": vid, "name": v["companyName"], "contacts": sorted(k for k, x in P.contact_vendor.items() if x == vid), "terms": v.get("terms") or "", "total": len(mine), "counts": cnt,
                        "open": [{"id": b["internalId"], "invoice": b["tranId"], "status": b["status"], "step": A.stage_of(b, P), "due": E.fdate(b["dueDate"]), "amount": float(b["userTotal"])}
                                 for b in sorted(mine, key=lambda b: b["tranDate"], reverse=True) if A.stage_of(b, P) != 4][:30]})
    bills = sorted(hits.values(), key=lambda b: b["tranDate"], reverse=True)[:8]
    if not bills and len(vendors) == 0 and len(q) >= 3:
        bills = [b for b in P.bills if q.lower() in (b.get("memo") or "").lower() or q.lower() in (b.get("poNumber") or "").lower()][:8]
    return {"q": q, "bills": [bill_card(b) for b in bills], "vendors": vendors}


# ----------------------------------------------------------------------------- find anything (Finance): the Cmd+K search
# One box for every record Tempo can see: invoices (any messy number), vendors, emails in the inbox, and people.
# "Go into all the other software and find me what I need" becomes one keystroke.
def search(q):
    q = (q or "").strip()[:120]
    if len(q) < 2: return {"q": q, "items": []}
    ql, items = q.lower(), []
    L = lookup(q)
    for b in L["bills"][:6]:
        st = A.STAGES[b["step"]] if b.get("step") is not None else "Needs a person"
        items.append({"kind": "invoice", "id": b["id"], "title": b["invoice"], "sub": f"{b['vendor']} · {st} · ${b['amount']:,.2f}", "go": b["invoice"]})
    for v in L["vendors"][:4]:
        items.append({"kind": "vendor", "id": v["id"], "title": v["name"], "sub": f"{v['total']} invoices · {len(v['open'])} not yet paid", "go": v["name"]})
    for t in P.tickets:
        hay = f"{t['id']} {t['subject']} {t['via']['source']['from']['address']} {t['via']['source']['from'].get('name') or ''}".lower()
        if ql in hay:
            o = BY.get(t["id"]) or {}
            items.append({"kind": "email", "id": t["id"], "title": t["subject"], "sub": f"#{t['id']} · {t['via']['source']['from'].get('name') or t['via']['source']['from']['address']} · {BK_LABEL.get(bucket(o), '') if o else ''}"})
            if sum(1 for x in items if x["kind"] == "email") >= 6: break
    for p in people():
        if ql in p["name"].lower() or ql in p["email"]:
            items.append({"kind": "person", "id": p["email"], "title": p["name"], "sub": p.get("title") or "Orchestra"})
    return {"q": q, "items": items[:20]}
BK_LABEL = {"send": "Ready to send", "approver": "Waiting on approver", "decide": "Needs a decision", "fraud": "Possible fraud", "none": "No reply needed"}


# ----------------------------------------------------------------------------- new ticket intake (Finance)
# A pasted email, one ticket from the case's JSON format, or a whole file (Thursday's batch). Each one is classified by the same engine,
# then joins the inbox like any other ticket: verdict, Gemini summary and reply, proof, approve and send.
NEW = {}
INTAKE_FILE = os.path.join(A.STATE_DIR, "intake.jsonl")


def add_ticket(t, users=(), save=True):
    import time
    t0 = time.time()
    for u in users or []:
        if u.get("id") is not None and u["id"] not in P.users: P.users[u["id"]] = u
    if t["id"] in TK: return t["id"], False
    t.setdefault("custom_fields", []); t.setdefault("email_cc_ids", [])
    res, aud = E.run([t], P)
    P.tickets.insert(0, t); TK[t["id"]] = t; BY[t["id"]] = res[0]; RESULTS.append(res[0]); AUDIT.append(aud[0])
    index_ticket(t)
    NEW[t["id"]] = {"at": dt.datetime.now().isoformat(timespec="seconds"), "ms": round((time.time() - t0) * 1000)}; _memo.pop("owners", None)
    if save:
        os.makedirs(A.STATE_DIR, exist_ok=True); open(INTAKE_FILE, "a").write(json.dumps({"ticket": t, "users": list(users or [])}) + "\n")
    return t["id"], True


def classification(tid):
    t, o = TK[tid], BY[tid]; c = E.build_ctx(t, P)
    bills = [P.bill_by_id[e["bill"]] for e in o["_evidence"] if "bill" in e] or c.bill_hits[:3]
    vid = c.vendor_from_sender
    return {**ticket_row(t), "category": CATEGORY.get(o["_rule"], o["_rule"]), "verdict": verdict(o), "ms": NEW.get(tid, {}).get("ms"),
            "sender": {"address": c.sender, "known": bool(vid or c.emp), "who": P.vendor_by_id[vid]["companyName"] if vid else ("Orchestra employee" if c.emp else "Not on file")},
            "invoices": [{"invoice": b["tranId"], "vendor": b["entityName"], "step": A.stage_of(b, P), "status": b["status"]} for b in bills],
            "signals": [k for k, v in E.rule_signals(c, P).items() if v and k in ("bank_change", "sign_in_link", "lookalike_domain", "threat", "early_pay", "late_fee", "not_received", "machine", "no_reply_sender")]}


def intake(body):
    import itertools
    next_id = max(itertools.chain([50000], (k for k in TK if k < 900000))) + 1
    out = []
    if body.get("tickets") is not None or body.get("ticket") is not None:
        tickets = body.get("tickets") or [body["ticket"]]
        if not isinstance(tickets, list) or not tickets: return {"ok": False, "message": "The file has no tickets in it."}
        for t in tickets[:200]:
            if not isinstance(t, dict) or not t.get("comments") and not t.get("description"):
                continue
            t = copy.deepcopy(t)
            if not t.get("comments"): t["comments"] = [{"id": 1, "author_id": t.get("requester_id"), "public": True, "body": t.get("description", ""), "attachments": []}]
            if not isinstance(t.get("id"), int): t["id"] = next_id; next_id += 1
            if not t.get("via"):
                u = P.users.get(t.get("requester_id")) or next((u for u in body.get("users") or [] if u.get("id") == t.get("requester_id")), {})
                t["via"] = {"channel": "email", "source": {"from": {"address": u.get("email", ""), "name": u.get("name", "")}}}
            tid, fresh = add_ticket(t, body.get("users") or [])
            out.append({**classification(tid), "already": not fresh})
    else:
        sender, text = (body.get("sender") or "").strip().lower(), (body.get("body") or "").strip()
        if not sender or not text: return {"ok": False, "message": "Add who it is from and the message."}
        known = next((u for u in P.users.values() if (u.get("email") or "").lower() == sender), None)
        uid = known["id"] if known else 800000 + next_id
        users = [] if known else [{"id": uid, "name": body.get("name") or sender.split("@")[0], "email": sender, "role": "end-user"}]
        t = {"id": next_id, "subject": (body.get("subject") or "(no subject)")[:200], "description": text[:8000], "status": "new", "group": "Accounts Payable", "requester_id": uid, "email_cc_ids": [],
             "via": {"channel": "email", "source": {"from": {"address": sender, "name": body.get("name") or ""}}}, "created_at": dt.datetime.now().isoformat(timespec="seconds") + "Z",
             "custom_fields": [{"id": "linked_ticket_ids", "value": []}], "comments": [{"id": 1, "author_id": uid, "public": True, "body": text[:8000], "created_at": dt.datetime.now().isoformat(timespec="seconds") + "Z", "attachments": []}]}
        tid, _ = add_ticket(t, users); out.append({**classification(tid), "already": False})
    if not out: return {"ok": False, "message": "No tickets could be read from that file. It should look like the tickets.json in the data pack."}
    auto_answer([x["id"] for x in out if not x["already"]])
    for x in out: x["auto"] = any(r.get("ticket_id") == x["id"] and r.get("auto") for r in APPROVED_REPLIES)
    for k in ("digests", "radar"): _memo.pop(k, None)
    return {"ok": True, "items": out, "counts": dict(C.Counter(x["bucket"] for x in out))}


# ----------------------------------------------------------------------------- live sync (Zendesk, NetSuite, middleware push)
import connectors as CX, urllib.parse
ZD, NS = CX.Zendesk(), CX.NetSuite()
SYNC_KEY = os.environ.get("SYNC_KEY", "")
SYNC_FILE = os.path.join(A.STATE_DIR, "sync.json")
SYNC_MIN = max(1, int(os.environ.get("SYNC_MINUTES", "5") or 5))
SYNC = {"zendesk": {}, "netsuite": {}, "push": {}}
LOCK = threading.RLock()


def _cursor():
    try: return json.load(open(SYNC_FILE))
    except Exception: return {}


def apply_sync(records, tickets, source):
    """Fold fresh records and tickets into the running app. Tickets already in Tempo are updated (new replies in the thread);
    new ones join the inbox marked New. Approvals made in Tempo stay applied until the record itself catches up."""
    with LOCK:
        before = {b["internalId"]: A.stage_of(b, P) for b in P.bills if str(b["entity"]) in SMS} if SMS else {}
        n = P.merge(records or {})
        added = updated = 0; fresh = []
        for t in tickets or []:
            t.setdefault("custom_fields", []); t.setdefault("email_cc_ids", []); t.setdefault("_source", source)
            if t["id"] in TK:
                old = TK[t["id"]]
                if old.get("comments") != t.get("comments") or old.get("status") != t.get("status"): old.clear(); old.update(t); updated += 1
            else:
                P.tickets.insert(0, t); TK[t["id"]] = t; NEW[t["id"]] = {"at": dt.datetime.now().isoformat(timespec="seconds"), "ms": None, "source": source}; added += 1; fresh.append(t["id"])
        if n or added or updated:
            for bid in list(APPROVED):
                b = P.bill_by_id.get(bid)
                if b and b["approvalStatus"] != "Approved": ORIG.pop(bid, None); set_approved(bid, True)
            recompute()
            if before: text_stage_changes(before)
        for tid in fresh: file_attachments(TK[tid])
        auto = auto_answer(fresh)
    return {"records": n, "new_tickets": added, "updated_tickets": updated, "answered": auto}


def sync_source(name):
    src = {"zendesk": ZD, "netsuite": NS}[name]; st = SYNC[name]
    if not src.on: return None
    cur = _cursor(); since = cur.get(name) or time.time() - 30 * 86400; started = time.time()
    try:
        if name == "zendesk": tickets, users = src.fetch(since); got = apply_sync({"users": users}, tickets, "zendesk")
        else: got = apply_sync(src.fetch(since), [], "netsuite")
        cur[name] = started - 60                                  # small overlap so nothing slips between two syncs
        os.makedirs(A.STATE_DIR, exist_ok=True); json.dump(cur, open(SYNC_FILE, "w"))
        st.update({"ok": True, "at": _now(), "got": got, "error": None, "seconds": round(time.time() - started, 1)})
    except Exception as e:
        st.update({"ok": False, "at": _now(), "error": f"{type(e).__name__}: {str(e)[:200]}"})
    return st


def _now(): return dt.datetime.now().isoformat(timespec="seconds").replace("T", " ")


def sync_all():
    return {k: sync_source(k) for k in ("netsuite", "zendesk")}          # records first, so new emails are judged against fresh data


def sync_loop():
    while True:
        try: sync_all()
        except Exception: pass
        time.sleep(SYNC_MIN * 60)


def sync_push(body, key):
    if not SYNC_KEY or not hmac.compare_digest(key or "", SYNC_KEY): return 403, {"ok": False, "error": "Wrong or missing X-Tempo-Key."}
    contracts = save_contracts(body.get("contracts")) if isinstance(body, dict) else 0
    rec, tickets = CX.from_push({k: v for k, v in (body or {}).items() if k != "contracts"})
    got = apply_sync(rec, tickets, "push")
    if contracts: got["records"] = {**got["records"], "contracts": contracts}
    SYNC["push"].update({"ok": True, "at": _now(), "got": got})
    return 200, {"ok": True, **got}


# What each connection needs, and the exact clicks to get it. Finance can enter the values here; they are kept in STATE_DIR
# (secret values are never sent back to the browser). Values set in Render's Environment work too and survive restarts.
CONN_FILE = os.path.join(A.STATE_DIR, "connections.json")
ENV_AT_START = dict(os.environ)
F = lambda name, label, hint="", secret=False, optional=False: {"name": name, "label": label, "hint": hint, "secret": secret, "optional": optional}
CONNECTORS = {
    "zendesk": {"name": "Zendesk", "role": "Payment emails come in; replies go back on the same ticket, so they land in the sender's thread", "oauth": True,
        "any_of": [["ZENDESK_OAUTH_TOKEN"], ["ZENDESK_REFRESH_TOKEN"], ["ZENDESK_CLIENT_ID", "ZENDESK_CLIENT_SECRET"], ["ZENDESK_EMAIL", "ZENDESK_API_TOKEN"]], "fields": [
        F("ZENDESK_SUBDOMAIN", "Subdomain", "The part before .zendesk.com, e.g. orchestra"), F("ZENDESK_CLIENT_ID", "OAuth client: unique identifier", "From the OAuth client you create", optional=True),
        F("ZENDESK_CLIENT_SECRET", "OAuth client: secret", "", True, optional=True), F("ZENDESK_GROUP_ID", "AP group ID", "Only read this group's tickets", optional=True),
        F("ZENDESK_EMAIL", "Old way: Zendesk user email", "Only with an API token", optional=True), F("ZENDESK_API_TOKEN", "Old way: API token", "Retires April 30, 2027", True, optional=True)],
        "steps": ["In Zendesk, open Admin Center, then Apps and integrations, then APIs, then OAuth Clients, and press Add OAuth client.",
                  "Name it Tempo, set Client kind to Confidential, and add the Redirect URL shown below. Save, then copy the unique identifier and the secret (Zendesk shows the secret once).",
                  "Enter your subdomain, the identifier and the secret here, press Save and connect, then press Sign in with Zendesk. Approve Tempo in Zendesk and you come straight back, connected. Tempo keeps the token renewed.",
                  "To read only the AP group, add its group ID (Admin Center, People, Groups: the number at the end of the group's address).",
                  "API tokens still work until April 30, 2027, when Zendesk switches them off. Use the old-way boxes only as a stopgap."]},
    "netsuite": {"name": "NetSuite", "role": "Invoices, approvals, payments and payment runs; approvals made in Tempo are written back",
        "any_of": [["NETSUITE_CLIENT_ID", "NETSUITE_CERT_ID", "NETSUITE_PRIVATE_KEY"], ["NETSUITE_TOKEN"], ["NETSUITE_CONSUMER_KEY", "NETSUITE_CONSUMER_SECRET", "NETSUITE_TOKEN_ID", "NETSUITE_TOKEN_SECRET"]], "fields": [
        F("NETSUITE_ACCOUNT", "Account ID", "e.g. 1234567, or 1234567_SB1 for a sandbox"), F("NETSUITE_CLIENT_ID", "OAuth 2.0: client ID", "The integration record's client ID", optional=True),
        F("NETSUITE_CERT_ID", "OAuth 2.0: certificate ID", "From the M2M setup page", optional=True), {**F("NETSUITE_PRIVATE_KEY", "OAuth 2.0: private key", "Paste all of tempo_key.pem", True, optional=True), "multiline": True},
        F("NETSUITE_CONSUMER_KEY", "Old way: consumer key", "Token-based auth", True, optional=True), F("NETSUITE_CONSUMER_SECRET", "Old way: consumer secret", "", True, optional=True),
        F("NETSUITE_TOKEN_ID", "Old way: token ID", "", True, optional=True), F("NETSUITE_TOKEN_SECRET", "Old way: token secret", "", True, optional=True)],
        "steps": ["Setup, Company, Enable Features, SuiteCloud tab: tick REST Web Services and OAuth 2.0.",
                  "Setup, Integration, Manage Integrations, New: name it Tempo, tick Client Credentials (Machine to Machine) Grant and the REST Web Services scope, untick Token-Based Authentication, save, and copy the client ID.",
                  "Make a certificate on any computer: openssl req -x509 -newkey rsa:4096 -sha256 -keyout tempo_key.pem -out tempo_cert.pem -nodes -days 730 -subj \"/CN=Tempo\"",
                  "Setup, Integration, OAuth 2.0 Client Credentials (M2M) Setup, Create New: pick the user, a role with REST Web Services and view access to Vendors, Employees, Bills, Bill Payments and the payment-run record (plus edit on Bills so approvals are written back), the Tempo application, and upload tempo_cert.pem. Copy the certificate ID.",
                  "Your account ID is under Setup, Company, Company Information. Enter it with the client ID, certificate ID and the contents of tempo_key.pem, press Save and connect, then Test. Tempo renews its 60-minute token by itself.",
                  "Token-based auth (the old-way boxes) still works for existing setups, but from NetSuite 2027.1 new integrations cannot use it."]},
    "push": {"name": "Middleware", "role": "Celigo or any integration tool can push records straight to Tempo", "fields": [F("SYNC_KEY", "Push key", "Press Make a key", True)],
        "steps": ["Press Make a key, then Save and connect.", "In Celigo (or any integration tool), add an HTTP step that sends a POST to the address below, with the header X-Tempo-Key set to your key and Content-Type set to application/json.",
                  "Send records in the same shape as the case data, under any of these names: tickets, vendor_bills, bill_payments, payment_runs, vendors, employees, users.",
                  "Records from other systems can come the same way. Contracts from the contract management platform go under contracts, one per vendor: vendor (its NetSuite ID), status, signed date, contracting entity, and source.",
                  "Each push shows here with what changed. A push with the wrong key is refused."]},
    "slack": {"name": "Slack", "role": "Thread messages are posted to a channel, and /tempo INV-12345 shows where an invoice stands", "fields": [
        F("SLACK_WEBHOOK_URL", "Incoming webhook URL", "Starts with https://hooks.slack.com/", True), F("SLACK_SIGNING_SECRET", "Signing secret", "For the /tempo command", True, optional=True)],
        "steps": ["Go to api.slack.com/apps, press Create New App, choose From scratch, name it Tempo and pick your workspace.",
                  "Incoming Webhooks: turn it on, press Add New Webhook to Workspace, choose the channel, and copy the webhook URL.",
                  "Slash Commands, Create New Command: command /tempo, Request URL below, short description Where an invoice stands.",
                  "Basic Information, App Credentials: copy the Signing Secret.", "Install the app to your workspace, enter both values, press Save and connect, then Test. Test posts a hello to the channel."]},
    "sms": {"name": "Text messages", "role": "Vendors who add a mobile number get their updates by text, and can text an invoice number for its status", "fields": [
        F("TWILIO_ACCOUNT_SID", "Account SID", "Starts with AC"), F("TWILIO_AUTH_TOKEN", "Auth token", "", True), F("TWILIO_FROM", "Sending number", "e.g. +15125550100")],
        "steps": ["Sign up at twilio.com. In the Console, copy the Account SID and Auth Token from the home page.",
                  "Phone Numbers, Buy a number: pick one that can send SMS. In the US, register it for business texting (Messaging, Regulatory compliance, A2P 10DLC: a brand and one campaign); carriers block unregistered business texts.",
                  "Open the number, and under Messaging, set A message comes in to Webhook, HTTP POST, with the address below.",
                  "Enter the three values, press Save and connect, then Test. Vendors can now add their number on their Tempo page."]},
    "email": {"name": "Email", "role": "Sends replies by email when Zendesk is not connected", "fields": [
        F("SMTP_HOST", "Mail server", "smtp.gmail.com or smtp.office365.com"), F("SMTP_PORT", "Port", "Usually 587", optional=True), F("SMTP_USER", "Username", "Usually the full email address"),
        F("SMTP_PASS", "Password", "For Gmail, an app password", True), F("MAIL_FROM", "Send from", "e.g. ap@orchestra.com"), F("MAIL_TEST_TO", "Send everything to", "For demos: your own address, so no vendor is emailed", optional=True)],
        "steps": ["Use the AP mailbox's sign-in. Google Workspace: server smtp.gmail.com, port 587, and an app password (Google Account, Security, 2-Step Verification, App passwords). Microsoft 365: smtp.office365.com, port 587.",
                  "Send from is the address replies come from.", "For a demo, put your own address in Send everything to, so no real vendor is emailed.",
                  "Press Save and connect, then Test. Test only signs in to the mail server; it sends nothing."]},
    "gemini": {"name": "AI model", "role": "Reads each email and words the reply. Gemini by default, or any OpenAI-compatible model; its wording is used only if every fact matches the records", "fields": [
        F("GEMINI_API_KEY", "Gemini API key", "", True, optional=True), F("AI_BASE_URL", "Other model: base URL", "e.g. https://api.openai.com/v1", optional=True),
        F("AI_MODEL", "Other model: name", "e.g. the model your team uses", optional=True), F("AI_API_KEY", "Other model: API key", "", True, optional=True)],
        "steps": ["For Gemini: go to aistudio.google.com, press Get API key, then Create API key, and paste it in the first box.",
                  "To use a different model instead (OpenAI, Anthropic, Azure, or one Orchestra hosts), fill in its base URL, model name and key. Tempo is not tied to one AI company.",
                  "Press Save and connect, then Test. Whatever model you pick, the same fact checker throws away any reply that changes a date, number or reference."]},
}
SYNC_THREAD = {"on": False}


def _saved():
    try: return json.load(open(CONN_FILE))
    except Exception: return {}


def apply_connections():
    """Rebuild every connection from Render's settings plus anything saved in Tempo."""
    global ZD, NS, SYNC_KEY, SLACK_HOOK, SLACK_SECRET, MAIL_ON, AI, TW
    for k, v in _saved().items(): os.environ[k] = v
    ZD, NS, TW = CX.Zendesk(), CX.NetSuite(), CX.Twilio()
    SYNC_KEY, SLACK_HOOK, SLACK_SECRET = os.environ.get("SYNC_KEY", ""), os.environ.get("SLACK_WEBHOOK_URL", ""), os.environ.get("SLACK_SIGNING_SECRET", "")
    MAIL_ON = bool(os.environ.get("SMTP_HOST") and os.environ.get("MAIL_FROM"))
    AI = E.AIReader(cache_dir=os.path.join(ROOT, ".llm_cache"))
    if (ZD.on or NS.on) and not SYNC_THREAD["on"] and SYNC_THREAD.get("serving"):
        SYNC_THREAD["on"] = True; threading.Thread(target=sync_loop, daemon=True).start()


def save_connection(body, who):
    if not who or who["role"] != "ap": return {"ok": False, "message": "Only Finance can change connections."}
    c = CONNECTORS.get(body.get("key"))
    if not c: return {"ok": False, "message": "Unknown connection."}
    names = {f["name"] for f in c["fields"]}; saved = _saved()
    if body.get("disconnect"):
        for n in names:
            saved.pop(n, None)
            if n in ENV_AT_START: os.environ[n] = ENV_AT_START[n]
            else: os.environ.pop(n, None)
    else:
        for n, v in (body.get("values") or {}).items():
            v = str(v or "").strip()[:500]
            if n in names and v: saved[n] = v
        missing = [f["label"] for f in c["fields"] if not f["optional"] and not (saved.get(f["name"]) or os.environ.get(f["name"]))]
        have = lambda n: bool(saved.get(n) or os.environ.get(n))
        if c.get("any_of") and not any(all(have(n) for n in grp) for grp in c["any_of"]):
            missing.append("one way to sign in (see How to connect)")
        if missing: return {"ok": False, "message": "Still needed: " + ", ".join(missing) + "."}
    log(who, ("Disconnected " if body.get("disconnect") else "Changed connection: ") + c["name"], ", ".join(n for n in (body.get("values") or {}) if (body.get("values") or {}).get(n)))
    os.makedirs(A.STATE_DIR, exist_ok=True); json.dump(saved, open(CONN_FILE, "w"))
    try: os.chmod(CONN_FILE, 0o600)
    except Exception: pass
    apply_connections()
    return {"ok": True, **connections()}


def test_connection(body, who):
    if not who or who["role"] != "ap": return {"ok": False, "message": "Only Finance can test connections."}
    k = body.get("key")
    try:
        if k == "zendesk": return {"ok": ZD.on, "message": ZD.test() if ZD.on else "Not set up yet."}
        if k == "netsuite": return {"ok": NS.on, "message": NS.test() if NS.on else "Not set up yet."}
        if k == "gemini":
            r = ai_test(); return {"ok": r["ok"], "message": f"Answered in {r['seconds']} s ({r['model']})." if r["ok"] else "Not answering: " + str(r["error"])}
        if k == "slack":
            if not SLACK_HOOK: return {"ok": False, "message": "Not set up yet."}
            CX._http("POST", SLACK_HOOK, body={"text": "Tempo is connected to this channel. Thread messages will appear here."}, timeout=10); return {"ok": True, "message": "Posted a hello to the channel."}
        if k == "email":
            if not MAIL_ON: return {"ok": False, "message": "Not set up yet."}
            with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", "587") or 587), timeout=20) as srv:
                srv.starttls(context=ssl.create_default_context())
                if os.environ.get("SMTP_USER"): srv.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASS", ""))
            return {"ok": True, "message": "Signed in to the mail server. Nothing was sent."}
        if k == "sms": return {"ok": TW.on, "message": TW.test() if TW.on else "Not set up yet."}
        if k == "push": return {"ok": bool(SYNC_KEY), "message": "Ready. Pushes with this key are accepted." if SYNC_KEY else "Make a key first."}
    except urllib.error.HTTPError as e:
        return {"ok": False, "message": f"Refused ({e.code}). Check the values: {e.reason}."}
    except Exception as e:
        return {"ok": False, "message": f"Could not connect ({type(e).__name__}: {str(e)[:160]})."}
    return {"ok": False, "message": "Unknown connection."}


# Zendesk OAuth sign-in: Finance presses Sign in with Zendesk, approves Tempo in Zendesk, and comes back connected.
ZD_REDIRECT = lambda: A.SITE + "/api/oauth/zendesk/callback"


def zd_oauth_start(who):
    if not who or who["role"] != "ap": return None
    cid, sub = os.environ.get("ZENDESK_CLIENT_ID"), os.environ.get("ZENDESK_SUBDOMAIN")
    if not (cid and (sub or os.environ.get("ZENDESK_BASE_URL"))): return None
    base = (os.environ.get("ZENDESK_BASE_URL") or f"https://{sub}.zendesk.com").rstrip("/")
    st = f"{int(time.time())}." + hmac.new(SECRET, f"zd{int(time.time())}".encode(), hashlib.sha256).hexdigest()[:24]
    return f"{base}/oauth/authorizations/new?" + urllib.parse.urlencode({"response_type": "code", "client_id": cid, "redirect_uri": ZD_REDIRECT(), "scope": "read write", "state": st})


def zd_oauth_finish(q, who):
    """Swap the one-time code for tokens and keep them like any other saved connection value."""
    if not who or who["role"] != "ap": return "Only Finance can connect Zendesk."
    try: ts, sig = (q.get("state") or "").split(".")
    except ValueError: return "That sign-in link is not valid. Start again from Connections."
    if not hmac.compare_digest(sig, hmac.new(SECRET, f"zd{ts}".encode(), hashlib.sha256).hexdigest()[:24]) or time.time() - int(ts) > 900: return "That sign-in link has expired. Start again from Connections."
    if q.get("error"): return "Zendesk said: " + q.get("error_description", q["error"])[:200]
    base = (os.environ.get("ZENDESK_BASE_URL") or f"https://{os.environ.get('ZENDESK_SUBDOMAIN')}.zendesk.com").rstrip("/")
    try:
        d = CX._http("POST", f"{base}/oauth/tokens", body={"grant_type": "authorization_code", "code": q.get("code", ""), "client_id": os.environ.get("ZENDESK_CLIENT_ID"),
                                                          "client_secret": os.environ.get("ZENDESK_CLIENT_SECRET"), "redirect_uri": ZD_REDIRECT(), "scope": "read write"})
    except Exception as e: return f"Zendesk did not accept the sign-in ({type(e).__name__})."
    saved = _saved(); saved["ZENDESK_OAUTH_TOKEN"] = d["access_token"]
    if d.get("refresh_token"): saved["ZENDESK_REFRESH_TOKEN"] = d["refresh_token"]
    os.makedirs(A.STATE_DIR, exist_ok=True); json.dump(saved, open(CONN_FILE, "w"))
    try: os.chmod(CONN_FILE, 0o600)
    except Exception: pass
    apply_connections(); log(who, "Connected Zendesk with OAuth")
    return None


def connections():
    src = "Live" if (ZD.on or NS.on or SYNC["push"].get("at")) else "Sample data pack"
    on = {"zendesk": ZD.on, "netsuite": NS.on, "push": bool(SYNC_KEY), "slack": bool(SLACK_HOOK), "sms": TW.on, "email": MAIL_ON, "gemini": AI.available}
    saved = _saved(); items = []
    for key, c in CONNECTORS.items():
        fields = [{**f, "set": bool(os.environ.get(f["name"])), "value": "" if f["secret"] else os.environ.get(f["name"], ""), "here": f["name"] in saved} for f in c["fields"]]
        items.append({"key": key, "name": c["name"], "role": c["role"], "on": on[key], **SYNC.get(key, {}), "fields": fields, "steps": c["steps"], "saved_here": any(f["here"] for f in fields),
                      "auth": {"zendesk": ZD.auth, "netsuite": NS.auth}.get(key, ""), "notice": {"zendesk": ZD.notice, "netsuite": NS.notice}.get(key, ""),
                      "oauth": bool(c.get("oauth")), "can_sign_in": bool(c.get("oauth") and os.environ.get("ZENDESK_CLIENT_ID") and os.environ.get("ZENDESK_CLIENT_SECRET"))})
    return {"source": src, "minutes": SYNC_MIN, "tickets": len(P.tickets), "bills": len(P.bills), "items": items, "site": A.SITE,
            "urls": {"push": "/api/sync/push", "slack": "/api/slack/command", "sms": "/api/sms/inbound", "zendesk": "/api/oauth/zendesk/callback"}}


# ----------------------------------------------------------------------------- answer verified status emails automatically (Finance switches this on)
# Only when every fact in the reply is in the records and nothing about the email needs judgement. Everything else waits for a person.
SETTINGS_FILE = os.path.join(A.STATE_DIR, "settings.json")
AUTO_RULES = set(RULES["answer_automatically"])


def settings():
    try: return {"auto_send": False, **json.load(open(SETTINGS_FILE))}
    except Exception: return {"auto_send": False}


def save_settings(body, who):
    if not who or who["role"] != "ap": return {"ok": False}
    log(who, "Turned automatic answers " + ("on" if body.get("auto_send") else "off"))
    cur = settings(); cur["auto_send"] = bool(body.get("auto_send")); cur["changed_by"] = who.get("name"); cur["changed_at"] = _now()
    os.makedirs(A.STATE_DIR, exist_ok=True); json.dump(cur, open(SETTINGS_FILE, "w"))
    return {"ok": True, **cur}


def auto_ok(tid):
    """Can this email be answered without a person? Every condition must hold."""
    o, t = BY[tid], TK[tid]; c = E.build_ctx(t, P)
    val = next((a["validator"] for a in AUDIT if a["ticket_id"] == tid), None)
    return (o["output_type"] == "draft_reply" and o["_rule"] in AUTO_RULES and not o["flags"] and not o["priority"] and (val == "ok" or val == [])
            and bool(c.vendor_from_sender) and not any(E.rule_signals(c, P).get(k) for k in ("bank_change", "sign_in_link", "lookalike_domain", "threat", "not_received")))


TEMPO = {"role": "ap", "name": "Tempo (automatic)", "email": ""}


def auto_answer(tids):
    """Called for brand-new emails only. Returns how many were answered."""
    if not settings()["auto_send"]: return 0
    n = 0; _memo.pop("owners", None)
    for tid in tids:
        if tid in TK and auto_ok(tid) and not any(x.get("ticket_id") == tid for x in APPROVED_REPLIES):
            d, probs = approve_reply(tid, None, "standard", TEMPO)
            if d and not probs: d["auto"] = True; send_message(d["id"], TEMPO); n += 1
    return n


# ----------------------------------------------------------------------------- threads: team conversations, each about one invoice, email or vendor
# Replaces the side emails and DMs ("why is this one held?") with one thread per topic that anyone involved can read later.
# The approver of an invoice is added to its thread automatically; @First Last adds anyone else. Mirrors to Slack when set up.
THREAD_FILE = os.path.join(A.STATE_DIR, "threads.json")
SEEN_FILE = os.path.join(A.STATE_DIR, "threads_seen.json")
SLACK_HOOK, SLACK_SECRET = os.environ.get("SLACK_WEBHOOK_URL", ""), os.environ.get("SLACK_SIGNING_SECRET", "")
def _load(f, d):
    try: return json.load(open(f))
    except Exception: return d
THREADS, SEEN = _load(THREAD_FILE, []), _load(SEEN_FILE, {})


def save_threads():
    os.makedirs(A.STATE_DIR, exist_ok=True); json.dump(THREADS, open(THREAD_FILE, "w")); json.dump(SEEN, open(SEEN_FILE, "w"))


def people():
    return [{"email": e["email"].lower(), "name": f"{e['firstName']} {e['lastName']}", "title": e.get("title", ""), "dept": e.get("department", "")}
            for e in P.employees if str(e.get("isInactive", "")).upper() not in ("T", "TRUE")]


def mentions(text):
    t = (text or "").lower()
    return [p["email"] for p in people() if "@" + p["name"].lower() in t or "@" + p["email"] in t]


def topic_of(kind, ref):
    """Work out what a thread is about, and the facts Tempo opens it with."""
    ref = str(ref or "").strip()
    if kind == "ticket" and ref.isdigit() and int(ref) in TK:
        t = TK[int(ref)]; o = BY[t["id"]]; v = verdict(o)
        who = [E.approver_for(P.bill_by_id[e["bill"]], P)[1].lower() for e in o["_evidence"] if "bill" in e and A.stage_of(P.bill_by_id[e["bill"]], P) == 0]
        return {"kind": "ticket", "ref": t["id"], "label": t["subject"]}, f"Email from {t['via']['source']['from'].get('address', '')}. Tempo's call: {v['title'].rstrip('.')}. {v['why']}", [x for x in who if x]
    if kind in ("invoice", "auto") and ref:
        r = lookup(ref)
        if r["bills"]:
            b = r["bills"][0]; who = [b["approver_email"].lower()] if b["approver_email"] and b["step"] == 0 else []
            fact = f"Invoice {b['invoice']} from {b['vendor']}, {b['status']}. " + (f"Waiting on {b['approver']} to approve. " if b["step"] == 0 else "") + (b["line"] or "") + (f" The vendor has emailed {len(b['emails'])} time(s) about it." if b["emails"] else "")
            return {"kind": "invoice", "ref": b["id"], "label": f"{b['invoice']} · {b['vendor']}"}, fact, who
        if r["vendors"]:
            v = r["vendors"][0]; return {"kind": "vendor", "ref": v["id"], "label": v["name"]}, f"{v['name']}: {v['total']} invoices on file.", []
    return {"kind": "general", "ref": "", "label": (ref or "General")[:80]}, "", []


def can_see_thread(who, th):
    return bool(who) and (who["role"] == "ap" or who.get("email") in th["people"])


def slack_post(th, m):
    if not SLACK_HOOK: return
    link = f"{A.SITE}/team#threads/{th['id']}"
    body = {"text": f"*{th['topic']['label']}* · {m['name']}: {m['text']}\n<{link}|Open in Tempo>"}
    threading.Thread(target=CX._http, args=("POST", SLACK_HOOK), kwargs={"body": body, "timeout": 10}, daemon=True).start()


def thread_post(th, who, text, source="tempo"):
    text = (text or "").strip()[:4000]
    if not text: return None
    m = {"id": uuid.uuid4().hex[:10], "by": who.get("email", ""), "name": who.get("name") or "Someone", "at": _now(), "text": text, "source": source}
    th["msgs"].append(m); th["updated"] = m["at"]
    for e in mentions(text):
        if e not in th["people"]: th["people"].append(e)
    if who.get("email"): SEEN.setdefault(who["email"], {})[th["id"]] = len(th["msgs"])
    save_threads()
    if source != "slack":
        try: slack_post(th, m)
        except Exception: pass
    return m


def thread_new(body, who):
    if not who or who["role"] not in ("ap", "employee"): return {"ok": False, "message": "Sign in again."}
    topic, fact, auto = topic_of(body.get("kind") or "auto", body.get("ref"))
    if topic["kind"] != "general":
        old = next((t for t in THREADS if t["topic"]["kind"] == topic["kind"] and str(t["topic"]["ref"]) == str(topic["ref"]) and not t.get("resolved")), None)
        if old:
            if who.get("email") and who["email"] not in old["people"]: old["people"].append(who["email"])
            if body.get("text"): thread_post(old, who, body["text"])
            return {"ok": True, "id": old["id"]}
    th = {"id": uuid.uuid4().hex[:10], "topic": topic, "by": who.get("email", ""), "at": _now(), "updated": _now(), "people": [x for x in [who.get("email")] + auto if x], "msgs": [], "resolved": False}
    if fact: th["msgs"].append({"id": uuid.uuid4().hex[:10], "by": "", "name": "Tempo", "at": th["at"], "text": fact, "source": "tempo"})
    THREADS.insert(0, th)
    if body.get("text"): thread_post(th, who, body["text"])
    else: save_threads()
    return {"ok": True, "id": th["id"]}


PO_RE = re.compile(r"\bP\.?O\.?\s*(?:number|num|no\.?|#)?\s*(?:is|=|:|#|-)?\s*([A-Z]{0,4}-?\d{3,}[A-Z0-9-]*)", re.I)


def waiting_on(th):
    """Who a thread is waiting on: the people the last message asked (by @name), or the approver if nobody has heard from them."""
    msgs = [m for m in th["msgs"] if m["name"] != "Tempo"]
    if not msgs: return None
    last = msgs[-1]; asked = [e for e in mentions(last["text"]) if e != last["by"]]
    if not asked and th["topic"]["kind"] == "invoice":
        asked = [e for e in th["people"] if e != last["by"] and e != th["by"] and not any(m["by"] == e for m in msgs)]
    if not asked or th.get("resolved"): return None
    names = {p["email"]: p["name"] for p in people()}
    try: hrs = (dt.datetime.now() - dt.datetime.fromisoformat(last["at"])).total_seconds() / 3600
    except Exception: hrs = 0
    return {"names": [names.get(e, e) for e in asked], "since": last["at"], "hours": round(hrs, 1)}


def record_suggestion(th):
    """A fact said in conversation that the record does not have yet. Today: a PO number for an invoice still missing one."""
    if th["topic"]["kind"] != "invoice": return None
    b = P.bill_by_id.get(str(th["topic"]["ref"]))
    if not b: return None
    for m in reversed(th["msgs"]):
        if m["name"] == "Tempo": continue
        dash = re.search(r"\b(P\.?O\.?-\d{3,}[A-Z0-9-]*)", m["text"], re.I); hit = PO_RE.search(m["text"])
        val = dash.group(1).replace(".", "").upper() if dash else hit.group(1).upper() if hit else None          # keep "PO-77120" as written
        if val and val != (b.get("poNumber") or "").upper() and not any(x.get("applied") == val for x in th["msgs"]):
            return {"field": "PO number", "value": val, "current": b.get("poNumber") or "", "from": m["name"], "invoice": b["tranId"], "pending_po": b["status"] == "Pending PO"}
    return None


def thread_apply(body, who):
    """Finance accepts a suggested record update from a thread: it is written to the invoice (and to NetSuite when connected) and noted in the thread."""
    th = next((t for t in THREADS if t["id"] == body.get("id")), None)
    if not th or not who or who["role"] != "ap": return {"ok": False, "message": "Only Finance can update a record."}
    sug = record_suggestion(th)
    if not sug or sug["value"] != str(body.get("value", "")).upper(): return {"ok": False, "message": "That suggestion has changed. Open the thread again."}
    b = P.bill_by_id[str(th["topic"]["ref"])]; b["poNumber"] = sug["value"]; note = ""; log(who, "Updated a record from a thread", f"PO {sug['value']} on {b['tranId']}")
    if NS.on:
        try:
            url = f"{NS.base}/services/rest/record/v1/vendorBill/{b['internalId']}"; CX._http("PATCH", url, NS._auth("PATCH", url), {"otherRefNum": sug["value"]}); note = " and in NetSuite"
        except Exception as e: note = f" (NetSuite did not take it: {type(e).__name__}; it is saved in Tempo)"
    m = thread_post(th, who, f"Added PO number {sug['value']} to {b['tranId']} in the record{note}.")
    if m: m["applied"] = sug["value"]; save_threads()
    for tid in BILL_TICKETS[b["internalId"]]:
        res, aud = E.run([TK[tid]], P); BY[tid] = res[0]
    return {"ok": True, **thread_get(th["id"], who)}


def thread_list(who):
    seen = SEEN.get((who or {}).get("email", ""), {})
    out = []
    for t in THREADS:
        if not can_see_thread(who, t): continue
        last = t["msgs"][-1] if t["msgs"] else None
        unread = sum(1 for m in t["msgs"][seen.get(t["id"], 0):] if m["by"] != who.get("email"))
        out.append({"id": t["id"], "topic": t["topic"], "updated": t["updated"], "resolved": t["resolved"], "count": len(t["msgs"]), "unread": unread if who.get("email") else 0, "waiting": waiting_on(t),
                    "last": {"name": last["name"], "text": last["text"][:140]} if last else None, "people": len(t["people"])})
    out.sort(key=lambda x: x["updated"], reverse=True); out.sort(key=lambda x: x["resolved"])      # open threads first, newest first
    return {"threads": out, "unread": sum(x["unread"] for x in out), "people": people(), "slack": bool(SLACK_HOOK)}


def thread_get(tid, who):
    th = next((t for t in THREADS if t["id"] == tid), None)
    if not th or not can_see_thread(who, th): return None
    if who.get("email") and th["msgs"]: SEEN.setdefault(who["email"], {})[tid] = len(th["msgs"]); save_threads()
    names = {p["email"]: p["name"] for p in people()}
    return {**th, "people": [{"email": e, "name": names.get(e, e)} for e in th["people"]], "waiting": waiting_on(th), "suggestion": record_suggestion(th) if who.get("role") == "ap" else None}


def thread_act(body, who):
    th = next((t for t in THREADS if t["id"] == body.get("id")), None)
    if not th or not can_see_thread(who, th): return {"ok": False}
    if "resolved" in body: th["resolved"] = bool(body["resolved"]); thread_post(th, who, "Marked this resolved." if th["resolved"] else "Reopened this.")
    elif body.get("add"):
        e = body["add"].lower()
        if e in {p["email"] for p in people()} and e not in th["people"]: th["people"].append(e); save_threads()
    else: thread_post(th, who, body.get("text"))
    return {"ok": True, **thread_get(th["id"], who)}


def slack_command(raw, headers):
    """/tempo in Slack. Checked with Slack's signing secret. '/tempo INV-95020' shows where an invoice stands;
    '/tempo note INV-95020 text' adds a note to that invoice's thread in Tempo."""
    ts = headers.get("X-Slack-Request-Timestamp", "0")
    sig = "v0=" + hmac.new(SLACK_SECRET.encode(), f"v0:{ts}:".encode() + raw, hashlib.sha256).hexdigest()
    if not SLACK_SECRET or not ts.isdigit() or abs(time.time() - int(ts)) > 300 or not hmac.compare_digest(sig, headers.get("X-Slack-Signature", "")):
        return 401, {"text": "Not signed by Slack."}
    f = dict(urllib.parse.parse_qsl(raw.decode()))
    words = (f.get("text") or "").strip().split(None, 2)
    if not words or words[0].lower() == "help":
        return 200, {"response_type": "ephemeral", "text": "`/tempo INV-95020` shows where an invoice stands. `/tempo note INV-95020 your note` adds a note to its thread in Tempo."}
    if words[0].lower() == "note" and len(words) == 3:
        r = thread_new({"kind": "invoice", "ref": words[1]}, {"role": "ap", "email": "", "name": "Tempo"})
        th = next(t for t in THREADS if t["id"] == r["id"])
        thread_post(th, {"email": "", "name": (f.get("user_name") or "Slack") + " (Slack)"}, words[2], source="slack")
        return 200, {"response_type": "in_channel", "text": f"Added to the {th['topic']['label']} thread in Tempo."}
    r = lookup(" ".join(words))
    if not r["bills"]: return 200, {"response_type": "ephemeral", "text": f"Nothing in the records matches “{' '.join(words)}”."}
    b = r["bills"][0]; stage = (A.STAGES[b["step"]] if b["step"] is not None else "Needs a person")
    return 200, {"response_type": "ephemeral", "text": f"*{b['invoice']}* · {b['vendor']} · {stage}\n{b['line'] or 'A person needs to check the records.'}" + (f"\nWaiting on {b['approver']}." if b["step"] == 0 else "")}


# ----------------------------------------------------------------------------- documents vendors must have on file before they can be paid
def vendor_docs(body, who):
    vid = vendor_id(body, who)
    if not vid: return {"ok": False, "message": "Please sign in again."}
    if body.get("profile"): DOCS.set_profile(vid, body["profile"])
    return {"ok": True, **{k: v for k, v in doc_status(vid).items() if k != "checks"}}          # internal checks (contracts) stay internal


def doc_request(body, who):
    """Finance asks a vendor for everything missing, in one message. Delivered like any approved reply."""
    vid = str(body.get("vendor") or "")
    if not who or who["role"] != "ap" or vid not in P.vendor_by_id: return {"ok": False}
    st = doc_status(vid); v = P.vendor_by_id[vid]
    if not st["missing"] and not st["needs_profile"]: return {"ok": False, "message": "Nothing is missing."}
    d = {"id": uuid.uuid4().hex[:12], "ticket_id": body.get("ticket_id"), "vendor": vid, "to": v["remittanceEmail"], "subject": "Documents we need to pay you",
         "text": DOC.request_text(v["companyName"], st["missing"], A.SITE, st["needs_profile"]), "source": "standard", "by": who.get("name") or "Reviewer", "at": _now(), "status": "Approved, ready to send", "kind": "documents"}
    APPROVED_REPLIES.append(d); save_outbox()
    return {"ok": True, **send_message(d["id"], who)}


def file_attachments(t):
    """W-9s and bank letters that arrive attached to an email are filed against the vendor for AP to review."""
    c = E.build_ctx(t, P); vid = c.vendor_from_sender
    if not vid: return
    for cm in t.get("comments") or []:
        for a in cm.get("attachments") or []:
            kind = DOC.guess_type(a.get("file_name"))
            if kind and a.get("url"): DOCS.note_email_attachment(vid, kind, a["file_name"], a["url"], c.sender)


def approved_queue():
    return {"items": sorted(({"bill": v["row"]["bill"], "vendor": v["row"]["vendor"], "amount": v["row"]["amount"], "by": v["name"], "at": v["at"][:16].replace("T", " ")} for v in APPROVED.values()), key=lambda x: x["at"], reverse=True)}


def vendor_login(body):
    vid = P.contact_vendor.get((body.get("email") or "").strip().lower())
    if not vid: return {"ok": False, "message": "We could not match that email to a vendor on file. Please contact Accounts Payable."}
    return {"ok": True, "token": vtoken(vid), "vendor": P.vendor_by_id[vid]["companyName"]}


def vendor_id(body, who):
    """Which vendor may this request see? A vendor: only their own. Finance staff: any, for preview. No sign-in configured (local demo): the demo token."""
    if who and who["role"] == "vendor": return who["id"]
    if who and who["role"] == "ap" and body.get("as") in P.vendor_by_id: return body["as"]
    if not AUTH_ON: return vid_of(body.get("token"))
    return None


def record_updated(b):
    """When this invoice's record last changed: NetSuite's own date when synced, otherwise the latest dated event on it."""
    if b.get("lastModified"): return b["lastModified"][:10]
    ds = [b["tranDate"]] + [x for p in P.pay_by_bill.get(b["internalId"], []) for x in (p.get("tranDate"), p.get("custbody_released_date"), p.get("custbody_settled_date")) if x]
    ds += [r["run_date"] for r in P.run_by_bill.get(b["internalId"], []) if r.get("run_date")]
    ap = APPROVED.get(b["internalId"])
    if ap: ds.append(ap["at"][:10])
    return max(d for d in ds if d)


def vendor_ask(body, who):
    """A vendor asks about ONE invoice from their page. It arrives in the AP inbox like an email, with the invoice already named,
    so nobody has to work out who they are or which invoice they mean."""
    vid = vendor_id(body, who); b = P.bill_by_id.get(str(body.get("id")))
    if not vid or not b or b["entity"] != vid: return {"ok": False, "message": "That invoice is not on your account."}
    q = (body.get("question") or "").strip()[:3000]
    if not q and not body.get("person"): return {"ok": False, "message": "Write your question first."}
    v = P.vendor_by_id[vid]; person = bool(body.get("person"))
    r = intake({"sender": (who or {}).get("email") or v["remittanceEmail"], "name": v["companyName"], "subject": f"Question about invoice {b['tranId']}" + (" (asked for a person)" if person else ""),
                "body": f"Invoice {b['tranId']}. " + (q or "Please have a person contact me about this invoice.") + (" I would like to talk to a person." if person and q else "")})
    tid = r["items"][0]["id"] if r.get("ok") else None
    if tid and person:
        seniors, staff = team(); fixed = _load(OWNER_FILE, {}); fixed[str(tid)] = staff[0]["email"] if staff else ""
        os.makedirs(A.STATE_DIR, exist_ok=True); json.dump(fixed, open(OWNER_FILE, "w")); _memo.pop("owners", None)
    return {"ok": bool(tid), "message": "Sent. A person on our team will reply by email." if person else "Sent. You will get a reply by email" + (" and by text." if (SMS.get(str(vid)) or {}).get("verified") else ".")}


def vendor_invoices(body, who=None):
    """Vendor view: ONLY this vendor's invoices: stage, the dates from the records, and the fact-checked status line.
    Shows balance, status and when the record changed (what Orchestra said vendors may see). No approver names, no bank details, no other vendors, no lifetime totals."""
    vid = vendor_id(body, who)
    if not vid: return {"ok": False, "message": "Please sign in again."}
    rows, counts = [], {k: 0 for k in A.KEYS + ["review"]}
    for b in P.bills:
        if b["entity"] != vid: continue
        s = A.stage_of(b, P); line, _, _ = E.line_for(b, P); kd = A.key_date(b, P)
        status = A.KEYS[s] if s is not None else "review"; counts[status] += 1
        rows.append({"id": b["internalId"], "invoice": b["tranId"], "date": E.fdate(b["tranDate"]), "due": E.fdate(b["dueDate"]), "sort": b["tranDate"], "step": s, "status": status,
                     "amount": float(b["userTotal"] or 0), "currency": b.get("currency") or "USD", "updated": E.fdate(record_updated(b)),
                     "key_label": kd[0] if kd else None, "key_date": kd[1] if kd else None, "line": line or "A person at Accounts Payable is looking at this invoice and will follow up."})
    rows.sort(key=lambda r: (r["step"] if r["step"] is not None else -1, r["sort"]))
    open_rows = [r for r in rows if r["status"] not in ("paid", "sent")]       # money not yet on its way
    return {"ok": True, "vendor": P.vendor_by_id[vid]["companyName"], "steps": A.STAGES, "keys": A.KEYS, "invoices": rows, "counts": counts, "total": len(rows),
            "balance": round(sum(r["amount"] for r in open_rows), 2), "balance_count": len(open_rows),
            "as_of": E.fdate(E.SNAPSHOT.isoformat()), "messages": vendor_messages(vid), "prefs": A.load_prefs().get(vid, []), "events": A.EVENTS, "staff": bool(who and who["role"] == "ap" and AUTH_ON)}


def notice_core(b, event):
    """The update email for one invoice at its current stage, built only from the records."""
    line, _, ev = E.line_for(b, P); v = P.vendor_by_id[b["entity"]]
    core = f"Hello {v['companyName']} team,\n\n{A.EVENTS[event]}.\n{line}\n\nKind regards,\nAccounts Payable"
    return core, ev, {"to": v["remittanceEmail"], "subject": f"{A.EVENTS[event]}: {b['tranId']}"}


def why_stage(b):
    """Plain-language reasons for the stage shown, each one tied to a record. Vendor-safe: no approver names, amounts or bank details."""
    state, rec, _ = E.bill_state(b, P); R = [{"ok": True, "label": "We have your invoice", "detail": f"Dated {E.fdate(b['tranDate'])}, due {E.fdate(b['dueDate'])}."}]
    add = lambda ok, label, detail: R.append({"ok": ok, "label": label, "detail": detail})
    if state == "pending":
        add(False, "It has not been approved yet", "It is waiting for internal approval at Orchestra" + (" and for its purchase order." if b["status"] == "Pending PO" else "."))
        add(False, "There is no payment date yet", "A date appears only once the invoice is placed in a scheduled payment run. We never guess one.")
    elif state == "approved_no_run":
        add(True, "It is approved", "Approval is recorded on the invoice.")
        add(False, "It is not in a payment run yet", f"Approved invoices are normally paid within {E.WINDOW}. A date appears once it is scheduled.")
    elif state == "scheduled":
        add(True, "It is approved", "Approval is recorded on the invoice.")
        add(True, "It is in a payment run", f"The run is dated {E.fdate(rec['run_date'])} and is marked Scheduled.")
    elif state == "released":
        add(True, "It is approved", "Approval is recorded on the invoice.")
        add(True, "The payment has been sent", f"Released on {E.fdate(rec['custbody_released_date'] or rec['tranDate'])} by {rec['paymentMethod']}, reference {rec['referenceNumber']}.")
        add(False, "It has not settled yet", "The funds have left our bank. It shows as Paid once the payment settles.")
    elif state == "paid":
        add(True, "It is approved", "Approval is recorded on the invoice.")
        add(True, "The payment has settled", f"Paid on {E.fdate(rec['tranDate'])} by {rec['paymentMethod']}, reference {rec['referenceNumber']}.")
    else:
        add(False, "A person is checking this one", "The payment records need a closer look before we can tell you more. Accounts Payable will follow up.")
    return R


def vendor_invoice(body, who=None):
    vid = vendor_id(body, who); b = P.bill_by_id.get(str(body.get("id")))
    if not vid or not b or b["entity"] != vid: return {"ok": False, "message": "That invoice is not on your account."}
    s = A.stage_of(b, P); out = {"ok": True, "id": b["internalId"], "invoice": b["tranId"], "why": why_stage(b), "email": None, "staff": bool(who and who["role"] == "ap" and AUTH_ON) or not AUTH_ON}
    if s is not None:
        core, ev, meta = notice_core(b, A.KEYS[s])
        if not E.validate({"output_type": "draft_reply", "text": core, "_evidence": [ev]}, P):
            out["email"] = {**meta, "text": core, "event": A.KEYS[s], "queued": next((x["at"] for x in APPROVED_REPLIES if x.get("bill") == b["internalId"] and x.get("event") == A.KEYS[s]), None),
                            "sent": next((x["sent_at"] for x in APPROVED_REPLIES if x.get("bill") == b["internalId"] and x.get("event") == A.KEYS[s] and x.get("sent_at")), None)}
    return out


def vendor_notice_ai(body, who):
    """Staff only: Gemini's wording of the update email. Used only if no fact differs from the record-built version."""
    b = P.bill_by_id.get(str(body.get("id"))); s = A.stage_of(b, P) if b else None
    if not who or who["role"] != "ap" or s is None: return {"ok": False, "error": "Not available."}
    if not AI.available: return {"ok": False, "error": "The AI is switched off on this server."}
    core, _, _ = notice_core(b, A.KEYS[s]); out = AI.polish(core)
    probs = getattr(AI, "polish_problems", [])
    why = None if out else ("Gemini changed a fact (" + "; ".join(probs) + "), so its version was thrown away." if probs else "Gemini did not answer just now (" + (AI.last_error or "no reason given") + ").")
    return {"ok": bool(out), "text": out, "model": AI.model_used or "Gemini", "same": bool(out) and out.strip() == core.strip(), "error": why}


def vendor_notice_approve(body, who):
    """Staff only: approve the update email for one invoice. An edited text is fact-checked against that invoice's records first."""
    b = P.bill_by_id.get(str(body.get("id"))); s = A.stage_of(b, P) if b else None
    if not who or who["role"] != "ap" or s is None: return {"ok": False, "problems": ["Only Accounts Payable can approve this."]}
    core, ev, meta = notice_core(b, A.KEYS[s]); text = (body.get("text") or core).strip()[:6000]
    probs = E.validate({"output_type": "draft_reply", "text": text, "_evidence": [ev]}, P) + ([f"it {x}" for x in E.check_style(text)] if text != core else [])
    if probs: return {"ok": False, "problems": [str(p) for p in probs]}
    d = {"id": uuid.uuid4().hex[:12], "ticket_id": None, "vendor": b["entity"], "bill": b["internalId"], "event": A.KEYS[s], **meta, "text": text, "source": body.get("source") if body.get("source") in ("gemini", "standard", "edited") else "standard",
         "by": who.get("name") or "Reviewer", "at": dt.datetime.now().isoformat(timespec="minutes").replace("T", " "), "status": "Approved, ready to send"}
    APPROVED_REPLIES[:] = [x for x in APPROVED_REPLIES if not (x.get("bill") == d["bill"] and x.get("event") == d["event"] and not x.get("sent_at"))] + [d]
    save_outbox()
    if body.get("send"): return {**send_message(d["id"], who), "at": d["at"]}
    return {"ok": True, "at": d["at"], "id": d["id"]}


# ----------------------------------------------------------------------------- invoice tracking links
# Every email and text to a vendor carries a link to that one invoice's live status, like a parcel's tracking number.
# Opening it needs sign-in: a signed-out visitor signs in first and lands straight on that invoice. Only that invoice's
# vendor (or Finance) can open it, and the link is signed, so it cannot be guessed or changed to another invoice.
# The page shows the stage and the dates: no bank details, no staff names, no other invoices.
TRACK_PATH = re.compile(r"^/t/\d+\.[0-9a-f]{24}$")
TRACK_ASKED = {}
TRACK_DOCS = {"w9", "w8bene", "w8ben", "vat", "ca590"}          # bank details never arrive through a link anyone could forward
def track_token(bid): return f"{bid}." + hmac.new(SECRET, b"track:" + str(bid).encode(), hashlib.sha256).hexdigest()[:24]
def track_url(bid): return f"{A.SITE}/t/{track_token(bid)}"
def bill_of_token(tok, who=None):
    """The invoice a link points to, if the link is genuine and the signed-in person may see it (its own vendor, or Finance)."""
    bid = str(tok or "").split(".")[0]
    b = P.bill_by_id.get(bid) if bid and hmac.compare_digest(track_token(bid), str(tok or "")) else None
    if not b: return None
    if AUTH_ON and not (who and (who["role"] == "ap" or (who["role"] == "vendor" and str(who["id"]) == str(b["entity"])))): return None
    return b


def track_view(tok, who=None):
    b = bill_of_token(tok, who)
    if not b: return {"ok": False, "message": "This invoice is not on the account you are signed in with. Sign in with the email Orchestra has on file for this vendor."}
    state, rec, _ = E.bill_state(b, P); s = A.stage_of(b, P); vid = b["entity"]
    when = [E.fdate(b["tranDate"]), None, None, None, None]          # one date per stage: received, approved, scheduled, sent, paid
    ap = APPROVED.get(b["internalId"])
    if s is not None and s >= 1: when[1] = E.fdate(ap["at"][:10]) if ap else "Recorded"
    if state in ("scheduled", "released", "paid"):
        run = next((r for r in P.run_by_bill.get(b["internalId"], []) if r.get("run_date")), None)
        when[2] = E.fdate(run["run_date"]) if run else "Recorded"
    if state == "released": when[3] = E.fdate(rec.get("custbody_released_date") or rec["tranDate"])
    if state == "paid": when[3] = E.fdate(rec.get("custbody_released_date") or rec["tranDate"]); when[4] = E.fdate(rec["tranDate"])
    nxt = {"pending": "Next, it is approved inside Orchestra. Then it joins a scheduled payment run, and the payment date appears here.",
           "approved_no_run": f"Next, it joins a scheduled payment run. Approved invoices are normally paid within {E.WINDOW}.",
           "scheduled": "Next, the payment is sent on the run date above.",
           "released": "Next, the payment settles in your account. This page shows Paid once it does.",
           "paid": "Nothing else to do. This invoice is paid."}.get(state, "A person at Accounts Payable is checking this one and will follow up by email.")
    docs = doc_status(vid); missing = [{"id": m["id"], "name": m["name"]} for m in docs.get("missing", []) if m["id"] in TRACK_DOCS]
    cal = payment_calendar()
    return {"ok": True, "invoice": b["tranId"], "vendor": P.vendor_by_id[vid]["companyName"], "steps": A.STAGES, "step": s, "when": when, "due": E.fdate(b["dueDate"]),
            "now": E.line_for(b, P)[0] or "A person at Accounts Payable is looking at this invoice and will follow up.", "next": nxt, "why": why_stage(b),
            "missing": missing, "holidays": [h["label"] for h in cal.get("holidays", [])] if state in ("pending", "approved_no_run", "scheduled") else [],
            "checked": E.fdate(record_updated(b)), "asked": bool(TRACK_ASKED.get(b["internalId"]))}


def track_person(body, who=None):
    """'Talk to a person' from a tracking link: one ticket per invoice per day, arriving in the AP inbox with the invoice already named."""
    b = bill_of_token(body.get("t"), who)
    if not b: return {"ok": False, "message": "This tracking link is not valid."}
    last = TRACK_ASKED.get(b["internalId"])
    if last and time.time() - last < 86400: return {"ok": True, "message": "Already sent. A person on our team will reply by email."}
    v = P.vendor_by_id[b["entity"]]; note = str(body.get("note") or "").strip()[:1500]
    r = intake({"sender": (who or {}).get("email") if (who or {}).get("role") == "vendor" else v["remittanceEmail"], "name": v["companyName"], "subject": f"Question about invoice {b['tranId']} (asked for a person)",
                "body": f"Invoice {b['tranId']}. Sent from the tracking link. " + (note or "Please have a person contact me about this invoice.") + " I would like to talk to a person."})
    tid = r["items"][0]["id"] if r.get("ok") else None
    if tid:
        TRACK_ASKED[b["internalId"]] = time.time()
        seniors, staff = team(); fixed = _load(OWNER_FILE, {}); fixed[str(tid)] = staff[0]["email"] if staff else ""
        os.makedirs(A.STATE_DIR, exist_ok=True); json.dump(fixed, open(OWNER_FILE, "w")); _memo.pop("owners", None)
    return {"ok": bool(tid), "message": "Sent. A person on our team will reply by email." if tid else "That did not go through. Reply to our email instead."}


# ----------------------------------------------------------------------------- text messages to and from vendors
# A vendor adds a mobile number on their page, confirms it with a 6-digit code, and picks what to be texted about.
# Texts are built from the same fact-checked line as the emails. A vendor can also text an invoice number to get its status,
# or text anything else, which becomes a ticket in the inbox. STOP stops all texts at once.
SMS_FILE, TEXT_FILE = os.path.join(A.STATE_DIR, "sms.json"), os.path.join(A.STATE_DIR, "texts.jsonl")
SMS, TEXTS = _load(SMS_FILE, {}), []
if os.path.exists(TEXT_FILE): TEXTS = [json.loads(l) for l in open(TEXT_FILE) if l.strip()][-2000:]
TW = CX.Twilio()
SMS_EVENTS = {**A.EVENTS, "reply": "We reply to one of your emails"}
STOP_WORDS, START_WORDS = {"stop", "stopall", "unsubscribe", "cancel", "end", "quit"}, {"start", "unstop", "yes"}
HUMAN = re.compile(r"\b(person|human|someone|agent|representative|call me|talk to)\b", re.I)


def _sms_save(): os.makedirs(A.STATE_DIR, exist_ok=True); json.dump(SMS, open(SMS_FILE, "w"))


def text_log(vid, to, body, direction, status):
    t = {"vendor": str(vid), "to": to, "body": body, "dir": direction, "status": status, "at": _now()}
    TEXTS.append(t); os.makedirs(A.STATE_DIR, exist_ok=True); open(TEXT_FILE, "a").write(json.dumps(t) + "\n"); return t


def text_raw(vid, phone, body):
    if TW.on:
        try: TW.send(phone, body); return text_log(vid, phone, body, "out", "Sent")
        except Exception as e: return text_log(vid, phone, body, "out", f"Not sent ({type(e).__name__})")
    return text_log(vid, phone, body, "out", "Shown in Tempo (texting is not connected)")


def text_vendor(vid, body, event=None):
    """Text a vendor, only if they confirmed their number, did not text STOP, and asked for this kind of update."""
    p = SMS.get(str(vid))
    if not p or not p.get("verified") or p.get("stopped") or (event and event not in p.get("events", [])): return None
    return text_raw(vid, p["phone"], body + " Reply STOP to stop texts.")


def stage_text(b, event):
    line, _, ev = E.line_for(b, P)
    if not line or E.validate({"output_type": "draft_reply", "text": line, "_evidence": [ev]}, P): return None
    return f"Orchestra AP: {SMS_EVENTS[event]} ({b['tranId']}). {line} Track it: {track_url(b['internalId'])}"


def text_stage_changes(before):
    """After records change, text each subscribed vendor whose invoice moved to a stage they asked about."""
    n = 0
    for b in P.bills:
        vid = str(b["entity"])
        if vid not in SMS: continue
        now = A.stage_of(b, P)
        if now is None or before.get(b["internalId"]) == now: continue
        body = stage_text(b, A.KEYS[now])
        if body and text_vendor(vid, body, A.KEYS[now]): n += 1
    return n


def sms_view(vid):
    p = SMS.get(str(vid)) or {}
    ph = p.get("phone", "")
    return {"phone": ph[:-4].replace(ph[2:-4], "•" * len(ph[2:-4])) + ph[-4:] if ph else "", "verified": bool(p.get("verified")), "pending": bool(p.get("code")) and not p.get("verified"),
            "stopped": bool(p.get("stopped")), "events": p.get("events", []), "all_events": SMS_EVENTS, "connected": TW.on,
            "texts": [t for t in TEXTS if t["vendor"] == str(vid)][-40:]}


def vendor_sms(body, who):
    vid = vendor_id(body, who)
    if not vid: return {"ok": False, "message": "Please sign in again."}
    act = body.get("action")
    if not act: return {"ok": True, **sms_view(vid)}
    p = SMS.setdefault(str(vid), {}); out = {}
    if act == "start":
        ph = CX.e164(body.get("phone"))
        if not ph: return {"ok": False, "message": "Enter a mobile number. Outside the US, start with + and the country code.", **sms_view(vid)}
        if any(x.get("phone") == ph and k != str(vid) and x.get("verified") for k, x in SMS.items()): return {"ok": False, "message": "That number is already used by another vendor.", **sms_view(vid)}
        code = f"{secrets.randbelow(1000000):06d}"
        p.update({"phone": ph, "verified": False, "code": hashlib.sha256(code.encode()).hexdigest(), "code_at": time.time(), "tries": 0, "stopped": False})
        p.setdefault("events", ["scheduled", "sent", "paid", "reply"])
        text_raw(vid, ph, f"Orchestra AP: your Tempo code is {code}. It expires in 10 minutes.")
        if not TW.on: out["demo_code"] = code                     # texting not connected: show the code so the demo still works
    elif act == "verify":
        if not p.get("code") or time.time() - p.get("code_at", 0) > 600: return {"ok": False, "message": "That code has expired. Send a new one.", **sms_view(vid)}
        p["tries"] = p.get("tries", 0) + 1
        if p["tries"] > 5: p.pop("code", None); _sms_save(); return {"ok": False, "message": "Too many tries. Send a new code.", **sms_view(vid)}
        if not hmac.compare_digest(hashlib.sha256(str(body.get("code", "")).strip().encode()).hexdigest(), p["code"]): _sms_save(); return {"ok": False, "message": "That code does not match.", **sms_view(vid)}
        p.update({"verified": True, "verified_at": _now()}); p.pop("code", None); log(who or {"name": P.vendor_by_id[str(vid)]["companyName"]}, "Turned on texts", "number ending " + p["phone"][-4:])
        text_raw(vid, p["phone"], f"Orchestra AP: texts are on for {P.vendor_by_id[str(vid)]['companyName']}. Text an invoice number any time for its status. Reply STOP to stop.")
    elif act == "events": p["events"] = [e for e in (body.get("events") or []) if e in SMS_EVENTS]
    elif act == "remove": SMS.pop(str(vid), None)
    elif act == "simulate":                                       # the "text us" box on the vendor page: same path as a real incoming text
        if not p.get("verified"): return {"ok": False, "message": "Confirm your number first.", **sms_view(vid)}
        sms_reply(p["phone"], str(body.get("text") or "")[:600])
    _sms_save()
    return {"ok": True, **out, **sms_view(vid)}


def sms_reply(phone, text):
    """Answer one incoming text. Returns the reply (or None for no reply). Logs both sides."""
    vid = next((k for k, x in SMS.items() if x.get("phone") == phone and x.get("verified")), None)
    if not vid: return "Orchestra AP: we could not match this number to a vendor. Add it on your Tempo page, or email ap@orchestra."
    text_log(vid, phone, text, "in", "Received"); w = text.strip().lower(); p = SMS[vid]
    if w in STOP_WORDS: p["stopped"] = True; _sms_save(); return None                 # the carrier sends the opt-out confirmation
    if w in START_WORDS: p["stopped"] = False; _sms_save(); reply = "Orchestra AP: texts are back on. Reply STOP to stop."
    elif w in ("help", "info"): reply = f"Orchestra AP: text an invoice number for its status, or PERSON to reach our team. Track everything at {A.SITE}/vendor. Reply STOP to stop."
    else:
        mine = [b for b in lookup(text)["bills"] if str(b["vendor_id"]) == vid] if not HUMAN.search(text) else []
        if mine:
            b = mine[0]; reply = "Orchestra AP: " + (b["line"] or f"{b['invoice']}: a person is checking this one and will follow up by email.") + (f" Track it: {track_url(b['id'])}" if b.get("id") in P.bill_by_id else "")
        else:
            v = P.vendor_by_id[vid]
            r = intake({"sender": v["remittanceEmail"], "name": v["companyName"], "subject": "Text message from " + phone, "body": text})
            reply = "Orchestra AP: thanks, our team has your message and will reply by email." + (" We could not find that invoice under your account." if not HUMAN.search(text) and re.search(r"\d{4,}", text) else "")
    return text_log(vid, phone, reply, "out", "Sent" if TW.on else "Shown in Tempo (texting is not connected)")["body"]


def sms_inbound(raw, headers):
    params = dict(urllib.parse.parse_qsl(raw.decode()))
    if not TW.on or not TW.valid(A.SITE + "/api/sms/inbound", params, headers.get("X-Twilio-Signature")):
        return 403, b"<Response/>"
    reply = sms_reply(CX.e164(params.get("From")) or "", params.get("Body", ""))
    esc = lambda x: x.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return 200, ("<?xml version=\"1.0\" encoding=\"UTF-8\"?><Response>" + (f"<Message>{esc(reply)}</Message>" if reply else "") + "</Response>").encode()


def vendor_prefs(body, who=None):
    vid = who["id"] if who and who["role"] == "vendor" else (vid_of(body.get("token")) if not AUTH_ON else None)
    if not vid: return {"ok": False, "message": "Please sign in again."}
    return {"ok": True, "prefs": A.save_prefs(vid, body.get("events") or [])}


def automations():
    d, demo = memo("digests", lambda: A.approver_digests(P)), memo("demo", lambda: A.demo_events(P))
    cal = payment_calendar()
    cut = (f"\n\nNext payment run: {cal['run_label']}. Approve by {cal['cutoff_label']} to make it." if cal.get("run") else "") + "".join("\n" + h["label"] for h in cal["holidays"])
    return {"reminders": [{**{k: g[k] for k in ("approver", "email", "count", "past_due", "subject")}, "text": g["text"].replace("\n\nAccounts Payable", cut + "\n\nAccounts Payable")} for g in d], "demo": demo, "signups": sum(1 for v in A.load_prefs().values() if v), "site": A.SITE, "live": LIVE_OUTBOX[:20], "replies": list(reversed(APPROVED_REPLIES))[:40], "mail": MAIL_ON,
            "feedback": {"yes": sum(1 for x in APPROVED_REPLIES if x.get("feedback") == "y"), "no": sum(1 for x in APPROVED_REPLIES if x.get("feedback") == "n"),
                         "notes": [{"subject": x["subject"], "note": x["feedback_note"], "at": x.get("feedback_at")} for x in reversed(APPROVED_REPLIES) if x.get("feedback_note")][:10]},
            "settings": settings(), "auto_eligible": sum(1 for t in P.tickets if auto_ok(t["id"])), "inbox": len(P.tickets), "zendesk": ZD.on}


VENDOR_OK = re.compile(r"^/($|vendor$|t/\d+\.[0-9a-f]{24}$|api/track(/person|/doc)?$|favicon\.ico$|art\.js$|app\.css$|theme\.css$|brand/|fonts/|api/vendor/)")
PUBLIC = re.compile(r"^/($|login$|favicon\.ico$|art\.js$|app\.css$|theme\.css$|brand/|fonts/|api/login$|api/logout$|api/me$|api/sync/push$|api/slack/command$|api/sms/inbound$|f/[0-9a-f]{12}/[yn]$)")
EMPLOYEE_OK = re.compile(r"^/(team$|api/threads(/new|/post|/[0-9a-f]+)?$|api/my$|api/my/approve$|api/my/tickets$|api/my/invoice/[^/]+$|api/ticket/\d+$|api/ai_assist$|api/help$|api/status$)")
PAGES = {"/": "landing.html", "/team": "index.html", "/vendor": "vendor.html", "/login": "landing.html"}
TYPES = {".js": "text/javascript", ".css": "text/css", ".png": "image/png", ".svg": "image/svg+xml", ".woff2": "font/woff2", ".html": "text/html; charset=utf-8"}
LOCAL = {"role": "ap", "id": "0", "email": "", "name": "Local demo", "title": "No sign-in configured"}


# The browser keeps the stylesheet and script for a day. Their address carries a fingerprint of the file, so a new deploy is picked up at once.
ASSET_V = hashlib.sha256(b"".join(open(os.path.join(ROOT, "webapp", f), "rb").read() for f in ("app.css", "art.js", "theme.css"))).hexdigest()[:10]
_pages = {}
def page(name):
    if name not in _pages:
        html = open(os.path.join(ROOT, "webapp", name), "rb").read()
        for f in (b"/app.css", b"/art.js", b"/theme.css"): html = html.replace(b'"' + f + b'"', b'"' + f + b"?v=" + ASSET_V.encode() + b'"')
        _pages[name] = html
    return _pages[name]


_memo = {}
def memo(name, fn):
    if name not in _memo: _memo[name] = fn()
    return _memo[name]
def warm():
    for n, f in (("radar", radar), ("proactive", proactive), ("directory", directory), ("redteam", redteam)):
        try: memo(n, f)
        except Exception: pass
if os.path.exists(APPR_FILE):
    for _l in open(APPR_FILE):
        _d = json.loads(_l)
        if _d.get("undo"):
            if APPROVED.pop(_d["bill"], None): set_approved(_d["bill"], False)
        elif _d["bill"] in P.bill_by_id: APPROVED[_d["bill"]] = _d; set_approved(_d["bill"], True)
if os.path.exists(INTAKE_FILE):
    for _l in open(INTAKE_FILE):
        try: _d = json.loads(_l); add_ticket(_d["ticket"], _d.get("users") or [], save=False)
        except Exception: pass
threading.Thread(target=warm, daemon=True).start()
SYNC_THREAD["serving"] = __name__ == "__main__"
apply_connections()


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

    def who(self):
        if not AUTH_ON: return LOCAL
        m = re.search(r"(?:^|;\s*)tempo=([^;]+)", self.headers.get("Cookie", ""))
        return read_session(m.group(1)) if m else None

    def redirect(self, to, cookie=None):
        self.send_response(302); self.send_header("Location", to); self.send_header("Content-Length", "0")
        if cookie is not None: self.send_header("Set-Cookie", cookie)
        self.end_headers()

    def cookie(self, value, age):
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
        return f"tempo={value}; Path=/; HttpOnly; SameSite=Lax; Max-Age={age}{secure}"

    def locked(self):
        """Who may load this path. With Supabase sign-in on: by role, enforced here on every request. Without it: the older shared passwords, or open on a local machine."""
        p = self.path.split("?")[0]
        if AUTH_ON:
            w = self.who()
            if PUBLIC.match(p) or (w and (w["role"] == "ap" or (w["role"] == "vendor" and VENDOR_OK.match(p)) or (w["role"] == "employee" and EMPLOYEE_OK.match(p)))): return False
            if p.startswith("/api/"): self.send(401 if not w else 403, {"error": "Sign in first." if not w else "Your account cannot see this."})
            elif not w and TRACK_PATH.match(p): self.redirect("/?next=" + urllib.parse.quote(p, safe=""))      # sign in, then straight to that invoice
            else: self.redirect("/" if not w else ("/vendor" if w["role"] == "vendor" else "/team"))
            return True
        team, vend = os.environ.get("APP_PASSWORD"), os.environ.get("VENDOR_PASSWORD")
        if not team: return False
        try: got = base64.b64decode(self.headers.get("Authorization", "").split(" ", 1)[1]).decode().split(":", 1)[1]
        except Exception: got = ""
        if hmac.compare_digest(got, team): return False
        if vend and hmac.compare_digest(got, vend):
            if VENDOR_OK.match(p): return False
            self.send(403, b"<h1>Team sign-in needed</h1><p>This area is for Orchestra employees. <a href='/vendor'>Go to the vendor page</a>.</p>", "text/html; charset=utf-8"); return True
        self.send_response(401); self.send_header("WWW-Authenticate", 'Basic realm="Orchestra payment status"'); self.send_header("Content-Length", "0"); self.end_headers(); return True

    def do_GET(self):
        if self.locked(): return
        p = self.path.split("?")[0]
        w = self.who()
        if p == "/api/me": return self.send(200, {"auth": AUTH_ON, "hint": SHARED_PW if SHARED_ON and AUTH_ON else None, "demo": DEMO_ON and AUTH_ON, "accounts": ACCOUNTS_ON, **({k: w[k] for k in ("role", "name", "email", "title")} if w else {"role": None})})
        if p == "/api/my": return self.send(200, my_work(w))
        if p == "/api/approved": return self.send(200, approved_queue())
        if p == "/api/safety": return self.send(200, safety())
        if p == "/api/search": return self.send(200, search(urllib.request.unquote((self.path.split("q=", 1) + [""])[1].split("&")[0]).replace("+", " ")))
        if p == "/api/lookup": return self.send(200, lookup(urllib.request.unquote((self.path.split("q=", 1) + [""])[1].split("&")[0]).replace("+", " ")))
        if p == "/api/logout": return self.redirect("/", self.cookie("", 0))
        if p in PAGES: return self.send(200, page(PAGES[p]), "text/html; charset=utf-8")
        if p.startswith("/t/"): return self.send(200, page("track.html"), "text/html; charset=utf-8")
        if p == "/brand/mozart":            # Orchestra's Mozart artwork
            return self.send(200, open(os.path.join(ROOT, "webapp", "brand", "mozart.png"), "rb").read(), "image/png", cache=True)
        if p in ("/app.css", "/art.js") or p.startswith("/fonts/") or p.startswith("/brand/"):
            f = os.path.join(ROOT, "webapp", *([os.path.basename(p)] if p in ("/app.css", "/art.js") else [p.split("/")[1], os.path.basename(p)]))
            if os.path.isfile(f):
                data = open(f, "rb").read()
                if p == "/app.css":      # only point the browser at brand font files that are really there (no failed downloads)
                    data = re.sub(rb',url\(/fonts/([\w-]+\.woff2)\) format\("woff2"\)', lambda m: m.group(0) if os.path.isfile(os.path.join(ROOT, "webapp", "fonts", m.group(1).decode())) else b"", data)
                return self.send(200, data, TYPES.get(os.path.splitext(f)[1], "application/octet-stream"), cache=p.startswith(("/fonts/", "/brand/")) or "v=" in self.path)
        if p == "/favicon.ico": return self.send(200, open(os.path.join(ROOT, "webapp", "brand", "logo.png"), "rb").read(), "image/png", cache=True)
        m = re.fullmatch(r"/f/([0-9a-f]{12})/([yn])", p)
        if m: return self.send(200, feedback_page(feedback(m.group(1), m.group(2)), m.group(2)), "text/html; charset=utf-8")
        if p == "/api/vendor/file":
            q = dict(urllib.parse.parse_qsl(self.path.split("?", 1)[1] if "?" in self.path else "")); vid = vendor_id(q, w)
            b = P.bill_by_id.get(q.get("id", ""))
            r = (FILES.open_items(vid, P, A.stage_of, A.KEYS) if q.get("kind") == "open" else FILES.remittance(b, P) if b and b["entity"] == vid else None) if vid else None
            if not r: return self.send(404, {"error": "That file is not available."})
            self.send_response(200); self.send_header("Content-Type", "application/pdf" if r[0].endswith(".pdf") else "text/csv; charset=utf-8"); self.send_header("Content-Length", str(len(r[1])))
            self.send_header("Content-Disposition", 'attachment; filename="' + r[0] + '"'); self.send_header("Cache-Control", "no-store"); self.send_header("X-Content-Type-Options", "nosniff"); self.end_headers(); self.wfile.write(r[1]); return
        if p == "/api/activity": return self.send(200, {"items": list(reversed(ACTIVITY))[:200]} if w and w["role"] == "ap" else {"items": []})
        if p == "/api/oauth/zendesk/start":
            u = zd_oauth_start(w)
            return self.redirect(u) if u else self.redirect("/team#conn")
        if p == "/api/oauth/zendesk/callback":
            err = zd_oauth_finish(dict(urllib.parse.parse_qsl(self.path.split("?", 1)[1] if "?" in self.path else "")), w)
            return self.redirect(("/team?zd=" + urllib.parse.quote(err) if err else "/team?zd=ok") + "#conn")
        if p == "/api/connections": return self.send(200, connections())
        if p.startswith("/api/docs/file/"):
            d = next((x for x in DOCS.items if x["id"] == p.rsplit("/", 1)[1] and x.get("source") == "upload"), None)
            if not d or not os.path.exists(DOCS.path(d)): return self.send(404, {"error": "not found"})
            self.send_response(200); self.send_header("Content-Type", DOC.TYPES.get(d["ext"], "application/octet-stream")); self.send_header("Content-Length", str(d["size"]))
            safe = re.sub(r"[^\w. -]", "_", d["name"]); self.send_header("Content-Disposition", 'attachment; filename="' + safe + '"'); self.send_header("X-Content-Type-Options", "nosniff"); self.send_header("Cache-Control", "no-store"); self.end_headers()
            with open(DOCS.path(d), "rb") as fh:
                while True:
                    b = fh.read(1 << 20)
                    if not b: break
                    self.wfile.write(b)
            return
        if p == "/api/threads": return self.send(200, thread_list(w))
        if p.startswith("/api/threads/"):
            d = thread_get(p.rsplit("/", 1)[1], w)
            return self.send(200, d) if d else self.send(403, {"error": "You are not in this thread."})
        if p == "/api/automations": return self.send(200, automations())
        if p == "/api/tickets": return self.send(200, {"tickets": [ticket_row(t) for t in P.tickets], "stats": decisions_stats(), "has_key": bool(KEY), "workload": workload(), "me": (w or {}).get("email", ""),
                                                      "key_pct": round(100 * sum(1 for t in P.tickets if match(t["id"])) / len(P.tickets), 1) if KEY else None})
        m = re.fullmatch(r"/api/ticket/(\d+)", p)
        if m and int(m.group(1)) in TK:
            if not can_see_ticket(w, int(m.group(1))): return self.send(403, {"error": "Your account cannot see this."})
            return self.send(200, {**detail(int(m.group(1))), "readonly": w["role"] != "ap"})
        if p == "/api/my/tickets": return self.send(200, my_tickets(w))
        if p.startswith("/api/my/invoice/"):
            d = my_invoice(w, p.rsplit("/", 1)[1])
            return self.send(200, d) if d else self.send(403, {"error": "That invoice is not waiting on you."})
        if p == "/api/status": return self.send(200, ai_status())
        if p == "/api/directory": return self.send(200, memo("directory", directory))
        if p == "/theme.css": return self.send(200, open(os.path.join(ROOT, "webapp", "theme.css"), "rb").read(), "text/css", cache="v=" in self.path)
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
            n = int(self.headers.get("Content-Length", 0))
            if n > 8_000_000: return self.send(413, {"error": "That file is too big."})
            raw = self.rfile.read(n)
            m = re.fullmatch(r"/f/([0-9a-f]{12})/n", self.path)
            if m:
                note = dict(urllib.parse.parse_qsl(raw.decode())).get("note", "").strip()
                return self.send(200, feedback_page(feedback(m.group(1), "n", note or None), "n", sent=bool(note)), "text/html; charset=utf-8")
            if self.path == "/api/slack/command": return self.send(*slack_command(raw, self.headers))
            if self.path == "/api/sms/inbound":
                code, xml = sms_inbound(raw, self.headers); return self.send(code, xml, "text/xml")
            body = json.loads(raw or b"{}"); w = self.who()
            if self.path == "/api/login":
                if not AUTH_ON: return self.send(200, {"ok": True, "go": "/team"})
                code, out, sess = login(body, self.headers.get("X-Forwarded-For", self.client_address[0]).split(",")[0].strip())
                if sess:
                    b = json.dumps(out).encode(); self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.send_header("Set-Cookie", self.cookie(sess, SESSION_HOURS * 3600)); self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(b); return
                return self.send(code, out)
            if self.path == "/api/sync/push": return self.send(*sync_push(body, self.headers.get("X-Tempo-Key")))
            if self.path == "/api/connections/save": return self.send(200, save_connection(body, w))
            if self.path == "/api/connections/test": return self.send(200, test_connection(body, w))
            if self.path == "/api/sync/now": return self.send(200, {"ok": True, "result": sync_all(), **connections()})
            if self.path == "/api/settings": return self.send(200, save_settings(body, w))
            if self.path == "/api/vendor/docs": return self.send(200, vendor_docs(body, w))
            if self.path == "/api/vendor/sms": return self.send(200, vendor_sms(body, w))
            if self.path == "/api/vendor/ask": return self.send(200, vendor_ask(body, w))
            if self.path == "/api/docs/request": return self.send(200, doc_request(body, w))
            if self.path == "/api/docs/review":
                if not w or w["role"] != "ap": return self.send(403, {"ok": False})
                d = DOCS.review(body.get("id"), bool(body.get("ok")), w.get("name"), body.get("note"))
                if d: log(w, ("Accepted " if body.get("ok") else "Sent back ") + "a vendor document", f"{d['type']} for {P.vendor_by_id.get(d['vendor'], {}).get('companyName', d['vendor'])}")
                return self.send(200, {"ok": bool(d), **(doc_status(d["vendor"]) if d else {})})
            if self.path == "/api/threads/new": return self.send(200, thread_new(body, w))
            if self.path == "/api/threads/post": return self.send(200, thread_act(body, w))
            if self.path == "/api/threads/apply": return self.send(200, thread_apply(body, w))
            if self.path == "/api/owner": return self.send(200, set_owner(body, w))
            if self.path == "/api/my/approve": return self.send(200, my_approve(body, w))
            if self.path == "/api/intake": return self.send(200, intake(body))
            if self.path == "/api/vendor/login": return self.send(200, vendor_login(body))
            if self.path == "/api/safety/away": return self.send(200, set_away(body, w))
            if self.path == "/api/safety/escalate": return self.send(200, escalate(body, w))
            if self.path == "/api/track": return self.send(200, track_view(body.get("t"), w))
            if self.path == "/api/track/person": return self.send(200, track_person(body, w))
            if self.path == "/api/vendor/invoices": return self.send(200, vendor_invoices(body, w))
            if self.path == "/api/vendor/prefs": return self.send(200, vendor_prefs(body, w))
            if self.path == "/api/vendor/invoice": return self.send(200, vendor_invoice(body, w))
            if self.path == "/api/send": return self.send(200, send_message(body.get("id"), w))
            if self.path == "/api/vendor/help":
                vid = vendor_id(body, w)
                return self.send(200, A.help_answer(body.get("q"), P, AI, vendor=vid) if vid else {"source": "none", "answer": "Please sign in again."})
            if self.path == "/api/vendor/notice_ai": return self.send(200, vendor_notice_ai(body, w))
            if self.path == "/api/vendor/notice_approve": return self.send(200, vendor_notice_approve(body, w))
            if self.path == "/api/help": return self.send(200, A.help_answer(body.get("q"), P, AI, only_approver=w["email"] if w and w["role"] == "employee" else None))
            if self.path == "/api/portal": return self.send(200, portal(body))
            if self.path == "/api/ai_assist":
                if not can_see_ticket(w, int(body.get("ticket_id", 0))): return self.send(403, {"error": "Your account cannot see this."})
                return self.send(200, ai_assist(body))
            if self.path == "/api/ai_test": return self.send(200, ai_test())
            if self.path == "/api/ai_read": return self.send(200, ai_read(body))
            if self.path == "/api/polish": return self.send(200, polish(body))
            if self.path == "/api/triage": return self.send(200, live(body))
            if self.path == "/api/decision":
                tid = int(body["ticket_id"]); dec = body["decision"]
                if tid not in TK or dec not in ("approve", "edit", "reject"): return self.send(400, {"error": "bad decision"})
                queued = None
                if dec == "approve":
                    queued, probs = approve_reply(tid, body.get("final_text"), body.get("source"), w)
                    if probs: return self.send(200, {"ok": False, "problems": [str(x) for x in probs]})
                d = {"ticket_id": tid, "decision": dec, "by": (w or {}).get("email", ""), "edited_text": (body.get("edited_text") or "")[:5000] if dec == "edit" else None, "at": dt.datetime.now().isoformat(timespec="seconds"), "rule": BY[tid]["_rule"]}
                DECISIONS[tid] = d; open(DEC_FILE, "a").write(json.dumps(d) + "\n")
                sent = send_message(queued["id"], w) if queued and body.get("send") else None
                return self.send(200, {"ok": True, "queued": bool(queued), "sent": bool(sent and sent.get("ok")), "delivery": (sent or {}).get("delivery"), "stats": decisions_stats()})
        except Exception as e:
            return self.send(400, {"error": str(e)})
        self.send(404, {"error": "not found"})

    def do_PUT(self):
        """Document upload: the body is the file itself, streamed to disk. /api/vendor/doc?type=w9&name=file.pdf"""
        if self.locked(): return
        q = dict(urllib.parse.parse_qsl(self.path.split("?", 1)[1] if "?" in self.path else ""))
        route = self.path.split("?")[0]
        if route not in ("/api/vendor/doc", "/api/track/doc"): return self.send(404, {"error": "not found"})
        if route == "/api/track/doc":                       # from a tracking link: only that invoice's vendor, only tax forms
            b = bill_of_token(q.get("t"), self.who()); vid = b["entity"] if b else None
            if not vid: return self.send(403, {"ok": False, "message": "This tracking link is not valid."})
            if q.get("type") not in TRACK_DOCS: return self.send(400, {"ok": False, "message": "Send bank details by signing in to your Tempo page."})
        else: vid = vendor_id(q, self.who())
        if not vid: return self.send(403, {"ok": False, "message": "Please sign in again."})
        if q.get("type") not in {r["id"] for r in DOC.rules()}: return self.send(400, {"ok": False, "message": "Unknown document type."})
        n = int(self.headers.get("Content-Length", 0) or 0)
        if n > DOC.MAX_BYTES: self.close_connection = True; return self.send(413, {"ok": False, "message": "Files can be up to 50 MB."})
        d, err = DOCS.save_stream(vid, q["type"], q.get("name", ""), self.rfile, n, (self.who() or {}).get("email") or "vendor")
        return self.send(200 if d else 400, {"ok": bool(d), "message": err, **(doc_status(vid) if d else {})})

    def log_message(self, *a): pass


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8790"))
    host = os.environ.get("HOST", "127.0.0.1")
    if host != "127.0.0.1" and not (AUTH_ON or os.environ.get("APP_PASSWORD")): sys.exit("Refusing to listen beyond this computer without sign-in (SUPABASE_URL + SUPABASE_PUBLISHABLE_KEY) or APP_PASSWORD.")
    print(f"Tempo on http://{host}:{port}  (sign-in: {'on' if AUTH_ON else 'shared password' if os.environ.get('APP_PASSWORD') else 'off, local only'})")
    HTTPServer((host, port), H).serve_forever()
