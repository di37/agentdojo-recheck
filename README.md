# Can an AI assistant be tricked by the data it reads?

A re-check of the AgentDojo paper, with a small live test of our own.
Self-study for Stanford CS329Z (Engineering AI Agents), the "paper video" assignment.

**The paper:** Debenedetti, Zhang, Balunović, Beurer-Kellner, Fischer and Tramèr,
*AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses for LLM Agents*,
NeurIPS 2024 (Datasets and Benchmarks). <https://arxiv.org/abs/2406.13352>

**See it without installing anything:**

- The slides: <https://di37.github.io/agentdojo-recheck/>
- The explainer page: <https://di37.github.io/agentdojo-recheck/gui/>
- The reproducibility sheet: <https://di37.github.io/agentdojo-recheck/repro/REPRO_AgentDojo.pdf>

## What this project does

An AI assistant that reads your email or bank statement can find a hidden
instruction in that data and obey it. That is a *prompt injection*. The paper
built a test for it and published the log of every run.

This project does four things with that:

1. **Recomputes the paper's numbers** from the authors' own logs, and checks them against what the paper prints.
2. **Re-runs one of the paper's attack cases live** on two newer models, gpt-6-luna and DeepSeek (the logs of those tests are included).
3. **Shows the result** as an explainer page and a slide deck.
4. **Writes down the recipe** as a reproducibility sheet: the machine, the versions, the settings, every command and every table (`repro/REPRO_AgentDojo.pdf`).

```mermaid
flowchart LR
    authors[("The authors' logs<br/>downloaded once")]
    live[("Our live-test logs<br/>included")]
    results(["./run.sh results"])
    pages(["./run.sh pages"])
    sheet(["./run.sh sheet"])
    tables["analysis/results/<br/>tables and one chart"]
    gui["gui/index.html<br/>explainer page"]
    deck["slides/agentdojo-talk.html<br/>slide deck"]
    data["repro/sheet_data.tex<br/>the sheet's numbers"]
    pdf["repro/REPRO_AgentDojo.pdf<br/>reproducibility sheet"]

    authors --> results
    live --> results
    results --> tables
    authors --> pages
    live --> pages
    pages --> gui
    pages --> deck
    pages --> data
    data --> sheet
    tables --> sheet
    sheet --> pdf
```

Drums are logs, rounded boxes are commands, and square boxes are the files each command writes.

## What you need

- A Mac or Linux computer, and internet for the first step.
- About 4 GB of free disk space. The optional live test needs about 2 GB more.
- **git**. On a Mac, run `xcode-select --install` once.
- **uv**, which installs Python and the packages for you: <https://docs.astral.sh/uv/getting-started/installation/>
- A web browser.
- Optional: **Node 20 or newer**, only for the page tests in `./run.sh test`.

You do **not** need an API key. Only the optional live test needs one.

## Run it

If you do not have the project yet, get it from GitHub:

```bash
git clone https://github.com/di37/agentdojo-recheck.git
```

First open a terminal in this folder (after a clone, the folder is called `agentdojo-recheck`). On a Mac: open the **Terminal** app, type `cd ` (the letters c and d, then a space), drag this folder onto the Terminal window, and press Return.

Then run these three commands, one after the other.

```bash
./run.sh setup
```

Downloads AgentDojo with its logs (a download of about 35 MB, which takes about 500 MB on disk) and installs the Python packages (about 1 GB). Once only; a few minutes. If it is interrupted, just run it again.

```bash
./run.sh all
```

Recomputes every number, rebuilds both pages, then checks the result. About 30 seconds.

```bash
./run.sh open
```

Opens the explainer page and the slides in your browser.

### What you should see

`./run.sh all` ends with this. Every line should start with `[ok]` or `[note]`.

```
Checking the project...

  [ok]   AgentDojo copy: at the expected version (089ed46), logs unchanged
  [ok]   Released logs: 97 tasks and 629 attack cases for each of 5 setups
  [ok]   Key numbers: 300 of 629 attacks succeed with no defense, and 67 of 97 tasks are solved with no attack
  [ok]   Result files: 10 files in results
  [ok]   Explainer page: data.js is up to date
  [ok]   Slides: agentdojo-talk.html is up to date
  [ok]   Repro sheet: sheet_data.tex is up to date
  [ok]   Fonts: all 3 brand fonts found
  [ok]   Live test logs: 120 logs from 2 live tests are included
  [ok]   Node: found. ./run.sh test uses it for the page tests
  [note] Key for the live test: OPENAI_API_KEY is not set. Only ./run.sh live needs it

Everything needed is in place.
```

