"""Draw today's plan as a dashboard on a dedicated Notion page. Does nothing until both settings exist."""
import json, os, time, urllib.request
import copy
from datetime import date, datetime, timedelta, timezone
from datetime import time as clock
from pathlib import Path

import revise

# Block types this script owns. Anything of these types on the page is replaced.
OURS = {"heading_2", "heading_3", "to_do", "paragraph", "callout", "divider", "toggle", "column_list", "table", "code"}
PROGRESS_TITLE = "Problem progress"


def call(method, path, body=None):
    req = urllib.request.Request(
        "https://api.notion.com/v1/" + path,
        json.dumps(body).encode() if body is not None else None,
        {"Authorization": "Bearer " + "".join(os.environ["NOTION_TOKEN"].split()),
         "Notion-Version": "2022-06-28", "Content-Type": "application/json"}, method=method)
    time.sleep(0.35)  # Notion allows about 3 requests a second
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.load(res)


def text(value, url=None, bold=False):
    item = {"type": "text", "text": {"content": value}, "annotations": {"bold": bold}}
    if url:
        item["text"]["link"] = {"url": url}
    return item


def block(kind, *rich, **extra):
    body = dict(extra)
    if kind != "divider":
        body["rich_text"] = list(rich)
    return {"object": "block", "type": kind, kind: body}


def columns(*groups):
    return {"object": "block", "type": "column_list", "column_list": {"children": [
        {"object": "block", "type": "column", "column": {"children": g}} for g in groups]}}


def card(emoji, colour, title, value, note):
    return block("callout", text(title + "\n"), text(value + "\n", bold=True), text(note),
                 icon={"type": "emoji", "emoji": emoji}, color=colour)


def solves(state):
    """Unique (day, problem) revisions."""
    return {(h["date"], h["slug"]) for h in state["history"]}


def milestone(emoji, colour, title, meaning, value, steps):
    """A goal card: what it means, a bar, and how far is left."""
    target = next((s for s in steps if s > value), None)
    if target is None:
        return block("callout", text(f"{title.format(steps[-1])}\n", bold=True), text("All goals reached 🏆"),
                     icon={"type": "emoji", "emoji": emoji}, color=colour + "_background")
    filled = 10 * value // target
    return block("callout", text(f"Next goal: {title.format(target)}\n", bold=True), text(meaning + "\n"),
                 text("🟩" * filled + "⬜" * (10 - filled) + "\n"),
                 text(f"{value} of {target}  ·  {target - value} to go", bold=True),
                 icon={"type": "emoji", "emoji": emoji}, color=colour + "_background")


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def weekly(done, today):
    count, active = week(done, today, 0)
    days = {d for d, _ in done}
    squares = "".join("🟩" if (today - timedelta(days=i)).isoformat() in days else "⬜" for i in range(6, -1, -1))
    if any(d <= (today - timedelta(days=7)).isoformat() for d in days):
        before = week(done, today, 7)[0]
        change = count - before
        trend = (f"▲ {change} more than the week before" if change > 0 else
                 f"▼ {-change} fewer than the week before" if change < 0 else
                 "Same as the week before")
    else:
        trend = "This is your first week, so there is nothing to compare yet."
    return block("callout", text(f"You revised {plural(count, 'problem')} in the last 7 days\n", bold=True),
                 text(f"{squares}\n"),
                 text(f"Each square is a day, today is on the right. Green means you revised: {active} of 7.\n"),
                 text(trend, bold=True),
                 icon={"type": "emoji", "emoji": "📆"}, color="green_background")


def week(done, today, offset):
    days = {(today - timedelta(days=offset + i)).isoformat() for i in range(7)}
    hits = [d for d, _ in done if d in days]
    return len(hits), len(set(hits))


def clear_date(state, cfg, today, per_day, horizon=60):
    """First day nothing is left due if you solve `per_day` a day in list order (no new solves)."""
    tz = timezone(timedelta(minutes=cfg["timezone_offset_minutes"]))
    sim = copy.deepcopy(state)
    for i in range(horizon):
        day = today + timedelta(days=i)
        now = day.isoformat()
        revise.update(sim, {}, [], {}, cfg, day, tz)
        done = {h["slug"] for h in sim["history"] if h["date"] == now}
        todo = [s for s in revise.queue(sim["problems"], now, cfg["intervals_days"]) if s not in done]
        todo.sort(key=lambda s: s not in sim["plan"]["slugs"])  # Start here first
        noon = int(datetime.combine(day, clock(12), tz).timestamp())
        solved = [{"titleSlug": s, "timestamp": noon + j}
                  for j, s in enumerate(todo[:max(0, per_day - len(done))])]
        revise.update(sim, {}, solved, {}, cfg, day, tz)
        if not any(p["due"] <= now for p in sim["problems"].values()):
            return day


