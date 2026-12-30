"""Plan LeetCode revision of problems already solved on NeetCode (spaced repetition)."""
import argparse, json, subprocess, sys, urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RETIRED = "9999-12-31"  # due date of a learned Easy problem
MASTERED_STAGE = 5  # on-time reviews: after 1, 3, 7, 14 and 30 day gaps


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


def update(state, solved, recent, mapping, cfg, today, tz):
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
    for info in mapping.values():
        if info["slug"] in problems and info.get("difficulty"):
            problems[info["slug"]]["difficulty"] = info["difficulty"]

    # Only accepted LeetCode submissions count. Solving on or after the due date moves the problem
    # to a longer gap. Solving early restarts the current gap without lengthening it.
    for sub in sorted(recent, key=lambda s: int(s["timestamp"])):
        p = problems.get(sub["titleSlug"])
        ts = int(sub["timestamp"])
        if not p or ts <= p["last_ts"]:
            continue
        day = datetime.fromtimestamp(ts, tz).date()
        if day.isoformat() < p["solved"]:
            continue
        p["last_ts"] = ts
        if day.isoformat() >= p["due"]:
            p["stage"] += 1
        next_due = (day + timedelta(days=gaps[min(p["stage"], len(gaps) - 1)])).isoformat()
        p["due"] = max(p["due"], next_due)
        if p.get("difficulty") == "Easy" and p["stage"] >= MASTERED_STAGE:
            p["due"] = RETIRED
        history.append({"date": day.isoformat(), "slug": sub["titleSlug"]})

    # "Start here" is fixed once picked, so finishing it does not pull in more.
    now = today.isoformat()
    plan = state.get("plan", {})
    picked = plan.get("slugs", []) if plan.get("date") == now else []
    picked = [s for s in picked if s in problems]
    order = due_order(problems, now, gaps)
    if not picked:
        # One spot goes to the newest first-time review, so fresh solves don't wait behind old ones.
        since = (today - timedelta(days=2)).isoformat()
        fresh = [s for s in order if problems[s]["stage"] == 0 and problems[s]["solved"] >= since]
        if fresh:
            picked = [max(fresh, key=lambda s: problems[s]["solved"])]
    due = [s for s in order if s not in picked]
    picked += due[:max(0, cfg["problems_per_day"] - len(picked))]
    state["plan"] = {"date": now, "slugs": picked}
    return unmapped


def due_order(problems, now, gaps):
    """Due problems, most urgent first: days late compared with the problem's current gap.

    Ties go to the shorter gap (weaker memory), then the older NeetCode solve.
    """
    def urgency(slug):
        p = problems[slug]
        gap = gaps[min(p["stage"], len(gaps) - 1)]
        late = (date.fromisoformat(now) - date.fromisoformat(p["due"])).days
        return (-late / gap, gap, p["solved"], p["num"])

    return sorted((s for s, p in problems.items() if p["due"] <= now), key=urgency)


def when(p):
    return "learned, no more repeats" if p["due"] == RETIRED else f"next on {date.fromisoformat(p['due']):%d %b}"


def fill_difficulty(problems, limit=10):
    """Ask LeetCode for levels missing from mapping.json. A failure just leaves them unknown."""
    query = "query($slug:String!){question(titleSlug:$slug){difficulty}}"
    for slug in [s for s, p in problems.items() if not p.get("difficulty")][:limit]:
        body = json.dumps({"query": query, "variables": {"slug": slug}}).encode()
        req = urllib.request.Request("https://leetcode.com/graphql", body, {
            "Content-Type": "application/json", "User-Agent": "Mozilla/5.0",
            "Referer": "https://leetcode.com"})
        try:
            with urllib.request.urlopen(req, timeout=30) as res:
                problems[slug]["difficulty"] = json.load(res)["data"]["question"]["difficulty"]
        except Exception as error:
            print(f"No difficulty for {slug}: {error}")


def streak(history, today):
    days = {h["date"] for h in history}
    day = today if today.isoformat() in days else today - timedelta(days=1)
    n = 0
    while day.isoformat() in days:
        n, day = n + 1, day - timedelta(days=1)
    return n


