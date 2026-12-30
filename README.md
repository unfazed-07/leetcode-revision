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

- First revision is due 1 day after the NeetCode solve, then 3, 7, 14, 30 and 60 days
  after each successful review (60 repeats).
- A review counts when LeetCode accepts it on or after the due date. Early solves are ignored.
- Missed problems stay due. The daily list never grows past `problems_per_day`.
- Change the daily load or gaps in `config.json`.

## Limits

- Without `LEETCODE_SESSION`, only your latest 20 accepted submissions are visible.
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

## Weak problems

- **From NeetCode:** 2 or more failed tries before the first accept (read from gaps in the
  submission numbers; this needs the sync filter set to accepted only).
- **From LeetCode:** failed tries during a review. A clean accept moves to a longer gap,
  1-2 fails repeat the same gap, 3 or more start over.
- Weak problems are picked first and listed under **Weak spots**.

### LeetCode failed tries (optional)

Failed submissions are private, so reading them needs your login cookie. In your browser on
leetcode.com: **F12 > Application > Cookies > LEETCODE_SESSION**, copy the value and add it as the
repo **secret** `LEETCODE_SESSION`. It gives full access to your LeetCode account, so never paste it
anywhere else. It expires from time to time; the plan then says so and you add a fresh one.