def forecast(state, cfg, today, waiting):
    if not waiting:
        return block("callout", text("Nothing is waiting. You are fully caught up.", bold=True),
                     icon={"type": "emoji", "emoji": "🏁"}, color="purple_background")
    parts = [text(f"{plural(waiting, 'problem')} waiting. When will you be clear?\n", bold=True)]
    for pace in (cfg["problems_per_day"], cfg["problems_per_day"] + 3, cfg["problems_per_day"] + 5):
        day = clear_date(state, cfg, today, pace)
        when = "more than 60 days" if day is None else "today" if day == today else f"{day:%a %d %b}"
        parts += [text(f"{pace} a day  →  "), text(f"{when}\n", bold=True)]
    parts.append(text("Assumes you follow the list and solve nothing new."))
    return block("callout", *parts, icon={"type": "emoji", "emoji": "🏁"}, color="purple_background")


def returning(problems, today):
    """Which problems come back on each of the next 7 days."""
    parts = [text("Coming back this week\n", bold=True)]
    for i in range(1, 8):
        day = today + timedelta(days=i)
        names = [p["title"] for p in problems.values() if p["due"] == day.isoformat()]
        if names:
            more = f" +{len(names) - 4} more" if len(names) > 4 else ""
            parts += [text(f"\n{day:%a %d}  ", bold=True), text(", ".join(names[:4]) + more)]
    if len(parts) == 1:
        parts.append(text("\nNothing is scheduled yet."))
    return block("callout", *parts, icon={"type": "emoji", "emoji": "🔁"}, color="gray_background")


def keeping_up(state, cfg, today):
    """How heavy the load is, and what the planner is doing about it."""
    mode = state.get("mode", "normal")
    new = revise.new_rate(state["problems"], today)
    parked = sum(p["due"] == revise.PARKED for p in state["problems"].values())
    title, colour, advice = {
        "normal": ("Load: normal", "green", "Every new problem gets the full set of reviews."),
        "busy": ("Load: busy", "yellow", "Gaps are wider and Easy problems need fewer reviews."),
        "heavy": ("Load: heavy", "orange", "Widest gaps, fewest reviews. Harder problems get in first."),
    }[mode]
    return block("callout", text(title + "\n", bold=True),
                 text(f"New: {new:.1f} a day  ·  Daily budget: {cfg['problems_per_day']}\n"),
                 text(advice + "\n"), text(f"Parked: {parked}. They are not overdue.", bold=True),
                 icon={"type": "emoji", "emoji": "⚖️"}, color=colour + "_background")


def header(cfg, today, progress_id=None, now=None, missed=False):
    """Date, when the page was last drawn, and links."""
    tz = timezone(timedelta(minutes=cfg["timezone_offset_minutes"]))
    now = now or datetime.now(tz)
    repo = os.environ.get("GITHUB_REPOSITORY", "unfazed-07/leetcode-revision")
    parts = [text(f"{today:%A, %d %B %Y}\n", bold=True),
             text(f"Last updated {now:%d %b, %H:%M}   ·   "),
             text("🔄 Refresh now", f"https://github.com/{repo}/actions/workflows/revise.yml", bold=True),
             text(" (then Run workflow)")]
    if progress_id:
        parts += [text("   ·   "), text("📈 Problem progress",
                  "https://www.notion.so/" + progress_id.replace("-", ""), bold=True)]
    if missed:
        parts.append(text("\nMore than 20 submissions since the last update, so some may be missing."))
    return block("callout", *parts, icon={"type": "emoji", "emoji": "🧠"}, color="gray_background")


def bar_heading(title, colour):
    return block("heading_3", text(title), color=colour + "_background")


def panel(body):
    """A boxed, fixed-width block so numbers and bars line up."""
    return block("code", text(body), language="plain text")


