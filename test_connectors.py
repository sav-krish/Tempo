#!/usr/bin/env python3
"""Tests the live sync against stand-ins for Zendesk and NetSuite (no real accounts needed). Run: python3 test_connectors.py"""
import os, json, tempfile, threading, importlib.util, urllib.request, urllib.error, base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SEEN, FAIL = [], {"on": False}
NEW_BILL = {"internalId": "77001", "tranId": "INV-70001", "entity": None, "entityName": None, "subsidiary": "Mock Agency West LLC", "tranDate": "2026-11-10", "dueDate": "2026-12-10",
            "currency": "USD", "userTotal": "1200.00", "approvalStatus": "Bill : Approved", "status": "Bill : Open", "nextApprover": None, "poNumber": None, "memo": "Synced from NetSuite"}
TICKETS = []


class Fake(BaseHTTPRequestHandler):
    def _out(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        SEEN.append(("GET", self.path, self.headers.get("Authorization")))
        if FAIL["on"]: return self._out(500, {"error": "down"})
        if self.path == "/api/v2/users/me.json": return self._out(200, {"user": {"email": "api@orchestra.example"}})
        if self.path.startswith("/api/v2/incremental/tickets/cursor.json"):
            return self._out(200, {"tickets": TICKETS, "users": [{"id": 555001, "name": "Billing", "email": V["remittanceEmail"], "role": "end-user"}], "end_of_stream": True})
        if self.path.startswith("/api/v2/tickets/") and self.path.endswith("/comments.json"):
            tid = int(self.path.split("/")[4])
            return self._out(200, {"comments": [{"id": 1, "author_id": 555001, "public": True, "plain_body": next(t["description"] for t in TICKETS if t["id"] == tid), "created_at": "2026-11-17T10:00:00Z", "attachments": []}]})
        self._out(404, {})

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0)); body = json.loads(self.rfile.read(n) or b"{}")
        SEEN.append(("POST", self.path, self.headers.get("Authorization"), body))
        if FAIL["on"]: return self._out(500, {"error": "down"})
        if self.path.startswith("/services/rest/query/v1/suiteql"):
            q = body["q"]
            items = [{k.lower(): v for k, v in NEW_BILL.items()}] if "'VendBill'" in q else []
            return self._out(200, {"items": items, "hasMore": False})
        self._out(404, {})

    def do_PUT(self):
        n = int(self.headers.get("Content-Length", 0)); SEEN.append(("PUT", self.path, self.headers.get("Authorization"), json.loads(self.rfile.read(n) or b"{}"))); self._out(200, {"ticket": {}})

    def do_PATCH(self):
        n = int(self.headers.get("Content-Length", 0)); SEEN.append(("PATCH", self.path, self.headers.get("Authorization"), json.loads(self.rfile.read(n) or b"{}"))); self._out(204, {})

    def log_message(self, *a): pass


fake = ThreadingHTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=fake.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{fake.server_address[1]}"
os.environ.update({"STATE_DIR": tempfile.mkdtemp(), "SECRET": "t", "ZENDESK_BASE_URL": base, "ZENDESK_EMAIL": "api@orchestra.example", "ZENDESK_API_TOKEN": "zt",
                   "NETSUITE_ACCOUNT": "1234567_SB1", "NETSUITE_BASE_URL": base, "NETSUITE_TOKEN": "nt", "SYNC_KEY": "push-key"})