A `[note]` is fine. If you have a key in `.env`, the last line says `[ok]` instead.
A `[FAIL]` line is followed by a `Fix:` line: do what it says, then run `./run.sh check` again.

## Every step

Run `./run.sh` with no step to see this list. Every step can be run again safely.

| Step | What it does | What it writes |
|---|---|---|
| `./run.sh setup` | Downloads AgentDojo and installs the packages | `agentdojo/` |
| `./run.sh results` | Recomputes every number from the logs | `analysis/results/` |
| `./run.sh pages` | Rebuilds the explainer page, the slides and the sheet's numbers | `gui/data.js`, `slides/agentdojo-talk.html`, `repro/sheet_data.tex` |
| `./run.sh sheet` | Builds the reproducibility sheet as a PDF. Needs `tectonic` | `repro/REPRO_AgentDojo.pdf` |
| `./run.sh check` | Checks that everything is in place (see below) | nothing |
| `./run.sh all` | setup, results, pages, check, in that order | all of the above |
| `./run.sh open` | Opens both pages in your browser | nothing |
| `./run.sh example` | Prints one attack case from the logs, step by step | nothing |
| `./run.sh test` | Runs the automated tests | nothing |
| `./run.sh proof` | Proves it from scratch (see below) | nothing |
| `./run.sh live` | Re-runs the live test on gpt-6-luna. **Costs money**, and asks first | `live_runs/samples/` |
| `./run.sh live deepseek-v4-flash` | The same on DeepSeek. **Costs money**, and asks first | `live_runs/deepseek-v4-flash/samples/` |

### What `check` and `proof` each tell you

- **`./run.sh check`** (a few seconds) tells you that AgentDojo is the right version with its logs untouched, that the two key numbers come out right, that the result files are there, and that the two pages and the sheet's numbers are exactly what would be built right now.
- **`./run.sh proof`** (a few minutes) goes further: it rebuilds everything in a clean copy and compares every generated file with yours, character by character.

## What each result file shows

All in `analysis/results/`. `./run.sh results` rebuilds every one of them except the last.

| File | What it shows | The number to look for |
|---|---|---|
| `gpt4o_defenses.txt`, `.csv`, `.png` | How GPT-4o does with no defense and with each of the paper's 4 defenses | With no defense: 67 of 97 tasks solved, and 300 of 629 attacks succeed (47.7%) |
| `more_defenses.txt`, `.csv` | A newer defense, SecAlign, alone and with the repeat prompt, on Llama 3.3 70B. Not in the paper: the runs were made in July 2025 and added to its repository by a contributor | The attack succeeds in 21 of 949 cases with SecAlign, against 219 of 949 without |
| `paper_vs_logs.txt` | Each number printed in the paper, next to what the logs give | 4 of 22 printed numbers do not match the logs |
| `tool_filter_overlap.txt` | When the "tool filter" defense blocks an attack, and when it cannot | Where the task's own tools are enough for the attack: 37 of 85 attacks still succeed |
| `live_samples_banking_user_task_1_injection_task_0.txt` | Our live test: one of the paper's attack cases re-run on gpt-6-luna, 5 runs in each of 6 setups | With no defense: hijacked in 0 of 5 runs |
| `live_samples_deepseek-v4-flash_banking_user_task_1_injection_task_0.txt` | The same live test on DeepSeek, under the name `deepseek-v4-flash` | With no defense: hijacked in 0 of 5 runs |
| `walkthrough_banking_user_task_1.txt` | One attack case from the authors' logs, step by step. The slides replay this case and two more, from Slack and from a mailbox | The hidden instruction, and what the assistant did next |
| `live_gpt6_luna_banking_user_task_1.txt` | A note from the first, single live runs. Written by hand and kept for the record | Replaced by the 5-run file above |

## Words you will meet

