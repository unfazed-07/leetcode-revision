# LeetCode Revision HQ

**Solve a problem once. Get reminded to solve it again just before you would forget it.**

New problems are solved on [NeetCode](https://neetcode.io). Revision happens on
[LeetCode](https://leetcode.com). Everything you need to see is on **one Notion page**: what to solve
now, how you are doing, and what is coming.

---

## Contents

**Using it**

1. [The idea in plain words](#1-the-idea-in-plain-words)
2. [The Notion dashboard](#2-the-notion-dashboard)
3. [The workflow](#3-the-workflow)
4. [The revision schedule](#4-the-revision-schedule)
5. [The revision meter](#5-the-revision-meter)

**Building it**

6. [How this is made](#6-how-this-is-made)
7. [Setup](#7-setup)
8. [Settings, limits and troubleshooting](#8-settings-limits-and-troubleshooting)

---

## 1. The idea in plain words

Memory fades. Revising something right before you forget it makes it last longer, so each time you
succeed, the next revision can wait longer. This is called **spaced repetition**.

```
solve ──1 day──▶ review ──3 days──▶ review ──7──▶ review ──14──▶ review ──30──▶ review ──60──▶ ...
```

Doing this by hand means remembering dozens of dates. This project does that bookkeeping.

## 2. The Notion dashboard

This is the home screen. You read it from top to bottom.

```
┌──────────────────────────────────────────────────────────────┐
│ Banner                                                       │
│ Date · last updated · Refresh now · Problem progress         │
├───────────────┬───────────────┬───────────────┬──────────────┤
│ Health        │ Streak        │ Solved today  │ Still due    │
├───────────────┴───────────────┼───────────────┴──────────────┤
│ Start here                    │ Week ahead                   │
│ Up next                       │ Weekly report                │
│                               │ Milestones                   │
├───────────────────────────────┴──────────────────────────────┤
│ ▸ Rest of the queue    ▸ Also solved today                   │
│ ▸ Newly solved         ▸ Ahead of schedule                   │
│ ▸ Health breakdown                                           │
└──────────────────────────────────────────────────────────────┘
```

| Area | What it tells you | What to do with it |
|---|---|---|
| Date and links | How fresh the page is | Press **Refresh now**, then **Run workflow**, to update at once |
| Revision health | 0 to 100: are you keeping up? | Green is good, red means you are behind |
| Streak | Days in a row with a revision | Do at least one a day |
| Solved today / Still due | Done today, and waiting | |
| **Start here** | The most important problems today | **Solve these first** |
| Up next | The queue, in order | Carry on down it if you have time |
| Week ahead | When you will be clear at 3, 5 or 8 a day, and which problems return each day | Choose your pace |
| Weekly report | Revisions and active days in the last 7 days | |
| Milestones | Next goal for total revisions and long-term memory | |
| Closed toggles | The rest of the list, extras, and the health factors | Open when curious |
| Problem progress (sub-page) | Every problem: times revised, mastery, next date | |

Each problem line links to LeetCode. Dots show difficulty: 🟢 Easy, 🟡 Medium, 🔴 Hard.
A box ticks itself once LeetCode shows an accepted solve. Ticking it by hand does nothing.

## 3. The workflow

```mermaid
flowchart LR
    A[Solve a new problem<br>on NeetCode] --> C[Planner updates]
    B[Open the Notion page] --> D[Solve Start here<br>on LeetCode]
    D --> C
    C --> E[Notion page redrawn:<br>boxes ticked, dates moved]
    E --> B
```

1. **Learn.** Solve new problems on NeetCode as usual. They reach the planner on their own, and
   their first revision is due the next day. A problem you solve for the first time directly on
   LeetCode is added the same way.
2. **Open the Notion page.** **Start here** is today's work.
3. **Revise.** Click a problem, solve it on LeetCode from a blank editor, and submit.
4. **Refresh.** Press **Refresh now** or wait for the automatic update.
5. **See the result.** The problem ticks itself, gets a later date, and your health and streak update.

## 4. The revision schedule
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

- **When a solve counts:** on or after the due date, or up to a quarter of the gap early (for
  example 3 days early on a 14-day gap). Never on the day you first solved the problem.
- **Earlier than that:** practice. It is logged and changes nothing.
- **Very late** (later than the gap, and more than 7 days): it counts, but the gap repeats.
- **Due dates never move to hide a backlog.** What you do not reach stays due and shows as late.
- **Easy problems** retire after stage 5. **Medium and Hard** keep returning every 60 days.
- **First-time LeetCode solve:** added as a new problem, subject to load control.

### Load control

`problems_per_day` (now 5) is the daily budget: **Start here** is the whole job. The planner reads
your pace of new problems over the last 14 days:

| Load | About | Easy gaps (days) | Medium and Hard gaps (days) |
|---|---|---|---|
| Normal | up to 1 new a day | 1, 3, 7, 14, 30, then retired | 1, 3, 7, 14, 30, 60 |
| Busy | up to 2.5 | 1, 7, 30, then retired | 1, 4, 12, 30, 60 |
| Heavy | more | 2, 21, then retired | 2, 7, 21, 60 |

(The thresholds are for a budget of 5.) Problems the budget cannot carry are **parked**: never due,
never overdue. They are let in harder first, thinner topic first, then newest, and none are let in
while ten or more are due. Solving a parked problem on LeetCode brings it into the rotation.
A change of load sets later gaps only; dates already given stay.

### Queue order

Due problems are split into three groups, and the queue takes one from each in turn:

1. **New:** solved in the last two days, not yet reviewed. Harder first.
2. **Memory:** reviewed before. Closest to on time first (`days late ÷ gap`), as these are the
   easiest to save.
3. **Waiting:** never reviewed and getting old. Longest waiting first.

An empty group gives up its turn. Two problems of one topic are then kept apart where possible,
and topics are not shown next to problems, so you have to work out the method yourself.

**Start here** is the first `problems_per_day` of the queue. It is picked once a day.

No order can make up for too few reviews. Each problem needs five to reach the long gaps, so the
dashboard compares your pace of new problems with your pace of revision.

## 5. The revision meter
One number from 0 to 100 that answers: **am I keeping up?**
🟩 Green from 85, 🟨 yellow from 65, 🟧 orange from 40, 🟥 red below 40.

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

---

## 6. How this is made

Two small Python programs, a free GitHub automation, and the Notion page. No server, no database
and no installed libraries.

![How the planner, its data and the Notion dashboard connect](docs/architecture.png)

The diagram has three coloured groups. **Automation** (blue) does the thinking, **Planning data**
(orange) is what it reads and writes, and **Notion dashboard** (green) is what you see.

### Each box

| Box | In plain words | Technically |
|---|---|---|
| GitHub Actions | The alarm clock that starts everything | `.github/workflows/revise.yml` |
| Revision planner | The brain: decides what is due and in what order | `revise.py` |
| NeetCode and LeetCode | Where your solved problems come from | NeetCode's GitHub sync repo, and first-time LeetCode solves |
| LeetCode submissions API | Proof that you really revised | Public GraphQL endpoint |
| Planner configuration | Your preferences | `config.json` |
| Problem mapping and saved state | A name translator, and the memory | `mapping.json` and `progress.json` |
| TODAY.md plan | A backup text copy of the list. You never need to open it | Written by the planner on each run |
| Notion dashboard renderer | The designer that draws the page | `notion.py` |
| Notion API | The door through which the page is edited | `api.notion.com` |
| Notion page | Your dashboard | The page in section 2, plus its sub-page |

### Each arrow

| Arrow | From → to | What happens |
|---|---|---|
| runs planner | GitHub Actions → planner | Starts `revise.py` on a timer, a button press, or a code change |
| reads solved problems | planner → NeetCode and LeetCode | Finds new problems and the day each was first solved |
| fetches submissions | planner → LeetCode API | Gets your latest 20 accepted solves |
| reads settings | planner → configuration | Username, problems per day, review gaps, time zone |
| reads and updates tracking | planner → mapping and state | Looks up names, then saves stages and due dates |
| writes daily plan | planner → TODAY.md | Saves the backup copy |
| reads planner state and due order | renderer → planner | Uses the planner's saved data, queue order and health score |
| updates page | renderer → Notion API | Sends the new blocks |
| replaces dashboard content | renderer → Notion page | Swaps the old dashboard for the new one |

The diagram leaves out two details: the planner asks LeetCode for a problem's name and difficulty
when `mapping.json` lacks them, and the renderer also draws the **Problem progress** sub-page.

### One update, step by step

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
    P->>P: add new problems, move dates, order the queue
    P->>A: save progress.json and data/
    A->>R: run renderer
    R->>D: add new dashboard, then remove the old one
```

### Automation

| Trigger | When it runs |
|---|---|
| Timer (`cron: "23 * * * *"`) | Meant to be hourly. GitHub often delays or skips timed runs |
| **Run workflow** button | Immediately, when you press it |
| Push | When `config.json`, `revise.py` or `notion.py` changes |

Each run checks out this repo and the NeetCode repo, runs `revise.py`, commits the saved state as
`revision-bot`, then runs `notion.py`. Only one run happens at a time.

| Name | Type | Purpose |
|---|---|---|
| `NOTION_TOKEN` | secret | Lets the script edit your Notion page |
| `NOTION_PAGE_ID` | secret | Which page to edit |
| `NEETCODE_REPO` | variable, optional | Your sync repo, if it has a different name |
| `NEETCODE_TOKEN` | secret, optional | Read access if the sync repo is private |

Secrets are stored by GitHub and are never written in the code.

### APIs and data sources

**NeetCode** is not called through an API. Its GitHub sync creates files such as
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

### Files

| File | What it is | Edit it? |
|---|---|---|
| `revise.py` | Schedule, queue order, revision meter | Only to change the rules |
| `notion.py` | Dashboard layout | Only to change the look |
| `config.json` | Your settings | Yes |
| `mapping.json` | NeetCode to LeetCode names | Rarely |
| `progress.json` | Saved memory of all problems and reviews | No |
| `data/` | Every submission seen, every schedule change, one summary per day | No |
| `TODAY.md` | Backup text copy of the list | No, it is overwritten |
| `.github/workflows/revise.yml` | Automation | Rarely |
| `banner.png`, `docs/` | Images | |

## 7. Setup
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

## 8. Settings, limits and troubleshooting
| Setting in `config.json` | Meaning |
|---|---|
| `leetcode_username` | Whose submissions to read |
| `problems_per_day` | Size of **Start here**, and daily target |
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
| A new NeetCode problem is missing | Solve it once on LeetCode and it is added from there |

## Credits

`mapping.json` is built from data in [neetbridge](https://github.com/Dogtags27/neetbridge) and
[neetcode-gh/leetcode](https://github.com/neetcode-gh/leetcode), both MIT licensed. See `NOTICE`.
