# mtp-cli

CLI tool for tracking MDI Membership Training Program (MTP) milestones on [Walkable](https://writable.site) (writable.site). Syncs trainee data to a local SQLite cache and supports read, search, and write operations over the Walkable Datapages WebSocket protocol.

## Quick Start

```bash
# Install
pip install mtp-cli

# Set up your token (opens browser, guides you through extraction)
mtp-cli setup

# Pull all trainee data
mtp-cli sync

# Look up someone's milestones
mtp-cli get "Raufi, Bruno"

# Mark a milestone complete
mtp-cli complete "Raufi, Bruno" 13
```

## Commands

| Command | Description |
|---------|-------------|
| `setup` | First-time setup — guides you through finding your Walkable token |
| `validate` | Test your token and connection |
| `sync` | Pull all trainees + milestones into local SQLite cache |
| `list [--status N]` | List cached trainees (filter by status 1-5) |
| `search <query>` | Search trainees by name or status number |
| `get <name>` | Show full trainee detail with milestone completion |
| `complete <name> <goal> [--date]` | Mark a milestone as done (defaults to today) |
| `uncomplete <name> <goal>` | Mark a milestone as not done |
| `stats` | Summary counts by status |

## Setup

The only thing you need is your **Walkable token URL**. This is the URL your browser uses to authenticate with the Walkable WebSocket API.

The `mtp-cli setup` command opens your browser to writable.site and guides you step by step:

1. Log into writable.site
2. Open DevTools (F12) → Network tab → filter "ws"
3. Refresh the page
4. Click the WebSocket connection → Messages tab
5. Find the frame containing `"useToken"` — the URL in that frame is your token
6. Paste it when prompted

The token is saved to `~/.mtp-cli/.env`.

### Manual configuration

Create `~/.mtp-cli/.env` with:

```env
WRITABLE_TOKEN_URL=https://writable.site/u/yourname/tokens/yourid#secret=yoursecret
```

Optional overrides:

```env
# Different Walkable instance (default: wss://b2.writable.site/_API)
WRITABLE_WS_URL=wss://b2.writable.site/_API

# Cache location (default: ~/.mtp-cli/mtp.db)
MTP_DB_PATH=~/.mtp-cli/mtp.db
```

## How it works

- **Protocol**: Walkable's Datapages API v0.0 over WebSocket (`wss://b2.writable.site/_API`)
- **Auth**: Token URL authentication via `useToken` RPC
- **Data**: Two page types — trainees (people) and milestones (goals per person)
- **Cache**: Local SQLite with WAL mode, updated via `sync`
- **Write**: `update` RPC with `howDone` + `completedDate` fields

## Data model

**Trainee fields**: `isMTP`, `lastName`, `firstName`, `team`, `division`, `mentor`, `status` (1-5)

**Milestone fields**: `isMTP`, `goal` (1-21), `person` (page ref), `howDone` (1=not yet, 2=done as MTP, 3=learned elsewhere, 4=waived), `completedDate`

**Goal mapping**: 1-Join MDI through 21-Special (defined in `GOAL_NAMES` in `client.py`)

## License

MIT
