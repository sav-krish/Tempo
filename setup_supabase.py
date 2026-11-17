#!/usr/bin/env python3
"""Create the Tempo sign-ins in Supabase Auth, one per active employee and one per vendor contact on file.
Run ONCE on a laptop, never on the server:   python3 setup_supabase.py          (safe to re-run; it updates instead of duplicating)
Needs in .env:  SUPABASE_URL, SUPABASE_SECRET_KEY, SUPABASE_PUBLISHABLE_KEY.  DEMO_PASSWORD is generated and saved to .env if missing.
The secret key stays in .env on this laptop. The website itself only needs the URL and the publishable key.
What each account may see is decided by the Tempo server from the records (Finance = everything, other employees = their own approvals, vendors = their own invoices)."""
import json, os, secrets, sys, urllib.request, urllib.error
import payment_status_copilot as E      # also loads .env

URL, KEY, PUB = os.environ.get("SUPABASE_URL", "").rstrip("/"), os.environ.get("SUPABASE_SECRET_KEY", ""), os.environ.get("SUPABASE_PUBLISHABLE_KEY", "")
if not (URL and KEY): sys.exit("Add SUPABASE_URL and SUPABASE_SECRET_KEY to .env first.")
PW = os.environ.get("DEMO_PASSWORD")
if not PW:
    PW = "Tempo-" + secrets.token_urlsafe(9)
    open(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"), "a").write(f"\nDEMO_PASSWORD={PW}\n")
    print("Generated a demo password and saved it to .env as DEMO_PASSWORD.")


def call(method, path, body=None, key=KEY):
    req = urllib.request.Request(URL + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                                 headers={"apikey": key, "Authorization": "Bearer " + key, "Content-Type": "application/json"})
    try: return json.load(urllib.request.urlopen(req, timeout=30))
    except urllib.error.HTTPError as e: sys.exit(f"Supabase said {e.code} on {method} {path}: {e.read().decode()[:300]}")


P = E.Pack(); accounts = []
for e in P.employees:
    if str(e["isInactive"]).upper() in ("T", "TRUE"): continue
    accounts.append({"email": e["email"].lower(), "name": f"{e['firstName']} {e['lastName']}", "role": "ap" if e["department"] == "Finance" else "employee", "ref": e["internalId"]})
staff = {a["email"] for a in accounts} | {e["email"].lower() for e in P.employees}
for email, vid in sorted(P.contact_vendor.items()):        # every contact on file for a vendor, not only the remittance address
    if email.lower() not in staff: accounts.append({"email": email.lower(), "name": P.vendor_by_id[vid]["companyName"], "role": "vendor", "ref": vid})

existing, page = {}, 1
while True:
    got = call("GET", f"/auth/v1/admin/users?page={page}&per_page=200").get("users", [])
    existing.update({u["email"].lower(): u["id"] for u in got if u.get("email")})
    if len(got) < 200: break
    page += 1

made = updated = 0
for a in accounts:
    body = {"email": a["email"], "password": PW, "email_confirm": True, "app_metadata": {"tempo_role": a["role"], "tempo_ref": a["ref"]}, "user_metadata": {"name": a["name"]}}
    if a["email"] in existing: call("PUT", "/auth/v1/admin/users/" + existing[a["email"]], body); updated += 1
    else: call("POST", "/auth/v1/admin/users", body); made += 1
import collections
print(f"{made} created, {updated} updated. " + ", ".join(f"{n} {r}" for r, n in collections.Counter(a["role"] for a in accounts).items()))
with open("logins.csv", "w") as f:
    f.write("email,name,role\n" + "".join(f"{a['email']},{a['name']},{a['role']}\n" for a in accounts))
print("Wrote logins.csv (emails and roles, no passwords). Everyone signs in with the DEMO_PASSWORD in .env.")
if PUB:      # prove one sign-in works end to end
    t = accounts[0]
    req = urllib.request.Request(URL + "/auth/v1/token?grant_type=password", data=json.dumps({"email": t["email"], "password": PW}).encode(), headers={"apikey": PUB, "Content-Type": "application/json"}, method="POST")
    try: print("Sign-in check:", "OK for " + json.load(urllib.request.urlopen(req, timeout=30))["user"]["email"])
    except urllib.error.HTTPError as e: print("Sign-in check FAILED:", e.code, e.read().decode()[:200])
