#!/usr/bin/env python3
"""Automations for the payment-status copilot. Standard library only.
  python3 automations.py run     -> daily approver reminders + new-invoice alerts + vendor stage notices, written to outbox/<date>/ as DRAFTS
Hard rule from the case: this tool never sends email. Everything lands in an outbox for a person (or, later, an approved mail connector) to send.
Every vendor-facing notice is built from the records and passed through the same fact checker as the inbox drafts."""
import collections, datetime as dt, json, os, re, sys
import payment_status_copilot as E

ROOT = os.path.dirname(os.path.abspath(__file__))
SITE = os.environ.get("SITE_URL", "https://nova-x-orchestra.onrender.com").rstrip("/")
STAGES = ["Received", "Approved", "Scheduled", "Sent", "Paid"]
EVENTS = {"received": "We received your invoice", "approved": "Your invoice was approved", "scheduled": "Your invoice is scheduled for payment", "sent": "Payment for your invoice has been sent", "paid": "Your invoice was paid"}
KEYS = list(EVENTS)
STATE_DIR = os.environ.get("STATE_DIR", os.path.join(ROOT, ".state"))
PREFS_FILE = os.path.join(STATE_DIR, "notify_prefs.json")
SNAP_FILE = os.path.join(STATE_DIR, "invoice_stages.json")


def stage_of(b, P):
    """0 Received, 1 Approved, 2 Scheduled, 3 Sent (released, not yet settled), 4 Paid (settled), None = needs a person (returned payment / conflicting records)."""
    return {"pending": 0, "approved_no_run": 1, "scheduled": 2, "released": 3, "paid": 4}.get(E.bill_state(b, P)[0])


def key_date(b, P):
    """The one date that matters for this stage, straight from the record that proves it. None when there is no date to give."""
    state, rec, _ = E.bill_state(b, P)
    if state == "scheduled": return "Payment scheduled", E.fdate(rec["run_date"])
    if state == "released": return "Payment sent", E.fdate(rec["custbody_released_date"] or rec["tranDate"])
    if state == "paid": return "Paid", E.fdate(rec["tranDate"])
    return None


# ----------------------------------------------------------------------------- 1. daily approver reminders
def pending_rows(P):
    snap, rows = E.SNAPSHOT, []
    for b in P.bills:
        if b["status"] not in ("Pending Approval", "Pending PO"): continue
        nm, em, inact = E.approver_for(b, P)
        rows.append({"id": b["internalId"], "bill": b["tranId"], "vendor": b["entityName"], "amount": float(b["userTotal"]), "status": b["status"], "due": E.fdate(b["dueDate"]),
                     "age": (snap - dt.date.fromisoformat(b["tranDate"])).days, "past_due": max((snap - dt.date.fromisoformat(b["dueDate"])).days, 0),
                     "approver": nm, "email": em, "delegate_for": inact or ""})
    return rows


def approver_digests(P):
    by = collections.defaultdict(list)
    for r in pending_rows(P): by[r["approver"]].append(r)
    out = []
    for name, v in by.items():
        v.sort(key=lambda x: (-x["past_due"], -x["age"]))
        g = {"approver": name, "email": v[0]["email"], "count": len(v), "amount": round(sum(x["amount"] for x in v)), "past_due": sum(1 for x in v if x["past_due"]), "oldest": max(x["age"] for x in v), "bills": v}
        g["subject"] = f"Daily approvals: {g['count']} invoices waiting on you" + (f" ({g['past_due']} past due)" if g["past_due"] else "")
        g["text"] = (f"Hi {name.split()[0]},\n\nYou have {g['count']} vendor invoices waiting on your approval (${g['amount']:,.0f} in total). "
                     + (f"{g['past_due']} are already past their due date. " if g["past_due"] else "") + f"The oldest has waited {g['oldest']} days.\n\nMost urgent first:\n"
                     + "\n".join(f"- {x['vendor']} {x['bill']}: waiting {x['age']} days" + (f", {x['past_due']} days past due" if x["past_due"] else "") for x in v[:8])
                     + (f"\n- and {len(v) - 8} more" if len(v) > 8 else "")
                     + f"\n\nUntil these are approved we cannot give the vendors a payment date.\nYour full list: {SITE}/team#approvals\n\nAccounts Payable")
        g["nudge"] = g["text"]
        out.append(g)
    return sorted(out, key=lambda g: -g["count"])


# ----------------------------------------------------------------------------- 2. vendor notification sign-ups
def load_prefs():
    try: return json.load(open(PREFS_FILE))
    except Exception: return {}


