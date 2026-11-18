#!/usr/bin/env python3
"""Live data for Tempo: Zendesk (the emails) and NetSuite (the invoice and payment records). Standard library only.

Tempo does not keep its own copy of the truth. Each sync asks the systems of record what changed since the last sync and
folds the answer into the same shapes the data pack uses, so the rules, the fact checker and every page work unchanged.

Three ways in, use whichever Orchestra's setup allows:
  1. Zendesk API     ZENDESK_SUBDOMAIN, ZENDESK_EMAIL, ZENDESK_API_TOKEN   (optional ZENDESK_GROUP_ID: only that group's tickets)
  2. NetSuite API    NETSUITE_ACCOUNT plus either NETSUITE_TOKEN (OAuth 2.0 access token) or token-based auth:
                     NETSUITE_CONSUMER_KEY, NETSUITE_CONSUMER_SECRET, NETSUITE_TOKEN_ID, NETSUITE_TOKEN_SECRET
  3. Middleware push the integration platform (Celigo or any other) POSTs records to /api/sync/push with the header
                     X-Tempo-Key: <SYNC_KEY>. Same record shapes as the data pack. Nothing else to install.
SYNC_MINUTES sets how often 1 and 2 are polled (default 5).

Replies go back through Zendesk as a public comment on the same ticket, so the sender gets the answer in their own inbox,
in the thread they started. Approvals made in Tempo are written back to the vendor bill in NetSuite."""
import base64, datetime as dt, hashlib, hmac, json, os, secrets, time, urllib.parse, urllib.request


def _http(method, url, headers=None, body=None, timeout=30):
    data = json.dumps(body).encode() if body is not None else None
    h = {"Accept": "application/json", **({"Content-Type": "application/json"} if data else {}), **(headers or {})}
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h, method=method), timeout=timeout) as r:
        raw = r.read()
    try: return json.loads(raw) if raw else {}
    except ValueError: return {"text": raw.decode(errors="replace")}      # Slack webhooks answer with plain "ok"


def _iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ----------------------------------------------------------------------------- signing without extra packages
# NetSuite's OAuth 2.0 machine-to-machine sign-in needs a JWT signed with the certificate's private key (PS256: RSA-PSS with SHA-256).
# Done here with Python's own big integers, so the server still needs nothing installed beyond Python.
def _der(b, i):
    """Read one DER item at i: returns (tag, value bytes, next index)."""
    tag, ln = b[i], b[i + 1]; i += 2
    if ln & 0x80:
        n = ln & 0x7F; ln = int.from_bytes(b[i:i + n], "big"); i += n
    return tag, b[i:i + ln], i + ln


def rsa_key(pem):
    """(n, d) from a PEM private key, PKCS#8 ("BEGIN PRIVATE KEY") or PKCS#1 ("BEGIN RSA PRIVATE KEY")."""
    pem = pem.replace("\\n", "\n")
    body = "".join(l for l in pem.strip().splitlines() if l and not l.startswith("-----"))
    der = base64.b64decode(body)
    tag, seq, _ = _der(der, 0); items, i = [], 0
    while i < len(seq): t, v, i = _der(seq, i); items.append((t, v))
    if items[1][0] == 0x30:                                   # PKCS#8: version, algorithm, OCTET STRING holding the PKCS#1 key
        return rsa_key("-----BEGIN RSA PRIVATE KEY-----\n" + base64.b64encode(items[2][1]).decode() + "\n-----END RSA PRIVATE KEY-----")
    ints = [int.from_bytes(v, "big") for t, v in items if t == 0x02]
    return ints[1], ints[3]                                   # version, n, e, d, ...


