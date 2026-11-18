#!/usr/bin/env python3
"""Files vendors ask for, built from the records instead of downloaded and dragged into Zendesk by hand. Standard library only.
  remittance(b, P) -> a one-page PDF remittance advice for one paid (or sent) invoice
  open_items(vid, P) -> a CSV of the vendor's invoices that are not paid yet (active items only; no history, no totals)"""
import csv, io, re
import payment_status_copilot as E

ASKS = re.compile(r"remittance|proof of payment|payment (confirmation|proof|details|advice)|confirm(ation)? of payment|(payment|account) statement|"
                  r"statement of account|\bcsv\b|spreadsheet|excel|list of (open|outstanding|unpaid)|open items|aging", re.I)


def wanted(text):
    """Which files an email is asking for."""
    t = text or ""
    out = []
    if re.search(r"remittance|proof of payment|payment (confirmation|proof|details|advice)|confirm(ation)? of payment", t, re.I): out.append("remittance")
    if re.search(r"statement|\bcsv\b|spreadsheet|excel|list of (open|outstanding|unpaid)|open items|aging", t, re.I): out.append("open")
    return out


def pdf(lines, title="Document"):
    """A minimal one-page PDF (Helvetica text). Enough for a remittance advice; no extra packages needed."""
    esc = lambda x: str(x).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").encode("latin-1", "replace").decode("latin-1")
    y, ops = 760, ["BT"]
    for i, (size, text) in enumerate(lines):
        y -= 10 + size * (1.1 if i else 0)
        ops.append(f"/F{2 if size >= 14 else 1} {size} Tf 56 {y:.0f} Td ({esc(text)}) Tj -56 {-y:.0f} Td")
    ops.append("ET"); stream = "\n".join(ops).encode("latin-1")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Title (" + esc(title).encode("latin-1") + b") /Producer (Tempo) >>"]
    out, offs = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        offs.append(len(out)); out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offs)
    out += b"trailer\n<< /Size %d /Root 1 0 R /Info 7 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)
    return bytes(out)


def remittance(b, P):
    """Remittance advice for one invoice, only if a payment record proves it was paid or sent. Returns (filename, bytes) or None."""
    state, rec, _ = E.bill_state(b, P)
    if state not in ("paid", "released") or not rec: return None
    v = P.vendor_by_id.get(b["entity"]) or {}
    lines = [(18, "Remittance advice"), (11, "Orchestra Accounts Payable"), (11, ""),
             (11, f"To: {v.get('companyName', b['entityName'])}"), (11, f"Invoice: {b['tranId']}   dated {E.fdate(b['tranDate'])}"),
             (11, f"Invoice amount: {float(b['userTotal']):,.2f} {b.get('currency') or 'USD'}"), (11, ""),
             (11, f"Payment {'settled' if state == 'paid' else 'sent'}: {E.fdate(rec['tranDate'] if state == 'paid' else (rec.get('custbody_released_date') or rec['tranDate']))}"),
             (11, f"Method: {rec['paymentMethod']}"), (11, f"Reference: {rec['referenceNumber']}"), (11, f"Payment number: {rec['tranId']}"), (11, ""),
             (9, "Built from Orchestra's payment records. Bank details are never included."), (9, "Questions? Reply to the email this came with, and a person will help.")]
    return f"Remittance_{re.sub(r'[^A-Za-z0-9-]', '', b['tranId'])}.pdf", pdf(lines, f"Remittance advice {b['tranId']}")


def open_items(vid, P, stage_of, keys):
    """CSV of this vendor's invoices that are not paid yet. Active items only, as Orchestra asked: no payment history, no lifetime totals."""
    f = io.StringIO(); w = csv.writer(f)
    w.writerow(["Invoice", "Invoice date", "Due date", "Amount", "Currency", "Status", "What we can tell you"])
    for b in sorted((b for b in P.bills if b["entity"] == vid), key=lambda b: b["dueDate"]):
        s = stage_of(b, P)
        if s == 4: continue
        line, _, _ = E.line_for(b, P)
        w.writerow([b["tranId"], b["tranDate"], b["dueDate"], f"{float(b['userTotal']):.2f}", b.get("currency") or "USD",
                    {None: "Being checked", 0: "Waiting for approval", 1: "Approved", 2: "Scheduled", 3: "Payment sent"}[s], line or "A person is checking this one."])
    name = re.sub(r"[^A-Za-z0-9]+", "_", (P.vendor_by_id.get(vid) or {}).get("companyName", "vendor")).strip("_")
    return f"Open_invoices_{name}.csv", f.getvalue().encode()
