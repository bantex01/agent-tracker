# Agent Tracker — Specification

## Overview

A lightweight web app that shows the real-time status of all OpenClaw agents — context usage, model, activity, and health at a glance. Optimised for iPhone viewing.

## Architecture

**Single HTML file** — no build tools, no frameworks, no server-side rendering.

- Backend: a tiny Python HTTP server that runs `openclaw status --json` on each request and returns the data as JSON
- Frontend: a single `index.html` with inline CSS + JS that fetches from the backend and renders the dashboard
- On refresh: browser hits the backend → backend runs `openclaw status --json` → returns fresh JSON → frontend renders

## Data Source

`openclaw status --json` provides everything we need:

Per-session data (from `sessions.byAgent[].recent[]`):
- `agentId` — agent name
- `key` — session key (identifies cron vs DM vs webchat)
- `model` — e.g. "glm-5.1:cloud", "qwen3.5:4b-agent"
- `contextTokens` — max context window
- `totalTokens` — tokens currently used
- `percentUsed` — context % (the key metric)
- `remainingTokens` — how much headroom left
- `updatedAt` — last activity timestamp (epoch ms)
- `kind` — session type (direct, cron, etc.)
- `abortedLastRun` — whether last run was aborted
- `systemSent` — whether system prompt has been sent

Per-agent data (from `agents.agents[]`):
- `id` / `name` — agent identity
- `sessionsCount` — total sessions
- `lastActiveAgeMs` — how long since last activity

## Backend Server

A simple Python script (`server.py`) that:

1. Listens on port 8199 (configurable)
2. On GET `/`: serves `index.html`
3. On GET `/api/status`: runs `openclaw status --json`, returns the JSON response
4. On GET `/api/status` with `?refresh`: forces a fresh run (otherwise may cache for 10s)
5. Binds to `0.0.0.0` so accessible from LAN

```python
# Pseudocode
import subprocess, json, http.server

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/api/status':
            result = subprocess.run(['openclaw', 'status', '--json'], capture_output=True, text=True)
            self.send_json(json.loads(result.stdout))
        elif self.path == '/':
            self.send_file('index.html')

HTTPServer(('0.0.0.0', 8199), Handler).serve_forever()
```

## Frontend Design

### Mobile-first layout

- Single column, no sidebars
- Each agent is a card/row
- Tapping a card expands to show session details
- Sticky header with "Last updated" timestamp + manual refresh button

### Agent Card (collapsed)

```
┌─────────────────────────────────────┐
│ 🤖 BobbyDee           glm-5.1:cloud  │
│ ████████████████░░░░  71%  3 active  │
│ Last: 2 min ago                      │
└─────────────────────────────────────┘
```

Components:
- Agent name (left, bold)
- Model (right, smaller, muted)
- Context bar: coloured progress bar
  - Green: 0-40%
  - Amber: 40-60%
  - Red: 60%+
- **Top-level percentage = highest context % among NON-CRON sessions only** (DMs, webchat, main sessions). Cron sessions are isolated one-shots — their context % only matters while running, so they shouldn't inflate the agent's headline number.
- Active session count
- "Last: X min ago" — time since last activity

### Agent Card (expanded)

Shows individual sessions for that agent:

```
┌─────────────────────────────────────┐
│ 🤖 BobbyDee           glm-5.1:cloud  │
│ ████████████████░░░░  71%           │
│                                      │
│ 💬 Slack DM     71%  144k/203k  2m   │
│ 🕐 UK News      35%  71k/203k   9h   │
│ 🕐 Obs Brief    28%  57k/203k   9h   │
└─────────────────────────────────────┘
```

Per-session row:
- Icon: 💬 for DM, 🕐 for cron, 🌐 for webchat
- Session label (derived from key — "Slack DM", cron name, etc.)
- Context % (number only)
- Tokens (used/max in short form like "144k/203k")
- Time since last activity (relative: "2m", "9h", "3d")
- Warning badge if `abortedLastRun` or percent > 80%

### Colour scheme

- Dark mode by default (easier on eyes, phone-friendly)
- Background: #1a1a2e
- Card background: #16213e
- Text: #e0e0e0
- Green: #00d47e
- Amber: #f5a623
- Red: #ff4757
- Bar background: #2d2d44

### Auto-refresh

- JS `setInterval` polls `/api/status` every 60 seconds (light background refresh)
- Manual refresh button for immediate update (primary way to get fresh data)
- Shows "Last updated: XX:XX:XX" in header
- Lightweight: only fetches the JSON, re-renders the DOM
- Note: each poll runs `openclaw status --json` (subprocess), so 60s interval avoids unnecessary load on the gateway

## Session Label Derivation

Parse the session `key` field to create human-readable labels:

- `agent:<name>:slack:direct:u0auq96gslc` → "💬 Slack DM"
- `agent:<name>:cron:<uuid>` → "🕐 [cron name from cron list]" or "🕐 Cron"
- `agent:<name>:main` → "🏠 Main session"
- `agent:<name>:webchat:*` → "🌐 Webchat"

For cron names, the backend can maintain a cron-name lookup by running `openclaw cron list` once at startup and caching it.

## Alerting / Sieve (optional, phase 2)

- If any Baldrick session > 50%: flag it in the UI with a warning badge
- If any session > 80%: flag it in red
- Could add a simple check script that runs on cron and DMs you via Slack if any agent hits danger zone

## Deployment

- Files live at `~/.openclaw/bin/agent-tracker/`
  - `server.py` — Python backend
  - `index.html` — frontend
- Run as a LaunchAgent or just start manually: `python3 server.py`
- Accessible at `http://<mm1-ip>:8199` from any device on LAN
- For Tailscale/remote: could be added as a Tailscale Serve endpoint later

## File Structure

```
~/.openclaw/bin/agent-tracker/
├── server.py          # Python HTTP server (serves HTML + API)
├── index.html         # Single-file frontend (HTML + CSS + JS)
└── README.md          # Quick start
```

## Key Constraints

- **No npm, no build step** — single HTML file with inline everything
- **No dependencies** — Python stdlib only for the server
- **iPhone optimised** — touch targets ≥ 44px, readable at 375px width, dark mode
- **Real-time on refresh** — backend caches status for 10s max (prevents duplicate subprocess spawns if you spam refresh); manual refresh always gets fresh data
- **Lightweight** — the whole thing should be < 50KB

## Out of Scope (for now)

- Authentication (it's on LAN only)
- Historical charts / time-series
- Push notifications
- WebSocket live updates (polling is fine for now)
- Multiple gateways