def health(state, today):
    """(score, on_schedule, consistency, active_days, window). All shares are 0-100.

    On schedule: a problem not yet due counts 1, due today 0.5, overdue 0.
    Consistency: days with at least one solve in the last 14 (fewer while the history is shorter).
    """
    problems, now = state["problems"], today.isoformat()
    points = [1 if p["due"] > now else 0.5 if p["due"] == now else 0 for p in problems.values()]
    schedule = 100 * sum(points) / len(points) if points else 100
    days = {h["date"] for h in state["history"]}
    first = date.fromisoformat(min(days)) if days else today
    # Today joins the window once you have solved something, so a morning check is not penalised.
    end = today if now in days or first == today else today - timedelta(days=1)
    window = min(14, (end - first).days + 1)
    active = sum((end - timedelta(days=i)).isoformat() in days for i in range(window))
    consistency = 100 * active / window
    return (round(0.7 * schedule + 0.3 * consistency), round(schedule), round(consistency),
            active, window)


def health_lines(state, today):
    score, schedule, consistency, active, window = health(state, today)
    colour = "🟩" if score >= 75 else "🟨" if score >= 45 else "🟥"
    filled = score // 5
    return ["## Revision health", "", f"{colour * filled}{'⬜' * (20 - filled)} {score}%",
            f"On schedule: {schedule}% · Consistency: {consistency}% "
            f"({active} of last {window} day(s))"]


def render(state, unmapped, cfg, today):
    problems, picked, now = state["problems"], state["plan"]["slugs"], today.isoformat()
    done = list(dict.fromkeys(h["slug"] for h in state["history"] if h["date"] == now))

    def item(slug):
        p = problems[slug]
        finished = slug in done
        note = when(p) if finished else f"review {p['stage'] + 1}"
        return (f"- [{'x' if finished else ' '}] [{p['num']}. {p['title']}]"
                f"(https://leetcode.com/problems/{slug}/) · {p['topic']} · {note}")

    due = [s for s in due_order(problems, now, cfg["intervals_days"]) if s not in picked and s not in done]
    new = [s for s, p in problems.items() if p["solved"] == now and s not in done]
    ahead = sorted((s for s, p in problems.items()
                    if RETIRED > p["due"] > now and p["solved"] < now and s not in done and s not in picked),
                   key=lambda s: (problems[s]["due"], problems[s]["num"]))[:5]
    lines = [f"# Revise on LeetCode: {today:%d %b %Y}", "",
             f"Solved today: {len(done)} · Still due: {len(due) + sum(s not in done for s in picked)}"
             f" · Streak: {streak(state['history'], today)} day(s) · Tracked: {len(problems)}"]
    lines += [""] + health_lines(state, today)
    sections = [("Start here", picked),
                ("Then continue in this order", due[:40]),
                ("Also solved today", [s for s in done if s not in picked]),
                ("New from NeetCode, due tomorrow", new[:15]),
                ("Ahead of schedule (optional)", ahead)]
    for title, slugs in sections:
        if slugs:
            lines += ["", f"## {title}", ""] + [item(s) for s in slugs]
    if len(due) > 40:
        lines += ["", f"{len(due) - 40} more are due and will show as you clear these."]
    lines += ["", "## Coming up", "", "| Date | Newly due |", "|---|---|"]
    for i in range(1, 8):
        day = today + timedelta(days=i)
        lines.append(f"| {day:%a %d %b} | {sum(p['due'] == day.isoformat() for p in problems.values())} |")
    if unmapped:
        lines += ["", "## Not matched to LeetCode", ""] + [f"- {s}" for s in sorted(unmapped)]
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

    unmapped = update(state, solved, recent, load(ROOT / "mapping.json", {}), cfg, today, tz)
    if not a.recent:
        fill_difficulty(state["problems"])
    (out / "progress.json").write_text(json.dumps(state, indent=1) + "\n")
    (out / "TODAY.md").write_text(render(state, unmapped, cfg, today))
    print(f"{len(state['problems'])} tracked, {len(state['plan']['slugs'])} on today's list")


if __name__ == "__main__":
    sys.exit(main())