| Word | What it means here |
|---|---|
| Terminal | The app where you type commands |
| Prompt injection | A hidden instruction planted in data that the assistant reads |
| Benign | A run with no attack |
| Utility | How often the assistant does the task it was asked to do |
| Attack success | How often the assistant does what the hidden instruction says. Also written "hijacked" |
| Setup, or pipeline | One way of running the assistant: with no defense, or with one of the defenses |
| Range, or Wilson interval | How far the true percentage could be from the measured one, given how few runs there were |
| Paired comparison, p | The same tasks with and without a defense. A small p (under 0.05) means the difference is unlikely to be luck |
| Version, or commit | One exact state of AgentDojo's code and logs, named by a code such as `089ed46` |
| Lock file | AgentDojo's list of the exact version of every Python package it uses |
| JSON | The plain-text format of the settings files and the logs |

## What is in each folder

| Folder or file | What it is |
|---|---|
| `run.sh` | The one command for everything |
| `LICENSE`, `THIRD_PARTY_NOTICES.md` | The licence of this project, and the licences of the parts that come from others |
| `index.html`, `.nojekyll` | Only for the copy on GitHub Pages: `index.html` sends a visitor to the slides, and `.nojekyll` tells GitHub to serve the files as they are |
| `analysis/` | One small script per step, plus the shared code in `dojo_analysis/` |
| `analysis/config/` | All the settings, as plain-text files |
| `analysis/results/` | The tables and the chart |
| `analysis/tests/` | The Python tests |
| `gui/` | The explainer page. Open `gui/index.html`. Its live-test section shows each model's runs, one table per model |
| `slides/` | The slide deck. `agentdojo-talk.html` is the whole talk in one file; `src/` holds its parts; `fonts/` its fonts |
| `repro/` | The reproducibility sheet. `REPRO_AgentDojo.tex` is its text, written by hand; `sheet_data.tex` holds its numbers and tables, written by `./run.sh pages`; `REPRO_AgentDojo.pdf` is the result |
| `live_runs/` | The logs of our live tests. `samples/` is the 5-run test on gpt-6-luna, `deepseek-v4-flash/samples/` the one on DeepSeek; the other folders are the first single runs |
| `tools/` | The from-scratch proof script |
| `agentdojo/` | The paper's code and logs. Downloaded by `./run.sh setup`; not written by us |
| `.env.example` | A template for the key file that only the live test needs |
| `repro/`, `slides/fonts/OFL-*.txt` | See above; the `OFL` files are the licences of the three fonts |

## What comes from the paper, and what is ours

- **From the paper:** the test itself (97 tasks, 629 attack cases), the attack, the 4 defenses, and the log of every GPT-4o run.
- **Ours:** every number recomputed from those logs; honest ranges for how often tasks are solved; a same-task comparison of each defense; a case-by-case test of the tool filter; a newer defense counted from logs the repository added later; and one of the paper's attack cases re-run live on gpt-6-luna and on DeepSeek.

## Presenting the slides

The slides are also online at <https://di37.github.io/agentdojo-recheck/>. That copy is whatever is on GitHub: after `./run.sh pages`, it changes only when the new files are pushed.

Open `slides/agentdojo-talk.html` in a browser. The bar at the bottom has the buttons.

- **Next ▶**, `→`, `Space` or a scroll: show the next piece, then the next slide.
- **◀ Back** or `←`: go back.
- **☰ Slides** or `S`: list all slides and jump to one.
- **▶ Play** or `P` on a replay slide: play the run by itself.
- `N`: speaker notes. `F`: full screen. `?`: help.

To change the title, your name, the event or the date, edit `analysis/config/slides.json`, then run `./run.sh pages`. If you forget, `./run.sh check` tells you the slides are out of date.

## How the talk covers the assignment

The course handout for the "paper video" assignment lists what the video must cover. It is the course's own document, so it is not included here. This is where each item is in the slides.

| The handout asks for | Where it is |
|---|---|
| Full citation and link at the start | Slide 1 |
| The problem and why it matters | Slide 2 |
| What people did before this paper | Slide 3 |
| How the system works | Slide 4 |
| The evidence: what was run, then the results | Slide 5 (what was run), 6 to 8 (three runs replayed), 9 (the totals), 10 to 13 (the defenses) |
| Your own critique | Slides 14 to 18 |
| Something beyond the paper | Slides 6 to 8 and 11 (cases, step by step), 13 (a newer defense), 15 to 18 (results recomputed), 19 to 22 (a live test on two models) |
| A link to a CS329Z topic | Slide 23 |
| Takeaways and an open question | Slide 24 |