def _mgf1(seed, length):
    out = b""
    for c in range((length + 31) // 32): out += hashlib.sha256(seed + c.to_bytes(4, "big")).digest()
    return out[:length]


def ps256(message, n, d):
    """RSASSA-PSS signature (RFC 8017), SHA-256, MGF1-SHA-256, 32-byte salt."""
    mod_bits = n.bit_length(); em_bits = mod_bits - 1; em_len = (em_bits + 7) // 8
    m_hash = hashlib.sha256(message).digest(); salt = secrets.token_bytes(32)
    h = hashlib.sha256(b"\x00" * 8 + m_hash + salt).digest()
    db = b"\x00" * (em_len - 32 - 32 - 2) + b"\x01" + salt
    masked = bytearray(x ^ y for x, y in zip(db, _mgf1(h, em_len - 33)))
    masked[0] &= 0xFF >> (8 * em_len - em_bits)
    em = bytes(masked) + h + b"\xbc"
    return pow(int.from_bytes(em, "big"), d, n).to_bytes((mod_bits + 7) // 8, "big")


def jwt_ps256(header, payload, pem):
    b64 = lambda x: base64.urlsafe_b64encode(x).rstrip(b"=").decode()
    n, d = rsa_key(pem)
    head = b64(json.dumps(header, separators=(",", ":")).encode()) + "." + b64(json.dumps(payload, separators=(",", ":")).encode())
    return head + "." + b64(ps256(head.encode(), n, d))


def _form(url, fields, headers=None, timeout=30):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode(), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r: return json.loads(r.read() or b"{}")


TOKEN_FILE = os.path.join(os.environ.get("STATE_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), ".state")), "oauth_tokens.json")


def _tok_load():
    try: return json.load(open(TOKEN_FILE))
    except Exception: return {}


def _tok_save(key, val):
    t = _tok_load(); t[key] = val
    try:
        os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True); json.dump(t, open(TOKEN_FILE, "w")); os.chmod(TOKEN_FILE, 0o600)
    except Exception: pass


# ----------------------------------------------------------------------------- Zendesk
class Zendesk:
    name = "Zendesk"

    def __init__(self, env=os.environ):
        self.sub, self.email, self.token = env.get("ZENDESK_SUBDOMAIN", ""), env.get("ZENDESK_EMAIL", ""), env.get("ZENDESK_API_TOKEN", "")
        self.base = (env.get("ZENDESK_BASE_URL") or (f"https://{self.sub}.zendesk.com" if self.sub else "")).rstrip("/")
        self.group = env.get("ZENDESK_GROUP_ID", "")
        # OAuth (Zendesk's way forward): an access token, and optionally a refresh token + client ID/secret so an expiring token renews itself.
        self.oauth, self.refresh = env.get("ZENDESK_OAUTH_TOKEN", ""), env.get("ZENDESK_REFRESH_TOKEN", "")
        self.cid, self.csecret = env.get("ZENDESK_CLIENT_ID", ""), env.get("ZENDESK_CLIENT_SECRET", "")
        self.seed = (self.oauth or self.refresh)[-12:]; saved = _tok_load().get("zendesk") or {}
        if self.seed and saved.get("seed") == self.seed: self.oauth, self.refresh, self.exp = saved["access"], saved.get("refresh") or self.refresh, saved.get("exp", 0)
        else: self.exp = 0
        self.on = bool(self.base and (self.oauth or self.refresh or (self.email and self.token)))
        self.auth = "OAuth" if (self.oauth or self.refresh) else "API token" if self.on else ""
        self.notice = "Zendesk is retiring API tokens: they stop working on April 30, 2027, and unused ones are removed after 30 days. Switch to OAuth below." if self.auth == "API token" else ""

    def _renew(self):
        """Swap the refresh token for a new access token (Zendesk rotates the refresh token too)."""
        d = _http("POST", f"{self.base}/oauth/tokens", body={"grant_type": "refresh_token", "refresh_token": self.refresh, "client_id": self.cid, "client_secret": self.csecret})
        seed = self.seed
        self.oauth, self.refresh = d["access_token"], d.get("refresh_token") or self.refresh
        self.exp = time.time() + int(d.get("expires_in") or 0) if d.get("expires_in") else 0
        _tok_save("zendesk", {"seed": seed, "access": self.oauth, "refresh": self.refresh, "exp": self.exp})

    def _h(self):
        if self.oauth or self.refresh:
            if self.refresh and self.cid and (not self.oauth or (self.exp and self.exp - time.time() < 300)): self._renew()
            return {"Authorization": "Bearer " + self.oauth}
        return {"Authorization": "Basic " + base64.b64encode(f"{self.email}/token:{self.token}".encode()).decode()}

    def fetch(self, since):
        """Tickets created or updated since `since` (unix seconds), with their full email thread, in the data-pack shape."""
        url = f"{self.base}/api/v2/incremental/tickets/cursor.json?start_time={int(since)}&include=users"
        tickets, users = [], {}
        for _ in range(50):                                   # at most 50 pages per sync (50,000 tickets)
            d = _http("GET", url, self._h())
            for u in d.get("users") or []:
                users[u["id"]] = {"id": u["id"], "name": u.get("name") or "", "email": (u.get("email") or "").lower(), "role": u.get("role") or "end-user"}
            for t in d.get("tickets") or []:
                if self.group and str(t.get("group_id")) != str(self.group): continue
                if t.get("status") == "deleted": continue
                tickets.append(t)
            if d.get("end_of_stream") or not d.get("after_url"): break
            url = d["after_url"]
        out = []
        for t in tickets:
            cs = _http("GET", f"{self.base}/api/v2/tickets/{t['id']}/comments.json", self._h()).get("comments") or []
            out.append(self.to_pack(t, cs, users))
        return out, list(users.values())

    @staticmethod
    def to_pack(t, comments, users):
        src = ((t.get("via") or {}).get("source") or {})
        frm = dict(src.get("from") or {})
        if not frm.get("address"):                            # web form or API ticket: fall back to the requester's email
            u = users.get(t.get("requester_id")) or {}
            frm = {"address": u.get("email", ""), "name": u.get("name", "")}
        return {"id": t["id"], "subject": t.get("subject") or t.get("raw_subject") or "(no subject)", "description": t.get("description") or "",
                "status": t.get("status"), "group": str(t.get("group_id") or ""), "requester_id": t.get("requester_id"),
                "email_cc_ids": t.get("email_cc_ids") or t.get("collaborator_ids") or [], "via": {"channel": (t.get("via") or {}).get("channel", "email"), "source": {"from": frm, "to": src.get("to") or {}}},
                "tags": t.get("tags") or [], "created_at": t.get("created_at"), "updated_at": t.get("updated_at"),
                "custom_fields": [{"id": "linked_ticket_ids", "value": []}], "_source": "zendesk",
                "comments": [{"id": c.get("id"), "author_id": c.get("author_id"), "public": c.get("public", True), "body": c.get("plain_body") or c.get("body") or "",
                              "created_at": c.get("created_at"), "attachments": [{"file_name": a.get("file_name"), "size": a.get("size"), "url": a.get("content_url")} for a in c.get("attachments") or []]}
                             for c in comments]}

    def upload(self, name, data):
        """Attach a file. `data` is bytes or an open file; a file is streamed in chunks, so large files never sit in memory.
        Returns Zendesk's upload token for the comment."""
        size = len(data) if isinstance(data, (bytes, bytearray)) else os.fstat(data.fileno()).st_size
        req = urllib.request.Request(f"{self.base}/api/v2/uploads.json?filename={urllib.parse.quote(name)}", data=data, method="POST",
                                     headers={**self._h(), "Content-Type": "application/binary", "Content-Length": str(size), "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as r: return json.loads(r.read())["upload"]["token"]

    def reply(self, ticket_id, text, files=()):
        """A public comment on the ticket, with any files attached. Zendesk emails it to the requester and everyone copied, in the same thread."""
        tokens = [self.upload(n, d) for n, d in files]
        comment = {"body": text, "public": True, **({"uploads": tokens} if tokens else {})}
        _http("PUT", f"{self.base}/api/v2/tickets/{int(ticket_id)}.json", self._h(), {"ticket": {"comment": comment, "status": "pending"}})
        return f"Posted to Zendesk ticket #{ticket_id}" + (f" with {len(tokens)} file{'s' if len(tokens) > 1 else ''} attached" if tokens else "") + ". Zendesk emails it to the sender in the same thread."

    def test(self):
        me = _http("GET", f"{self.base}/api/v2/users/me.json", self._h()).get("user") or {}
        return f"Signed in to Zendesk as {me.get('email') or me.get('name') or 'the API user'}."


# ----------------------------------------------------------------------------- NetSuite
# SuiteQL that returns rows in the data pack's column names. SuiteQL lowercases aliases, so COLS maps them back.
# Field names follow a standard NetSuite account. If Orchestra's account uses different custom fields (the payment release
# fields, or the payment-run record), put corrected queries in a JSON file and point NETSUITE_QUERIES_FILE at it.
D = "TO_CHAR({},'YYYY-MM-DD')"
QUERIES = {
    "vendors": "SELECT v.id AS internalId, v.entityid AS entityId, v.companyname AS companyName, v.isperson AS isPerson, v.email AS email, "
               "v.email AS authorizedContacts, v.email AS remittanceEmail, BUILTIN.DF(v.terms) AS terms, BUILTIN.DF(v.subsidiary) AS subsidiary, v.isinactive AS isInactive "
               "FROM vendor v WHERE v.lastmodifieddate >= TO_DATE('{since}','YYYY-MM-DD HH24:MI:SS')",
    "employees": "SELECT e.id AS internalId, e.entityid AS entityId, e.firstname AS firstName, e.lastname AS lastName, e.email AS email, e.title AS title, "
                 "BUILTIN.DF(e.department) AS department, e.isinactive AS isInactive, (SELECT d.email FROM employee d WHERE d.id = e.approver) AS delegateEmail "
                 "FROM employee e WHERE e.lastmodifieddate >= TO_DATE('{since}','YYYY-MM-DD HH24:MI:SS')",
    "bills": f"SELECT t.id AS internalId, t.tranid AS tranId, t.entity AS entity, BUILTIN.DF(t.entity) AS entityName, BUILTIN.DF(tl.subsidiary) AS subsidiary, "
             f"{D.format('t.trandate')} AS tranDate, {D.format('t.duedate')} AS dueDate, BUILTIN.DF(t.currency) AS currency, t.foreigntotal AS userTotal, "
             "BUILTIN.DF(t.approvalstatus) AS approvalStatus, BUILTIN.DF(t.status) AS status, (SELECT e.email FROM employee e WHERE e.id = t.nextapprover) AS nextApprover, "
             "t.otherrefnum AS poNumber, t.memo AS memo FROM transaction t JOIN transactionline tl ON tl.transaction = t.id AND tl.mainline = 'T' "
             "WHERE t.type = 'VendBill' AND t.lastmodifieddate >= TO_DATE('{since}','YYYY-MM-DD HH24:MI:SS')",
    "payments": f"SELECT t.id AS internalId, t.tranid AS tranId, t.entity AS entity, BUILTIN.DF(t.entity) AS entityName, BUILTIN.DF(tl.subsidiary) AS subsidiary, "
                f"{D.format('t.trandate')} AS tranDate, BUILTIN.DF(t.paymentmethod) AS paymentMethod, t.otherrefnum AS referenceNumber, ABS(t.foreigntotal) AS total, "
                "(SELECT LISTAGG(l.previousdoc, ';') FROM PreviousTransactionLink l WHERE l.nextdoc = t.id) AS appliedBills, "
                f"BUILTIN.DF(t.custbody_release_status) AS custbody_release_status, {D.format('t.custbody_released_date')} AS custbody_released_date, "
                f"{D.format('t.custbody_settled_date')} AS custbody_settled_date, t.custbody_failure_reason AS custbody_failure_reason "
                "FROM transaction t JOIN transactionline tl ON tl.transaction = t.id AND tl.mainline = 'T' "
                "WHERE t.type = 'VendPymt' AND t.lastmodifieddate >= TO_DATE('{since}','YYYY-MM-DD HH24:MI:SS')",
    "runs": f"SELECT r.name AS run_id, {D.format('r.custrecord_run_date')} AS run_date, BUILTIN.DF(r.custrecord_run_status) AS run_status, "
            "r.custrecord_run_bill AS bill_internal_id, BUILTIN.DF(r.custrecord_run_bill) AS bill_tranId, BUILTIN.DF(r.custrecord_run_vendor) AS entityName "
            "FROM customrecord_payment_run r WHERE r.lastmodified >= TO_DATE('{since}','YYYY-MM-DD HH24:MI:SS')",
}
COLS = {k.lower(): k for k in ("internalId entityId companyName isPerson email authorizedContacts remittanceEmail terms subsidiary isInactive firstName lastName title department "
                               "delegateEmail tranId entity entityName tranDate dueDate currency userTotal approvalStatus status nextApprover poNumber memo paymentMethod "
                               "referenceNumber total appliedBills custbody_release_status custbody_released_date custbody_settled_date custbody_failure_reason "
                               "run_id run_date run_status bill_internal_id bill_tranId").split()}


def ns_row(r):
    """One SuiteQL row back into the data pack's columns and value style."""
    out = {}
    for k, v in r.items():
        if k == "links": continue
        k = COLS.get(k.lower(), k); v = "" if v is None else str(v)
        if k in ("status", "approvalStatus") and ":" in v: v = v.split(":", 1)[1].strip()        # "Bill : Paid In Full" -> "Paid In Full"
        if k in ("isPerson", "isInactive"): v = "T" if v.upper() in ("T", "TRUE", "YES") else "F"
        out[k] = v
    return out


class NetSuite:
    name = "NetSuite"

    def __init__(self, env=os.environ):
        self.account = env.get("NETSUITE_ACCOUNT", "")
        host = self.account.lower().replace("_", "-")
        self.base = (env.get("NETSUITE_BASE_URL") or (f"https://{host}.suitetalk.api.netsuite.com" if host else "")).rstrip("/")
        self.bearer = env.get("NETSUITE_TOKEN", "")
        self.tba = [env.get(k, "") for k in ("NETSUITE_CONSUMER_KEY", "NETSUITE_CONSUMER_SECRET", "NETSUITE_TOKEN_ID", "NETSUITE_TOKEN_SECRET")]
        # OAuth 2.0 machine-to-machine (Oracle's way forward): client ID + certificate ID + the certificate's private key.
        # Access tokens last 60 minutes; a new one is fetched automatically a few minutes before the old one runs out.
        self.cid, self.kid, self.key = env.get("NETSUITE_CLIENT_ID", ""), env.get("NETSUITE_CERT_ID", ""), env.get("NETSUITE_PRIVATE_KEY", "")
        self.m2m = bool(self.cid and self.kid and self.key)
        self.access, self.exp = "", 0
        self.on = bool(self.base and (self.m2m or self.bearer or all(self.tba)))
        self.auth = "OAuth 2.0" if self.m2m else "Access token" if self.bearer else "Token-based auth" if self.on else ""
        self.notice = ("Token-based auth keeps working for now, but from NetSuite 2027.1 new integrations cannot use it. Move to OAuth 2.0 (machine to machine) below." if self.auth == "Token-based auth"
                       else "A pasted access token expires after 60 minutes. Use OAuth 2.0 (machine to machine) below so Tempo renews it by itself." if self.auth == "Access token" else "")
        self.queries = dict(QUERIES)
        qf = env.get("NETSUITE_QUERIES_FILE")
        if qf and os.path.exists(qf): self.queries.update(json.load(open(qf)))

    def _m2m_token(self):
        if self.access and self.exp - time.time() > 300: return self.access
        url = f"{self.base}/services/rest/auth/oauth2/v1/token"; now = int(time.time())
        assertion = jwt_ps256({"alg": "PS256", "typ": "JWT", "kid": self.kid},
                              {"iss": self.cid, "scope": ["rest_webservices"], "aud": url, "iat": now, "exp": now + 3600}, self.key)
        d = _form(url, {"grant_type": "client_credentials", "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer", "client_assertion": assertion})
        self.access, self.exp = d["access_token"], now + int(d.get("expires_in") or 3600)
        return self.access

    def _auth(self, method, url):
        if self.m2m: return {"Authorization": "Bearer " + self._m2m_token()}
        if self.bearer: return {"Authorization": "Bearer " + self.bearer}
        ck, cs, tid, ts = self.tba                                  # OAuth 1.0a, HMAC-SHA256, the way NetSuite token-based auth signs requests
        u = urllib.parse.urlsplit(url); q = urllib.parse.parse_qsl(u.query)
        o = {"oauth_consumer_key": ck, "oauth_token": tid, "oauth_signature_method": "HMAC-SHA256", "oauth_timestamp": str(int(time.time())), "oauth_nonce": secrets.token_hex(12), "oauth_version": "1.0"}
        enc = lambda s: urllib.parse.quote(str(s), safe="~")
        params = "&".join(f"{enc(k)}={enc(v)}" for k, v in sorted(q + list(o.items())))
        base = "&".join([method.upper(), enc(f"{u.scheme}://{u.netloc}{u.path}"), enc(params)])
        o["oauth_signature"] = base64.b64encode(hmac.new(f"{enc(cs)}&{enc(ts)}".encode(), base.encode(), hashlib.sha256).digest()).decode()
        realm = self.account.upper().replace("-", "_")
        return {"Authorization": f'OAuth realm="{realm}", ' + ", ".join(f'{k}="{enc(v)}"' for k, v in o.items())}

    def suiteql(self, q):
        rows, offset = [], 0
        while True:
            url = f"{self.base}/services/rest/query/v1/suiteql?limit=1000&offset={offset}"
            d = _http("POST", url, {**self._auth("POST", url), "Prefer": "transient"}, {"q": q})
            rows += d.get("items") or []
            if not d.get("hasMore"): return rows
            offset += 1000

    def fetch(self, since):
        s = dt.datetime.fromtimestamp(since, dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        return {kind: [ns_row(r) for r in self.suiteql(q.replace("{since}", s))] for kind, q in self.queries.items()}

    def approve(self, bill_id):
        """Write a Tempo approval back to the vendor bill (approval status 2 = Approved)."""
        url = f"{self.base}/services/rest/record/v1/vendorBill/{bill_id}"
        _http("PATCH", url, self._auth("PATCH", url), {"approvalStatus": {"id": "2"}})
        return "Approval written to NetSuite."

    def test(self):
        self.suiteql("SELECT id FROM vendor WHERE ROWNUM <= 1")
        return "Connected to NetSuite."


# ----------------------------------------------------------------------------- middleware push
ALIASES = {"vendor_bills": "bills", "bill_payments": "payments", "payment_runs": "runs"}


def from_push(body):
    """Records POSTed by middleware. Accepts the data pack's own file names too (vendor_bills, bill_payments, payment_runs)."""
    rec = {ALIASES.get(k, k): v for k, v in (body or {}).items() if isinstance(v, list)}
    tickets = rec.pop("tickets", [])
    return rec, [t for t in tickets if isinstance(t, dict) and t.get("id") is not None]


# ----------------------------------------------------------------------------- text messages (Twilio)
class Twilio:
    """Texts to vendors who asked for them, and texts from vendors (Twilio calls /api/sms/inbound).
    TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, and TWILIO_FROM (the sending number, +15125550100) or TWILIO_MESSAGING_SID."""
    name = "Text messages"

    def __init__(self, env=os.environ):
        self.sid, self.token = env.get("TWILIO_ACCOUNT_SID", ""), env.get("TWILIO_AUTH_TOKEN", "")
        self.sender, self.service = env.get("TWILIO_FROM", ""), env.get("TWILIO_MESSAGING_SID", "")
        self.base = (env.get("TWILIO_BASE_URL") or "https://api.twilio.com").rstrip("/")
        self.on = bool(self.sid and self.token and (self.sender or self.service))

    def _h(self):
        return {"Authorization": "Basic " + base64.b64encode(f"{self.sid}:{self.token}".encode()).decode(), "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}

    def send(self, to, body):
        form = {"To": to, "Body": body[:1500], **({"MessagingServiceSid": self.service} if self.service else {"From": self.sender})}
        req = urllib.request.Request(f"{self.base}/2010-04-01/Accounts/{self.sid}/Messages.json", data=urllib.parse.urlencode(form).encode(), headers=self._h(), method="POST")
        with urllib.request.urlopen(req, timeout=20) as r: return json.loads(r.read() or b"{}").get("sid", "")

    def valid(self, url, params, signature):
        """Twilio signs each webhook: base64 HMAC-SHA1 of the full URL plus every POST field, sorted by name."""
        data = url + "".join(k + params[k] for k in sorted(params))
        good = base64.b64encode(hmac.new(self.token.encode(), data.encode(), hashlib.sha1).digest()).decode()
        return bool(self.token) and hmac.compare_digest(good, signature or "")

    def test(self):
        req = urllib.request.Request(f"{self.base}/2010-04-01/Accounts/{self.sid}.json", headers=self._h())
        with urllib.request.urlopen(req, timeout=20) as r: d = json.loads(r.read() or b"{}")
        return f"Connected to Twilio account {d.get('friendly_name') or self.sid}."


def e164(raw):
    """A phone number as +15125550100. US numbers may be typed any way; others need their country code."""
    s = (raw or "").strip(); digits = "".join(ch for ch in s if ch.isdigit())
    if s.startswith("+") and 8 <= len(digits) <= 15: return "+" + digits
    if len(digits) == 10: return "+1" + digits
    if len(digits) == 11 and digits.startswith("1"): return "+" + digits
    return None
