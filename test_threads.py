#!/usr/bin/env python3
"""Tests team threads and the Slack /tempo command. Run: python3 test_threads.py"""
import os, json, tempfile, threading, importlib.util, time, hmac, hashlib, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
GOT = []


class Hook(BaseHTTPRequestHandler):
    def do_POST(self):
        GOT.append(json.loads(self.rfile.read(int(self.headers["Content-Length"])))); self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"ok")
    def log_message(self, *a): pass


hook = ThreadingHTTPServer(("127.0.0.1", 0), Hook); threading.Thread(target=hook.serve_forever, daemon=True).start()
os.environ.update({"STATE_DIR": tempfile.mkdtemp(), "SECRET": "t", "SLACK_WEBHOOK_URL": f"http://127.0.0.1:{hook.server_address[1]}/hook", "SLACK_SIGNING_SECRET": "slack-secret"})
for k in ("SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "ZENDESK_API_TOKEN", "NETSUITE_TOKEN", "GEMINI_API_KEY"): os.environ.pop(k, None)
spec = importlib.util.spec_from_file_location("srv", os.path.join(os.path.dirname(os.path.abspath(__file__)), "webapp", "server.py")); S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
ok = True
def check(name, cond):
    global ok; print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

P = S.P
ap = {"role": "ap", "email": "ulla.abernathy@orchestra-mock.example", "name": "Ulla Abernathy"}
g = S.A.approver_digests(P)[0]; bill = g["bills"][0]
appr = {"role": "employee", "email": g["email"].lower(), "name": g["approver"]}
stranger = {"role": "employee", "email": S.A.approver_digests(P)[1]["email"].lower(), "name": "Other"}

r = S.thread_new({"kind": "invoice", "ref": bill["bill"], "text": "Why is this one held? The vendor has asked twice."}, ap)
th = S.thread_get(r["id"], ap)
check("a thread about an invoice opens with Tempo's facts from the records", th["msgs"][0]["name"] == "Tempo" and bill["bill"] in th["msgs"][0]["text"] and "Waiting on" in th["msgs"][0]["text"])
check("the invoice's approver is added to the thread automatically", appr["email"] in [p["email"] for p in th["people"]])
check("the approver sees it as unread; someone not involved cannot see it", S.thread_list(appr)["unread"] >= 1 and S.thread_get(r["id"], stranger) is None and not S.thread_list(stranger)["threads"])
S.thread_act({"id": r["id"], "text": "Approving now. It was waiting on the PO."}, appr)
check("reading the thread clears the unread count", S.thread_list(appr)["unread"] == 0 and S.thread_list(ap)["unread"] == 1)
check("starting a thread on the same invoice reuses the open one", S.thread_new({"kind": "invoice", "ref": bill["bill"]}, ap)["id"] == r["id"])
S.thread_act({"id": r["id"], "text": "@Elena Lockhart can you sign off on the late fee?"}, ap)
check("@First Last brings that person into the thread", "elena.lockhart@orchestra-mock.example" in S.thread_get(r["id"], ap)["people"].__repr__())
time.sleep(0.5)
check("each message is mirrored to Slack, with a link back to the thread", len(GOT) >= 3 and bill["bill"] in GOT[-1]["text"] and "#threads/" + r["id"] in GOT[-1]["text"])
t2 = S.thread_new({"kind": "ticket", "ref": P.tickets[0]["id"]}, ap)
check("a thread about an email opens with Tempo's verdict on it", "Tempo's call" in S.thread_get(t2["id"], ap)["msgs"][0]["text"])


def slack(text, secret="slack-secret", age=0):
    raw = urllib.parse.urlencode({"text": text, "user_name": "omar"}).encode(); ts = str(int(time.time()) - age)
    sig = "v0=" + hmac.new(secret.encode(), f"v0:{ts}:".encode() + raw, hashlib.sha256).hexdigest()
    return S.slack_command(raw, {"X-Slack-Request-Timestamp": ts, "X-Slack-Signature": sig})


code, out = slack(bill["bill"])
check("/tempo INV-… in Slack answers where the invoice stands", code == 200 and bill["bill"] in out["text"] and "Waiting on" in out["text"])
check("a request not signed by Slack, or an old one, is refused", slack(bill["bill"], "wrong")[0] == 401 and slack(bill["bill"], age=900)[0] == 401)
n = len(S.thread_get(r["id"], ap)["msgs"]); code, out = slack(f"note {bill['bill']} Chased the approver on the phone.")
check("/tempo note adds a note from Slack to the invoice's thread", code == 200 and len(S.thread_get(r["id"], ap)["msgs"]) == n + 1 and S.thread_get(r["id"], ap)["msgs"][-1]["source"] == "slack")
g2 = S.A.approver_digests(P)[2]; b2 = g2["bills"][0]; ap2 = {"role": "employee", "email": g2["email"].lower(), "name": g2["approver"]}
t3 = S.thread_new({"kind": "invoice", "ref": b2["bill"], "text": "Can you look at this one today?"}, ap)["id"]
check("a thread shows who it is waiting on (the approver who has not answered)", S.thread_get(t3, ap)["waiting"]["names"] == [g2["approver"]])
check("and the list shows it too", next(x for x in S.thread_list(ap)["threads"] if x["id"] == t3)["waiting"]["names"] == [g2["approver"]])
S.thread_act({"id": t3, "text": "It is waiting on purchase order PO-77120. I will approve once that is in."}, ap2)
sug = S.thread_get(t3, ap)["suggestion"]
check("a PO number said in the thread is offered as an update to the record", sug and sug["value"] == "PO-77120" and sug["invoice"] == b2["bill"])
check("only Finance sees and applies record updates", S.thread_get(t3, ap2)["suggestion"] is None and not S.thread_apply({"id": t3, "value": "PO-77120"}, ap2)["ok"])
r = S.thread_apply({"id": t3, "value": "PO-77120"}, ap)
check("applying it writes the PO to the invoice and notes it in the thread", r["ok"] and P.bill_by_id[b2["id"]]["poNumber"] == "PO-77120" and "Added PO number PO-77120" in r["msgs"][-1]["text"] and r["suggestion"] is None)
print("\nALL PASS" if ok else "\nSOME FAILED"); raise SystemExit(0 if ok else 1)
