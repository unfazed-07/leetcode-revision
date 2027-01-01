"""Plan LeetCode revision of problems already solved on NeetCode (spaced repetition)."""
import argparse, json, math, subprocess, sys, urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GRACE_DAYS = 7  # a review later than its gap (and than this) repeats the gap instead of moving up
ROOT_DATA = "data"  # append-only record of everything the planner has seen
PARKED = "9998-12-31"  # due date of a problem waiting for room: never due, never overdue
# Review gaps by load. The more new problems arrive, the fewer and wider the reviews, so more
# problems fit in the same daily budget. "normal" Medium/Hard uses intervals_days from config.json.
LADDERS = {"normal": {"Easy": [1, 3, 7, 14, 30]},
           "busy": {"Easy": [1, 7, 30], "other": [1, 4, 12, 30, 60]},
           "heavy": {"Easy": [2, 21], "other": [2, 7, 21, 60]}}
REVIEWS_EACH = {"normal": 5, "busy": 4, "heavy": 3}  # rough reviews a new problem costs
RETIRED = "9999-12-31"  # due date of a learned Easy problem
MASTERED_STAGE = 5  # on-time reviews: after 1, 3, 7, 14 and 30 day gaps
LEVEL_WEIGHT = {"Easy": 1, "Medium": 2, "Hard": 3}  # how much a problem counts in revision health
REVIEW_WEIGHT = {1: 2, 2: 2, 3: 1.5}  # by review number: early recall is fragile; 4th onwards count 1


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


def neetcode_submissions(repo):
    """Every submission file NeetCode has synced, oldest first."""
    log = subprocess.run(
        ["git", "-C", str(repo), "-c", "core.quotepath=off", "log", "--reverse",
         "--diff-filter=A", "--name-only", "--format=@%aI"],
        capture_output=True, text=True, check=True).stdout
    rows, when_ = [], None
    for line in log.splitlines():
        if line.startswith("@"):
            when_ = line[1:]
            continue
        parts = line.split("/")
        if len(parts) >= 3 and parts[-1].startswith("submission-"):
            rows.append({"slug": parts[-2], "file": line, "time": when_})
    return rows


def leetcode_recent(username):
    query = ("query($username:String!,$limit:Int){recentAcSubmissionList("
             "username:$username,limit:$limit){id titleSlug timestamp}}")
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


def ladder(p, mode, gaps):
    easy = p.get("difficulty") == "Easy"
    return LADDERS[mode]["Easy"] if easy else LADDERS[mode].get("other", gaps)


def gap_of(p, gaps):
    """The gap this problem was actually given; a change of load never moves a set date."""
    return p.get("gap") or gaps[min(p["stage"], len(gaps) - 1)]


def active(problems):
    return {s: p for s, p in problems.items() if p["due"] != PARKED}


def new_rate(problems, today, days=14):
    if not problems:
        return 0
    first = date.fromisoformat(min(p["solved"] for p in problems.values()))
    window = max(7, min(days, (today - first).days + 1))
    start = (today - timedelta(days=window - 1)).isoformat()
    return sum(p["solved"] >= start for p in problems.values()) / window


def load_mode(problems, today, budget):
    demand = new_rate(problems, today) * REVIEWS_EACH["normal"] / budget
    return "normal" if demand <= 1 else "busy" if demand <= 2.5 else "heavy"


def admission_order(problems):
    """Parked problems, most worth reviewing first: harder, then a thinner topic, then newer."""
    covered = {}
    for p in active(problems).values():
        covered[p["topic"]] = covered.get(p["topic"], 0) + 1
    level = lambda p: min(2, LEVEL_WEIGHT.get(p.get("difficulty"), 2))
    parked = [(s, p) for s, p in problems.items() if p["due"] == PARKED]
    parked.sort(key=lambda x: x[1]["solved"], reverse=True)
    parked.sort(key=lambda x: (-level(x[1]), covered.get(x[1]["topic"], 0)))
    return [s for s, _ in parked]


def admit(state, today, cfg):
    """Once a day, let in as many parked problems as the daily budget can carry."""
    now, problems = today.isoformat(), state["problems"]
    if state.get("admitted_on") == now:
        return
    state["admitted_on"] = now
    budget, gaps = cfg["problems_per_day"], cfg["intervals_days"]
    mode = state["mode"] = load_mode(problems, today, budget)
    share = budget / REVIEWS_EACH[mode]
    credit = min(state.get("credit", 0) + share, budget)
    due = sum(p["due"] <= now for p in problems.values())
    for slug in admission_order(problems):
        p = problems[slug]
        if credit < 1 or due >= 2 * budget:  # a pile-up closes the door until it shrinks
            break
        if p["solved"] >= now:
            continue
        p["gap"] = ladder(p, mode, gaps)[0]
        p["due"] = max(now, (date.fromisoformat(p["solved"]) + timedelta(days=p["gap"])).isoformat())
        credit -= 1
        due += p["due"] <= now
    state["credit"] = round(credit, 2)


