"""Mirror today's plan to a dedicated Notion page. Does nothing until both settings exist."""
import json, os, re, time, urllib.request
from pathlib import Path

OURS = {"heading_2", "to_do", "paragraph"}  # the only block types this script replaces


def call(method, path, body=None):
    req = urllib.request.Request(
        "https://api.notion.com/v1/" + path,
        json.dumps(body).encode() if body is not None else None,
        {"Authorization": "Bearer " + "".join(os.environ["NOTION_TOKEN"].split()),
         "Notion-Version": "2022-06-28", "Content-Type": "application/json"}, method=method)
    time.sleep(0.35)
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.load(res)


def text(value, url=None):
    item = {"type": "text", "text": {"content": value}}
    if url:
        item["text"]["link"] = {"url": url}
    return [item]


def block(kind, rich, **extra):
    return {"object": "block", "type": kind, kind: {"rich_text": rich, **extra}}


def to_blocks(markdown):
    blocks = []
    for line in markdown.splitlines():
        task = re.match(r"- \[( |x)\] \[(.+?)\]\((\S+?)\)(.*)", line)
        if task:
            done, title, url, rest = task.groups()
            blocks.append(block("to_do", text(title, url) + (text(rest) if rest else []), checked=done == "x"))
        elif line.startswith("# "):
            blocks.append(block("heading_2", text(line[2:])))
        elif line.startswith("## Coming up"):
            break  # the forecast table stays in TODAY.md
        elif line.startswith("## "):
            blocks.append(block("heading_2", text(line[3:])))
        elif line.strip():
            blocks.append(block("paragraph", text(line)))
    return blocks


def sync(page, markdown, request=call):
    old, cursor = [], ""
    while True:
        res = request("GET", f"blocks/{page}/children?page_size=100{cursor}")
        old += [b["id"] for b in res["results"] if b["type"] in OURS]
        if not res.get("has_more"):
            break
        cursor = "&start_cursor=" + res["next_cursor"]
    for block_id in old:
        request("DELETE", "blocks/" + block_id)
    new = to_blocks(markdown)
    for i in range(0, len(new), 100):  # Notion accepts 100 blocks per request
        request("PATCH", f"blocks/{page}/children", {"children": new[i:i + 100]})


if __name__ == "__main__":
    page = os.environ.get("NOTION_PAGE_ID", "").strip()
    if not (page and os.environ.get("NOTION_TOKEN")):
        print("Notion not configured, skipping")
    else:
        sync(page, (Path(__file__).parent / "TODAY.md").read_text())
        print("Notion page updated")
