#!/usr/bin/env python3
"""
Agent Tracker — lightweight HTTP server for OpenClaw agent status.
Serves index.html on /, JSON API on /api/status and /api/crons.
Caches status for 10s to avoid hammering openclaw status.
"""

import http.server
import json
import os
import re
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
_mm2_cache = (None, 0)


def parse_memory_pressure(output):
    """Parse memory_pressure stdout into structured dict."""
    data = {
        "totalBytes": None,
        "pageSize": None,
        "freePercent": None,
        "pages": {},
        "swap": {},
        "fileio": {},
    }
    lines = output.splitlines()
    for line in lines:
        line = line.strip()
        if not line:
            continue
        # First line: total bytes and page size
        m = re.match(r"The system has (\d+) \(\d+ pages with a page size of (\d+)\)", line)
        if m:
            data["totalBytes"] = int(m.group(1))
            data["pageSize"] = int(m.group(2))
            continue
        # Pages free
        m = re.match(r"Pages free: (\d+)", line)
        if m:
            data["pages"]["free"] = int(m.group(1))
            continue
        # Pages purgeable
        m = re.match(r"Pages purgeable: (\d+)", line)
        if m:
            data["pages"]["purgeable"] = int(m.group(1))
            continue
        # Pages active
        m = re.match(r"Pages active: (\d+)", line)
        if m:
            data["pages"]["active"] = int(m.group(1))
            continue
        # Pages inactive
        m = re.match(r"Pages inactive: (\d+)", line)
        if m:
            data["pages"]["inactive"] = int(m.group(1))
            continue
        # Pages speculative
        m = re.match(r"Pages speculative: (\d+)", line)
        if m:
            data["pages"]["speculative"] = int(m.group(1))
            continue
        # Pages wired down
        m = re.match(r"Pages wired down: (\d+)", line)
        if m:
            data["pages"]["wired"] = int(m.group(1))
            continue
        # Pages used by compressor
        m = re.match(r"Pages used by compressor: (\d+)", line)
        if m:
            data["pages"]["compressed"] = int(m.group(1))
            continue
        # Pages compressed (Compressor Stats, alternate)
        m = re.match(r"Pages compressed: (\d+)", line)
        if m and "compressed" not in data["pages"]:
            data["pages"]["compressed"] = int(m.group(1))
            continue
        # Swapins
        m = re.match(r"Swapins: (\d+)", line)
        if m:
            data["swap"]["swapins"] = int(m.group(1))
            continue
        # Swapouts
        m = re.match(r"Swapouts: (\d+)", line)
        if m:
            data["swap"]["swapouts"] = int(m.group(1))
            continue
        # Pageins
        m = re.match(r"Pageins: (\d+)", line)
        if m:
            data["fileio"]["pageins"] = int(m.group(1))
            continue
        # Pageouts
        m = re.match(r"Pageouts: (\d+)", line)
        if m:
            data["fileio"]["pageouts"] = int(m.group(1))
            continue
        # Free percentage
        m = re.match(r"System-wide memory free percentage: (\d+)%", line)
        if m:
            data["freePercent"] = int(m.group(1))
            continue
    return data


def _parse_swapusage(output):
    """Parse vm.swapusage output. Returns (used_gb, total_gb)."""
    m = re.search(r"used = ([\d.]+)([KMGT]?)", output)
    n = re.search(r"total = ([\d.]+)([KMGT]?)", output)
    used = 0.0
    total = 0.0
    multipliers = {"": 1, "K": 1e-9, "M": 1e-3, "G": 1, "T": 1e3}
    if m:
        used = float(m.group(1)) * multipliers.get(m.group(2).upper() or "", 1)
    if n:
        total = float(n.group(1)) * multipliers.get(n.group(2).upper() or "", 1)
    return used, total


def get_mm2_memory():
    """SSH to mm2 and parse memory_pressure output."""
    global _mm2_cache
    data, ts = _mm2_cache
    now = time.time()
    if data is not None and (now - ts) < 30:
        return data
    try:
        result = subprocess.run(
            ["ssh", "adalton-mm2", "memory_pressure"],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode == 0:
            data = parse_memory_pressure(result.stdout)
        else:
            data = {"error": result.stderr.strip() or "ssh/memory_pressure failed"}
    except subprocess.TimeoutExpired:
        data = {"error": "ssh to mm2 timed out"}
    except Exception as e:
        data = {"error": str(e)}

    if "error" not in data:
        # Swap usage
        try:
            swap_result = subprocess.run(
                ["ssh", "adalton-mm2", "sysctl", "vm.swapusage"],
                capture_output=True, text=True, timeout=10,
            )
            if swap_result.returncode == 0:
                used, total = _parse_swapusage(swap_result.stdout)
                data["swapGB"] = round(used, 2)
                data["swapTotalGB"] = round(total, 2)
        except Exception:
            pass
        # Ollama models
        try:
            ollama_result = subprocess.run(
                ["curl", "-s", "http://adalton-mm2:11434/api/ps"],
                capture_output=True, text=True, timeout=10,
            )
            if ollama_result.returncode == 0:
                ollama = json.loads(ollama_result.stdout)
                models = ollama.get("models", [])
                if models:
                    m = models[0]
                    data["ollama"] = {
                        "model": m.get("name", m.get("model", "unknown")),
                        "vramGB": round(m.get("size", 0) / 1e9, 2),
                        "expiresAt": m.get("expires_at", ""),
                    }
                else:
                    data["ollama"] = {"model": "none", "vramGB": 0, "expiresAt": ""}
        except Exception:
            pass

    _mm2_cache = (data, now)
    return data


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
    """Run openclaw cron list --json and return parsed job data."""
    global _crons_cache
    data, ts = _crons_cache
    now = time.time()
    if data is not None and (now - ts) < 60:
        return data
    try:
        result = subprocess.run(
            ["openclaw", "cron", "list", "--json"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode == 0:
            parsed = json.loads(result.stdout)
            data = parsed.get("jobs", [])
        else:
            data = []
    except Exception:
        data = []
    _crons_cache = (data, now)
    return data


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
        elif path == "/api/mm2-memory":
            data = get_mm2_memory()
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