def build(state, cfg, progress_id=None):
    today = date.fromisoformat(state["plan"]["date"])
    now = today.isoformat()
    problems, picked = state["problems"], state["plan"]["slugs"]
    done = solves(state)
    done_today = [h["slug"] for h in state["history"] if h["date"] == now]
    done_today = list(dict.fromkeys(done_today))

    def task(slug):
        p, finished = problems[slug], slug in done_today
        note = revise.when(p) if finished else revise.status(p, now, cfg["intervals_days"])
        dot = {"Easy": "🟢", "Medium": "🟡", "Hard": "🔴"}.get(p.get("difficulty"), "⚪")
        detail = text(f"   {note}")  # no topic: working out the method is part of the recall
        detail["annotations"]["color"] = "gray"
        return block("to_do", text(f"{dot} "),
                     text(f"{p['num']}. {p['title']}", f"https://leetcode.com/problems/{slug}/", bold=True),
                     detail, checked=finished)

    queue = [s for s in revise.queue(problems, now, cfg["intervals_days"], len(set(picked) | set(done_today)))
             if s not in picked and s not in done_today]
    due_count = len(queue) + sum(s not in done_today for s in picked)
    new = [s for s in revise.admission_order(problems) if s not in done_today]
    ahead = sorted((s for s, p in problems.items()
                    if revise.PARKED > p["due"] > now and p["solved"] < now and s not in done_today and s not in picked),
                   key=lambda s: (problems[s]["due"], problems[s]["num"]))[:5]

    score, factors = revise.health(state, today, cfg)
    colour = revise.colour_of(score)
    square = {"green": "🟩", "yellow": "🟨", "orange": "🟧", "red": "🟥"}[colour]
    cards = columns(
        [card("❤️", colour + "_background", "Revision health", f"{score}%",
              square * (score // 10) + "⬜" * (10 - score // 10))],
        [card("🔥", "orange_background", "Streak", f"{revise.streak(state['history'], today, state.get('load'))} day(s)",
              f"Best: {revise.best_streak((d for d, _ in done), state.get('load'))}")],
        [card("✅", "blue_background", "Solved today", str(len(done_today)), f"Tracked: {len(problems)}")],
        [card("⏳", "purple_background", "Still due", str(due_count),
              "Waiting for review")])

    left = [bar_heading("🎯 Start here", "blue"),
            block("paragraph", text("This is the whole job for today. Anything below is optional."))]
    left += [task(s) for s in picked] or [block("paragraph", text("Nothing due right now."))]

    upnext, rest = queue[:8], queue[8:]
    if upnext:
        left += [bar_heading("⏭️ Up next", "gray")] + [task(s) for s in upnext]

    right = [bar_heading("🔭 Week ahead", "purple"),
             forecast(state, cfg, today, due_count), keeping_up(state, cfg, today), returning(problems, today)]
    right += [bar_heading("📊 Weekly report", "green"), weekly(done, today),
              bar_heading("🏅 Milestones", "yellow"),
              milestone("📚", "blue", "{} revisions", "Every problem you revise counts towards this.",
                        len(done), [10, 25, 50, 100, 250, 500, 1000]),
              milestone("🧠", "purple", "{} in long-term memory",
                        "Problems you recalled 4 times on schedule, so they now wait 30+ days.",
                        sum(p["stage"] >= 4 for p in problems.values()), [1, 5, 10, 25, 50, 100])]

    blocks = [header(cfg, today, progress_id, missed=state.get("missed_on") == now), cards,
              block("divider"), columns(left, right), block("divider")]
    for title, slugs in (("Rest of the queue", rest[:40]),
                         ("Also solved today", [s for s in done_today if s not in picked]),
                         ("Parked until there is room", new[:40]),
                         ("Ahead of schedule (optional)", ahead)):
        if slugs:
            total = len(rest) if title == "Rest of the queue" else len(slugs)
            blocks.append(block("toggle", text(f"{title} ({total})", bold=True),
                                children=[task(s) for s in slugs]))
    if state.get("unmapped"):
        blocks.append(block("toggle", text(f"Not matched to LeetCode ({len(state['unmapped'])})", bold=True),
                            children=[block("paragraph", text(s)) for s in state["unmapped"][:90]]))
    blocks.append(block("toggle", text("Health breakdown", bold=True),
                        children=[panel("\n".join(revise.factor_lines(factors)))]))
    return blocks


def table(rows):
    cells = lambda row: {"object": "block", "type": "table_row",
                         "table_row": {"cells": [[c if isinstance(c, dict) else text(c)] for c in row]}}
    header = ["Problem", "Level", "Times revised", "Mastery", "Next"]
    return {"object": "block", "type": "table", "table": {
        "table_width": len(header), "has_column_header": True, "has_row_header": False,
        "children": [cells(r) for r in [header] + rows]}}


def build_progress(state):
    """One table per difficulty. Mastery is 20% per on-time review, 100% after the 30-day one."""
    problems = state["problems"]
    times = {}
    for _, slug in solves(state):
        times[slug] = times.get(slug, 0) + 1
    mastery = {s: 100 if p["due"] == revise.RETIRED else 20 * min(p["stage"], revise.MASTERED_STAGE)
               for s, p in problems.items()}
    average = round(sum(mastery.values()) / len(mastery)) if mastery else 0
    learned = sum(m == 100 for m in mastery.values())
    blocks = [block("callout",
                    text(f"Average mastery: {average}%\n", bold=True),
                    text("▰" * (average // 10) + "▱" * (10 - average // 10) + "\n"),
                    text(f"{learned} of {len(problems)} mastered. Each on-time review adds 20%. "
                         "Easy problems stop repeating at 100%."),
                    icon={"type": "emoji", "emoji": "📈"}, color="blue_background")]
    for level, dot in (("Hard", "🔴"), ("Medium", "🟡"), ("Easy", "🟢"), (None, "⚪")):
        slugs = sorted((s for s, p in problems.items() if p.get("difficulty") == level),
                       key=lambda s: (-mastery[s], problems[s]["num"]))
        if not slugs:
            continue
        rows = []
        for s in slugs:
            p, m = problems[s], mastery[s]
            nxt = ("Learned ✅" if p["due"] == revise.RETIRED else "Parked" if p["due"] == revise.PARKED
                   else f"{date.fromisoformat(p['due']):%d %b}")
            rows.append([text(f"{p['num']}. {p['title']}", f"https://leetcode.com/problems/{s}/"),
                         level or "?", f"{times.get(s, 0)}×", f"{'▰' * (m // 20)}{'▱' * (5 - m // 20)} {m}%", nxt])
        blocks.append(block("heading_3", text(f"{dot} {level or 'Unknown'} ({len(slugs)})")))
        blocks += [table(rows[i:i + 99]) for i in range(0, len(rows), 99)]
    return blocks


def children(page, request=call):
    found, cursor = [], ""
    while True:
        res = request("GET", f"blocks/{page}/children?page_size=100{cursor}")
        found += res["results"]
        if not res.get("has_more"):
            return found
        cursor = "&start_cursor=" + res["next_cursor"]


def progress_page(page, request=call):
    """The sub-page inside the dashboard, created the first time."""
    for b in children(page, request):
        if b["type"] == "child_page" and b["child_page"]["title"] == PROGRESS_TITLE:
            return b["id"]
    return request("POST", "pages", {
        "parent": {"page_id": page}, "icon": {"type": "emoji", "emoji": "📈"},
        "properties": {"title": {"title": [text(PROGRESS_TITLE)]}}})["id"]


def sync(page, blocks, request=call):
    old, cursor = [], ""
    while True:
        res = request("GET", f"blocks/{page}/children?page_size=100{cursor}")
        old += [b["id"] for b in res["results"] if b["type"] in OURS]
        if not res.get("has_more"):
            break
        cursor = "&start_cursor=" + res["next_cursor"]
    # Write the new dashboard first, so a failed request leaves the old one in place.
    request("PATCH", f"blocks/{page}/children", {"children": blocks})
    for block_id in old:
        request("DELETE", "blocks/" + block_id)


if __name__ == "__main__":
    page = os.environ.get("NOTION_PAGE_ID", "").strip()
    if not (page and os.environ.get("NOTION_TOKEN")):
        print("Notion not configured, skipping")
    else:
        root = Path(__file__).parent
        state = json.loads((root / "progress.json").read_text())
        cfg = json.loads((root / "config.json").read_text())
        try:
            progress = progress_page(page)
            sync(page, build(state, cfg, progress))
            sync(progress, build_progress(state))
            cover = {"cover": {"type": "external", "external": {"url":
                     "https://raw.githubusercontent.com/"
                     + os.environ.get("GITHUB_REPOSITORY", "unfazed-07/leetcode-revision")
                     + "/main/banner.png"}}}
            for target in (page, progress):
                call("PATCH", "pages/" + target, cover)
        except urllib.error.HTTPError as error:
            raise SystemExit(f"Notion error {error.code}: {error.read().decode()[:600]}")
        print("Notion page updated")
