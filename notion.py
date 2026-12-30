"""Draw today's plan as a dashboard on a dedicated Notion page. Does nothing until both settings exist."""
import json, os, time, urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import revise

# Block types this script owns. Anything of these types on the page is replaced.
OURS = {"heading_2", "heading_3", "to_do", "paragraph", "callout", "divider", "toggle", "column_list"}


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


def best_streak(days):
    best = run = 0
    previous = None
    for day in sorted(map(date.fromisoformat, days)):
        run = run + 1 if previous and (day - previous).days == 1 else 1
        best, previous = max(best, run), day
    return best


def milestone(label, value, steps):
    target = next((s for s in steps if s > value), None)
    if target is None:
        return block("paragraph", text(f"🏆 {label}: {value}"))
    filled = 10 * value // target
    return block("paragraph", text(f"{label}: {value} of {target}\n", bold=True),
                 text("▰" * filled + "▱" * (10 - filled)))


def week(done, today, offset):
    days = {(today - timedelta(days=offset + i)).isoformat() for i in range(7)}
    hits = [d for d, _ in done if d in days]
    return len(hits), len(set(hits))


def status_line(cfg, now=None):
    """When the page was last drawn, plus a link to run the planner by hand."""
    tz = timezone(timedelta(minutes=cfg["timezone_offset_minutes"]))
    now = now or datetime.now(tz)
    repo = os.environ.get("GITHUB_REPOSITORY", "unfazed-07/leetcode-revision")
    return block("paragraph", text(f"🕒 Last updated: {now:%d %b, %H:%M}   ·   "),
                 text("🔄 Refresh now", f"https://github.com/{repo}/actions/workflows/revise.yml", bold=True),
                 text(" (then press Run workflow)"))


def build(state, cfg):
    today = date.fromisoformat(state["plan"]["date"])
    now = today.isoformat()
    problems, picked = state["problems"], state["plan"]["slugs"]
    done = solves(state)
    done_today = [h["slug"] for h in state["history"] if h["date"] == now]
    done_today = list(dict.fromkeys(done_today))

    def task(slug):
        p, finished = problems[slug], slug in done_today
        note = (f"next on {date.fromisoformat(p['due']):%d %b}" if finished
                else f"review {p['stage'] + 1}")
        return block("to_do", text(f"{p['num']}. {p['title']}", f"https://leetcode.com/problems/{slug}/"),
                     text(f" · {p['topic']} · {note}"), checked=finished)

    queue = [s for s in revise.due_order(problems, now, cfg["intervals_days"])
             if s not in picked and s not in done_today]
    due_count = len(queue) + sum(s not in done_today for s in picked)
    new = [s for s, p in problems.items() if p["solved"] == now and s not in done_today]
    ahead = sorted((s for s, p in problems.items()
                    if p["due"] > now and p["solved"] < now and s not in done_today and s not in picked),
                   key=lambda s: (problems[s]["due"], problems[s]["num"]))[:5]

    score, schedule, consistency, active, window = revise.health(state, today)
    colour = "green" if score >= 75 else "yellow" if score >= 45 else "red"
    square = {"green": "🟩", "yellow": "🟨", "red": "🟥"}[colour]
    cards = columns(
        [card("❤️", colour + "_background", "Revision health", f"{score}%",
              square * (score // 10) + "⬜" * (10 - score // 10))],
        [card("🔥", "orange_background", "Streak", f"{revise.streak(state['history'], today)} day(s)",
              f"Best: {best_streak(d for d, _ in done)}")],
        [card("✅", "blue_background", "Solved today", str(len(done_today)), f"Tracked: {len(problems)}")],
        [card("⏳", "purple_background", "Still due", str(due_count),
              f"On schedule: {schedule}%")])

    left = [block("heading_3", text("🎯 Start here"))]
    left += [task(s) for s in picked] or [block("paragraph", text("Nothing due right now."))]

    upnext, rest = queue[:8], queue[8:]
    if upnext:
        left += [block("divider"), block("heading_3", text("⏭️ Up next"))] + [task(s) for s in upnext]

    right = [block("heading_3", text("📅 Next 7 days"))]
    lines = []
    for i in range(1, 8):
        day = today + timedelta(days=i)
        count = sum(p["due"] == day.isoformat() for p in problems.values())
        lines.append(f"{day:%a %d}  {'▰' * min(count, 20)} {count}")
    right.append(block("paragraph", text("\n".join(lines))))
    this_solved, this_days = week(done, today, 0)
    last_solved, last_days = week(done, today, 7)
    has_last = any(d <= (today - timedelta(days=7)).isoformat() for d, _ in done)
    right += [block("divider"), block("heading_3", text("📊 Weekly report")),
              block("paragraph", text("Last 7 days: ", bold=True),
                    text(f"{this_solved} solved on {this_days} day(s)\n"),
                    text("7 days before: ", bold=True),
                    text(f"{last_solved} solved on {last_days} day(s)" if has_last else "no history yet")),
              block("paragraph", text(f"Health = 70% on schedule ({schedule}%) + 30% consistency "
                                      f"({consistency}%, {active} of {window} day(s))")),
              block("divider"), block("heading_3", text("🏅 Milestones")),
              milestone("Total revisions", len(done), [10, 25, 50, 100, 250, 500, 1000]),
              milestone("Best streak (days)", best_streak(d for d, _ in done), [3, 7, 14, 30, 60, 100]),
              milestone("Problems at 30+ day gap",
                        sum(p["stage"] >= 4 for p in problems.values()), [1, 5, 10, 25, 50, 100])]

    blocks = [block("heading_2", text(f"Revise on LeetCode: {today:%d %b %Y}")), status_line(cfg), cards,
              block("divider"), columns(left, right), block("divider")]
    for title, slugs in (("Rest of the queue", rest[:40]),
                         ("Also solved today", [s for s in done_today if s not in picked]),
                         ("New from NeetCode, due tomorrow", new[:40]),
                         ("Ahead of schedule (optional)", ahead)):
        if slugs:
            total = len(rest) if title == "Rest of the queue" else len(slugs)
            blocks.append(block("toggle", text(f"{title} ({total})", bold=True),
                                children=[task(s) for s in slugs]))
    return blocks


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
            sync(page, build(state, cfg))
        except urllib.error.HTTPError as error:
            raise SystemExit(f"Notion error {error.code}: {error.read().decode()[:600]}")
        print("Notion page updated")
