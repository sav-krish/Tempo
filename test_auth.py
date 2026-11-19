#!/usr/bin/env python3
"""Tests sign-in and who-sees-what, without calling Supabase (a stand-in checks the password). Run: python3 test_auth.py"""
import os, json, tempfile, importlib.util, threading, urllib.request, urllib.error, http.cookiejar, time
os.environ.update({"SUPABASE_URL": "https://example.supabase.co", "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test", "STATE_DIR": tempfile.mkdtemp(), "SECRET": "test-secret"})
spec = importlib.util.spec_from_file_location("srv", os.path.join(os.path.dirname(os.path.abspath(__file__)), "webapp", "server.py")); S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
def fake(email, pw):
    if pw != "right": raise urllib.error.HTTPError("x", 400, "bad", {}, None)
    return email
S.sb_password_login = fake
srv = S.HTTPServer(("127.0.0.1", 0), S.H); port = srv.server_address[1]; threading.Thread(target=srv.serve_forever, daemon=True).start()
ok = True
def check(name, cond):
    global ok; print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)
class Who:
    def __init__(s): s.o = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()), NoRedirect())
    def req(s, path, body=None):
        r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode() if body is not None else None)
        try: x = s.o.open(r); return x.status, x.read()
        except urllib.error.HTTPError as e: return e.code, e.read()
    def login(s, email, pw="right"): return s.req("/api/login", {"email": email, "password": pw})
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None
P = S.P; J = lambda b: json.loads(b)
ap = next(e for e in P.employees if e["department"] == "Finance" and e["isInactive"] != "T")["email"]
digs = S.A.approver_digests(P); emp, other = digs[0]["email"], digs[1]
gone = next(e for e in P.employees if e["isInactive"] == "T")["email"]
v1, v2 = P.vendors[0], P.vendors[1]

a = Who(); check("no sign-in: team page redirects to /login", a.req("/team")[0] == 302); check("no sign-in: data is refused", a.req("/api/tickets")[0] == 401 and a.req("/api/vendor/invoices", {})[0] == 401)
check("the landing page (with sign-in) is public", a.req("/")[0] == 200 and a.req("/login")[0] == 200)
check("wrong password is refused", a.login(ap, "wrong")[0] == 401 and a.req("/api/tickets")[0] == 401)
check("an email that is not in the records gets no access even with a valid password", Who().login("stranger@example.com")[0] == 403)
check("an inactive employee gets no access", Who().login(gone)[0] == 403)

x = Who(); r = x.req("/api/login", {"email": v1["remittanceEmail"], "password": "right", "as": "staff"}); check("a vendor who picks 'I work at Orchestra' is told to sign in as a vendor, and is not signed in", r[0] == 403 and J(r[1])["switch"] == "vendor" and x.req("/api/vendor/invoices", {})[0] == 401)
x = Who(); r = x.req("/api/login", {"email": ap, "password": "right", "as": "vendor"}); check("staff who pick 'I'm a vendor' are told to use the staff side, and are not signed in", r[0] == 403 and J(r[1])["switch"] == "staff" and x.req("/api/tickets")[0] == 401)
x = Who(); check("the right side signs in normally", x.req("/api/login", {"email": v1["remittanceEmail"], "password": "right", "as": "vendor"})[0] == 200 and Who().req("/api/login", {"email": ap, "password": "right", "as": "staff"})[0] == 200)

f = Who(); check("Finance staff sign in", f.login(ap)[0] == 200 and J(f.req("/api/me")[1])["role"] == "ap")
check("Finance staff see the whole workspace", all(f.req(p)[0] == 200 for p in ("/team", "/api/tickets", "/api/radar", "/api/automations")))
check("Finance staff can preview any vendor", J(f.req("/api/vendor/invoices", {"as": v1["internalId"]})[1])["vendor"] == v1["companyName"])

