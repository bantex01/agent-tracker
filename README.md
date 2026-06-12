# Agent Tracker

A lightweight web dashboard for monitoring OpenClaw agent status — context usage, model, activity, cron jobs, and infrastructure health at a glance.

**Optimised for iPhone viewing.** Dark mode, mobile-first, zero dependencies.

## Quick Start

```bash
python3 server.py
# Access at http://localhost:8199 (LAN: http://192.168.0.254:8199)
```

## Features

### Agent Status
- **Real-time agent status** — context usage bars, model info, last activity
- **Top-level context %** excludes cron sessions (they're transient one-shots)
- **Expandable agent cards** — tap to see individual session details per agent
- **Colour-coded** — green (<40%), amber (40-60%), red (60%+)
- **Mobile-first** — touch targets ≥ 44px, readable at 375px width

### Cron Jobs
- **Full cron dashboard** — all scheduled jobs with status, schedule, next/last run, duration
- **Filter tabs** — view all, errors only, or filter by agent
- **Expandable cron cards** — tap any cron job to see:
  - **Prompt** — the full cron prompt text (with "Show more" for long prompts)
  - **Delivery settings** — mode, channel, recipient, account ID
  - **Payload details** — thinking mode, light context, tools allow, session target, delete after run
- **Error details** — expandable error messages with consecutive error streaks
- **One-shot indicators** — visual badge for one-time cron jobs

### mm2 Memory Monitor
- **Real-time memory card** — shows mm2 (M4 Mac Mini) memory usage, swap, compressed/active/wired pages
- **Ollama model info** — which model is loaded and VRAM usage
- **SSH-based** — fetches data from mm2 via SSH (30s cache)
- **Health warnings** — swap usage highlighted when high

## Architecture

- **Backend:** Python HTTP server (`server.py`) — runs `openclaw status --json` per request (10s cache), `openclaw cron list --json` (60s cache), and SSH-based mm2 memory check (30s cache)
- **Frontend:** Single HTML file (`index.html`) — inline CSS + JS, no build tools
- **No dependencies** — Python stdlib only, no npm

## API Endpoints

| Endpoint | Description |
|---|---|
| `GET /` | Dashboard HTML |
| `GET /api/status` | OpenClaw agent status (cached 10s) |
| `GET /api/status?refresh` | Force-refresh agent status |
| `GET /api/crons` | All cron jobs with full details (cached 60s) |
| `GET /api/mm2-memory` | mm2 memory stats via SSH (cached 30s) |

## Requirements

- [OpenClaw](https://openclaw.ai) running locally with `openclaw status --json` available
- Python 3.7+
- SSH access to mm2 (for memory monitoring) — key-based auth to `adalton-mm2`
- macOS: Homebrew python3 needs firewall allow rule for LAN access (or turn off firewall)

## Deployment

```bash
# Manual start
python3 ~/.openclaw/bin/agent-tracker/server.py

# As a LaunchAgent (TODO: set this up)
# cp com.openclaw.agent-tracker.plist ~/Library/LaunchAgents/
# launchctl load ~/Library/LaunchAgents/com.openclaw.agent-tracker.plist
```

## Configuration

- **Port:** 8199 (change in `server.py`)
- **Bind:** `0.0.0.0` (accessible from LAN)
- **Cache:** 10s agent status, 60s cron data, 30s mm2 memory
- **Frontend auto-refresh:** 60s

## Context % Explained

The percentage shown is the highest context usage among **non-cron sessions** only. Cron sessions are isolated one-shots — their context % is transient and shouldn't inflate the headline number.

Small-context models (GLM-5.1 @ 203k) start at 34-50% before any conversation due to system prompt + tool schema overhead. This is normal.

## License

MIT