def save_prefs(vid, events):
    os.makedirs(STATE_DIR, exist_ok=True)
    p = load_prefs(); p[str(vid)] = sorted(e for e in events if e in EVENTS)
    json.dump(p, open(PREFS_FILE, "w")); return p[str(vid)]


def vendor_notice(b, P, event):
    """One vendor-facing notice. Facts come from line_for (records only) and are fact-checked; returns None if the checker objects."""
    line, _, ev = E.line_for(b, P)
    if not line: return None
    v = P.vendor_by_id[b["entity"]]
    text = (f"Hello {v['companyName']} team,\n\n{EVENTS[event]}.\n{line}\n\nYou can see all of your invoices at {SITE}/vendor\n\n"
            "You are getting this because you signed up for payment updates. You can change that on the same page.\n\nAccounts Payable")
    if E.validate({"output_type": "draft_reply", "text": line, "_evidence": [ev]}, P): return None
    return {"type": "vendor_notice", "event": event, "to": v["remittanceEmail"], "vendor": v["companyName"], "invoice": b["tranId"], "subject": f"{EVENTS[event]}: {b['tranId']}", "text": text}


def approver_alert(b, P, waiting):
    nm, em, _ = E.approver_for(b, P)
    return {"type": "new_invoice", "to": em, "approver": nm, "vendor": b["entityName"], "invoice": b["tranId"], "subject": f"New invoice to approve: {b['entityName']} {b['tranId']}",
            "text": f"Hi {nm.split()[0]},\n\nA new invoice needs your approval: {b['entityName']} {b['tranId']}, due {E.fdate(b['dueDate'])}.\nYou now have {waiting} waiting.\n\nOpen the report: {SITE}/team#approvals\n\nAccounts Payable"}


# ----------------------------------------------------------------------------- 3. change detection (new invoices + stage changes)
def snapshot(P):
    return {b["internalId"]: stage_of(b, P) for b in P.bills}


def detect(P, before, prefs=None, everyone=False):
    """Compare today's records with the last snapshot. Returns the drafts to queue. `everyone=True` ignores sign-ups (used by the demo)."""
    prefs = load_prefs() if prefs is None else prefs
    waiting = collections.Counter(r["approver"] for r in pending_rows(P))
    out = []
    for b in P.bills:
        now, was, new = stage_of(b, P), before.get(b["internalId"], "missing"), b["internalId"] not in before
        if now is None or (not new and was == now): continue
        if new and now == 0: out.append(approver_alert(b, P, waiting[E.approver_for(b, P)[0]]))
        event = KEYS[now]
        if everyone or event in prefs.get(str(b["entity"]), []):
            n = vendor_notice(b, P, event)
            if n: out.append(n)
    return out


def demo_events(P, n=3):
    """For the website: pretend a few real invoices were one step earlier yesterday, and show exactly what would be queued. Clearly a simulation."""
    before, picked = snapshot(P), collections.Counter()
    for b in sorted(P.bills, key=lambda x: x["tranDate"], reverse=True):
        s = before[b["internalId"]]
        if s is None or picked[s] >= n: continue
        picked[s] += 1
        if s == 0: del before[b["internalId"]]
        else: before[b["internalId"]] = s - 1
    return detect(P, before, everyone=True)


def run(P, today=None):
    today = today or dt.date.today().isoformat()
    os.makedirs(STATE_DIR, exist_ok=True)
    drafts = [{"type": "approver_reminder", "to": g["email"], "approver": g["approver"], "subject": g["subject"], "text": g["text"]} for g in approver_digests(P)]
    if os.path.exists(SNAP_FILE): drafts += detect(P, {k: v for k, v in json.load(open(SNAP_FILE)).items()})
    else: print("First run: remembering today's invoices; changes are reported from the next run.")
    json.dump(snapshot(P), open(SNAP_FILE, "w"))
    folder = os.path.join(ROOT, "outbox", today); os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "outbox.jsonl"), "w") as f:
        for i, d in enumerate(drafts):
            d["status"] = "DRAFT - not sent"; f.write(json.dumps(d) + "\n")
            slug = re.sub(r"[^a-z0-9]+", "-", d["to"].lower())[:40]
            open(os.path.join(folder, f"{i:03d}_{d['type']}_{slug}.txt"), "w").write(f"To: {d['to']}\nSubject: {d['subject']}\nStatus: DRAFT - not sent\n\n{d['text']}\n")
    print(f"{len(drafts)} drafts in {folder}: " + ", ".join(f"{v} {k}" for k, v in collections.Counter(d["type"] for d in drafts).items()))
    return drafts


