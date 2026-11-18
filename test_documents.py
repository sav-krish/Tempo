#!/usr/bin/env python3
"""Tests the documents checklist and file uploads. Run: python3 test_documents.py"""
import os, json, tempfile, threading, importlib.util, http.client, hashlib
os.environ.update({"STATE_DIR": tempfile.mkdtemp(), "SECRET": "t"})
for k in ("SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "APP_PASSWORD", "ZENDESK_API_TOKEN", "NETSUITE_TOKEN", "GEMINI_API_KEY", "SMTP_HOST", "SLACK_WEBHOOK_URL"): os.environ.pop(k, None)
spec = importlib.util.spec_from_file_location("srv", os.path.join(os.path.dirname(os.path.abspath(__file__)), "webapp", "server.py")); S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
srv = S.HTTPServer(("127.0.0.1", 0), S.H); port = srv.server_address[1]; threading.Thread(target=srv.serve_forever, daemon=True).start()
ok = True
def check(name, cond):
    global ok; print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)
def call(method, path, body=b"", headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=60); c.request(method, path, body=body, headers=headers or {}); r = c.getresponse(); out = r.read(); c.close(); return r.status, out

P = S.P; v = P.vendors[0]; vid = v["internalId"]; tok = S.vtoken(vid)
AP = {"role": "ap", "name": "Ulla Abernathy", "email": "ulla@x"}
r = S.vendor_docs({"token": tok}, None)
check("a vendor with no location yet is asked for it first", r["ok"] and r["needs_profile"] and not r["items"])
r = S.vendor_docs({"token": tok, "profile": {"country": "US", "state": "CA", "method": "ACH"}}, None)
check("a California vendor paid by ACH needs a W-9, a bank letter and Form 590", [x["id"] for x in r["items"]] == ["w9", "bank_letter", "ca590"] and len(r["missing"]) == 3)
big = os.urandom(20 * 1024 * 1024)
code, out = call("PUT", f"/api/vendor/doc?type=w9&name=Signed%20W9.pdf&token={tok}", big, {"Content-Length": str(len(big))})
d = next(x for x in S.DOCS.items if x["type"] == "w9")
check("a 20 MB upload is streamed to disk intact", code == 200 and d["size"] == len(big) and d["sha256"] == hashlib.sha256(big).hexdigest() and os.path.getsize(S.DOCS.path(d)) == len(big))
check("the checklist shows the W-9 as received, waiting for AP", next(x for x in S.doc_status(vid)["items"] if x["id"] == "w9")["state"] == "received")
code, out = call("PUT", f"/api/vendor/doc?type=w9&name=run.exe&token={tok}", b"MZ", {"Content-Length": "2"})
check("an unexpected file type is refused", code == 400 and "PDF" in json.loads(out)["message"])
code, out = call("PUT", f"/api/vendor/doc?type=w9&name=a.pdf&token={tok}", b"", {"Content-Length": str(60 * 1024 * 1024)})
check("a file over 50 MB is refused before it is read", code == 413)
code, out = call("PUT", f"/api/vendor/doc?type=w9&name=a.pdf&token=bad", b"x", {"Content-Length": "1"})
check("an upload without a valid vendor sign-in is refused", code == 403)
code, out = call("GET", f"/api/docs/file/{d['id']}")
check("AP can download the file", code == 200 and len(out) == len(big))
check("only Finance can accept or reject a document", not S.DOCS.review("nope", True, "x"))
S.DOCS.review(d["id"], True, "Ulla Abernathy")
st = S.doc_status(vid)
check("an accepted W-9 leaves the bank letter and Form 590 missing", [x["id"] for x in st["missing"]] == ["bank_letter", "ca590"] and not st["complete"])
r = S.doc_request({"vendor": vid}, AP)
check("one request lists everything missing, and reaches the vendor", r["ok"] and "Bank letter" in r["text"] and "Form 590" in r["text"] and "W-9" not in r["text"] and any(m["subject"] == "Documents we need to pay you" for m in S.vendor_messages(vid)))
check("staff outside Finance cannot send that request", not S.doc_request({"vendor": vid}, {"role": "employee"})["ok"])
t = {"id": 980001, "subject": "Paperwork", "requester_id": None, "via": {"source": {"from": {"address": v["remittanceEmail"]}}}, "custom_fields": [], "email_cc_ids": [],
     "comments": [{"id": 1, "author_id": None, "public": True, "body": "Bank letter attached.", "attachments": [{"file_name": "Bank_Letter_2026.pdf", "url": "https://zendesk.example/a/1"}]}]}
S.file_attachments(t)
check("a bank letter attached to an email is filed for AP to review", next(x for x in S.doc_status(vid)["items"] if x["id"] == "bank_letter")["state"] == "received")
r = S.intake({"sender": v["remittanceEmail"], "subject": "New vendor setup", "body": "Hi, we just started working with you. What documents do you need from us to get paid? Do you need a W-9?"})
check("an email asking what paperwork is needed shows the vendor's checklist next to it", r["ok"] and S.detail(r["items"][0]["id"])["docs"]["vendor_id"] == vid)
o = S.BY[r["items"][0]["id"]]
check("its reply is the list of what is still missing, not 'we could not find that invoice'", o["_rule"] == "documents" and o["output_type"] == "draft_reply" and "Form 590" in o["text"] and "could not find" not in o["text"])
check("an ordinary status email does not", S.detail(P.tickets[-1]["id"])["docs"] is None)
check("without a contract system the contract check says it is not connected", S.doc_status(vid)["checks"][0]["state"] == "unknown")
os.environ["SYNC_KEY"] = "k"; S.SYNC_KEY = "k"
code, _ = S.sync_push({"contracts": [{"vendor": vid, "status": "Pending signature", "source": "Ironclad"}]}, "k")
st = S.doc_status(vid)
check("a contract pushed from another system shows in the checklist, and an unsigned one blocks Ready to pay", code == 200 and st["checks"][0]["state"] == "missing" and "Ironclad" in st["checks"][0]["source"] and not st["complete"])
check("vendors never see Orchestra's internal checks", "checks" not in S.vendor_docs({"token": tok}, None))
print("\nALL PASS" if ok else "\nSOME FAILED"); raise SystemExit(0 if ok else 1)
