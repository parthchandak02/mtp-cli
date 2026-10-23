<div align="center">

<h1>mtp-cli</h1>

<p><b>MTP milestone tracking, from the terminal.</b></p>

<p><i>Checking off a trainee's 21 MDI training goals means clicking through writable.site page by page. This syncs them once and answers from a local copy.</i></p>

<h6>

![Python](https://img.shields.io/badge/Python-3.8%2B-111111?style=flat-square&logo=python&logoColor=white)
![API](https://img.shields.io/badge/API-writable.site%20Datapages-2E7D32?style=flat-square)
![Cache](https://img.shields.io/badge/cache-SQLite-111111?style=flat-square&logo=sqlite&logoColor=white)
![Status](https://img.shields.io/badge/status-v0.1%20beta-2E7D32?style=flat-square)
![License](https://img.shields.io/badge/license-MIT-555555?style=flat-square)

</h6>

<a href="#how-it-works"><b>How it works</b></a> ·
<a href="#install"><b>Install</b></a> ·
<a href="#usage"><b>Usage</b></a>

<br><br>

<img src="docs/assets/readme/cli.png" width="560" alt="Terminal running mtp-cli get for a demo trainee: name, team, division, mentor, status and note, then all 21 MTP goals with a check mark and completion date for the 10 that are done">

<sub>Real output from the CLI against a local cache seeded with fictional trainees.</sub>

</div>

<br>

## The problem

The MDI Membership Training Program (MTP) tracks each trainee through 21 goals, from
"Join MDI" to "Completion Ceremony", and the records live as pages on writable.site. Seeing
where one person stands, or how a whole cohort is doing, takes a lot of clicking. `mtp-cli`
pulls every MTP page into SQLite in one `sync`, answers lookups offline, and can mark a goal
done or not done straight from the command line.

## How it works

<table>
<tr>
<td width="33%" valign="top">

**1 · Connect**

`setup` walks you through copying your writable.site token URL from the browser's
WebSocket traffic and saves it to `~/.mtp-cli/.env`. `validate` checks it.

</td>
<td width="33%" valign="top">

**2 · Sync**

`sync` opens a streaming view over the Datapages WebSocket API, collects every page with
`isMTP` set, and writes trainees and milestones to `~/.mtp-cli/mtp.db`.

</td>
<td width="33%" valign="top">

**3 · Ask and update**

`list`, `search`, `get` and `stats` read the local cache. `complete` and `uncomplete` send an
`update` call for one milestone and read it back to confirm.

</td>
</tr>
</table>

## The whole cohort

<div align="center">
<img src="docs/assets/readme/list.png" width="720" alt="Terminal output of mtp-cli list showing six demo trainees with team, division and status, followed by mtp-cli stats counting trainees, milestones and trainees per status">
<br><sub><code>list</code> and <code>stats</code> on the same fictional data.</sub>
</div>

## Install

Not published to PyPI; install from source. Python 3.8+.

```bash
git clone https://github.com/parthchandak02/mtp-cli.git
cd mtp-cli
pip install .
mtp-cli setup        # opens writable.site and asks for your token URL
```

## Usage

```bash
mtp-cli sync                                  # pull all trainees and milestones
mtp-cli list --status 2                       # everyone in progress (1-5)
mtp-cli search Rivera                         # by name, or by status number
mtp-cli get "Rivera, Sam"                     # one trainee, all 21 goals
mtp-cli complete "Rivera, Sam" 13           # mark goal 13 done today (--date to backdate)
mtp-cli uncomplete "Rivera, Sam" 13           # undo it
```

Reads come from the local cache, so run `sync` again to see changes made on the site.
Names are matched as exact `Last, First`, or as a partial first or last name.

<details>
<summary><b>All commands</b></summary>

| Command | |
|---|---|
| `setup` | First-time setup: find and save your writable.site token URL |
| `validate` | Test the token and connection |
| `sync` | Pull all trainees and milestones into the SQLite cache |
| `list [--status N]` | Cached trainees, optionally filtered by status 1-5 |
| `search <query>` | Trainees by name, or by status number |
| `get <name>` | Trainee detail with every milestone and its date |
| `complete <name> <goal> [--date]` | Mark a milestone done (defaults to today) |
| `uncomplete <name> <goal>` | Mark a milestone not done |
| `stats` | Counts of trainees and milestones, and trainees per status |

</details>

<details>
<summary><b>Configuration</b></summary>

`~/.mtp-cli/.env` (or environment variables; see [`.env.example`](.env.example)):

| Variable | Default | |
|---|---|---|
| `WRITABLE_TOKEN_URL` | | Required. Your token URL, of the form `https://writable.site/u/<name>/tokens/<id>#secret=<secret>` |
| `WRITABLE_WS_URL` | `wss://b2.writable.site/_API` | WebSocket endpoint |
| `MTP_DB_PATH` | `~/.mtp-cli/mtp.db` | SQLite cache |
| `MTP_CONFIG_DIR` | `~/.mtp-cli` | Where `.env` is read from |

Finding the token by hand: log into writable.site, open DevTools, Network tab, filter `ws`,
refresh, open the WebSocket connection's Messages tab and find the frame containing
`"useToken"`. The URL in that frame is the token.

</details>

<details>
<summary><b>Data model</b></summary>

- **Protocol**: writable.site Datapages API v0.0 over WebSocket; auth with the `useToken` call.
- **Trainee pages**: `isMTP`, `lastName`, `firstName`, `team`, `division`, `mentor`, `status`
  (1 not yet started, 2 in progress, 3 completed program, 4 paused, 5 left), `note`.
- **Milestone pages**: `isMTP`, `goal` (1-21), `person` (page reference), `howDone`
  (1 not yet, 2 done as MTP, 3 learned elsewhere, 4 waived), `completedDate`.
- **Goal names**: defined in `GOAL_NAMES` in [`mtp_cli/client.py`](mtp_cli/client.py).
- **Cache**: SQLite in WAL mode, tables `trainees` and `milestones`, each row keeping the raw page JSON.

</details>

<br>

<div align="center">
<sub>Built with Python, websockets and SQLite. Not affiliated with MDI or writable.site.</sub>
</div>