e = Who(); check("an approver outside Finance signs in as an employee", e.login(emp)[0] == 200 and J(e.req("/api/me")[1])["role"] == "employee")
mine = J(e.req("/api/my")[1])
check("employee sees exactly their own pending invoices", mine["count"] == digs[0]["count"] and {b["id"] for b in mine["bills"]} == {b["id"] for b in digs[0]["bills"]})
check("employee cannot load the full inbox, other approvers, automations or test data", all(e.req(p)[0] == 403 for p in ("/api/tickets", "/api/radar", "/api/automations", "/api/redteam", "/api/directory")))
mt = J(e.req("/api/my/tickets")[1])["tickets"]; ids = {x["id"] for x in mt}
check("employee has their own emails (sent by them, copied to them, or about their invoices)", len(ids) >= 1 and ids == S.MY_TICKETS[emp])
d = J(e.req(f"/api/ticket/{next(iter(ids))}")[1]); check("employee can open one of their emails with the verdict, the drafted text and the proof", d["verdict"]["title"] and "text" in d and d["checks"] and d["readonly"] is True)
notmine = next(x["id"] for x in P.tickets if x["id"] not in ids); check("employee cannot open an email that is not theirs", e.req(f"/api/ticket/{notmine}")[0] == 403)
iv = J(e.req("/api/my/invoice/" + digs[0]["bills"][0]["id"])[1]); check("employee can open the full detail of an invoice waiting on them", iv["invoice"] == digs[0]["bills"][0]["bill"] and iv["step"] == 0 and iv["why"] and iv["line"])
check("employee cannot open the detail of an invoice waiting on someone else", e.req("/api/my/invoice/" + other["bills"][0]["id"])[0] == 403)
check("employee cannot record a decision on a draft (Finance only)", e.req("/api/decision", {"ticket_id": next(iter(ids)), "decision": "approve"})[0] == 403)
check("employee cannot open the vendor area or run the triage tool", e.req("/api/vendor/invoices", {"as": v1["internalId"]})[0] == 403 and e.req("/api/triage", {"sender": "a@b.c", "body": "x"})[0] == 403)
h = J(e.req("/api/help", {"q": "where is " + other["bills"][0]["bill"]})[1]); check("help will not show an employee an invoice that is waiting on someone else", h["source"] == "none")
h = J(e.req("/api/help", {"q": "where is " + digs[0]["bills"][0]["bill"]})[1]); check("help does show an employee their own pending invoice", h["source"] == "records")

R1, R2 = digs[0]["bills"][0], digs[0]["bills"][1]; b1, b2 = R1["id"], R2["id"]; bill1 = P.bill_by_id[b1]
vend1 = next(k for k, vid in S.VENDOR_LOGIN.items() if vid == bill1["entity"]); S.A.save_prefs(bill1["entity"], ["approved"])
r = J(e.req("/api/my/approve", {"bills": [b1, b2]})[1]); check("an approver can approve invoices that are waiting on them", r["changed"] == 2 and r["count"] == digs[0]["count"] - 2 and r["done"] == 2)
check("the approved invoice now shows as Approved in the approver's own detail view", J(e.req("/api/my/invoice/" + b1)[1])["step"] == 1)
vv = Who(); vv.login(vend1); row = next(x for x in J(vv.req("/api/vendor/invoices", {})[1])["invoices"] if x["invoice"] == bill1["tranId"])
check("the vendor sees that invoice as Approved straight away, with the standard window and no invented date", row["status"] == "approved" and row["key_date"] is None and "5 to 10 business days" in row["line"])
check("Finance totals drop by the approved invoices", J(f.req("/api/radar")[1])["total"] == sum(g["count"] for g in digs) - 2)
check("a vendor who signed up for 'approved' gets a drafted update", any(x["invoice"] == bill1["tranId"] and x["status"].startswith("DRAFT") for x in J(f.req("/api/automations")[1])["live"]))
r = J(e.req("/api/my/approve", {"bills": [other["bills"][0]["id"], "NOT-REAL"]})[1]); check("an approver cannot approve an invoice that is waiting on someone else", r["changed"] == 0 and other["bills"][0]["id"] not in S.APPROVED)
r = J(e.req("/api/my/approve", {"bills": [b2], "undo": True})[1]); check("an approval can be taken back, and the invoice returns to waiting", r["done"] == 1 and b2 not in S.APPROVED and P.bill_by_id[b2]["status"] == "Pending Approval")
import csv as _csv
check("the data pack file on disk is not rewritten", next(x for x in _csv.DictReader(open(os.path.join(S.E.find_data_dir(), "vendor_bills.csv"))) if x["internalId"] == b1)["status"] in ("Pending Approval", "Pending PO"))
q = J(f.req("/api/approved")[1]); check("Finance sees who approved what", [x["bill"] for x in q["items"]] == [R1["bill"]] and q["items"][0]["by"] == digs[0]["approver"])
check("the approvals log is closed to employees outside Finance", e.req("/api/approved")[0] == 403)

