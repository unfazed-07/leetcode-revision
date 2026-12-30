"""Plan LeetCode revision of problems already solved on NeetCode (spaced repetition)."""
import argparse, json, subprocess, sys, urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RETIRED = "9999-12-31"  # due date of a learned Easy problem
MASTERED_STAGE = 5  # on-time reviews: after 1, 3, 7, 14 and 30 day gaps
LEVEL_WEIGHT = {"Easy": 1, "Medium": 2, "Hard": 3}  # how much a problem counts in revision health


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
    since = state.setdefault("health_since", today.isoformat())
    reviews = state.setdefault("reviews", [])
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
            if p["due"] >= since:
                reviews.append({"slug": sub["titleSlug"], "due": p["due"], "done": day.isoformat()})
            p["stage"] += 1
        next_due = (day + timedelta(days=gaps[min(p["stage"], len(gaps) - 1)])).isoformat()
        p["due"] = max(p["due"], next_due)
        if p.get("difficulty") == "Easy" and p["stage"] >= MASTERED_STAGE:
            p["due"] = RETIRED
        history.append({"date": day.isoformat(), "slug": sub["titleSlug"]})

    spread(problems, today, cfg["problems_per_day"])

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
    # How much there was to do today, so a day with nothing due is never held against you.
    load = state.setdefault("load", {})
    done_now = {h["slug"] for h in history if h["date"] == now}
    load[now] = max(load.get(now, 0), len(done_now | set(order)))
    return unmapped


def spread(problems, today, cap):
    """Keep any future day to `cap` problems by moving extra reviews to the next day.

    First-time reviews never move (new solves are meant to be revised the next day). Problems on
    longer gaps move first, as a day's delay matters least to them.
    """
    days = {}
    for p in problems.values():
        if today.isoformat() < p["due"] < RETIRED:
            days.setdefault(p["due"], []).append(p)
    day = today + timedelta(days=1)
    while days:
        here = days.pop(day.isoformat(), [])
        here.sort(key=lambda p: (p["stage"] > 0, p["stage"], p["solved"], p["num"]))
        keep = max(cap, sum(p["stage"] == 0 for p in here))
        day += timedelta(days=1)
        for p in here[keep:]:
            p["due"] = day.isoformat()
            days.setdefault(p["due"], []).append(p)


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


def colour_of(score):
    return "green" if score >= 85 else "yellow" if score >= 60 else "red"


def health(state, today, cfg):
    """(score, factors). factors is [(name, weight, share 0-100 or None if no data yet)].

    A factor without data is left out and the other weights are scaled up.
    """
    problems, now = state["problems"], today.isoformat()
    gaps, per_day = cfg["intervals_days"], cfg["problems_per_day"]
    since = state.get("health_since", now)
    ago = lambda n: (today - timedelta(days=n)).isoformat()
    mean = lambda xs: 100 * sum(xs) / len(xs) if xs else None
    level = lambda slug: LEVEL_WEIGHT.get(problems.get(slug, {}).get("difficulty"), 2)
    # For factors judged per problem: (slug, share) pairs, averaged by difficulty.
    by_level = lambda xs: (100 * sum(level(s) * v for s, v in xs) / sum(level(s) for s, _ in xs)
                           if xs else None)

    # Backlog: overdue earns at most half, and nothing once it is a whole gap late.
    def on_time(p):
        if p["due"] > now:
            return 1
        late = (today - date.fromisoformat(p["due"])).days
        return max(0, 0.5 * (1 - late / gaps[min(p["stage"], len(gaps) - 1)]))
    backlog = by_level([(s, on_time(p)) for s, p in problems.items()])

    # Follow-through: reviews due in the last 30 days, done on the due day or the next.
    days_between = lambda a, b: (date.fromisoformat(b) - date.fromisoformat(a)).days
    hits = [(r["slug"], int(days_between(r["due"], r["done"]) <= 1))
            for r in state.get("reviews", []) if r["due"] >= ago(30)]
    hits += [(s, 0) for s, p in problems.items() if max(since, ago(30)) <= p["due"] <= ago(2)]

    # Consistency: a day is worth its share of the daily target, over 7 to 14 days.
    per_date = {}
    for h in state["history"]:
        per_date.setdefault(h["date"], set()).add(h["slug"])
    first = date.fromisoformat(min(per_date)) if per_date else today
    end = today if now in per_date else today - timedelta(days=1)
    window = max(7, min(14, (end - first).days + 1))
    shares = []
    for i in range(window):
        day = (end - timedelta(days=i)).isoformat()
        target = min(per_day, state.get("load", {}).get(day, per_day))
        if target:
            shares.append(min(1, len(per_date.get(day, ())) / target))
    consistency = mean(shares)

    # Pickup: new NeetCode solves revised by the next day.
    pickup = []
    for slug, p in problems.items():
        if p["solved"] < max(since, ago(14)):
            continue
        done = min((h["date"] for h in state["history"] if h["slug"] == slug), default=None)
        if done:
            pickup.append((slug, int(days_between(p["solved"], done) <= 1)))
        elif p["solved"] <= ago(2):
            pickup.append((slug, 0))

    # Depth: review stages reached against the most that could have been reached by now.
    depth = []
    for slug, p in problems.items():
        age = days_between(max(p["solved"], since), now)
        possible = sum(sum(gaps[:i + 1]) <= age for i in range(MASTERED_STAGE))
        if possible:
            depth.append((slug, min(1, p["stage"] / possible)))

    factors = [("Backlog", 30, backlog), ("Follow-through", 25, by_level(hits)),
               ("Consistency", 20, consistency), ("New-problem pickup", 15, by_level(pickup)),
               ("Memory depth", 10, by_level(depth))]
    known = [(w, v) for _, w, v in factors if v is not None]
    score = round(sum(w * v for w, v in known) / sum(w for w, _ in known)) if known else 100
    return score, [(n, w, None if v is None else round(v)) for n, w, v in factors]


def factor_lines(factors):
    return [f"{name:<20}{weight:>2}%  " + ("no data yet" if v is None else
            f"{'█' * (v // 10)}{'░' * (10 - v // 10)} {v:>3}%") for name, weight, v in factors]


def health_lines(state, today, cfg):
    score, factors = health(state, today, cfg)
    square = {"green": "🟩", "yellow": "🟨", "red": "🟥"}[colour_of(score)]
    filled = score // 5
    return (["## Revision health", "", f"{square * filled}{'⬜' * (20 - filled)} {score}%", "", "```"]
            + factor_lines(factors) + ["```"])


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
    lines += [""] + health_lines(state, today, cfg)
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
