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

f = Who(); check("Finance staff sign in", f.login(ap)[0] == 200 and J(f.req("/api/me")[1])["role"] == "ap")
check("Finance staff see the whole workspace", all(f.req(p)[0] == 200 for p in ("/team", "/api/tickets", "/api/radar", "/api/automations")))
check("Finance staff can preview any vendor", J(f.req("/api/vendor/invoices", {"as": v1["internalId"]})[1])["vendor"] == v1["companyName"])

e = Who(); check("an approver outside Finance signs in as an employee", e.login(emp)[0] == 200 and J(e.req("/api/me")[1])["role"] == "employee")
mine = J(e.req("/api/my")[1])
check("employee sees exactly their own pending invoices", mine["count"] == digs[0]["count"] and {b["bill"] for b in mine["bills"]} == {b["bill"] for b in digs[0]["bills"]})
check("employee cannot load the inbox, other approvers, automations or test data", all(e.req(p)[0] == 403 for p in ("/api/tickets", "/api/radar", "/api/automations", "/api/redteam", "/api/directory", "/api/ticket/41249")))
check("employee cannot open the vendor area or run the triage tool", e.req("/api/vendor/invoices", {"as": v1["internalId"]})[0] == 403 and e.req("/api/triage", {"sender": "a@b.c", "body": "x"})[0] == 403)
h = J(e.req("/api/help", {"q": "where is " + other["bills"][0]["bill"]})[1]); check("help will not show an employee an invoice that is waiting on someone else", h["source"] == "none")
h = J(e.req("/api/help", {"q": "where is " + digs[0]["bills"][0]["bill"]})[1]); check("help does show an employee their own pending invoice", h["source"] == "records")

b1, b2 = digs[0]["bills"][0]["bill"], digs[0]["bills"][1]["bill"]
r = J(e.req("/api/my/approve", {"bills": [b1, b2]})[1]); check("an approver can approve invoices that are waiting on them", r["changed"] == 2 and r["count"] == digs[0]["count"] - 2 and r["done"] == 2)
r = J(e.req("/api/my/approve", {"bills": [other["bills"][0]["bill"], "NOT-REAL"]})[1]); check("an approver cannot approve an invoice that is waiting on someone else", r["changed"] == 0 and other["bills"][0]["bill"] not in S.APPROVED)
r = J(e.req("/api/my/approve", {"bills": [b2], "undo": True})[1]); check("an approval can be taken back", r["done"] == 1 and b2 not in S.APPROVED)
check("approving in Tempo does not change the payment records", next(b for b in P.bills if b["tranId"] == b1)["status"] in ("Pending Approval", "Pending PO"))
q = J(f.req("/api/approved")[1]); check("Finance sees who approved what, to post it", [x["bill"] for x in q["items"]] == [b1] and q["items"][0]["by"] == digs[0]["approver"])
check("the approved list is closed to employees outside Finance", e.req("/api/approved")[0] == 403)

v = Who(); check("a vendor signs in", v.login(v1["remittanceEmail"])[0] == 200 and J(v.req("/api/me")[1])["role"] == "vendor")
inv = J(v.req("/api/vendor/invoices", {})[1]); check("vendor sees only their own invoices", inv["vendor"] == v1["companyName"] and inv["total"] == sum(1 for b in P.bills if b["entity"] == v1["internalId"]))
inv2 = J(v.req("/api/vendor/invoices", {"as": v2["internalId"], "token": S.vtoken(v2["internalId"])})[1]); check("vendor cannot switch to another vendor by asking", inv2["vendor"] == v1["companyName"])
check("vendor cannot approve anything", v.req("/api/my/approve", {"bills": [b2]})[0] == 403 and b2 not in S.APPROVED)
check("vendor cannot load any staff page or data", v.req("/team")[0] == 302 and all(v.req(p)[0] == 403 for p in ("/api/tickets", "/api/radar", "/api/my", "/api/automations")) and v.req("/api/help", {"q": "x"})[0] == 403)
t = Who(); t.o.addheaders = [("Cookie", "tempo=" + S.make_session({"role": "ap", "id": "1", "email": ap, "name": "x", "title": "x"})[:-4] + "0000")]; check("a tampered session cookie is refused", t.req("/api/tickets")[0] == 401)
t = Who(); t.o.addheaders = [("Cookie", "tempo=" + S.make_session({"role": "ap", "id": "1", "email": "stranger@example.com", "name": "x", "title": "x"}))]; check("a session for an email no longer in the records is refused", t.req("/api/tickets")[0] == 401)
v.req("/api/logout"); check("after sign-out the data is closed again", v.req("/api/vendor/invoices", {})[0] == 401)
for _ in range(9): r = Who().login(ap, "wrong")
check("repeated wrong passwords are slowed down", r[0] == 429)
print("\nALL PASS" if ok else "\nSOME FAILED"); raise SystemExit(0 if ok else 1)