L = J(f.req("/api/lookup?q=" + R2["bill"].lower().replace("-", "+"))[1]); check("Finance can look up an invoice by a messy number and see the full record", any(b["invoice"] == R2["bill"] for b in L["bills"]) and L["bills"][0]["why"] and "approver" in L["bills"][0])
L = J(f.req("/api/lookup?q=" + v1["companyName"].split()[0].lower())[1]); check("Finance can look up a vendor by name", L["vendors"] and L["vendors"][0]["name"] == v1["companyName"])
check("lookup is closed to employees outside Finance and to vendors", e.req("/api/lookup?q=inv")[0] == 403)
n0 = len(J(f.req("/api/tickets")[1])["tickets"])
r = J(f.req("/api/intake", {"sender": v1["remittanceEmail"], "subject": "where is my money", "body": "hey any news on invoice " + next(b for b in P.bills if b["entity"] == v1["internalId"])["tranId"] + " pls"})[1])
check("a pasted email is classified and joins the inbox", r["ok"] and r["items"][0]["sender"]["known"] and r["items"][0]["invoices"] and len(J(f.req("/api/tickets")[1])["tickets"]) == n0 + 1)
nt = r["items"][0]["id"]; d = J(f.req(f"/api/ticket/{nt}")[1]); check("the new ticket opens with a verdict, a reply and proof", d["verdict"]["title"] and d["checks"] and d["new"] is True)
batch = json.load(open(os.path.join(S.E.find_data_dir(), "tickets.json"))); sample = {"tickets": [dict(x, id=x["id"] + 700000) for x in batch["tickets"][:3]], "users": batch["users"]}
r = J(f.req("/api/intake", sample)[1]); check("a ticket file in the case format is classified ticket by ticket", r["ok"] and len(r["items"]) == 3 and all(x["category"] for x in r["items"]))
r2 = J(f.req("/api/intake", sample)[1]); check("uploading the same file twice does not duplicate tickets", all(x["already"] for x in r2["items"]))
r = J(f.req("/api/intake", {"sender": "x@evil.example", "subject": "bank", "body": "We changed banks. Please send all future payments to account 000123456 routing 021000021."})[1]); check("a new bank-change email is flagged as possible fraud", r["items"][0]["bucket"] == "fraud")
check("intake is closed to employees outside Finance and to vendors", e.req("/api/intake", {"sender": "a@b.c", "body": "x"})[0] == 403)

