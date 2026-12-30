"""Plan LeetCode revision of problems already solved on NeetCode (spaced repetition)."""
import argparse, json, os, subprocess, sys, time, urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def neetcode_solved(repo, tz):
    """{neetcode_slug: (first solve date, failed tries before it)}, from the synced repo.

    NeetCode numbers every submission from 0 but (with "accepted only" sync) pushes only
    accepted ones, so the lowest number present is how many tries failed first.
    """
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
            number = int(parts[-1].split("-")[1].split(".")[0])
            first, fails = solved.get(parts[-2], (day.isoformat(), number))
            solved[parts[-2]] = (first, min(fails, number))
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


def leetcode_history(session):
    """All your latest submissions, failed ones included. Needs your own session cookie."""
    query = ("query($offset:Int!,$limit:Int!){submissionList(offset:$offset,limit:$limit)"
             "{hasNext submissions{titleSlug statusDisplay timestamp}}}")
    token = "x" * 32
    subs = []
    for offset in range(0, 100, 20):
        body = json.dumps({"query": query, "variables": {"offset": offset, "limit": 20}}).encode()
        req = urllib.request.Request("https://leetcode.com/graphql", body, {
            "Content-Type": "application/json", "User-Agent": "Mozilla/5.0",
            "Referer": "https://leetcode.com", "x-csrftoken": token,
            "Cookie": f"LEETCODE_SESSION={session}; csrftoken={token}"})
        with urllib.request.urlopen(req, timeout=30) as res:
            page = (json.load(res).get("data") or {}).get("submissionList")
        if not page or page.get("submissions") is None:
            raise ValueError("session cookie rejected or expired")
        subs += page["submissions"]
        if not page["hasNext"]:
            break
        time.sleep(1)
    return subs


def submissions(cfg):
    """(submissions, warning). Falls back to the public accepted-only list."""
    session = "".join(os.environ.get("LEETCODE_SESSION", "").split())
    if session:
        try:
            return leetcode_history(session), ""
        except Exception as error:
            print(f"Could not read full history: {type(error).__name__}: {error}")
            warning = "LeetCode session failed (probably expired): failed tries are not being counted."
    else:
        warning = "Failed tries on LeetCode are not counted until LEETCODE_SESSION is added."
    return leetcode_recent(cfg["leetcode_username"]), warning


def is_weak(p, cfg):
    if p.get("open_fails"):
        return True
    if "review_fails" in p:
        return p["review_fails"] > 0
    return p.get("nc_fails", 0) >= cfg["weak_after_failed_tries"]


def update(state, solved, recent, mapping, cfg, today, tz):
    problems = state.setdefault("problems", {})
    history = state.setdefault("history", [])
    gaps = cfg["intervals_days"]
    unmapped = []

    for nc_slug, (first, nc_fails) in solved.items():
        info = mapping.get(nc_slug)
        if not info:
            unmapped.append(nc_slug)
            continue
        if info["premium"] and cfg["skip_premium"]:
            continue
        due = date.fromisoformat(first) + timedelta(days=gaps[0])
        p = problems.setdefault(info["slug"], {
            "title": info["title"], "num": info["num"], "topic": info["topic"],
            "solved": first, "stage": 0, "due": due.isoformat(), "last_ts": 0})
        p["nc_fails"] = nc_fails

    # A review counts on or after the due date. Failed tries before the accept set the next date:
    # none = longer gap, 1-2 = same gap again, 3 or more = start over.
    fails = {}
    for sub in sorted(recent, key=lambda s: int(s["timestamp"])):
        slug = sub["titleSlug"]
        p = problems.get(slug)
        ts = int(sub["timestamp"])
        status = sub.get("statusDisplay", "Accepted")
        if not p or ts <= p["last_ts"] or status in ("Pending", "Judging"):
            continue
        day = datetime.fromtimestamp(ts, tz).date()
        due_now = day.isoformat() >= p["due"]
        if status != "Accepted":
            if due_now:
                fails[slug] = fails.get(slug, 0) + 1
            continue
        p["last_ts"] = ts
        p.pop("open_fails", None)
        missed = fails.pop(slug, 0)
        if not due_now:
            continue
        p["review_fails"] = missed
        if missed == 0:
            p["stage"] += 1
        elif missed >= 3:
            p["stage"] = 0
        gap = gaps[p["stage"]] if p["stage"] < len(gaps) else gaps[-1]
        p["due"] = (day + timedelta(days=gap)).isoformat()
        history.append({"date": day.isoformat(), "slug": slug})
    for slug, count in fails.items():
        problems[slug]["open_fails"] = count

    # Today's list is fixed once picked, so finishing it does not pull in more.
    plan = state.get("plan", {})
    picked = plan.get("slugs", []) if plan.get("date") == today.isoformat() else []
    picked = [s for s in picked if s in problems]
    due = sorted((s for s, p in problems.items() if p["due"] <= today.isoformat() and s not in picked),
                 key=lambda s: (not is_weak(problems[s], cfg), problems[s]["stage"] == 0, problems[s]["due"], problems[s]["num"]))
    picked += due[:max(0, cfg["problems_per_day"] - len(picked))]
    state["plan"] = {"date": today.isoformat(), "slugs": picked}
    return unmapped


