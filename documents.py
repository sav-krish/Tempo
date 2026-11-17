#!/usr/bin/env python3
"""What Orchestra needs on file before it can pay a vendor, and the files vendors send. Standard library only.

The back-and-forth for documents (W-9, bank letter, state forms) is the slowest part of paying a new vendor. Tempo works out
the full list from where the vendor is based and how they are paid, shows what is already on file, and asks for everything
missing in one message. AP edits the list in webapp/documents.json; nothing here is hard-wired to one country."""
import datetime as dt, hashlib, json, os, re, uuid

ROOT = os.path.dirname(os.path.abspath(__file__))
RULES_FILE = os.path.join(ROOT, "webapp", "documents.json")
MAX_BYTES = 50 * 1024 * 1024
TYPES = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".csv": "text/csv",
         ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
EU = {"AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE"}
DOC_WORDS = re.compile(r"\bw-?9\b|\bw-?8(ben)?(-?e)?\b|tax form|tax id|\btin\b|\bein\b|bank letter|voided check|new vendor|vendor (setup|set up|onboarding|registration)|onboard|what (do you|documents|docs|paperwork) .*need|\bcoi\b|certificate of insurance|form 590|form 587", re.I)


def rules():
    return json.load(open(RULES_FILE))


def needed(profile, is_person=False):
    """The documents this vendor must have on file, from its country, US state and payment method."""
    p = profile or {}; country = (p.get("country") or "").upper(); state = (p.get("state") or "").upper(); method = p.get("method") or ""
    out = []
    for r in rules():
        w = r.get("when", {})
        if "country" in w and country not in w["country"]: continue
        if w.get("not_country") and country in w["not_country"]: continue
        if w.get("eu") and country not in EU: continue
        if "state" in w and state not in w["state"]: continue
        if "method" in w and method not in w["method"]: continue
        if "person" in w and bool(w["person"]) != bool(is_person): continue
        out.append({k: r[k] for k in ("id", "name", "why")})
    return out


class Store:
    """Files vendors send, and AP's decision on each. Files are written to disk in chunks as they arrive, never held in memory."""

    def __init__(self, state_dir):
        self.dir = os.path.join(state_dir, "docs"); self.index_file = os.path.join(self.dir, "index.json"); self.prof_file = os.path.join(self.dir, "profiles.json")
        try: self.items = json.load(open(self.index_file))
        except Exception: self.items = []
        try: self.profiles = json.load(open(self.prof_file))
        except Exception: self.profiles = {}

    def _save(self):
        os.makedirs(self.dir, exist_ok=True); json.dump(self.items, open(self.index_file, "w")); json.dump(self.profiles, open(self.prof_file, "w"))

    def set_profile(self, vid, body):
        p = self.profiles.setdefault(str(vid), {})
        for k in ("country", "state", "method"):
            if k in body: p[k] = re.sub(r"[^A-Za-z ]", "", str(body[k] or ""))[:40].strip()
        self._save(); return p

    def save_stream(self, vid, doc_type, name, stream, length, by):
        """Copy an upload to disk 1 MB at a time, hashing as it goes. Refuses empty, oversized or unexpected files."""
        ext = os.path.splitext(name or "")[1].lower()
        if ext not in TYPES: return None, "Send a PDF, image, CSV, Excel or Word file."
        if not 0 < length <= MAX_BYTES: return None, "Files can be up to 50 MB."
        did = uuid.uuid4().hex[:12]; folder = os.path.join(self.dir, re.sub(r"\W", "", str(vid))); os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, did + ext); h = hashlib.sha256(); left = length
        with open(path, "wb") as f:
            while left > 0:
                chunk = stream.read(min(1 << 20, left))
                if not chunk: break
                f.write(chunk); h.update(chunk); left -= len(chunk)
        if left: os.remove(path); return None, "The upload was cut off. Try again."
        d = {"id": did, "vendor": str(vid), "type": doc_type, "name": os.path.basename(name)[:120], "ext": ext, "size": length, "sha256": h.hexdigest(),
             "at": dt.datetime.now().isoformat(timespec="minutes").replace("T", " "), "by": by, "status": "received", "source": "upload"}
        self.items = [x for x in self.items if not (x["vendor"] == d["vendor"] and x["type"] == doc_type and x["status"] == "received")] + [d]
        self._save(); return d, None

    def note_email_attachment(self, vid, doc_type, name, url, by):
        """A document that arrived attached to an email (from Zendesk). Recorded for AP to review; the file stays in Zendesk."""
        if any(x["vendor"] == str(vid) and x.get("url") == url for x in self.items): return None
        d = {"id": uuid.uuid4().hex[:12], "vendor": str(vid), "type": doc_type, "name": name, "ext": os.path.splitext(name)[1].lower(), "size": None, "url": url,
             "at": dt.datetime.now().isoformat(timespec="minutes").replace("T", " "), "by": by, "status": "received", "source": "email"}
        self.items.append(d); self._save(); return d

    def review(self, did, ok, by, note=""):
        d = next((x for x in self.items if x["id"] == did), None)
        if not d: return None
        d.update({"status": "accepted" if ok else "rejected", "reviewed_by": by, "reviewed_at": dt.datetime.now().isoformat(timespec="minutes").replace("T", " "), "note": (note or "")[:300]})
        self._save(); return d

    def path(self, d):
        return os.path.join(self.dir, re.sub(r"\W", "", d["vendor"]), d["id"] + d["ext"])

    def checklist(self, vid, is_person=False):
        prof = self.profiles.get(str(vid), {})
        mine = [x for x in self.items if x["vendor"] == str(vid)]
        rows = []
        for r in needed(prof, is_person):
            files = sorted((x for x in mine if x["type"] == r["id"]), key=lambda x: x["at"], reverse=True)
            best = next((x for x in files if x["status"] == "accepted"), None) or next((x for x in files if x["status"] == "received"), None) or (files[0] if files else None)
            rows.append({**r, "state": best["status"] if best else "missing", "file": {k: best.get(k) for k in ("id", "name", "size", "at", "status", "note", "source", "url")} if best else None})
        missing = [r for r in rows if r["state"] in ("missing", "rejected")]
        return {"profile": prof, "complete": bool(prof.get("country")) and not missing and all(r["state"] == "accepted" for r in rows),
                "items": rows, "missing": missing, "needs_profile": not prof.get("country")}


def request_text(vendor_name, missing, site, needs_profile=False):
    """One message that asks for everything at once, instead of one document per email."""
    lines = [f"- {m['name']}: {m['why']}" for m in missing]
    ask = ("To pay you without another round of emails, we need these on file:\n\n" + "\n".join(lines) + "\n\n") if lines else ""
    prof = "Please also tell us where your business is based and how you would like to be paid, so we can confirm the full list.\n\n" if needs_profile else ""
    return f"Hello {vendor_name} team,\n\n" + ask + prof + \
           f"You can upload them on your Tempo page: {site}/vendor\nIf you attach them to a reply instead, our team will file them for you.\n\nKind regards,\nAccounts Payable"


def is_doc_email(text):
    return bool(DOC_WORDS.search(text or ""))


def guess_type(file_name):
    n = (file_name or "").lower()
    for pat, t in ((r"w-?9", "w9"), (r"w-?8", "w8bene"), (r"bank|void|check|cheque|iban", "bank_letter"), (r"590", "ca590"), (r"587", "ca587"), (r"vat", "vat")):
        if re.search(pat, n): return t
    return None