v = Who(); check("a vendor signs in", v.login(v1["remittanceEmail"])[0] == 200 and J(v.req("/api/me")[1])["role"] == "vendor")
inv = J(v.req("/api/vendor/invoices", {})[1]); check("vendor sees only their own invoices", inv["vendor"] == v1["companyName"] and inv["total"] == sum(1 for b in P.bills if b["entity"] == v1["internalId"]))
inv2 = J(v.req("/api/vendor/invoices", {"as": v2["internalId"], "token": S.vtoken(v2["internalId"])})[1]); check("vendor cannot switch to another vendor by asking", inv2["vendor"] == v1["companyName"])
mine_inv = inv["invoices"][0]; d = J(v.req("/api/vendor/invoice", {"id": mine_inv["id"]})[1])
check("vendor can open one of their invoices and see why it has its status, plus the update email", d["ok"] and len(d["why"]) >= 2 and d["email"]["text"] and d["staff"] is False)
check("the reasons shown to a vendor name no approver and no amount", not any(g["approver"].split()[0] in json.dumps(d) for g in digs) and "$" not in json.dumps(d))
other_inv = next(b for b in P.bills if b["entity"] == v2["internalId"])["internalId"]
check("vendor cannot open another vendor's invoice", J(v.req("/api/vendor/invoice", {"id": other_inv})[1])["ok"] is False)
check("vendor cannot approve an outgoing email or ask the AI to write one", J(v.req("/api/vendor/notice_approve", {"id": mine_inv["id"]})[1])["ok"] is False and J(v.req("/api/vendor/notice_ai", {"id": mine_inv["id"]})[1])["ok"] is False)
sch = next(b for b in P.bills if b["entity"] == v1["internalId"] and S.A.stage_of(b, P) == 2)
r = J(f.req("/api/vendor/notice_approve", {"as": v1["internalId"], "id": sch["internalId"]})[1]); check("Finance can approve the update email for a vendor's invoice", r["ok"] and any(x.get("bill") == sch["internalId"] for x in J(f.req("/api/automations")[1])["replies"]))
r = J(f.req("/api/vendor/notice_approve", {"as": v1["internalId"], "id": sch["internalId"], "text": "Hello, your invoice will be paid on December 25, 2026.", "source": "edited"})[1]); check("an edited update email with a date that is not in the records is refused", r["ok"] is False and r["problems"])
r = J(f.req("/api/vendor/notice_approve", {"as": v1["internalId"], "id": sch["internalId"], "send": True})[1]); check("Finance can approve and send; the message is marked Sent with who and when", r["ok"] and r["status"] == "Sent" and r["sent_by"] and "Tempo" in r["delivery"])
msgs = J(v.req("/api/vendor/invoices", {})[1])["messages"]; check("the vendor sees the sent message inside Tempo", len(msgs) == 1 and sch["tranId"] in msgs[0]["text"])
v2w = Who(); v2w.login(v2["remittanceEmail"]); check("another vendor does not see that message", J(v2w.req("/api/vendor/invoices", {})[1])["messages"] == [])
check("a vendor or an employee cannot press Send", J(v.req("/api/vendor/notice_approve", {"id": mine_inv["id"], "send": True})[1])["ok"] is False and v.req("/api/send", {"id": r["id"]})[0] == 403 and e.req("/api/send", {"id": r["id"]})[0] == 403)
h = J(v.req("/api/vendor/help", {"q": "when will I be paid?"})[1]); check("vendors have Mozart with vendor answers", h["source"] == "faq" and "paid" in h["title"].lower())
h = J(v.req("/api/vendor/help", {"q": "where is " + next(b for b in P.bills if b["entity"] == v2["internalId"])["tranId"]})[1]); check("Mozart will not show a vendor another vendor's invoice", h["source"] == "none")
h = J(v.req("/api/vendor/help", {"q": "A vendor asked to change their bank details"})[1]); check("vendors never get the staff-only procedures", "Do not reply" not in json.dumps(h))
check("vendor cannot approve anything", v.req("/api/my/approve", {"bills": [b2]})[0] == 403 and b2 not in S.APPROVED)
check("vendor cannot use lookup or intake", v.req("/api/lookup?q=a")[0] == 403 and v.req("/api/intake", {"sender": "a@b.c", "body": "x"})[0] == 403)
check("vendor cannot load any staff page or data", v.req("/team")[0] == 302 and all(v.req(p)[0] == 403 for p in ("/api/tickets", "/api/radar", "/api/my", "/api/automations")) and v.req("/api/help", {"q": "x"})[0] == 403)
t = Who(); t.o.addheaders = [("Cookie", "tempo=" + S.make_session({"role": "ap", "id": "1", "email": ap, "name": "x", "title": "x"})[:-4] + "0000")]; check("a tampered session cookie is refused", t.req("/api/tickets")[0] == 401)
t = Who(); t.o.addheaders = [("Cookie", "tempo=" + S.make_session({"role": "ap", "id": "1", "email": "stranger@example.com", "name": "x", "title": "x"}))]; check("a session for an email no longer in the records is refused", t.req("/api/tickets")[0] == 401)
v.req("/api/logout"); check("after sign-out the data is closed again", v.req("/api/vendor/invoices", {})[0] == 401)
still = next(b for g in S.A.approver_digests(P) if g["email"] == emp for b in g["bills"])
r = f.req("/api/threads/new", {"kind": "invoice", "ref": still["bill"], "text": "Can you look at this one?"}); tid = J(r[1])["id"]
check("an approver can open Threads and read a thread about their own invoice", e.req("/api/threads")[0] == 200 and e.req("/api/threads/" + tid)[0] == 200)
o2 = Who(); o2.login(other["email"]); check("another approver cannot read it", o2.req("/api/threads/" + tid)[0] == 403)
check("vendors cannot reach Threads", v.req("/api/threads")[0] in (401, 403))
c = Who(); check("the Slack command answers only requests signed by Slack", c.req("/api/slack/command", {})[0] == 401)
x = Who(); check("the shared password 'Tempo' signs in any staff email on file, without Supabase", x.login(ap, "Tempo")[0] == 200 and J(x.req("/api/me")[1])["role"] == "ap")
x = Who(); check("it works for vendors too, and ignores capitals and stray spaces", x.req("/api/login", {"email": v1["remittanceEmail"], "password": " tempo ", "as": "vendor"})[0] == 200)
check("it does not open an email that is not on file", Who().login("stranger@example.com", "Tempo")[0] == 403)
check("it still respects the staff/vendor door", Who().req("/api/login", {"email": v1["remittanceEmail"], "password": "Tempo", "as": "staff"})[0] == 403)
check("the sign-in page shows the password", J(Who().req("/api/me")[1])["hint"] == "Tempo")
staff_ok = all((lambda x: x.req("/api/login", {"email": e["email"], "password": "Tempo", "as": "staff"})[0] == 200 and J(x.req("/api/me")[1])["email"] == e["email"].lower())(Who())
               for e in P.employees if e["isInactive"] != "T")