# ----------------------------------------------------------------------------- 4. help assistant (answers only from faq.json and the records)
STOP = set("a an the is are was were do does did i we you my our to of for in on at it this that and or how what when where why can could should would be have has with from about me us they them their there please need want get".split())
FAQ = json.load(open(os.path.join(ROOT, "webapp", "faq.json")))
stem = lambda w: re.sub(r"(ing|ed|es|s)$", "", w) if len(w) > 4 else w
toks = lambda s: [stem(w) for w in re.findall(r"[a-z]+", s.lower()) if w not in STOP]


def faq_match(q, aud=None):
    qt = set(toks(q)); best = []
    for f in FAQ:
        if f.get("aud") != aud: continue
        keys, title = set(toks(f["keys"])), set(toks(f["q"]))
        best.append((2 * len(qt & keys) + len(qt & title), f))
    best.sort(key=lambda x: -x[0])
    return best


def help_answer(q, P, ai=None, only_approver=None, vendor=None):
    q = (q or "").strip()[:500]
    if not q: return {"source": "none", "answer": "Ask a question or type an invoice number."}
    t = {"id": 0, "subject": "", "comments": [], "custom_fields": []}
    cands = E.invoice_candidates(t, q, P)
    bills = {b["internalId"]: b for c in cands for b in (P.by_full.get(c, []) or (P.by_tail.get(c, []) if c.isdigit() and len(c) >= 4 else []))}
    if vendor:             # a vendor may only look up their own invoices, and gets the vendor-safe wording
        mine = {k: b for k, b in bills.items() if b["entity"] == vendor}
        if bills and not mine: return {"source": "none", "answer": "I can only show invoices on your own account. Check the number, or contact Accounts Payable."}
        if 0 < len(mine) <= 4:
            return {"source": "records", "answer": "Here is what our records say.", "steps_labels": STAGES,
                    "invoices": [{"invoice": b["tranId"], "vendor": b["entityName"], "step": stage_of(b, P), "line": E.line_for(b, P)[0] or "A person at Accounts Payable is looking at this invoice."} for b in mine.values()]}
        bills = {}
    if only_approver:      # an employee who is not in Finance may only look up invoices that are waiting on them
        mine = {k: b for k, b in bills.items() if stage_of(b, P) == 0 and E.approver_for(b, P)[1].lower() == only_approver}
        if bills and not mine: return {"source": "none", "answer": "I can only show you invoices that are waiting on your approval. Ask Accounts Payable about this one."}
        bills = mine
    if 0 < len(bills) <= 4:
        lines = []
        for b in bills.values():
            line, _, _ = E.line_for(b, P); s = stage_of(b, P)
            extra = f" Waiting on {E.approver_for(b, P)[0]}." if s == 0 else ""
            lines.append({"invoice": b["tranId"], "vendor": b["entityName"], "step": s, "line": (line or "Needs a person: the payment records need checking.") + extra})
        return {"source": "records", "answer": "Here is what the records say.", "invoices": lines, "steps_labels": STAGES}
    aud = "vendor" if vendor else None
    ranked = faq_match(q, aud); top, f = ranked[0]
    if top < 3 and ai is not None and ai.available:
        ids = [x["id"] for x in FAQ if x.get("aud") == aud]
        raw = ai._generate("Pick the ONE FAQ that answers the employee's question, or 'none'. Reply as JSON.\nFAQs:\n" + "\n".join(f"{x['id']}: {x['q']}" for x in FAQ if x.get("aud") == aud) + "\n\nQUESTION: " + E.redact(q),
                           {"type": "OBJECT", "properties": {"id": {"type": "STRING", "enum": ids + ["none"]}}, "required": ["id"]}, 30)
        try:
            pick = json.loads(raw)["id"]
            if pick in ids: f, top = next(x for x in FAQ if x["id"] == pick), 3
        except Exception: pass
    if top < 3:
        return {"source": "none", "answer": "I don't have an answer for that, and I won't guess. " + ("Contact Accounts Payable." if vendor else "Ask the AP lead.") + " These are the topics I can help with:", "related": [x[1]["q"] for x in ranked[:4]]}
    return {"source": "faq", "title": f["q"], "steps": f["steps"], "related": [x[1]["q"] for x in ranked[1:4] if x[0] >= 2]}


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "run": run(E.Pack())
    else: print(__doc__)
