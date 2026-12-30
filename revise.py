"""Plan LeetCode revision of problems already solved on NeetCode (spaced repetition)."""
import argparse, json, subprocess, sys, urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def neetcode_solved(repo, tz):
    """{neetcode_slug: first solve date}, read from the synced repo's git history."""
    log = subprocess.run(
        ["git", "-C", str(repo), "-c", "core.quotepath=off", "log", "--reverse",
         "--diff-filter=A", "--name-only", "--format=@%aI"],
        capture_output=True, text=True, check=True).stdout
    solved, day = {}, None
    for line in log.splitlines():
        if line.startswith("@"):
            day = datetime.fromisoformat(line[1:].replace("Z", "+00:00")).astimezone(tz).date()
            continue
        parts = line.split("/")
        if len(parts) >= 3 and parts[-1].startswith("submission-"):
            solved.setdefault(parts[-2], day.isoformat())
    return solved


def leetcode_recent(username):
    query = ("query($username:String!,$limit:Int){recentAcSubmissionList("
             "username:$username,limit:$limit){titleSlug timestamp}}")
    body = json.dumps({"query": query, "variables": {"username": username, "limit": 20}}).encode()
    req = urllib.request.Request("https://leetcode.com/graphql", body, {
        "Content-Type": "application/json", "User-Agent": "Mozilla/5.0",
        "Referer": "https://leetcode.com"})
    with urllib.request.urlopen(req, timeout=30) as res:
        data = json.load(res)
    subs = (data.get("data") or {}).get("recentAcSubmissionList")
    if subs is None:
        raise SystemExit(f"LeetCode returned no data (check the username): {data}")
    return subs


def update(state, solved, recent, struggled, mapping, cfg, today, tz):
    problems = state.setdefault("problems", {})
    history = state.setdefault("history", [])
    gaps = cfg["intervals_days"]
    unmapped = []

    for nc_slug, first in solved.items():
        info = mapping.get(nc_slug)
        if not info:
            unmapped.append(nc_slug)
            continue
        if info["premium"] and cfg["skip_premium"]:
            continue
        due = date.fromisoformat(first) + timedelta(days=gaps[0])
        problems.setdefault(info["slug"], {
            "title": info["title"], "num": info["num"], "topic": info["topic"],
            "solved": first, "stage": 0, "due": due.isoformat(), "last_ts": 0})

    # An accepted submission counts only on or after the due date, once.
    for sub in sorted(recent, key=lambda s: int(s["timestamp"])):
        p = problems.get(sub["titleSlug"])
        ts = int(sub["timestamp"])
        if not p or ts <= p["last_ts"]:
            continue
        day = datetime.fromtimestamp(ts, tz).date()
        p["last_ts"] = ts
        if day.isoformat() < p["due"]:
            continue
        p["stage"] += 1
        gap = gaps[p["stage"]] if p["stage"] < len(gaps) else gaps[-1]
        p["due"] = (day + timedelta(days=gap)).isoformat()
        history.append({"date": day.isoformat(), "slug": sub["titleSlug"]})

    unknown = []
    for slug in struggled:
        if slug in problems:
            problems[slug]["stage"] = 0
            problems[slug]["due"] = (today + timedelta(days=gaps[0])).isoformat()
        else:
            unknown.append(slug)

    # Today's list is fixed once picked, so finishing it does not pull in more.
    plan = state.get("plan", {})
    picked = plan.get("slugs", []) if plan.get("date") == today.isoformat() else []
    picked = [s for s in picked if s in problems]
    due = sorted((s for s, p in problems.items() if p["due"] <= today.isoformat() and s not in picked),
                 key=lambda s: (problems[s]["stage"] == 0, problems[s]["due"], problems[s]["num"]))
    picked += due[:max(0, cfg["problems_per_day"] - len(picked))]
    state["plan"] = {"date": today.isoformat(), "slugs": picked}
    return unmapped, unknown


def streak(history, today):
    days = {h["date"] for h in history}
    day = today if today.isoformat() in days else today - timedelta(days=1)
    n = 0
    while day.isoformat() in days:
        n, day = n + 1, day - timedelta(days=1)
    return n


def render(state, unmapped, unknown, cfg, today):
    problems, picked = state["problems"], state["plan"]["slugs"]
    done = {h["slug"] for h in state["history"] if h["date"] == today.isoformat()}
    lines = [f"# Revise on LeetCode: {today:%d %b %Y}", ""]
    for slug in picked:
        p = problems[slug]
        mark = "x" if slug in done else " "
        note = f"next on {date.fromisoformat(p['due']):%d %b}" if slug in done else f"review {p['stage'] + 1}"
        lines.append(f"- [{mark}] [{p['num']}. {p['title']}](https://leetcode.com/problems/{slug}/)"
                     f" · {p['topic']} · {note}")
    if not picked:
        lines.append("Nothing due today.")
    waiting = sum(p["due"] <= today.isoformat() for s, p in problems.items() if s not in picked)
    lines += ["", f"Streak: {streak(state['history'], today)} day(s) · Tracked: {len(problems)}"
              f" · Due but waiting: {waiting}", "", "## Coming up", "",
              "| Date | Newly due |", "|---|---|"]
    for i in range(1, 8):
        day = today + timedelta(days=i)
        lines.append(f"| {day:%a %d %b} | {sum(p['due'] == day.isoformat() for p in problems.values())} |")
    if unmapped:
        lines += ["", "## Not matched to LeetCode", ""] + [f"- {s}" for s in sorted(unmapped)]
    if unknown:
        lines += ["", "## Unrecognised lines from struggled.txt", ""] + [f"- {s}" for s in unknown]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--neetcode", required=True, help="path to your NeetCode sync repo")
    ap.add_argument("--recent", help="JSON file used instead of calling LeetCode (testing)")
    ap.add_argument("--today", help="YYYY-MM-DD (testing)")
    ap.add_argument("--out", default=str(ROOT), help="folder for progress.json and TODAY.md")
    a = ap.parse_args()

    cfg = load(ROOT / "config.json", None)
    tz = timezone(timedelta(minutes=cfg["timezone_offset_minutes"]))
    today = date.fromisoformat(a.today) if a.today else datetime.now(tz).date()
    out = Path(a.out)
    state = load(out / "progress.json", {})

    solved = neetcode_solved(a.neetcode, tz)
    recent = json.loads(Path(a.recent).read_text()) if a.recent else leetcode_recent(cfg["leetcode_username"])
    note = out / "struggled.txt"
    # Accepts a LeetCode slug or a full problem link on each line.
    struggled = [l.strip().split("/problems/")[-1].split("/")[0]
                 for l in (note.read_text().splitlines() if note.exists() else []) if l.strip()]

    unmapped, unknown = update(state, solved, recent, struggled, load(ROOT / "mapping.json", {}), cfg, today, tz)
    (out / "progress.json").write_text(json.dumps(state, indent=1) + "\n")
    (out / "TODAY.md").write_text(render(state, unmapped, unknown, cfg, today))
    if note.exists():
        note.write_text("")
    print(f"{len(state['problems'])} tracked, {len(state['plan']['slugs'])} on today's list")


if __name__ == "__main__":
    sys.exit(main())
