#!/usr/bin/env python3
"""
Agent Tracker — lightweight HTTP server for OpenClaw agent status.
Serves index.html on /, JSON API on /api/status and /api/crons.
Caches status for 10s to avoid hammering openclaw status.
"""

import http.server
import json
import os
import subprocess
import time
from urllib.parse import urlparse, parse_qs

# Config
PORT = 8199
CACHE_TTL = 10  # seconds
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
INDEX_HTML = os.path.join(SCRIPT_DIR, "index.html")

# Cache
_status_cache = (None, 0)  # (data, timestamp)
_crons_cache = (None, 0)


def get_status(force=False):
    """Run openclaw status --json with caching."""
    global _status_cache
    data, ts = _status_cache
    now = time.time()
    if not force and data is not None and (now - ts) < CACHE_TTL:
        return data
    try:
        result = subprocess.run(
            ["openclaw", "status", "--json"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode == 0:
            data = json.loads(result.stdout)
        else:
            data = {"error": result.stderr.strip() or "openclaw status failed"}
    except subprocess.TimeoutExpired:
        data = {"error": "openclaw status timed out"}
    except Exception as e:
        data = {"error": str(e)}
    _status_cache = (data, now)
    return data


def get_crons():
    """Run openclaw cron list and parse table output."""
    global _crons_cache
    data, ts = _crons_cache
    now = time.time()
    if data is not None and (now - ts) < 60:
        return data
    lookup = {}
    try:
        result = subprocess.run(
            ["openclaw", "cron", "list"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode == 0:
            lines = result.stdout.strip().splitlines()
            # Skip header line (ID  Name  Schedule...)
            for line in lines[1:]:
                parts = line.split(None, 2)
                if len(parts) >= 2:
                    cron_id = parts[0]
                    name = parts[1]
                    lookup[cron_id] = name
    except Exception:
        pass
    _crons_cache = (lookup, now)
    return lookup


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Quiet logs
        pass

    def _send_json(self, data, status=200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, path, status=200):
        with open(path, "rb") as f:
            body = f.read()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_404(self):
        self.send_response(404)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"Not found")

    def do_GET(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        path = parsed.path

        if path == "/":
            if os.path.exists(INDEX_HTML):
                self._send_html(INDEX_HTML)
            else:
                self._send_404()
        elif path == "/api/status":
            force = "refresh" in query
            data = get_status(force=force)
            self._send_json(data)
        elif path == "/api/crons":
            data = get_crons()
            self._send_json(data)
        else:
            self._send_404()


def main():
    server = http.server.HTTPServer(("0.0.0.0", PORT), Handler)
    print(f"Agent Tracker serving on http://0.0.0.0:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.shutdown()


if __name__ == "__main__":
    main()
