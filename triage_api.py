#!/usr/bin/env python3
"""Tiny local API so an automation tool (n8n, Activepieces) can call the engine. Read-only, localhost only.
  python3 triage_api.py        -> http://127.0.0.1:8788
  POST /triage   body = one Zendesk-style ticket (same shape as tickets.json entries, plus optional "users": [...])
  returns {output..., "evidence": [...], "validator": "ok"|[problems]}.  Nothing is sent; output is a draft/note for a person."""
import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
import payment_status_copilot as C
P = C.Pack()
class H(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        b = json.dumps(obj, indent=1).encode(); self.send_response(code); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        if self.path != "/triage": return self._send(404, {"error": "use POST /triage"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            for u in body.pop("users", []): P.users[u["id"]] = u
            res, audit = C.run([body], P)
            o = res[0]; self._send(200, {**C.public(o), "evidence": o["_evidence"], "rule": o["_rule"], "validator": audit[0]["validator"]})
        except Exception as e: self._send(400, {"error": str(e)})
    def do_GET(self): self._send(200, {"status": "ok", "mode": "read-only; drafts only"})
    def log_message(self, *a): pass
if __name__ == "__main__":
    print("Triage API on http://127.0.0.1:8788"); HTTPServer((__import__("os").environ.get("API_HOST","127.0.0.1"), 8788), H).serve_forever()
