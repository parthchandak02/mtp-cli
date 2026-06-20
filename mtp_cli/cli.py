"""MTP CLI — argparse entry point."""

import os
import sys
import asyncio
import argparse
from pathlib import Path
from datetime import date

from .client import STATUS_MAP, GOAL_NAMES
from .tracker import MTPTracker


def _load_config():
    """Load config from env vars and ~/.mtp-cli/.env."""
    # Find config directory
    config_dir = Path(os.environ.get("MTP_CONFIG_DIR", "~/.mtp-cli")).expanduser()
    env_path = config_dir / ".env"

    # Load .env if it exists
    if env_path.exists():
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    k, v = k.strip(), v.strip()
                    # Don't override existing env vars
                    if k not in os.environ:
                        os.environ[k] = v

    # Read resolved values
    token_url = os.environ.get("WRITABLE_TOKEN_URL")
    ws_url = os.environ.get(
        "WRITABLE_WS_URL", "wss://b2.writable.site/_API"
    )
    db_path = os.environ.get("MTP_DB_PATH", str(config_dir / "mtp.db"))

    return token_url, ws_url, db_path


def _make_tracker():
    token_url, ws_url, db_path = _load_config()
    if not token_url:
        print("Error: WRITABLE_TOKEN_URL not set.", file=sys.stderr)
        print("Run 'mtp-cli setup' to configure your token.", file=sys.stderr)
        sys.exit(1)
    return MTPTracker(ws_url, token_url, db_path)


def cmd_setup(args):
    from .setup_token import run_setup

    run_setup()


def cmd_sync(args):
    tracker = _make_tracker()
    people, milestones = asyncio.run(tracker.sync())
    print(f"\nSynced {len(people)} people, {len(milestones)} milestones")


def cmd_list(args):
    tracker = _make_tracker()
    rows = tracker.list_trainees(status=args.status)
    if not rows:
        print("No data. Run 'mtp-cli sync' first.")
        return
    print(f"{'Name':30s} {'Team':20s} {'Division':20s} {'Status':20s}")
    print("-" * 90)
    for r in rows:
        name = f"{r[1]}, {r[2]}" if r[1] and r[2] else (r[1] or r[2] or "?")
        print(
            f"{name:30s} {str(r[3] or ''):20s} {str(r[4] or ''):20s}"
            f" {STATUS_MAP.get(r[5], ''):20s}"
        )


def cmd_search(args):
    tracker = _make_tracker()
    rows = tracker.search(args.query)
    if not rows:
        print("No matches. Run 'mtp-cli sync' first.")
        return
    for r in rows:
        name = f"{r[1]}, {r[2]}" if r[1] and r[2] else (r[1] or r[2] or "?")
        print(
            f"{name:30s} {str(r[3] or ''):20s} {str(r[4] or ''):20s}"
            f" {STATUS_MAP.get(r[5], ''):20s}"
        )
    print(f"\n{len(rows)} results")


def cmd_get(args):
    tracker = _make_tracker()
    result = tracker.get_trainee(args.name)
    if not result:
        print("Not found. Run 'mtp-cli sync' first.")
        return
    r = result["trainee"]
    name = f"{r[1]}, {r[2]}" if r[1] and r[2] else (r[1] or r[2])
    print(f"Name:     {name}")
    print(f"Team:     {r[3] or '-'}")
    print(f"Division: {r[4] or '-'}")
    print(f"Mentor:   {r[5] or '-'}")
    print(f"Status:   {STATUS_MAP.get(r[6], r[6]) if r[6] else '-'}")
    print(f"Note:     {r[7] or '-'}")
    done = {m[2] for m in result["milestones"] if (m[3] or 0) >= 2}
    print(f"\nMilestones ({len(result['milestones'])} entries, {len(done)} done):")
    for g in range(1, 22):
        entries = [m for m in result["milestones"] if m[2] == g]
        is_done = g in done
        icon = "✅" if is_done else "⬜"
        dates = [m[4] for m in entries if m[4]]
        d = f" ({dates[0]})" if dates else ""
        print(f"  {icon} Goal {g}: {GOAL_NAMES.get(g, '?')}{d}")


