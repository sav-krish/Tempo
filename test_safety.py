#!/usr/bin/env python3
"""Find anything (Cmd+K search) and the safety net. Run: python3 test_safety.py"""
import os, json, tempfile, importlib.util, threading, urllib.request, urllib.error, http.cookiejar
os.environ.update({"SUPABASE_URL": "https://example.supabase.co", "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test", "STATE_DIR": tempfile.mkdtemp(), "SECRET": "test-secret"})
spec = importlib.util.spec_from_file_location("srv", os.path.join(os.path.dirname(os.path.abspath(__file__)), "webapp", "server.py")); S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
srv = S.HTTPServer(("127.0.0.1", 0), S.H); port = srv.server_address[1]; threading.Thread(target=srv.serve_forever, daemon=True).start()
P = S.P; ok = True
def check(name, cond, detail=""):
    global ok; print(("PASS " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else "")); ok &= bool(cond)
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None
class Who:
    def __init__(s): s.o = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()), NoRedirect())
    def req(s, path, body=None):
        r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode() if body is not None else None)
        try: x = s.o.open(r); return x.status, json.loads(x.read() or b"null")
        except urllib.error.HTTPError as e: return e.code, None
fin = Who(); fin.req("/api/login", {"email": "Tempo", "password": "Test", "as": "staff"})
b = next(x for x in P.bills if x["tranId"].startswith("INV-"))

# Find anything
r = fin.req("/api/search?q=" + b["tranId"])[1]
check("search finds an invoice by its number", any(i["kind"] == "invoice" and i["title"] == b["tranId"] for i in r["items"]))
r = fin.req("/api/search?q=" + b["tranId"].split("-")[1])[1]
check("…and by the digits alone, the way people type them", any(i["kind"] == "invoice" and i["title"] == b["tranId"] for i in r["items"]))
v = P.vendor_by_id[b["entity"]]["companyName"]
check("search finds a vendor by part of its name", any(i["kind"] == "vendor" and i["title"] == v for i in fin.req("/api/search?q=" + urllib.request.quote(v.split()[0].lower()))[1]["items"]))
t = P.tickets[0]
check("search finds an email by its ticket number", any(i["kind"] == "email" and i["id"] == t["id"] for i in fin.req(f"/api/search?q={t['id']}")[1]["items"]))
check("search finds a colleague by name", any(i["kind"] == "person" for i in fin.req("/api/search?q=merriweather")[1]["items"]))
vend = Who(); vend.req("/api/login", {"email": next(iter(S.VENDOR_LOGIN)), "password": "Tempo", "as": "vendor"})
check("vendors cannot use staff search", vend.req("/api/search?q=inv")[0] == 403)
check("signed-out visitors cannot either", Who().req("/api/search?q=inv")[0] == 401)

# Safety net
s = fin.req("/api/safety")[1]
check("it lists vendors who had to ask again (the data has follow-ups)", s["again_total"] > 0 and all(x["times"] >= 2 for x in s["again"]))
check("none of those invoices is already paid", all(x["stage"] != "Paid" for x in s["again"]))
check("it lists approvals past the deadline, worst first", s["overdue"] and s["overdue"][0]["count"] >= s["overdue"][-1]["count"] and all(x["oldest"] > s["sla"] for x in s["overdue"]))
check("it lists emails with no reply yet, each with an owner", s["waiting_total"] > 0 and all(x["owner"] for x in s["waiting"]))
check("vendors cannot see the safety net", vend.req("/api/safety")[0] == 403)

# Escalate
x = s["overdue"][0]; r = fin.req("/api/safety/escalate", {"email": x["email"]})[1]
th = next(t for t in S.THREADS if t["id"] == r["thread"])
check("escalate opens a thread that tags the approver and a senior", r["ok"] and x["email"] in th["people"] and len(S.waiting_on(th)["names"]) >= 2)
s2 = fin.req("/api/safety")[1]
check("…and it now shows under questions left hanging", any(o["id"] == r["thread"] for o in s2["owed"]))

# Away cover
team = s["team"]; gone, cover = team[-1], team[-2]
before = sum(1 for o in S.owners().values() if o["email"] == gone["email"])
r = fin.req("/api/safety/away", {"email": gone["email"], "until": "2026-12-31", "cover": cover["email"]})[1]
after = sum(1 for o in S.owners().values() if o["email"] == gone["email"])
check("marking someone away moves their emails to the colleague covering", r["ok"] and before > 0 and after == 0 and r["away"][0]["moved"] == before, f"{before} -> {after}")
check("cover needs a colleague other than themselves", not fin.req("/api/safety/away", {"email": gone["email"], "until": "2026-12-31", "cover": gone["email"]})[1]["ok"])
check("a date in the past is refused", not fin.req("/api/safety/away", {"email": gone["email"], "until": "2020-01-01", "cover": cover["email"]})[1]["ok"])
r = fin.req("/api/safety/away", {"email": gone["email"], "back": True})[1]
check("marking them back returns their emails", r["ok"] and sum(1 for o in S.owners().values() if o["email"] == gone["email"]) == before)
check("vendors cannot set cover", vend.req("/api/safety/away", {"email": gone["email"], "until": "2026-12-31", "cover": cover["email"]})[0] == 403)

print("\nALL PASS" if ok else "\nSOME FAILED"); raise SystemExit(0 if ok else 1)
