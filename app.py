#!/usr/bin/env python3
"""FuHx Settings Editor - Railway web service (stdlib only, no deps).

Serves index.html and offers POST /api/apply which edits ONLY the
settings lines in an uploaded main.py (same logic as apply_settings.py).
It NEVER runs main.py, NEVER creates accounts, NEVER logs in anywhere.
It only does text replacement + a py_compile check, then returns the
edited file for download.

Routes:
  GET  /              -> index.html (the editor)
  GET  /health        -> {"ok": true}
  GET  /settings.json -> default settings
  POST /api/apply     -> multipart: file=main.py, settings={...json...}
                         returns edited main.py, or 400 JSON on bad input

Railway: PORT env is honoured (Railway sets it). Procfile runs this file.
"""
import json
import os
import py_compile
import sys
import tempfile
from email.parser import BytesParser
from email.policy import default as email_default
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

from apply_settings import apply, REGIONS  # noqa: E402

MAX_UPLOAD = 2 * 1024 * 1024  # 2 MB - main.py is ~200 KB


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _serve_file(self, path, ctype):
        p = BASE / path
        if not p.exists():
            return self._send(404, json.dumps({"error": "not found"}))
        self._send(200, p.read_bytes(), ctype)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            return self._serve_file("index.html", "text/html; charset=utf-8")
        if self.path == "/health":
            return self._send(200, json.dumps({"ok": True}))
        if self.path == "/settings.json":
            return self._serve_file("settings.json", "application/json")
        if self.path == "/apply_settings.py":
            return self._send(404, json.dumps({"error": "not found"}))
        return self._send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        if self.path != "/api/apply":
            return self._send(404, json.dumps({"error": "not found"}))
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_UPLOAD + 65536:
            return self._send(400, json.dumps({"error": "upload too large or empty (max 2 MB)"}))
        ctype = self.headers.get("Content-Type", "")
        body = self.rfile.read(length)
        text = None
        settings = None
        if "multipart/form-data" in ctype:
            # stdlib email parser (cgi was removed in Python 3.13)
            raw = b"Content-Type: " + ctype.encode() + b"\r\nMIME-Version: 1.0\r\n\r\n" + body
            msg = BytesParser(policy=email_default).parsebytes(raw)
            parts = {}
            for part in msg.iter_parts():
                name = part.get_param("name", header="content-disposition")
                if name:
                    parts[name] = part.get_content()
            if "file" not in parts or "settings" not in parts:
                return self._send(400, json.dumps({"error": "need both 'file' and 'settings' fields"}))
            file_val, settings_val = parts["file"], parts["settings"]
            text = file_val.decode("utf-8") if isinstance(file_val, bytes) else str(file_val)
            try:
                settings = json.loads(settings_val)
            except Exception:
                return self._send(400, json.dumps({"error": "settings must be valid JSON"}))
        elif "application/json" in ctype:
            try:
                payload = json.loads(body.decode("utf-8"))
                text = payload.get("content", "")
                settings = payload.get("settings", {})
            except Exception:
                return self._send(400, json.dumps({"error": "invalid JSON body"}))
        else:
            return self._send(400, json.dumps({"error": "send multipart/form-data (file + settings) or JSON {content, settings}"}))
        if not isinstance(text, str) or not text:
            return self._send(400, json.dumps({"error": "file must be UTF-8 text (.py)"}))
        if len(text) > MAX_UPLOAD:
            return self._send(400, json.dumps({"error": "file too large (max 2 MB)"}))
        if not isinstance(settings, dict) or not settings:
            return self._send(400, json.dumps({"error": "settings must be a non-empty object"}))
        try:
            out_text, changed = apply(text, settings)
        except SystemExit as e:
            return self._send(400, json.dumps({"error": f"invalid settings (code {e.code})"}))
        except Exception as e:
            return self._send(400, json.dumps({"error": str(e)}))
        # verify it still compiles before returning it
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as f:
            f.write(out_text)
            tmp = f.name
        try:
            py_compile.compile(tmp, doraise=True)
        except Exception as e:
            os.unlink(tmp)
            return self._send(400, json.dumps({"error": f"edited file does not compile: {e}"}))
        os.unlink(tmp)
        data = out_text.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Disposition", 'attachment; filename="main.py"')
        self.send_header("X-Changed", ",".join(changed) if changed else "(none)")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt % args))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"FuHx Settings Editor listening on 0.0.0.0:{port} (bot is NOT run here)", flush=True)
    server.serve_forever()
