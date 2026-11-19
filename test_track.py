#!/usr/bin/env python3
"""Invoice tracking links: one signed link per invoice, no sign-in, vendor-safe. Run: python3 test_track.py"""
import os, json, tempfile, importlib.util, threading, urllib.request, urllib.error
os.environ.update({"SUPABASE_URL": "https://example.supabase.co", "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test", "STATE_DIR": tempfile.mkdtemp(), "SECRET": "test-secret"})
spec = importlib.util.spec_from_file_location("srv", os.path.join(os.path.dirname(os.path.abspath(__file__)), "webapp", "server.py")); S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
srv = S.HTTPServer(("127.0.0.1", 0), S.H); port = srv.server_address[1]; threading.Thread(target=srv.serve_forever, daemon=True).start()
P = S.P; ok = True
def check(name, cond, detail=""):
    global ok; print(("PASS " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else "")); ok &= bool(cond)
def req(path, body=None, method=None, data=None):
    r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data if data is not None else (json.dumps(body).encode() if body is not None else None), method=method)
    try: x = urllib.request.urlopen(r); return x.status, x.read().decode()
    except urllib.error.HTTPError as e: return e.code, e.read().decode()

b = next(x for x in P.bills if S.E.bill_state(x, P)[0] == "scheduled"); tok = S.track_token(b["internalId"])
code, page = req("/t/" + tok)
check("a tracking link opens without signing in", code == 200 and "Track your invoice" in page)
r = json.loads(req("/api/track", {"t": tok})[1])
check("it shows that invoice's stage and run date", r["ok"] and r["invoice"] == b["tranId"] and r["step"] == 2 and r["when"][2])
other = P.bills[0] if P.bills[0]["internalId"] != b["internalId"] else P.bills[1]
forged = other["internalId"] + "." + tok.split(".")[1]
check("a link edited to point at another invoice is refused", not json.loads(req("/api/track", {"t": forged})[1])["ok"])
check("a made-up link is refused", not json.loads(req("/api/track", {"t": "1.abc"})[1])["ok"])
txt = json.dumps(r).lower()
amount = f"{float(b['userTotal']):,.2f}"
staff = [f"{e['firstName']} {e['lastName']}".lower() for e in P.employees] + [e["email"].lower() for e in P.employees]
check("it shows no amount", amount not in txt and str(b["userTotal"]) not in txt)
check("it names no Orchestra employee", not [n for n in staff if n in txt])
check("it shows no other invoice", sum(1 for x in P.bills if x["entity"] == b["entity"] and x["tranId"].lower() in txt) == 1)

# Uploads through a link: tax forms only, never bank details.
code, body = req(f"/api/track/doc?t={tok}&type=bank_letter&name=bank.pdf", method="PUT", data=b"%PDF-1.4 test")
check("bank details cannot be sent through a tracking link", code == 400)
code, body = req(f"/api/track/doc?t={tok}&type=w9&name=w9.pdf", method="PUT", data=b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF")
check("a W-9 can be added from the link", code == 200 and json.loads(body)["ok"], body[:200])
check("a forged link cannot upload", req(f"/api/track/doc?t={forged}&type=w9&name=w9.pdf", method="PUT", data=b"%PDF-1.4")[0] == 403)

# Talk to a person: one ticket per invoice per day.
n0 = len(S.NEW); a1 = json.loads(req("/api/track/person", {"t": tok, "note": "Can someone call me?"})[1]); a2 = json.loads(req("/api/track/person", {"t": tok})[1])
check("'Talk to a person' opens one ticket in the inbox, not one per tap", a1["ok"] and a2["ok"] and len(S.NEW) == n0 + 1)

# The link goes out with every vendor message.
d = {"id": "abc123abc123", "vendor": b["entity"], "bill": b["internalId"]}
check("vendor emails carry the tracking link", S.track_url(b["internalId"]) in S.footer(d))
check("emails to employees carry no tracking link", "Track invoice" not in S.footer({"id": "abc123abc123", "vendor": None, "bill": b["internalId"]}))
t = S.stage_text(b, "scheduled")
check("vendor texts carry the tracking link", t and S.track_url(b["internalId"]) in t)

print("\nALL PASS" if ok else "\nSOME FAILED"); raise SystemExit(0 if ok else 1)
