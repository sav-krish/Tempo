#!/usr/bin/env python3
"""Tests text messages to and from vendors, against a stand-in for Twilio. Run: python3 test_sms.py"""
import os, json, tempfile, threading, importlib.util, urllib.parse, hmac, hashlib, base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
SENT = []


class Fake(BaseHTTPRequestHandler):
    def do_POST(self):
        f = dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers["Content-Length"])).decode())); SENT.append(f)
        b = json.dumps({"sid": "SM1"}).encode(); self.send_response(201); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass


fake = ThreadingHTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=fake.serve_forever, daemon=True).start()
os.environ.update({"STATE_DIR": tempfile.mkdtemp(), "SECRET": "t", "TWILIO_ACCOUNT_SID": "AC1", "TWILIO_AUTH_TOKEN": "tok", "TWILIO_FROM": "+15125550000",
                   "TWILIO_BASE_URL": f"http://127.0.0.1:{fake.server_address[1]}", "SITE_URL": "https://tempo.example"})
for k in ("SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "ZENDESK_API_TOKEN", "NETSUITE_TOKEN", "GEMINI_API_KEY", "SMTP_HOST", "SLACK_WEBHOOK_URL"): os.environ.pop(k, None)
spec = importlib.util.spec_from_file_location("srv", os.path.join(os.path.dirname(os.path.abspath(__file__)), "webapp", "server.py")); S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
ok = True
def check(name, cond):
    global ok; print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

P = S.P
g = S.A.approver_digests(P)[0]; bill = P.bill_by_id[g["bills"][0]["id"]]; vid = bill["entity"]; v = P.vendor_by_id[vid]
VW = {"role": "vendor", "id": vid, "email": v["remittanceEmail"], "name": v["companyName"]}
r = S.vendor_sms({"action": "start", "phone": "12"}, VW)
check("a number that is not a phone number is refused", not r["ok"])
r = S.vendor_sms({"action": "start", "phone": "(512) 555-0142"}, VW)
code = SENT[-1]["Body"].split("code is ")[1][:6]
check("a 6-digit code is texted to the number, from Orchestra's number", r["ok"] and SENT[-1]["To"] == "+15125550142" and SENT[-1]["From"] == "+15125550000" and code.isdigit() and "demo_code" not in r)
check("the page shows the number masked", r["phone"].endswith("0142") and "512555" not in r["phone"])
check("a wrong code is refused", not S.vendor_sms({"action": "verify", "code": "000000" if code != "000000" else "111111"}, VW)["ok"])
r = S.vendor_sms({"action": "verify", "code": code}, VW)
check("the right code turns texts on", r["ok"] and r["verified"] and "texts are on" in SENT[-1]["Body"])
S.vendor_sms({"action": "events", "events": ["approved", "paid", "nonsense"]}, VW)
check("the vendor chooses what to be texted about", S.SMS[vid]["events"] == ["approved", "paid"])
n = len(SENT); S.my_approve({"bills": [bill["internalId"]]}, {"email": g["email"].lower(), "name": g["approver"], "role": "employee", "title": ""})
check("when the approver approves, the vendor gets a text built from the records", len(SENT) == n + 1 and bill["tranId"] in SENT[-1]["Body"] and "approved" in SENT[-1]["Body"].lower() and "STOP" in SENT[-1]["Body"])
check("a stage the vendor did not pick sends nothing", S.text_vendor(vid, "x", "scheduled") is None)
check("texting an invoice number answers with its status", bill["tranId"] in S.sms_reply("+15125550142", "status of " + bill["tranId"] + "?"))
other = next(b for b in P.bills if b["entity"] != vid)
n0 = len(P.tickets); rep = S.sms_reply("+15125550142", other["tranId"])
check("another vendor's invoice is never shown", other["tranId"] not in rep and len(P.tickets) == n0 + 1)
n0 = len(P.tickets); rep = S.sms_reply("+15125550142", "Can a person call me about the late fee?")
check("asking for a person becomes a ticket in the inbox", len(P.tickets) == n0 + 1 and P.tickets[0]["subject"].startswith("Text message from") and "our team has your message" in rep)
check("an unknown number is told how to sign up, and nothing is shown", "could not match" in S.sms_reply("+19995550100", bill["tranId"]))
S.sms_reply("+15125550142", "STOP"); n = len(SENT)
check("STOP stops every text", S.text_vendor(vid, "x", "approved") is None and len(SENT) == n)
S.sms_reply("+15125550142", "START")
check("START turns them back on", S.text_vendor(vid, "hello", "approved") is not None)
url = "https://tempo.example/api/sms/inbound"; params = {"From": "+15125550142", "Body": bill["tranId"]}
sig = base64.b64encode(hmac.new(b"tok", (url + "".join(k + params[k] for k in sorted(params))).encode(), hashlib.sha1).digest()).decode()
code_, xml = S.sms_inbound(urllib.parse.urlencode(params).encode(), {"X-Twilio-Signature": sig})
check("a real incoming text from Twilio is answered", code_ == 200 and bill["tranId"].encode() in xml and xml.startswith(b"<?xml"))
check("a text not signed by Twilio is refused", S.sms_inbound(urllib.parse.urlencode(params).encode(), {"X-Twilio-Signature": "forged"})[0] == 403)
check("another vendor cannot claim a number already in use", not S.vendor_sms({"action": "start", "phone": "512-555-0142"}, {"role": "vendor", "id": other["entity"]})["ok"])
print("\nALL PASS" if ok else "\nSOME FAILED"); raise SystemExit(0 if ok else 1)
