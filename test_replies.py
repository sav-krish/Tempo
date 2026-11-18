#!/usr/bin/env python3
"""Tests what every reply ends with (helpful yes/no, the way to a person, and the automatic label) and the feedback links. Run: python3 test_replies.py"""
import os, json, tempfile, threading, importlib.util, http.client, urllib.parse
os.environ.update({"STATE_DIR": tempfile.mkdtemp(), "SECRET": "t", "SITE_URL": "https://tempo.example"})
for k in ("SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "ZENDESK_API_TOKEN", "NETSUITE_TOKEN", "GEMINI_API_KEY", "SMTP_HOST", "SLACK_WEBHOOK_URL", "TWILIO_AUTH_TOKEN"): os.environ.pop(k, None)
spec = importlib.util.spec_from_file_location("srv", os.path.join(os.path.dirname(os.path.abspath(__file__)), "webapp", "server.py")); S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
srv = S.HTTPServer(("127.0.0.1", 0), S.H); port = srv.server_address[1]; threading.Thread(target=srv.serve_forever, daemon=True).start()
ok = True
def check(name, cond):
    global ok; print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)
def call(method, path, body=b"", headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=30); c.request(method, path, body=body, headers=headers or {}); r = c.getresponse(); out = r.read(); c.close(); return r.status, out

OUT, FILES_OUT = [], []; S.email_out = lambda to, subject, text, files=(): OUT.append(text) or FILES_OUT.append(files) or "captured"
AP = {"role": "ap", "name": "Ulla Abernathy", "email": "ulla@x"}
tid = next(t["id"] for t in S.P.tickets if S.BY[t["id"]]["output_type"] == "draft_reply")
d, probs = S.approve_reply(tid, None, "standard", AP); S.send_message(d["id"], AP)
check("a sent reply ends with a yes/no helpful link and the way to a person", f"/f/{d['id']}/y" in OUT[-1] and f"/f/{d['id']}/n" in OUT[-1] and "talk to a person" in OUT[-1])
check("a reply a person approved does not claim to be automatic", "automatically" not in OUT[-1])
check("the links are added after the fact check, so they never block a reply", not probs and S.BY[tid]["text"] in OUT[-1])
d2 = {**d, "id": "abcdefabcdef", "auto": True}
check("a reply Tempo sent by itself says so", "sent automatically" in S.footer(d2))
code, page = call("GET", f"/f/{d['id']}/y")
check("Yes is recorded, with no sign-in needed", code == 200 and b"Thank you" in page and S.APPROVED_REPLIES[-1]["feedback"] == "y")
d3, _ = S.approve_reply(next(t["id"] for t in S.P.tickets if S.BY[t["id"]]["output_type"] == "draft_reply" and t["id"] != tid), None, "standard", AP); S.send_message(d3["id"], AP)
code, page = call("GET", f"/f/{d3['id']}/n")
check("No asks what they needed", code == 200 and b"Sorry it did not help" in page and b"<form" in page)
n0 = len(S.P.tickets)
code, page = call("POST", f"/f/{d3['id']}/n", urllib.parse.urlencode({"note": "I need the remittance advice <b>PDF</b>"}).encode(), {"Content-Type": "application/x-www-form-urlencoded"})
new = S.P.tickets[0]
check("their note becomes a ticket, assigned to a person", code == 200 and len(S.P.tickets) == n0 + 1 and new["subject"].startswith("Not helpful") and S.owners()[new["id"]]["name"] != "Tempo")
check("a second note on the same link does not open another ticket", call("POST", f"/f/{d3['id']}/n", b"note=again", {"Content-Type": "application/x-www-form-urlencoded"})[0] == 200 and len(S.P.tickets) == n0 + 1)
check("a made-up link changes nothing", b"expired" in call("GET", "/f/000000000000/y")[1])
a = S.automations()["feedback"]
check("Automations counts the answers and shows the notes", a["yes"] == 1 and a["no"] == 1 and "remittance" in a["notes"][0]["note"])
paid = next(b for b in S.P.bills if S.E.bill_state(b, S.P)[0] == "paid"); v = S.P.vendor_by_id[paid["entity"]]
r = S.intake({"sender": v["remittanceEmail"], "subject": "Remittance", "body": f"Hi, could you send the remittance advice for {paid['tranId']}? Thanks"})
t3 = r["items"][0]["id"]; det = S.detail(t3)
check("an email asking for remittance advice shows the PDF that will be attached", det["files"] and det["files"][0]["name"] == f"Remittance_{paid['tranId']}.pdf")
d4, _ = S.approve_reply(t3, None, "standard", AP); S.send_message(d4["id"], AP)
check("the reply goes out with the PDF attached, built from the payment record", FILES_OUT[-1] and FILES_OUT[-1][0][1].startswith(b"%PDF") and paid["tranId"].encode() in FILES_OUT[-1][0][1] and "Attached: Remittance_" in OUT[-1])
tok = S.vtoken(paid["entity"])
code, body = call("GET", f"/api/vendor/file?kind=remittance&id={paid['internalId']}&token={tok}")
check("vendors can download the remittance advice for their own paid invoice", code == 200 and body.startswith(b"%PDF"))
other = next(b for b in S.P.bills if b["entity"] != paid["entity"] and S.E.bill_state(b, S.P)[0] == "paid")
check("but never for another vendor's invoice", call("GET", f"/api/vendor/file?kind=remittance&id={other['internalId']}&token={tok}")[0] == 404)
code, body = call("GET", f"/api/vendor/file?kind=open&token={tok}")
check("the open-invoices CSV lists only unpaid items", code == 200 and body.startswith(b"Invoice,") and paid["tranId"].encode() not in body)
print("\nALL PASS" if ok else "\nSOME FAILED"); raise SystemExit(0 if ok else 1)