def cmd_complete(args):
    tracker = _make_tracker()
    person = tracker.find_person_id(args.name)
    if not person:
        print(
            f"Trainee '{args.name}' not found. Run 'mtp-cli sync' first."
        )
        sys.exit(1)
    pid, ln, fn = person
    name = f"{ln}, {fn}" if ln and fn else (ln or fn)

    milestone = tracker.find_milestone_page(pid, args.goal)
    if not milestone:
        print(f"Goal {args.goal} milestone not found for {name}")
        sys.exit(1)

    mid = milestone[0]
    date_str = args.date or date.today().isoformat()

    print(
        f"Marking Goal {args.goal} ({GOAL_NAMES.get(args.goal, '?')})"
        f" for {name} as complete on {date_str}..."
    )
    verify = asyncio.run(
        tracker.complete_milestone(pid, mid, args.goal, date_str)
    )
    print(
        f"Result: howDone={verify.get('howDone')},"
        f" completedDate={verify.get('completedDate')}"
    )


def cmd_uncomplete(args):
    tracker = _make_tracker()
    person = tracker.find_person_id(args.name)
    if not person:
        print(
            f"Trainee '{args.name}' not found. Run 'mtp-cli sync' first."
        )
        sys.exit(1)
    pid, ln, fn = person
    name = f"{ln}, {fn}" if ln and fn else (ln or fn)

    milestone = tracker.find_milestone_page(pid, args.goal)
    if not milestone:
        print(f"Goal {args.goal} milestone not found for {name}")
        sys.exit(1)

    mid = milestone[0]
    print(
        f"Marking Goal {args.goal} ({GOAL_NAMES.get(args.goal, '?')})"
        f" for {name} as not complete..."
    )
    verify = asyncio.run(
        tracker.uncomplete_milestone(pid, mid, args.goal)
    )
    print(
        f"Result: howDone={verify.get('howDone')},"
        f" completedDate={verify.get('completedDate')}"
    )


def cmd_stats(args):
    tracker = _make_tracker()
    tc, mc, sc = tracker.stats()
    print(f"Trainees:  {tc}")
    print(f"Milestones: {mc}")
    for s, c in sc:
        print(f"  {STATUS_MAP.get(s, f'?{s}')}: {c}")


def cmd_validate(args):
    """Test connectivity and authentication."""
    tracker = _make_tracker()
    token_url, ws_url, _ = _load_config()
    print(f"WebSocket: {ws_url}")
    print(f"Token:     {token_url[:60]}..." if len(token_url) > 60 else f"Token:     {token_url}")
    print("Connecting...")
    ok, msg = asyncio.run(tracker.validate_token())
    if ok:
        print(f"✅ {msg}")
    else:
        print(f"❌ {msg}")
        sys.exit(1)


def main():
    p = argparse.ArgumentParser(
        description="MTP Tracker CLI — Track MDI MTP milestones on writable.site."
    )
    sub = p.add_subparsers(dest="cmd")

    sub.add_parser("setup", help="First-time setup: get your token URL")
    sub.add_parser("validate", help="Test connection and authentication")
    sub.add_parser("sync", help="Pull all MTP data into local cache")
    sub.add_parser("stats", help="Count breakdown by status")

    lp = sub.add_parser("list", help="List cached trainees")
    lp.add_argument("--status", type=int, choices=[1, 2, 3, 4, 5])

    sp = sub.add_parser("search", help="Search by name or status")
    sp.add_argument("query")

    gp = sub.add_parser("get", help="Show full trainee detail with milestones")
    gp.add_argument("name", help="'Last, First' or partial name")

    cp = sub.add_parser("complete", help="Mark a milestone as done")
    cp.add_argument("name", help="Trainee name (Last, First)")
    cp.add_argument("goal", type=int, help="Goal number (1-21)")
    cp.add_argument("--date", help="Completion date (YYYY-MM-DD, defaults to today)")

    up = sub.add_parser("uncomplete", help="Mark a milestone as not done")
    up.add_argument("name", help="Trainee name (Last, First)")
    up.add_argument("goal", type=int, help="Goal number (1-21)")

    args = p.parse_args()

    if not args.cmd:
        p.print_help()
        return

    cmd_map = {
        "setup": cmd_setup,
        "validate": cmd_validate,
        "sync": cmd_sync,
        "list": cmd_list,
        "search": cmd_search,
        "get": cmd_get,
        "complete": cmd_complete,
        "uncomplete": cmd_uncomplete,
        "stats": cmd_stats,
    }
    cmd_map[args.cmd](args)


if __name__ == "__main__":
    main()