def trim_backlog(state, today, cfg):
    """One-time: park never-reviewed problems beyond one day's budget."""
    if state.get("schema") == 3:
        return
    state["schema"] = 3
    now, problems = today.isoformat(), state.get("problems", {})
    picked = state.get("plan", {}).get("slugs", [])
    waiting = [s for s, p in problems.items() if p["stage"] == 0 and p["due"] <= now and s not in picked]
    waiting.sort(key=lambda s: problems[s]["solved"], reverse=True)
    waiting.sort(key=lambda s: -LEVEL_WEIGHT.get(problems[s].get("difficulty"), 2))
    for slug in waiting[cfg["problems_per_day"]:]:
        problems[slug]["due"] = PARKED


def window_opens(p, gaps):
    """First day a solve counts as this review: up to a quarter of the gap before it is due."""
    if p["due"] >= PARKED:
        return p["due"]
    return (date.fromisoformat(p["due"]) - timedelta(days=gap_of(p, gaps) // 4)).isoformat()


def restore_due_dates(state, gaps):
    """One-time: undo dates that the old daily cap pushed later."""
    if state.get("schema", 1) >= 2:
        return
    for slug, p in state.get("problems", {}).items():
        if p["due"] == RETIRED:
            continue
        if p["stage"] == 0:
            last = p["solved"]
        else:
            done = [r["done"] for r in state.get("reviews", []) if r["slug"] == slug]
            done = done or [h["date"] for h in state.get("history", []) if h["slug"] == slug]
            if not done:
                continue
            last = p["reviewed"] = max(done)
        true_due = (date.fromisoformat(last) + timedelta(days=gap_of(p, gaps))).isoformat()
        p["due"] = min(p["due"], true_due)
    state["schema"] = 2


def update(state, solved, recent, mapping, cfg, today, tz, lookup=None, events=None):
    gaps = cfg["intervals_days"]
    restore_due_dates(state, gaps)
    trim_backlog(state, today, cfg)
    problems = state.setdefault("problems", {})
    history = state.setdefault("history", [])
    since = state.setdefault("health_since", today.isoformat())
    reviews = state.setdefault("reviews", [])
    events = [] if events is None else events
    unmapped = []

    for nc_slug, first in solved.items():
        info = mapping.get(nc_slug)
        if not info:
            unmapped.append(nc_slug)
            continue
        if info["premium"] and cfg["skip_premium"]:
            continue
        problems.setdefault(info["slug"], {
            "title": info["title"], "num": info["num"], "topic": info["topic"],
            "solved": first, "stage": 0, "due": PARKED, "last_ts": 0})
    for info in mapping.values():
        if info["slug"] in problems and info.get("difficulty"):
            problems[info["slug"]]["difficulty"] = info["difficulty"]

    # Only accepted LeetCode submissions count. A solve inside the review window moves the problem
    # on. An earlier one is practice and changes nothing, so extra practice never stalls a problem.
    # A problem first solved on LeetCode is tracked like a new NeetCode solve.
    by_slug = {info["slug"]: info for info in mapping.values()}
    for sub in sorted(recent, key=lambda s: int(s["timestamp"])):
        slug = sub["titleSlug"]
        p = problems.get(slug)
        ts = int(sub["timestamp"])
        day = datetime.fromtimestamp(ts, tz).date()
        now = day.isoformat()
        if not p:
            info = now >= since and (by_slug.get(slug) or (lookup and lookup(slug)))
            if info:
                p = problems[slug] = {
                    "title": info["title"], "num": info["num"], "topic": info["topic"],
                    "solved": now, "stage": 0, "last_ts": ts, "source": "leetcode",
                    "due": PARKED}
                if info.get("difficulty"):
                    p["difficulty"] = info["difficulty"]
                events.append({"ts": ts, "date": now, "slug": slug, "kind": "new", "due_after": p["due"]})
            continue
        if ts <= p["last_ts"] or now < p["solved"]:
            continue
        p["last_ts"] = ts
        event = {"ts": ts, "date": now, "slug": slug, "kind": "practice",
                 "stage_before": p["stage"], "due_before": p["due"]}
        events.append(event)
        if p["due"] == PARKED and now > p["solved"]:
            p["due"] = now  # you chose to revise it, so it joins the rotation
        if now == p["solved"] or now < window_opens(p, gaps):
            continue
        late = (day - date.fromisoformat(p["due"])).days
        held = late > max(gap_of(p, gaps), GRACE_DAYS)
        if p["due"] >= since:
            reviews.append({"slug": slug, "due": p["due"], "done": now, "stage": p["stage"]})
        if not held:
            p["stage"] += 1
        p["reviewed"] = now
        mode = state.get("mode") or load_mode(problems, today, cfg["problems_per_day"])
        steps = ladder(p, mode, gaps)
        p["gap"] = steps[min(p["stage"], len(steps) - 1)]
        p["due"] = (day + timedelta(days=p["gap"])).isoformat()
        if p.get("difficulty") == "Easy" and p["stage"] >= len(steps):
            p["due"] = RETIRED
        history.append({"date": now, "slug": slug})
        event.update(kind="review_held" if held else "review", days_late=late,
                     stage_after=p["stage"], due_after=p["due"])

    # "Start here" is fixed once picked, so finishing it does not pull in more. Reviews already done
    # before the first run of the day fill their places.
    admit(state, today, cfg)
    now = today.isoformat()
    per_day = cfg["problems_per_day"]
    plan = state.get("plan", {})
    done_now = list(dict.fromkeys(h["slug"] for h in history if h["date"] == now))
    if plan.get("date") == now:
        picked = [s for s in plan.get("slugs", []) if s in problems]
    else:
        picked = done_now[:per_day]
    taken = set(picked) | set(done_now)
    order = queue(problems, now, gaps, len(taken))
    picked += [s for s in order if s not in taken][:max(0, per_day - len(picked))]
    state["plan"] = {"date": now, "slugs": picked}
    # How much there was to do today, so a day with nothing due is never held against you.
    load = state.setdefault("load", {})
    load[now] = max(load.get(now, 0), len(set(done_now) | set(order)))
    return unmapped


def days_late(p, now):
    return (date.fromisoformat(now) - date.fromisoformat(p["due"])).days


def buckets(problems, now, gaps):
    """Due problems in three groups, each in its own best order.

    new: solved in the last two days and not reviewed yet. Harder first.
    memory: reviewed before. The ones closest to on time first, as they are the easiest to save.
    waiting: never reviewed and getting old. Longest waiting first, so none is forgotten for ever.
    """
    level = lambda p: LEVEL_WEIGHT.get(p.get("difficulty"), 2)
    due = [(s, p) for s, p in problems.items() if p["due"] <= now]
    new = sorted((days_late(p, now), -level(p), p["num"], s) for s, p in due
                 if p["stage"] == 0 and days_late(p, now) <= 1)
    memory = sorted((days_late(p, now) / gap_of(p, gaps), -level(p), p["solved"], p["num"], s)
                    for s, p in due if p["stage"] > 0)
    waiting = sorted((p["solved"], -level(p), p["num"], s) for s, p in due
                     if p["stage"] == 0 and days_late(p, now) > 1)
    return [[row[-1] for row in group] for group in (new, memory, waiting)]


def queue(problems, now, gaps, start=0):
    """Every due problem in solving order: new, memory, waiting, then around again.

    `start` is how many are already done or picked, so the turn carries on from there.
    Two problems of one topic are kept apart where possible, so the topic never gives away
    the method.
    """
    groups = buckets(problems, now, gaps)
    mixed, turn = [], start
    while any(groups):
        group = groups[turn % 3]
        if group:
            mixed.append(group.pop(0))
        turn += 1
    order, last = [], None
    while mixed:
        pick = next((i for i, s in enumerate(mixed[:3]) if problems[s]["topic"] != last), 0)
        slug = mixed.pop(pick)
        order.append(slug)
        last = problems[slug]["topic"]
    return order


def status(p, now, gaps):
    """Short note beside a problem still to be solved."""
    note = f"review {p['stage'] + 1}"
    if p["due"] == PARKED:
        return "parked · counts from the day after solving"
    if p["due"] <= now:
        late = days_late(p, now)
        return note + (f" · {late} days late" if late > 1 else "")
    return note + (" · counts if done today" if now >= window_opens(p, gaps) else " · practice only")


def when(p):
    if p["due"] == PARKED:
        return "parked"
    return "learned, no more repeats" if p["due"] == RETIRED else f"next on {date.fromisoformat(p['due']):%d %b}"


def leetcode_question(slug):
    """Details of a problem missing from mapping.json, or None (retried on the next run)."""
    query = ("query($slug:String!){question(titleSlug:$slug)"
             "{questionFrontendId title difficulty topicTags{name}}}")
    body = json.dumps({"query": query, "variables": {"slug": slug}}).encode()
    req = urllib.request.Request("https://leetcode.com/graphql", body, {
        "Content-Type": "application/json", "User-Agent": "Mozilla/5.0",
        "Referer": "https://leetcode.com"})
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            q = json.load(res)["data"]["question"]
        tags = q["topicTags"]
        return {"title": q["title"], "num": int(q["questionFrontendId"]), "difficulty": q["difficulty"],
                "topic": tags[0]["name"] if tags else "LeetCode"}
    except Exception as error:
        print(f"Could not look up {slug}: {error}")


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


def streak(history, today, load=None):
    """Days in a row with a review. A day with nothing due neither counts nor breaks it."""
    days, load = {h["date"] for h in history}, load or {}
    day = today if today.isoformat() in days else today - timedelta(days=1)
    n = 0
    while day.isoformat() in days or load.get(day.isoformat()) == 0:
        n += day.isoformat() in days
        day -= timedelta(days=1)
    return n


def best_streak(days, load=None):
    load = load or {}
    best = run = 0
    previous = None
    for day in sorted(map(date.fromisoformat, set(days))):
        between = [] if previous is None else [previous + timedelta(days=i)
                                               for i in range(1, (day - previous).days)]
        joined = previous is not None and all(load.get(d.isoformat()) == 0 for d in between)
        run = run + 1 if joined else 1
        best, previous = max(best, run), day
    return best


def colour_of(score):
    return "green" if score >= 85 else "yellow" if score >= 65 else "orange" if score >= 40 else "red"


def health(state, today, cfg):
    """(score, factors). factors is [(name, weight, share 0-100 or None if no data yet)].

    A factor without data is left out and the other weights are scaled up.
    """
    problems, now = active(state["problems"]), today.isoformat()
    gaps, per_day = cfg["intervals_days"], cfg["problems_per_day"]
    since = state.get("health_since", now)
    ago = lambda n: (today - timedelta(days=n)).isoformat()
    mean = lambda xs: 100 * sum(xs) / len(xs) if xs else None
    level = lambda slug: LEVEL_WEIGHT.get(problems.get(slug, {}).get("difficulty"), 2)
    # Backlog and follow-through also count early reviews more. `stage` is reviews already done.
    early = lambda stage: REVIEW_WEIGHT.get(stage + 1, 1)
    weighted = lambda xs: (100 * sum(w * v for w, v in xs) / sum(w for w, _ in xs) if xs else None)
    stage_of = lambda slug: problems.get(slug, {}).get("stage", 0)
    # For factors judged per problem: (slug, share) pairs, averaged by difficulty.
    by_level = lambda xs: (100 * sum(level(s) * v for s, v in xs) / sum(level(s) for s, _ in xs)
                           if xs else None)

    # Backlog: overdue earns at most half, and nothing once it is a whole gap late.
    def on_time(p):
        if p["due"] > now:
            return 1
        late = (today - date.fromisoformat(p["due"])).days
        return max(0, 0.5 * (1 - late / gaps[min(p["stage"], len(gaps) - 1)]))
    backlog = weighted([(level(s) * early(p["stage"]), on_time(p)) for s, p in problems.items()])

    # Follow-through: reviews due in the last 30 days, done on the due day or the next.
    days_between = lambda a, b: (date.fromisoformat(b) - date.fromisoformat(a)).days
    hits = [(level(r["slug"]) * early(r.get("stage", max(0, stage_of(r["slug"]) - 1))),
             int(days_between(r["due"], r["done"]) <= 1))
            for r in state.get("reviews", []) if r["due"] >= ago(30)]
    hits += [(level(s) * early(p["stage"]), 0) for s, p in problems.items() if max(since, ago(30)) <= p["due"] <= ago(2)]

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
        steps = ladder(p, state.get("mode", "normal"), gaps)[:MASTERED_STAGE]
        possible = sum(sum(steps[:i + 1]) <= age for i in range(len(steps)))
        if possible:
            depth.append((slug, min(1, p["stage"] / possible)))

    factors = [("Backlog", 30, backlog), ("Follow-through", 25, weighted(hits)),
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
    square = {"green": "🟩", "yellow": "🟨", "orange": "🟧", "red": "🟥"}[colour_of(score)]
    filled = score // 5
    return (["## Revision health", "", f"{square * filled}{'⬜' * (20 - filled)} {score}%", "", "```"]
            + factor_lines(factors) + ["```"])


def render(state, unmapped, cfg, today):
    problems, picked, now = state["problems"], state["plan"]["slugs"], today.isoformat()
    done = list(dict.fromkeys(h["slug"] for h in state["history"] if h["date"] == now))

    gaps = cfg["intervals_days"]

    def item(slug):
        p = problems[slug]
        finished = slug in done
        note = when(p) if finished else status(p, now, gaps)
        return (f"- [{'x' if finished else ' '}] [{p['num']}. {p['title']}]"
                f"(https://leetcode.com/problems/{slug}/) · {note}")

    due = [s for s in queue(problems, now, gaps, len(set(picked) | set(done))) if s not in picked and s not in done]
    new = [s for s, p in problems.items() if p["due"] == PARKED and s not in done]
    ahead = sorted((s for s, p in problems.items()
                    if PARKED > p["due"] > now and p["solved"] < now and s not in done and s not in picked),
                   key=lambda s: (problems[s]["due"], problems[s]["num"]))[:5]
    lines = [f"# Revise on LeetCode: {today:%d %b %Y}", "",
             f"Solved today: {len(done)} · Still due: {len(due) + sum(s not in done for s in picked)}"
             f" · Streak: {streak(state['history'], today, state.get('load'))} day(s) · Tracked: {len(problems)}"]
    lines += [""] + health_lines(state, today, cfg)
    sections = [("Start here", picked),
                ("Then continue in this order", due[:40]),
                ("Also solved today", [s for s in done if s not in picked]),
                ("Parked until there is room (optional)", new[:15]),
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


def append_log(path, rows, key):
    """Add the rows whose key is not in the file yet."""
    seen = set()
    if path.exists():
        seen = {json.loads(line)[key] for line in path.read_text().splitlines() if line}
    fresh = [r for r in rows if r[key] not in seen]
    if fresh:
        with path.open("a") as f:
            f.writelines(json.dumps(r) + "\n" for r in fresh)


def record(folder, state, recent, synced, events, cfg, today, tz):
    """Keep every submission, every schedule change and one summary row per day."""
    folder.mkdir(exist_ok=True)
    subs = [{"id": str(r.get("id") or f"{r['titleSlug']}-{r['timestamp']}"), "slug": r["titleSlug"],
             "time": datetime.fromtimestamp(int(r["timestamp"]), tz).isoformat()}
            for r in sorted(recent, key=lambda r: int(r["timestamp"]))]
    append_log(folder / "leetcode_submissions.jsonl", subs, "id")
    append_log(folder / "neetcode_submissions.jsonl", synced, "file")
    append_log(folder / "events.jsonl", [dict(e, key=f"{e['slug']}-{e['ts']}") for e in events], "key")

    now = today.isoformat()
    path = folder / "daily.jsonl"
    rows = [json.loads(l) for l in path.read_text().splitlines() if l] if path.exists() else []
    score, factors = health(state, today, cfg)
    rows = [r for r in rows if r["date"] != now] + [{
        "date": now, "start_here": state["plan"]["slugs"],
        "done": list(dict.fromkeys(h["slug"] for h in state["history"] if h["date"] == now)),
        "due": [s for s, p in state["problems"].items() if p["due"] <= now],
        "health": score, "factors": {n: v for n, _, v in factors}}]
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def missed_some(path, recent):
    """True if all 20 visible submissions are unseen, so older ones may have scrolled away."""
    if len(recent) < 20 or not path.exists():
        return False
    seen = {json.loads(l)["id"] for l in path.read_text().splitlines() if l}
    return bool(seen) and not any(str(r.get("id")) in seen for r in recent)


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

    events = []
    unmapped = update(state, solved, recent, load(ROOT / "mapping.json", {}), cfg, today, tz,
                      None if a.recent else leetcode_question, events)
    state["unmapped"] = sorted(unmapped)
    if missed_some(out / ROOT_DATA / "leetcode_submissions.jsonl", recent):
        state["missed_on"] = today.isoformat()
    if not a.recent:
        fill_difficulty(state["problems"])
    record(out / ROOT_DATA, state, recent, neetcode_submissions(a.neetcode), events, cfg, today, tz)
    (out / "progress.json").write_text(json.dumps(state, indent=1) + "\n")
    (out / "TODAY.md").write_text(render(state, unmapped, cfg, today))
    print(f"{len(state['problems'])} tracked, {len(state['plan']['slugs'])} on today's list")


if __name__ == "__main__":
    sys.exit(main())