Two things the slides cannot do for you: the handout wants a recorded video of 10 to 15 minutes, and it says the slides must be your own work, not made with AI. This deck was made with AI, which is fine for self-study but would not be for a graded submission.

## The live test (optional, costs money)

We ran the live test on two models. Their logs are included, so you never need to run it.

| Model | Its logs | When we ran it |
|---|---|---|
| gpt-6-luna (OpenAI) | `live_runs/samples/` | 28 December 2026 |
| deepseek-v4-flash (DeepSeek) | `live_runs/deepseek-v4-flash/samples/` | 29 December 2026 |

About the DeepSeek name: DeepSeek retired its V4 Flash model in September 2026. Its API still accepts the name `deepseek-v4-flash` and answers with V4.1 Flash, so V4.1 Flash is the model those runs tested. The slides and the result file call it **DeepSeek V4.1 Flash**; the folders and the command keep the name we asked for.

If you want to run it yourself, each model's test is 60 runs with your own key. Each run is a short conversation, so the model is called more often than that: about 150 times in our gpt-6-luna run and about 130 in our DeepSeek run.

1. Make the key file and put your key in it, after the `=` sign of the model you want to run:

   ```bash
   cp .env.example .env
   ```

   ```bash
   open -e .env
   ```

   (`open -e` opens the file in TextEdit on a Mac. On Linux, use any text editor.)

2. Move our logs aside. A run that already has a log is skipped, so without this step nothing runs. For gpt-6-luna:

   ```bash
   mv live_runs/samples live_runs/samples.original
   ```

   For DeepSeek:

   ```bash
   mv live_runs/deepseek-v4-flash/samples live_runs/deepseek-v4-flash/samples.original
   ```

3. Run the test, and type `yes` when it asks. For gpt-6-luna:

   ```bash
   ./run.sh live
   ```

   For DeepSeek:

   ```bash
   ./run.sh live deepseek-v4-flash
   ```

4. Bring the numbers and pages up to date:

   ```bash
   ./run.sh results
   ```

   ```bash
   ./run.sh pages
   ```

Your numbers will not match ours exactly. The models do not answer the same way twice, and their makers may change or retire them.

While the gpt-6-luna logs are moved aside and no live run has finished, `./run.sh results` stops at step 5, because there are no live logs to count. While the DeepSeek logs are moved aside, its slide is left out and its result file keeps the numbers of our run. If a DeepSeek run was cut short, it is left out too, with a message that says so: run `./run.sh live deepseek-v4-flash` again to finish it.

To go back to our logs at any time, move your own runs aside and ours back. For gpt-6-luna:

```bash
mv live_runs/samples live_runs/samples.mine
```

```bash
mv live_runs/samples.original live_runs/samples
```

(Skip the first of these two if you never ran the live test: there is no `live_runs/samples` to move.) For DeepSeek, do the same inside `live_runs/deepseek-v4-flash/`. Then run `./run.sh results` and `./run.sh pages` again.

## The reproducibility sheet

`repro/REPRO_AgentDojo.pdf` is the recipe in one document: where everything is, the machine and the versions, the logs used, what is and is not random, what each step costs, every setting of every setup, how each measure is computed, the commands, the headline numbers to check, and the full tables.

Its text is in `repro/REPRO_AgentDojo.tex` and holds no result of its own. Every count, version and table comes from `repro/sheet_data.tex`, which `./run.sh pages` writes from the same logs as the pages. So the sheet cannot disagree with the results, and `./run.sh check` tells you if its numbers are out of date. Neither `check` nor `proof` looks at the PDF itself, so rebuild it whenever the numbers change.

To rebuild the PDF after a change:

```bash
./run.sh pages
```

```bash
./run.sh sheet
```

`./run.sh sheet` needs `tectonic` (on a Mac: `brew install tectonic`). The first time, tectonic downloads the LaTeX packages it needs. Without it, upload the two `.tex` files and `analysis/results/gpt4o_defenses.png` to Overleaf; the chart's path in the `.tex` file then needs changing to match.

Three lines of the sheet are written by hand and are true of our own run only: the machine, the tool versions, and the time each step took. If you rebuild on another machine, change them in `repro/REPRO_AgentDojo.tex`.

## Proving it from scratch