def streak(history, today):
    days = {h["date"] for h in history}
    day = today if today.isoformat() in days else today - timedelta(days=1)
    n = 0
    while day.isoformat() in days:
        n, day = n + 1, day - timedelta(days=1)
    return n


def render(state, unmapped, warning, cfg, today):
    problems, picked = state["problems"], state["plan"]["slugs"]
    done = {h["slug"] for h in state["history"] if h["date"] == today.isoformat()}
    lines = [f"# Revise on LeetCode: {today:%d %b %Y}", ""]
    for slug in picked:
        p = problems[slug]
        mark = "x" if slug in done else " "
        note = f"next on {date.fromisoformat(p['due']):%d %b}" if slug in done else f"review {p['stage'] + 1}"
        if is_weak(p, cfg) and slug not in done:
            note += " · weak"
        lines.append(f"- [{mark}] [{p['num']}. {p['title']}](https://leetcode.com/problems/{slug}/)"
                     f" · {p['topic']} · {note}")
    if not picked:
        lines.append("Nothing due today.")
    waiting = sum(p["due"] <= today.isoformat() for s, p in problems.items() if s not in picked)
    lines += ["", f"Streak: {streak(state['history'], today)} day(s) · Tracked: {len(problems)}"
              f" · Due but waiting: {waiting}"]
    weak = []
    for p in sorted(problems.values(), key=lambda p: p["num"]):
        if is_weak(p, cfg):
            if p.get("open_fails"):
                why = f"{p['open_fails']} failed on LeetCode, not accepted yet"
            elif "review_fails" in p:
                why = f"{p['review_fails']} failed at last LeetCode review"
            else:
                why = f"{p['nc_fails']} failed on NeetCode"
            weak.append(f"• {p['num']}. {p['title']} ({why})")
    if weak:
        lines += ["", "## Weak spots", ""] + weak
    if warning:
        lines += ["", warning]
    lines += ["", "## Coming up", "",
              "| Date | Newly due |", "|---|---|"]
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
    if a.recent:
        recent, warning = json.loads(Path(a.recent).read_text()), ""
    else:
        recent, warning = submissions(cfg)

    unmapped = update(state, solved, recent, load(ROOT / "mapping.json", {}), cfg, today, tz)
    (out / "progress.json").write_text(json.dumps(state, indent=1) + "\n")
    (out / "TODAY.md").write_text(render(state, unmapped, warning, cfg, today))
    print(f"{len(state['problems'])} tracked, {len(state['plan']['slugs'])} on today's list")


if __name__ == "__main__":
    sys.exit(main())
