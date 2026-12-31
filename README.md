# LeetCode Revision HQ

**Solve a problem once. Get reminded to solve it again just before you would forget it.**

New problems are solved on [NeetCode](https://neetcode.io). Revision happens on
[LeetCode](https://leetcode.com). This project watches both, works out what to revise each day, and
shows it on a Notion dashboard. You never tick anything by hand.

---

## Contents

1. [The idea in plain words](#1-the-idea-in-plain-words)
2. [Your daily routine](#2-your-daily-routine)
3. [How the pieces connect](#3-how-the-pieces-connect)
4. [What happens in one update](#4-what-happens-in-one-update)
5. [Automation](#5-automation)
6. [APIs and data sources](#6-apis-and-data-sources)
7. [The revision schedule](#7-the-revision-schedule)
8. [The revision meter](#8-the-revision-meter)
9. [Everything else on the dashboard](#9-everything-else-on-the-dashboard)
10. [Files](#10-files)
11. [Setup](#11-setup)
12. [Settings, limits and troubleshooting](#12-settings-limits-and-troubleshooting)

---

## 1. The idea in plain words

Memory fades. Revising something right before you forget it makes it last longer, so each time you
succeed, the next revision can wait longer. This is called **spaced repetition**.

```
solve ──1 day──▶ review ──3 days──▶ review ──7──▶ review ──14──▶ review ──30──▶ review ──60──▶ ...
```

Doing this by hand means remembering dozens of dates. This project does that bookkeeping.

## 2. Your daily routine

1. Open the Notion dashboard.
2. Solve the problems under **Start here**, then carry on down **Up next**.
3. Solve each one on LeetCode from a blank editor and submit. Only accepted submissions count.
4. Press **Refresh now** (or wait for the automatic update). Finished problems tick themselves.

Solved something new on NeetCode, or for the first time on LeetCode? It is picked up automatically.

## 3. How the pieces connect

![How the planner, its data and the Notion dashboard connect](docs/architecture.png)

Read it from the middle outwards. **GitHub Actions** is the alarm clock. It runs the **revision
planner**, which is the brain. The **dashboard renderer** then draws the result in Notion.

| Box in the diagram | In plain words | Technically |
|---|---|---|
| GitHub Actions | The alarm clock that starts everything | `.github/workflows/revise.yml` |
| Revision planner | The brain: decides what is due | `revise.py` |
| NeetCode and LeetCode | What you have solved | NeetCode: a GitHub repo it syncs to. LeetCode: first-time solves |
| LeetCode submissions API | Proof that you revised | Public GraphQL endpoint |
| Planner configuration | Your preferences | `config.json` |
| Problem mapping and saved state | Name translator and memory | `mapping.json`, `progress.json` |
| TODAY.md plan | A plain-text copy of today's list | Written on every run |
| Notion dashboard renderer | The designer | `notion.py` |
| Notion API and page | What you look at | Dashboard page plus a **Problem progress** sub-page |

The diagram leaves out two details: the planner also asks LeetCode for a problem's name and
difficulty when `mapping.json` lacks them, and the renderer also draws the progress sub-page.

## 4. What happens in one update

```mermaid
sequenceDiagram
    participant A as GitHub Actions
    participant N as NeetCode sync repo
    participant P as revise.py
    participant L as LeetCode
    participant R as notion.py
    participant D as Notion
    A->>N: download with full history
    A->>P: run planner
    P->>N: which problems, first solved when?
    P->>L: latest 20 accepted submissions
    P->>P: add new problems, advance reviews, order the queue
    P->>A: save progress.json and TODAY.md
    A->>R: run renderer
    R->>D: add new dashboard, then remove the old one
```

1. **Collect new problems.** NeetCode commits each solution to GitHub. The date of the first commit
   for a problem is the day you solved it.
2. **Translate names.** `mapping.json` turns a NeetCode name into the LeetCode problem.
3. **Read revisions.** The latest accepted LeetCode submissions are fetched. Ones already processed
   are skipped using their timestamps.
4. **Reschedule.** Each revision moves that problem's next date (section 7).
5. **Plan today.** Due problems are put in order and **Start here** is picked.
6. **Remember.** Everything is saved in `progress.json`, so older submissions are never lost.
7. **Draw.** Notion is rewritten. The new content is added before the old is removed, so a failed
   request does not leave the page empty.

## 5. Automation

| Trigger | When it runs |
|---|---|
| Timer (`cron: "23 * * * *"`) | Meant to be hourly. GitHub often delays or skips timed runs |
| **Run workflow** button | Immediately, when you press it |
| Push | When `config.json` or `revise.py` changes |

Each run: checks out this repo and the NeetCode repo, runs `revise.py`, commits `progress.json` and
`TODAY.md` as `revision-bot`, then runs `notion.py`. Only one run happens at a time
(`concurrency: revise`).

| Name | Type | Purpose |
|---|---|---|
| `NOTION_TOKEN` | secret | Lets the script edit your Notion page |
| `NOTION_PAGE_ID` | secret | Which page to edit |
| `NEETCODE_REPO` | variable, optional | Your sync repo, if it has a different name |
| `NEETCODE_TOKEN` | secret, optional | Read access if the sync repo is private |

Secrets are stored by GitHub and are never written in the code.

## 6. APIs and data sources

**NeetCode** has no API here. Its GitHub sync creates files such as
`Data Structures & Algorithms/two-integer-sum/submission-0.py`, and `git log` gives the dates.

**LeetCode** (`https://leetcode.com/graphql`, public and unofficial, no password):

| Query | Returns | Used for |
|---|---|---|
| `recentAcSubmissionList` | Latest 20 accepted: name and time | Detecting revisions and first-time solves |
| `question` | Number, title, difficulty, topics | Problems missing from `mapping.json` |

**Notion** (`https://api.notion.com/v1`, version `2022-06-28`):

| Call | Used for |
|---|---|
| `GET /blocks/{id}/children` | Find the old content and the sub-page |
| `PATCH /blocks/{id}/children` | Add the new dashboard |
| `DELETE /blocks/{id}` | Remove the old blocks |
| `POST /pages` | Create **Problem progress** the first time |
| `PATCH /pages/{id}` | Set the banner |

Calls are paced to about three per second.

## 7. The revision schedule

### Stages

Each problem has a **stage** (successful reviews so far) and a **due date**.

| Stage reached | Next review after |
|---|---|
| 0 (just solved) | 1 day |
| 1 | 3 days |
| 2 | 7 days |
| 3 | 14 days |
| 4 | 30 days |
| 5 and up | 60 days |

Example, solving on time every time: solved 1 Jan, then reviews on 2 Jan, 5 Jan, 12 Jan, 26 Jan,
25 Feb and 26 Apr.

### Rules

- **On or after the due date:** the stage goes up and the gap grows.
- **Early:** the stage stays. The current gap restarts if that gives a later date.
- **Easy problems** retire after stage 5. **Medium and Hard** keep returning every 60 days.
- **First-time LeetCode solve:** added as a new problem, due the next day. That solve is not counted
  as a revision.

### Daily cap

No future day holds more than `problems_per_day` scheduled reviews. Extras move to the next day,
starting with those on the longest gaps. First reviews of new solves never move, so a day with many
new solves can exceed the cap.

### Queue order

1. **New solves from yesterday** (last day to count as picked up on time).
2. **Other reviews still on time** (due today or yesterday): last chance first, then harder ones.
3. **Overdue backlog**, by `days late ÷ current gap`. Three days late on a 3-day gap is more urgent
   than three days late on a 30-day gap.

**Start here** takes the first `problems_per_day`, and always keeps one place for the backlog so it
keeps shrinking. It is picked once a day, so finishing it does not pull in more.

## 8. The revision meter

One number from 0 to 100 that answers: **am I keeping up?**
Green from 85, yellow from 60, red below.

### The five factors

| Factor | Weight | Plain question | Calculation |
|---|---|---|---|
| Backlog | 30% | How far behind am I now? | Not due = 1. Due today = 0.5. Overdue = `0.5 × (1 − days late ÷ gap)`, never below 0 |
| Follow-through | 25% | Do I do reviews when they fall due? | Reviews due in the last 30 days: 1 if done on the due day or next day, else 0 |
| Consistency | 20% | Do I show up? | Each day: `solved ÷ target` (max 1), over 7 to 14 days. Target = `problems_per_day`, or fewer if less was due. Days with nothing due are skipped |
| New-problem pickup | 15% | Do new solves get reviewed quickly? | New solves of the last 14 days: 1 if revised by the next day. Counted as 0 after two days without one |
| Memory depth | 10% | Have problems progressed as far as they could? | `stage ÷ possible stage` (max 1). Possible stages are reached after 1, 4, 11, 25 and 55 days |

```
score = Σ(weight × factor) ÷ Σ(weights of factors that have data)
```

A factor with no data yet is left out, so a new user is not punished for it. History before the
meter started is not judged by Follow-through, pickup or depth.

### Not all problems count equally

| By difficulty | Multiplier |
|---|---|
| Easy | 1 |
| Medium (or unknown) | 2 |
| Hard | 3 |

| By review number | Multiplier |
|---|---|
| 1st or 2nd review | 2 |
| 3rd review | 1.5 |
| 4th and later | 1 |

Difficulty applies to every factor except Consistency. Review number applies to Backlog and
Follow-through, on top of difficulty. So a Hard problem awaiting its 1st review weighs 3 × 2 = 6,
while an Easy one awaiting its 5th weighs 1.

### Worked example

A Medium problem on a 7-day gap that is 2 days late scores `0.5 × (1 − 2/7) = 0.36` in Backlog.

Early on, suppose only two factors have data: Backlog 71% and Consistency 14%.

```
score = (30 × 71 + 20 × 14) ÷ (30 + 20) = 48%
```

## 9. Everything else on the dashboard

| Section | Meaning |
|---|---|
| Streak | Days in a row with at least one revision. Today not yet done does not break it |
| Solved today / Still due | Done today, and waiting now |
| Start here / Up next / Rest of the queue | The ordered list from section 7 |
| Week ahead: when will you be clear | A simulation of following the list at 3, 5 or 8 a day with no new solves |
| Week ahead: coming back | Which problems return on each of the next 7 days |
| Weekly report | Revisions and active days in the last 7 days, compared with the week before |
| Milestones | Total revisions, and problems that reached stage 4 (now waiting 30+ days) |
| Health breakdown | The five factors, in a closed toggle at the bottom |
| Problem progress (sub-page) | Every problem: times revised, mastery (20% per stage, 100% at stage 5), next date |

Dots show difficulty: 🟢 Easy, 🟡 Medium, 🔴 Hard.

## 10. Files

| File | What it is | Edit it? |
|---|---|---|
| `revise.py` | Schedule, queue order, revision meter | Only to change the rules |
| `notion.py` | Dashboard layout | Only to change the look |
| `config.json` | Your settings | Yes |
| `mapping.json` | NeetCode to LeetCode names | Rarely |
| `progress.json` | Saved memory of all problems and reviews | No |
| `TODAY.md` | Today's list as text | No, it is overwritten |
| `.github/workflows/revise.yml` | Automation | Rarely |
| `banner.png`, `docs/` | Images | |

Only the Python standard library is used, so there is nothing to install.

## 11. Setup

1. On [NeetCode's GitHub page](https://neetcode.io/profile/github), connect GitHub, turn on
   auto-commit with **accepted only**, then run **Bulk Sync**.
2. Copy this project into your own repo. Set your LeetCode username in `config.json`, and delete
   `progress.json` so you start fresh.
3. Keep your LeetCode recent submissions publicly visible.
4. If your sync repo has a different name, add the `NEETCODE_REPO` variable
   (**Settings > Secrets and variables > Actions**). If it is private, also add `NEETCODE_TOKEN`
   with read-only **Contents** access to that repo.
5. Create an empty Notion page used only for this, and an
   [internal connection](https://developers.notion.com/guides/connections-and-tokens/internal-connections).
   Add the connection to the page (**... > Connections**).
6. Add the secrets `NOTION_TOKEN` and `NOTION_PAGE_ID` (the 32-character code at the end of the
   page link).
7. **Actions > Update revision plan > Run workflow**.

## 12. Settings, limits and troubleshooting

| Setting in `config.json` | Meaning |
|---|---|
| `leetcode_username` | Whose submissions to read |
| `problems_per_day` | Size of **Start here**, daily target and daily cap |
| `intervals_days` | The review gaps |
| `timezone_offset_minutes` | 330 is India time |
| `skip_premium` | Leave out LeetCode Premium problems from NeetCode |

**Limits**

- LeetCode shows only the latest 20 accepted submissions, resubmissions included. Refresh after a
  big session.
- The LeetCode endpoint is unofficial and can change or block requests.
- After a Bulk Sync, old problems can all carry the same date.
- Do not keep your own notes on the Notion pages: the script replaces their content.
- The banner is loaded from this repo, so it stops showing if the repo becomes private.

| Problem | What to do |
|---|---|
| A solved problem is not ticked | Check it was accepted, then press **Run workflow** |
| Page not updating | Look for a red run in the **Actions** tab and open it |
| Notion error 401 or 404 | Check the two secrets, and that the connection is added to the page |
| A new problem is missing | Look under "Not matched to LeetCode" in `TODAY.md` |

## Credits

`mapping.json` is built from data in [neetbridge](https://github.com/Dogtags27/neetbridge) and
[neetcode-gh/leetcode](https://github.com/neetcode-gh/leetcode), both MIT licensed. See `NOTICE`.