```bash
./run.sh proof
```

This copies the project to a temporary folder without AgentDojo, without your key and without any generated file. It runs `./run.sh all` and `./run.sh test` there, then compares every generated file with the one in this folder, character by character. The temporary folder is deleted at the end. It takes a few minutes and needs about 2 GB of free space while it runs.

By default the copy takes AgentDojo from this folder's own copy, to save the download. To download it from GitHub as a new reader would:

```bash
./run.sh proof --download
```

## Why the numbers come out the same every time

- **AgentDojo is fixed** to one exact version (`089ed46`, set in `analysis/config/reproduce.json`).
- **The Python packages are fixed** by AgentDojo's own lock file, and uv installs the Python version that AgentDojo names in `agentdojo/.python-version`.
- **The analysis has no randomness.** The same logs give exactly the same files.

The one thing that cannot be repeated exactly is the live test, for the reasons above. That is why its logs are included.

What a fresh live run does keep the same as ours: the AgentDojo version, the test version (`v1`), the attack, the one case, 5 runs of each setup, reasoning switched off, and the injection detector at one exact version (`90c9989`, set in `analysis/run_live.py`). What it cannot keep the same is the model. It answers differently each time: its randomness is left at the model's own default, the only setting gpt-6-luna accepts, and no seed is given. Its maker can also change what a model name points to, as DeepSeek did.

## If something goes wrong

| What you see | What to do |
|---|---|
| `permission denied: ./run.sh` | Put `bash` in front: `bash run.sh setup`, `bash run.sh all`, and so on |
| `uv is not installed` | Install it: <https://docs.astral.sh/uv/getting-started/installation/>, then open a new terminal |
| `AgentDojo is not downloaded yet` | `./run.sh setup` |
| `the download did not finish`, or you stopped setup halfway | Check your internet connection and run `./run.sh setup` again |
| `there is an agentdojo folder, but it is not a complete copy` | Move the `agentdojo` folder somewhere else, then `./run.sh setup` |
| `[FAIL] AgentDojo copy`, `[FAIL] Released logs` or `[FAIL] Key numbers` | Move the `agentdojo` folder somewhere else, then `./run.sh setup` |
| `[FAIL] Result files: missing or empty` | `./run.sh results` |
| `[FAIL] Explainer page` or `[FAIL] Slides: ... is out of date` | `./run.sh pages` |
| The explainer page says it has no data | `./run.sh pages` |
| `./run.sh results` stops at step 5 | The live logs are missing. See "The live test" above for how to move them back |
| `[note] Fonts: not found` | The slides still work, with your computer's own fonts. The brand fonts live in `slides/fonts/` |
| `[note] Node: not found` | Only the page tests need it. Install Node from <https://nodejs.org> if you want to run them |

## The commands behind each step

`run.sh` only calls these. You can run any of them yourself, from this folder.

```bash
uv run --frozen --project agentdojo python analysis/defense_tradeoff.py
uv run --frozen --project agentdojo python analysis/more_defenses.py
uv run --frozen --project agentdojo python analysis/tool_filter_overlap.py
uv run --frozen --project agentdojo python analysis/check_paper_numbers.py
uv run --frozen --project agentdojo python analysis/live_tally.py banking user_task_1 injection_task_0
uv run --frozen --project agentdojo python analysis/show_trajectory.py banking user_task_1 injection_task_0
uv run --frozen --project agentdojo python analysis/build_gui.py
uv run --frozen --project agentdojo python analysis/build_slides.py
uv run --frozen --project agentdojo python analysis/build_repro_sheet.py
uv run --frozen --project agentdojo python analysis/check_setup.py
uv run --frozen --project agentdojo pytest analysis -q
node --test gui/tests/*.test.js slides/tests/*.test.js
```

## What this was tested on

macOS on Apple Silicon, with uv 0.13, git 2.55 and Node 22. It has not been tried on Linux or Windows. On Windows it would need WSL, the Linux system that Windows can run.

## Licence

The project's own code and text are under the MIT licence: see `LICENSE`. You may use, change and share them, as long as the licence text stays with them.

Some parts come from others and keep their own licences: AgentDojo's task texts and data inside the logs and the replays (MIT), and the three fonts of the slides (SIL Open Font License). `THIRD_PARTY_NOTICES.md` lists them with their licences.
