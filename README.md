# LeetCode revision planner

Solve new problems on NeetCode. Revise them on LeetCode. `TODAY.md` says which ones.

## Setup (once)

1. Go to https://neetcode.io/profile/github, connect GitHub, turn on auto-commit,
   set the status filter to **accepted only**, then run **Bulk Sync** for past solutions.
2. Create a new GitHub repo (for example `leetcode-revision`) and upload everything in this
   folder, keeping `.github/workflows/revise.yml` at that path. The folder is hidden on some
   computers; if it does not upload, use **Add file > Create new file** on GitHub, type that
   path as the name and paste the contents.
3. In that repo: **Settings > Secrets and variables > Actions > Variables**, add
   `NEETCODE_REPO` only if your sync repo is not `unfazed-07/neetcode-submissions`.
4. Only if the NeetCode repo is private: create a fine-grained token with read-only
   **Contents** access to that one repo and add it as the **secret** `NEETCODE_TOKEN`.
5. Keep your LeetCode recent submissions publicly visible.
6. **Actions** tab > *Update revision plan* > **Run workflow**. Then open `TODAY.md`.

## Daily use

1. Open `TODAY.md`.
2. Solve each problem on LeetCode **from a blank editor** and submit.

The list refreshes about every hour (GitHub can run late). Press **Run workflow** to refresh immediately.

## Rules

- New problems come from NeetCode, or from a first-time accepted solve on LeetCode. All revision
  happens on **LeetCode**.
- Only accepted LeetCode submissions count.
- First revision is due 1 day after the first solve. Each on-time solve moves the next one
  3, 7, 14, 30, then 60 days out (60 repeats).
- Solving early restarts the current gap without lengthening it.
- Solve 1, 5 or all of them. **Start here** holds `problems_per_day` suggestions; **Then continue in this order**
  lists the rest. Just work from the top: reviews that can still be done on time come first, then
  the overdue backlog. **Start here** keeps one spot for the backlog. One solve keeps the streak.
- **Ahead of schedule** offers the next few if you want more.
- Change the daily load or gaps in `config.json`.

## Limits

- LeetCode publicly shows only your latest 20 accepted submissions.
- It uses LeetCode's unofficial public endpoint, which can change or block requests.
  A failed run shows red in the Actions tab and leaves your progress untouched.
- After a Bulk Sync, old problems may all carry the sync date. They are released a few per day.
- A very new problem missing from `mapping.json` is listed at the bottom of `TODAY.md`.

## Show it in Notion (optional)

1. Create a new, empty Notion page used only for this. The script replaces the text,
   headings and checkboxes on it, so do not keep your own notes there.
2. Create an internal connection with an API token:
   https://developers.notion.com/guides/connections-and-tokens/internal-connections
3. On the page: **... menu > Connections**, add that connection.
4. In the GitHub repo add two **secrets**: `NOTION_TOKEN` (the token) and `NOTION_PAGE_ID`
   (the 32-character code at the end of the page link).
5. Run the workflow once.

Ticking a box in Notion does not count. Submit on LeetCode and the box ticks itself on the next run.

## Progress and retiring

- The **Problem progress** sub-page shows times revised and mastery (20% per on-time review).
- Easy problems stop repeating once mastered (5 on-time reviews). Medium and Hard keep
  returning every 60 days.

## Notion dashboard

The script replaces headings, text, checkboxes, callouts, dividers, toggles and columns on its page.
Do not keep your own notes there.

## Daily cap

No future day gets more than `problems_per_day` scheduled reviews; extras move to the next free
day. First reviews of new NeetCode solves are never moved.

## Revision health

| Factor | Weight | Measures |
|---|---|---|
| Backlog | 30% | Not yet due = 1, due today = 0.5. Overdue starts below 0.5 and hits 0 once a whole gap late. |
| Follow-through | 25% | Reviews due in the last 30 days that were done on the due day or the next. |
| Consistency | 20% | Daily share of `problems_per_day` solved, over the last 7 to 14 days. Days with nothing due are skipped. |
| New-problem pickup | 15% | New NeetCode solves revised by the next day. |
| Memory depth | 10% | Review stages reached out of those possible by now. |

Hard problems count 3x and Medium 2x as much as Easy in every factor except Consistency.
In Backlog and Follow-through, a 1st or 2nd review also counts 2x and a 3rd 1.5x as much as a
later one.
A factor with no data yet is left out and the others are scaled up. Green from 85, yellow from 60,
red below.