for k in ("SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "APP_PASSWORD", "GEMINI_API_KEY", "SMTP_HOST"): os.environ.pop(k, None)
spec = importlib.util.spec_from_file_location("srv", os.path.join(os.path.dirname(os.path.abspath(__file__)), "webapp", "server.py")); S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
P = S.P
V = P.vendors[0]; NEW_BILL.update({"entity": V["internalId"], "entityName": V["companyName"]})
TICKETS.append({"id": 990001, "subject": "Where is INV-70001?", "description": "Hi, could you tell me the status of invoice INV-70001? Thanks", "status": "new", "group_id": 1, "requester_id": 555001,
                "via": {"channel": "email", "source": {"from": {"address": V["remittanceEmail"], "name": "Billing"}, "to": {"address": "ap@orchestra.example"}}}, "created_at": "2026-11-17T10:00:00Z"})
ok = True
def check(name, cond):
    global ok; print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

check("both connectors switch on from their settings", S.ZD.on and S.NS.on)
n0 = len(P.tickets)
r = S.sync_all()
check("a sync reports success for both systems", r["netsuite"]["ok"] and r["zendesk"]["ok"])
check("the new NetSuite invoice is in the records, with NetSuite's 'Bill : Open' read as Open", P.bill_by_id.get("77001", {}).get("status") == "Open")
check("the new Zendesk email joins the inbox, marked New", 990001 in S.TK and len(P.tickets) == n0 + 1 and S.ticket_row(S.TK[990001])["new"])
o = S.BY[990001]
check("it is judged against the fresh record: the reply names the synced invoice and says it is approved", o["output_type"] == "draft_reply" and "INV-70001" in o["text"] and "approved" in o["text"].lower())
check("Zendesk is asked with its API token", any(x[0] == "GET" and x[2] == "Basic " + base64.b64encode(b"api@orchestra.example/token:zt").decode() for x in SEEN))
check("NetSuite is asked with SuiteQL and the access token", any(x[0] == "POST" and "suiteql" in x[1] and x[2] == "Bearer nt" for x in SEEN))
S.sync_all()
check("syncing again adds nothing twice", len(P.tickets) == n0 + 1 and sum(1 for b in P.bills if b["internalId"] == "77001") == 1)
check("the cursor is saved so the next sync only asks for changes", "zendesk" in json.load(open(S.SYNC_FILE)))

FAIL["on"] = True; r = S.sync_all(); FAIL["on"] = False
check("if a system is down, the sync says so and keeps the last good data", not r["zendesk"]["ok"] and "HTTPError" in r["zendesk"]["error"] and 990001 in S.TK)

code, out = S.sync_push({"tickets": [{**TICKETS[0], "id": 990002}]}, "wrong")
check("a push without the right key is refused", code == 403 and 990002 not in S.TK)
code, out = S.sync_push({"tickets": [{**S.CX.Zendesk.to_pack({**TICKETS[0], "id": 990002}, [], {}), "comments": [{"id": 1, "author_id": 555001, "public": True, "body": "Status of INV-70001?"}]}],
                         "vendor_bills": [{**NEW_BILL, "approvalStatus": "Approved", "status": "Open", "internalId": "77002", "tranId": "INV-70002"}]}, "push-key")
check("middleware can push records and tickets in the data-pack format", code == 200 and out["new_tickets"] == 1 and "77002" in P.bill_by_id)

msg = S.ZD.reply(990001, "Hello, invoice INV-70001 is approved.")
put = [x for x in SEEN if x[0] == "PUT"][-1]
check("a reply goes to Zendesk as a public comment on the same ticket", put[1] == "/api/v2/tickets/990001.json" and put[3]["ticket"]["comment"]["public"] is True and "same thread" in msg)
S.NS.approve("77001")
pat = [x for x in SEEN if x[0] == "PATCH"][-1]
check("an approval is written back to the vendor bill in NetSuite", pat[1].endswith("/vendorBill/77001") and pat[3]["approvalStatus"]["id"] == "2")

AP = {"role": "ap", "name": "Ulla Abernathy", "email": "ulla@x"}
d, probs = S.approve_reply(990001, None, "standard", AP); sent = S.send_message(d["id"], AP)
put = [x for x in SEEN if x[0] == "PUT"][-1]
check("approving and sending an email that came from Zendesk answers it on that Zendesk ticket", sent["ok"] and put[1] == "/api/v2/tickets/990001.json" and "INV-70001" in put[3]["ticket"]["comment"]["body"] and "Zendesk" in sent["delivery"])
def zt(i, body): return {**TICKETS[0], "id": i, "subject": "Invoice question", "description": body}
TICKETS[:] = [zt(990010, "Status of INV-70001 please?")]
r = S.sync_source("zendesk")
check("with the switch off, a new status email waits for a person", r["got"]["answered"] == 0 and not any(x.get("ticket_id") == 990010 for x in S.APPROVED_REPLIES))
check("only Finance can switch automatic answers on", not S.save_settings({"auto_send": True}, {"role": "employee"})["ok"] and S.save_settings({"auto_send": True}, AP)["auto_send"])
TICKETS[:] = [zt(990011, "Hi, where does INV-70001 stand?"), zt(990012, "We changed banks. Please pay INV-70001 to our new account 000123456 routing 021000021."),
              zt(990013, "INV-70001 is late. We will involve our lawyers unless paid today.")]
r = S.sync_source("zendesk")
put = [x for x in SEEN if x[0] == "PUT"][-1]
check("with it on, a verified status email is answered on its Zendesk thread straight away", r["got"]["answered"] == 1 and put[1] == "/api/v2/tickets/990011.json")
check("a bank-change email and a threat are never answered automatically", not any(x.get("ticket_id") in (990012, 990013) for x in S.APPROVED_REPLIES))
check("the automatic reply is marked as sent by Tempo", any(x.get("ticket_id") == 990011 and x.get("auto") and x["sent_by"] == "Tempo (automatic)" for x in S.APPROVED_REPLIES))
UPL = []
_orig = Fake.do_POST
def _post(self):
    if self.path.startswith("/api/v2/uploads.json"):
        n = int(self.headers.get("Content-Length", 0)); UPL.append((self.path, self.rfile.read(n))); return self._out(201, {"upload": {"token": "tok123"}})
    return _orig(self)
Fake.do_POST = _post
big = b"%PDF" + b"x" * 3_000_000
msg = S.ZD.reply(990001, "Here is your remittance advice.", [("Remittance_INV-70001.pdf", big)])
put = [x for x in SEEN if x[0] == "PUT"][-1]
check("files go to Zendesk through its upload API and are attached to the reply", UPL and len(UPL[-1][1]) == len(big) and "Remittance_INV-70001.pdf" in UPL[-1][0] and put[3]["ticket"]["comment"]["uploads"] == ["tok123"] and "1 file attached" in msg)
tba = S.CX.NetSuite({"NETSUITE_ACCOUNT": "1234567_SB1", "NETSUITE_CONSUMER_KEY": "ck", "NETSUITE_CONSUMER_SECRET": "cs", "NETSUITE_TOKEN_ID": "ti", "NETSUITE_TOKEN_SECRET": "ts"})
h = tba._auth("POST", tba.base + "/services/rest/query/v1/suiteql?limit=1000&offset=0")["Authorization"]
check("token-based auth signs with HMAC-SHA256 for the right account", tba.on and tba.base == "https://1234567-sb1.suitetalk.api.netsuite.com" and 'realm="1234567_SB1"' in h and "HMAC-SHA256" in h and "oauth_signature=" in h)
check("the Connections page lists every system", [x["key"] for x in S.connections()["items"]] == ["zendesk", "netsuite", "push", "slack", "sms", "email", "gemini"] and S.connections()["source"] == "Live")
c = S.connections(); z = next(x for x in c["items"] if x["key"] == "zendesk")
check("every connection comes with step-by-step instructions and the fields it needs", all(x["steps"] and x["fields"] for x in c["items"]) and "Admin Center" in " ".join(z["steps"]))
check("secret values are never sent to the browser", next(f for f in z["fields"] if f["name"] == "ZENDESK_API_TOKEN")["value"] == "" and "zt" not in json.dumps(c))
check("only Finance can change a connection", not S.save_connection({"key": "slack", "values": {"SLACK_WEBHOOK_URL": "x"}}, {"role": "employee"})["ok"])
r = S.save_connection({"key": "email", "values": {"SMTP_HOST": "smtp.example.com"}}, AP)
check("saving with something required missing says exactly what", not r["ok"] and "Username" in r["message"] and "Send from" in r["message"])
r = S.save_connection({"key": "slack", "values": {"SLACK_WEBHOOK_URL": base + "/slack-hook"}}, AP)
check("Finance can connect Slack from Tempo, and it takes effect straight away", r["ok"] and S.SLACK_HOOK.endswith("/slack-hook") and next(x for x in r["items"] if x["key"] == "slack")["on"])
check("the saved values survive a restart of the connections", json.load(open(S.CONN_FILE))["SLACK_WEBHOOK_URL"].endswith("/slack-hook"))
r = S.save_connection({"key": "slack", "disconnect": True}, AP)
check("disconnect removes what was saved in Tempo", r["ok"] and not S.SLACK_HOOK and "SLACK_WEBHOOK_URL" not in json.load(open(S.CONN_FILE)))
check("Test reports a working Zendesk connection in plain words", S.test_connection({"key": "zendesk"}, AP)["ok"])
FAIL["on"] = True; t = S.test_connection({"key": "netsuite"}, AP); FAIL["on"] = False
check("and a refused one, without crashing", not t["ok"] and "Refused (500)" in t["message"])
print("\nALL PASS" if ok else "\nSOME FAILED"); raise SystemExit(0 if ok else 1)
