# Agent Tracker

A lightweight web dashboard for monitoring OpenClaw agent status — context usage, model, activity, and health at a glance.

**Optimised for iPhone viewing.** Dark mode, mobile-first, zero dependencies.

## Quick Start

```bash
python3 server.py
# Access at http://localhost:8199 (LAN: http://192.168.0.254:8199)
```

## Features

- **Real-time agent status** — context usage bars, model info, last activity
- **Top-level context %** excludes cron sessions (they're transient one-shots)
- **Auto-refresh** every 60s with manual refresh button
- **Expandable cards** — tap to see individual session details
- **Colour-coded** — green (<40%), amber (40-60%), red (60%+)
- **Mobile-first** — touch targets ≥ 44px, readable at 375px width

## Architecture

- **Backend:** Python HTTP server (`server.py`) — runs `openclaw status --json` per request, 10s cache
- **Frontend:** Single HTML file (`index.html`) — inline CSS + JS, no build tools
- **No dependencies** — Python stdlib only, no npm

## Requirements

- [OpenClaw](https://openclaw.ai) running locally with `openclaw status --json` available
- Python 3.7+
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
- **Cache:** 10s backend cache, 60s frontend auto-refresh

## Context % Explained

The percentage shown is the highest context usage among **non-cron sessions** only. Cron sessions are isolated one-shots — their context % is transient and shouldn't inflate the headline number.

Small-context models (GLM-5.1 @ 203k) start at 34-50% before any conversation due to system prompt + tool schema overhead. This is normal.

## License

MIT