check("every active employee signs in to their OWN account with Tempo", staff_ok)
vend = sorted(S.VENDOR_LOGIN.items())
vend_ok = all((lambda x: x.req("/api/login", {"email": em, "password": "Tempo", "as": "vendor"})[0] == 200 and J(x.req("/api/vendor/invoices", {})[1])["vendor"] == P.vendor_by_id[vid]["companyName"])(Who())
              for em, vid in vend)
check(f"every vendor contact on file ({len(vend)}) signs in to their own vendor's page with Tempo", vend_ok)
check("an inactive employee cannot sign in", Who().req("/api/login", {"email": gone, "password": "Tempo", "as": "staff"})[0] == 403)
acts = J(f.req("/api/activity")[1])["items"]
check("the activity log records sign-ins and wrong passwords, for Finance to review", any(x["action"] == "Signed in" for x in acts) and any(x["action"] == "Wrong password" for x in acts))
check("staff outside Finance and vendors cannot read it", e.req("/api/activity")[0] == 403 and v.req("/api/activity")[0] in (401, 403))
x = Who(); r = x.req("/api/login", {"email": "Tempo", "password": "Test", "as": "staff"}); me = J(x.req("/api/me")[1])
check("demo login Tempo / Test on the staff side opens Finance", r[0] == 200 and me["role"] == "ap" and me["name"] == "Ulla Abernathy")
x = Who(); r = x.req("/api/login", {"email": "tempo", "password": "test", "as": "vendor"}); me = J(x.req("/api/me")[1])
check("the same login on the vendor side opens a vendor's page", r[0] == 200 and me["role"] == "vendor" and me["name"] == "Amberline Transcription")
check("the demo username with a wrong password is refused", Who().req("/api/login", {"email": "Tempo", "password": "nope", "as": "staff"})[0] == 401)
for u, role, side in (("finance", "ap", "staff"), ("employee", "employee", "vendor"), ("vendor", "vendor", "staff")):
    x = Who(); r = x.req("/api/login", {"email": u, "password": "demo", "as": side}); me = J(x.req("/api/me")[1])
    check(f"demo account '{u}' / 'demo' signs in as {role}, from either side of the page", r[0] == 200 and me["role"] == role)
check("a demo account with the wrong password is refused", Who().req("/api/login", {"email": "finance", "password": "Demo1"})[0] == 401)
x = Who(); x.req("/api/login", {"email": "employee", "password": "demo"})
check("the employee demo sees only their own work, not the Finance inbox", x.req("/api/tickets")[0] == 403 and x.req("/api/my")[0] == 200)
x = Who(); x.req("/api/login", {"email": "vendor", "password": "demo"})
check("the vendor demo sees only its own invoices", x.req("/api/tickets")[0] == 403 and J(x.req("/api/vendor/invoices", {})[1])["ok"])
for _ in range(9): r = Who().login(ap, "wrong")
check("repeated wrong passwords are slowed down", r[0] == 429)
print("\nALL PASS" if ok else "\nSOME FAILED"); raise SystemExit(0 if ok else 1)
