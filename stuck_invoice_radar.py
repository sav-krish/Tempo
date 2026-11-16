#!/usr/bin/env python3
"""Stuck-invoice radar: finds bills stuck in Pending Approval / Pending PO, who holds them, how old/late they are.
Uses only vendor_bills.csv + employees.csv (read-only). Writes CSV, per-approver nudge digest, summary JSON and two charts.
Usage: python3 stuck_invoice_radar.py [outdir]"""
import csv, datetime as dt, json, os, statistics as st, sys, collections as C
import payment_status_copilot as P0
SNAP = dt.date(2026, 11, 13)
out = sys.argv[1] if len(sys.argv) > 1 else "outputs"; os.makedirs(out, exist_ok=True)
P = P0.Pack()
rows = []
for b in P.bills:
    if b["status"] not in ("Pending Approval", "Pending PO"): continue
    nm, em, inact = P0.approver_for(b, P)
    age = (SNAP - dt.date.fromisoformat(b["tranDate"])).days
    late = (SNAP - dt.date.fromisoformat(b["dueDate"])).days
    rows.append({"bill": b["tranId"], "vendor": b["entityName"], "amount": float(b["userTotal"]), "status": b["status"], "invoice_date": b["tranDate"], "due_date": b["dueDate"],
                 "age_days": age, "days_past_due": max(late, 0), "approver": nm, "approver_email": em, "approver_inactive_delegate_for": inact or ""})
rows.sort(key=lambda r: (-r["days_past_due"], -r["age_days"]))
with open(f"{out}/stuck_invoice_radar.csv", "w", newline="") as f:
    w = csv.DictWriter(f, rows[0].keys()); w.writeheader(); w.writerows(rows)
by = C.defaultdict(list)
for r in rows: by[r["approver"]].append(r)
rank = sorted(by.items(), key=lambda kv: -len(kv[1]))
tot = sum(r["amount"] for r in rows); pdue = [r for r in rows if r["days_past_due"] > 0]
bl = P.bills
paid_no_pay = [b for b in bl if b["status"] == "Paid In Full" and not P.pay_by_bill.get(b["internalId"])]
card_open = [b for b in bl if b["status"] == "Open" and any(p["custbody_release_status"] == "Settled" for p in P.pay_by_bill.get(b["internalId"], []))]
returned = [p for p in P.payments if p["custbody_release_status"] == "Returned"]
shared = [k for k, v in P.by_full.items() if len({b["entity"] for b in v}) > 1]
states = C.Counter(P0.bill_state(b, P)[0] for b in bl)
summary = {"snapshot": str(SNAP), "stuck_bills": len(rows), "stuck_amount": round(tot, 2), "median_age_days": st.median(r["age_days"] for r in rows),
           "older_than_14_days": sum(r["age_days"] > 14 for r in rows), "past_due": len(pdue), "past_due_amount": round(sum(r["amount"] for r in pdue), 2),
           "approvers": len(by), "top5_share_of_bills": round(sum(len(v) for _, v in rank[:5]) / len(rows), 3), "top5": [(k, len(v), round(sum(r['amount'] for r in v))) for k, v in rank[:5]],
           "approved_no_run_bills": states["approved_no_run"], "scheduled_bills": states["scheduled"],
           "hygiene": {"paid_in_full_no_payment": len(paid_no_pay), "shared_invoice_numbers": len(shared), "settled_payment_bill_still_open": len(card_open), "returned_payments": len(returned)},
           "proactive_notice_pool": {"scheduled": states["scheduled"], "released": states["released"], "approved_no_run": states["approved_no_run"]}}
json.dump(summary, open(f"{out}/radar_summary.json", "w"), indent=1)
with open(f"{out}/approver_nudge_digest.md", "w") as f:
    f.write("# Approver nudge digest (DRAFT for a person to send)\n\n")
    for k, v in rank:
        f.write(f"## {k} <{v[0]['approver_email']}> - {len(v)} invoices, ${sum(r['amount'] for r in v):,.0f}\n")
        for r in v[:8]: f.write(f"- {r['vendor']} {r['bill']}: {r['age_days']} days waiting, {r['days_past_due']} days past due, {r['status']}\n")
        if len(v) > 8: f.write(f"- ...and {len(v) - 8} more (see CSV)\n")
        f.write("\n")
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
INK, MUTE, HUE = "#2b2b2b", "#6b6b6b", "#2a6fb0"
def style(ax):
    for s in ("top", "right", "left"): ax.spines[s].set_visible(False)
    ax.tick_params(colors=MUTE, length=0); ax.grid(axis="x", color="#e6e6e6", lw=.6); ax.set_axisbelow(True)
fig, ax = plt.subplots(figsize=(8, 4.2)); names = [k for k, _ in rank][::-1]; vals = [len(v) for _, v in rank][::-1]
ax.barh(names, vals, color=HUE, height=.6); style(ax)
for i, v in enumerate(vals): ax.text(v + .6, i, str(v), va="center", color=INK, fontsize=9)
ax.set_title(f"{len(rows)} bills stuck in approval: five approvers hold {summary['top5_share_of_bills']:.0%}", loc="left", color=INK, fontsize=12)
ax.set_xlabel("Bills waiting (Pending Approval / Pending PO)", color=MUTE); plt.tight_layout(); plt.savefig(f"{out}/chart_stuck_by_approver.png", dpi=160); plt.close()
fig, ax = plt.subplots(figsize=(8, 3.8)); ages = [r["age_days"] for r in rows]
ax.hist(ages, bins=range(0, max(ages) + 5, 5), color=HUE, edgecolor="white", linewidth=1.5); style(ax); ax.grid(axis="x", visible=False); ax.grid(axis="y", color="#e6e6e6", lw=.6)
ax.axvline(14, color=MUTE, lw=1, ls="--"); ax.text(14.5, ax.get_ylim()[1] * .92, "14 days", color=MUTE, fontsize=9)
ax.set_title(f"Median wait {summary['median_age_days']:.0f} days; {summary['past_due']} bills already past due", loc="left", color=INK, fontsize=12)
ax.set_xlabel("Days since invoice date", color=MUTE); ax.set_ylabel("Bills", color=MUTE); plt.tight_layout(); plt.savefig(f"{out}/chart_stuck_age.png", dpi=160); plt.close()
print(json.dumps(summary, indent=1))
