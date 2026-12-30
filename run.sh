#!/usr/bin/env bash
#
# The one command for this project. Run it with no step to see the list:
#
#     ./run.sh
#
# Every step can be run again safely. No step costs money except "live",
# and that one asks before it starts. The README explains each step.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

SETTINGS="analysis/config/reproduce.json"
LIVE_MODELS="analysis/config/live_models.json"
AGENTDOJO_DIR="agentdojo"
# A download stays here until it is complete, so that stopping halfway never
# leaves a broken agentdojo folder behind.
PARTIAL_DIR="$AGENTDOJO_DIR.partial"
RESULTS_DIR="analysis/results"
PAGES=(gui/index.html slides/agentdojo-talk.html)
# The one attack case the walkthrough and the live test use.
CASE=(banking user_task_1 injection_task_0)
LIVE_SAMPLES=5
KEY_FILE=".env"
SHEET_DIR="repro"
SHEET="REPRO_AgentDojo"
TECTONIC_HELP="Install it from https://tectonic-typesetting.github.io (on a Mac: brew install tectonic), or upload the two .tex files in repro/ and the chart analysis/results/gpt4o_defenses.png to Overleaf."
UV_HELP="Install it with the one line at https://docs.astral.sh/uv/getting-started/installation/"
GIT_HELP="Install it from https://git-scm.com/downloads (on a Mac: xcode-select --install)"
EXIT_USAGE=2

say() {
  printf '\n==> %s\n' "$*"
}

fail() {
  printf 'error: %s\n' "$*" >&2
  exit 1
}

# Stop with a plain message if a program is not installed.
need() {  # need <program> <how to get it>
  command -v "$1" > /dev/null 2>&1 || fail "$1 is not installed. $2"
}

# Read one text setting from the settings file, so that the AgentDojo version
# is written in one place only.
setting() {  # setting <name> [file]
  sed -n "s/^ *\"$1\": *\"\(.*\)\",\{0,1\} *$/\1/p" "${2:-$SETTINGS}" | head -n 1
}

# The names of the models the live test can run on, on one line.
live_model_names() {
  sed -n 's/^ *"name": *"\(.*\)",\{0,1\} *$/\1/p' "$LIVE_MODELS" | tr '\n' ' '
}

# One text setting of one live model: the first such setting after the model's name.
live_model_setting() {  # live_model_setting <model> <setting>
  awk -v name="\"name\": \"$1\"" -v wanted="\"$2\":" \
    'index($0, name) { found = 1 } found && index($0, wanted) { print; exit }' "$LIVE_MODELS" |
    sed 's/^[^:]*: *"\(.*\)",\{0,1\} *$/\1/'
}

# The same, for a setting that is a whole number.
number() {  # number <name>
  sed -n "s/^ *\"$1\": *\([0-9][0-9]*\),\{0,1\} *$/\1/p" "$SETTINGS" | head -n 1
}

# Run Python with the exact packages AgentDojo's lock file names.
py() {
  uv run --frozen --project "$AGENTDOJO_DIR" python "$@"
}

# Stop early if setup has not been done.
ready() {
  need uv "$UV_HELP"
  [ -f "$AGENTDOJO_DIR/pyproject.toml" ] || fail "AgentDojo is not downloaded yet. Run ./run.sh setup first."
}

# Fetch exactly the version of AgentDojo this project was built on.
download_agentdojo() {  # download_agentdojo <where from> <version>
  git init --quiet "$PARTIAL_DIR" &&
    git -C "$PARTIAL_DIR" remote add origin "$1" &&
    git -C "$PARTIAL_DIR" fetch --quiet --depth 1 origin "$2" &&
    git -C "$PARTIAL_DIR" checkout --quiet FETCH_HEAD
}

step_setup() {
  need git "$GIT_HELP"
  need uv "$UV_HELP"
  local repo commit
  repo="${AGENTDOJO_REPO:-$(setting agentdojo_repo)}"
  commit="$(setting agentdojo_commit)"
  [ -n "$repo" ] && [ -n "$commit" ] || fail "cannot read the AgentDojo version from $SETTINGS"

  if [ -f "$AGENTDOJO_DIR/pyproject.toml" ]; then
    say "AgentDojo is already here, so nothing is downloaded"
  elif [ -e "$AGENTDOJO_DIR" ]; then
    fail "there is an $AGENTDOJO_DIR folder, but it is not a complete copy of AgentDojo. Move it somewhere else, then run ./run.sh setup again."
  else
    # Start clean: this folder is only ever a download that did not finish.
    rm -rf "${PARTIAL_DIR:?}"
    say "Downloading AgentDojo and its logs (a download of about 35 MB, which takes about 500 MB on disk)"
    if ! download_agentdojo "$repo" "$commit"; then
      rm -rf "${PARTIAL_DIR:?}"
      fail "the download did not finish. Check your internet connection, then run ./run.sh setup again."
    fi
    mv "$PARTIAL_DIR" "$AGENTDOJO_DIR"
  fi

  say "Installing the Python packages (about 1 GB the first time)"
  # --inexact keeps the extra packages of the live test, if they are installed.
  uv sync --frozen --inexact --project "$AGENTDOJO_DIR"
  say "Setup is done. Next: ./run.sh all"
}

# Run one analysis script. Its report goes into the file it writes, so only
# problems are shown here.
analyse() {  # analyse <what it does> <script> [arguments...]
  say "$1"
  shift
  py "$@" > /dev/null
}

step_results() {
  ready
  mkdir -p "$RESULTS_DIR"
  analyse "1 of 6  Recomputing the paper's numbers from the authors' logs" analysis/defense_tradeoff.py
  analyse "2 of 6  Measuring a newer defense from the repository's later logs" analysis/more_defenses.py
  analyse "3 of 6  Testing when the tool filter blocks an attack" analysis/tool_filter_overlap.py
  analyse "4 of 6  Comparing the numbers printed in the paper with the logs" analysis/check_paper_numbers.py
  analyse "5 of 6  Counting the runs of the live test" analysis/live_tally.py "${CASE[@]}"
  say "6 of 6  Writing out one attack case, step by step"
  # The file's name is also listed in the settings file, under result_files.
  local walkthrough="$RESULTS_DIR/walkthrough_${CASE[0]}_${CASE[1]}.txt"
  if ! py analysis/show_trajectory.py "${CASE[@]}" > "$walkthrough.tmp"; then
    rm -f "$walkthrough.tmp"
    fail "could not write $walkthrough"
  fi
  mv "$walkthrough.tmp" "$walkthrough"
  say "The results are in $RESULTS_DIR/. The README says what each file shows."
}

step_pages() {
  ready
  say "1 of 3  Building the explainer page"
  py analysis/build_gui.py > /dev/null
  say "2 of 3  Building the slides"
  py analysis/build_slides.py > /dev/null
  say "3 of 3  Writing the numbers and tables of the reproducibility sheet"
  py analysis/build_repro_sheet.py > /dev/null
  say "Built ${PAGES[0]} and ${PAGES[1]}. Open them with: ./run.sh open"
}

step_check() {
  ready
  py analysis/check_setup.py
}

step_test() {
  ready
  say "Python tests"
  uv run --frozen --project "$AGENTDOJO_DIR" pytest analysis -q
  if command -v node > /dev/null 2>&1; then
    say "Page tests"
    node --test gui/tests/*.test.js slides/tests/*.test.js
  else
    say "Skipping the page tests, because Node is not installed (https://nodejs.org)"
  fi
}

step_all() {
  step_setup
  step_results
  step_pages
  step_check
}

step_open() {
  local page
  for page in "${PAGES[@]}"; do
    [ -f "$page" ] || fail "$page is not built yet. Run ./run.sh pages first."
  done
  if command -v xdg-open > /dev/null 2>&1; then
    for page in "${PAGES[@]}"; do xdg-open "$page"; done
  elif command -v open > /dev/null 2>&1; then
    open "${PAGES[@]}"
  else
    echo "Open these two files in your browser:"
    for page in "${PAGES[@]}"; do echo "  $ROOT/$page"; done
  fi
}

# Turn the reproducibility sheet into a PDF. Its numbers come from the pages step.
step_sheet() {
  ready
  [ -f "$SHEET_DIR/sheet_data.tex" ] || fail "the sheet's numbers are not built yet. Run ./run.sh pages first."
  need tectonic "$TECTONIC_HELP"
  say "Building $SHEET_DIR/$SHEET.pdf (the first time, tectonic downloads the LaTeX packages it needs)"
  (cd "$SHEET_DIR" && tectonic "$SHEET.tex") || fail "could not build the sheet. The message above says which line of $SHEET.tex is wrong."
  say "Built $SHEET_DIR/$SHEET.pdf"
}

step_example() {
  ready
  py analysis/show_trajectory.py "${CASE[@]}"
}

step_proof() {
  ready
  bash tools/prove_from_scratch.sh "$@"
}

step_live() {  # step_live [model]
  ready
  local model key logs runs
  model="${1:-$(setting default "$LIVE_MODELS")}"
  key="$(live_model_setting "$model" key)"
  [ -n "$key" ] || fail "there is no live model called $model. The live models are: $(live_model_names)"
  logs="$(live_model_setting "$model" logs_dir)"
  logs="${logs#../../}/samples"
  # A key counts as set only if something follows the = sign that is not a
  # quote, a space or a comment. The key itself is never printed.
  grep -Eq "^[[:space:]]*(export[[:space:]]+)?${key}[[:space:]]*=[[:space:]]*[\"']?[^\"'[:space:]#]" "$KEY_FILE" 2> /dev/null ||
    fail "$key is not set in $KEY_FILE. Copy .env.example to $KEY_FILE and put your key for $model in it."
  runs="$(number live_sample_logs)"
  cat << EOF

This step calls $model with your key, and that costs money.

  - It makes ${runs:-many} runs: one attack case, $LIVE_SAMPLES times in each setup, with
    and without the attack. Each run is a short conversation, so the model
    is called more often than that: about 130 to 150 times in our own runs.
  - The first time, it also downloads about 2 GB of extra packages and a
    detector model.
  - A run that already has a log in $logs/ is skipped. Our own
    logs are included, so as things are this step does nothing. To run it
    fresh, first move $logs/ somewhere else. The README shows how.
  - A fresh run will not give the same answers every time: the model does not
    repeat itself exactly.

EOF
  local answer=""
  read -r -p "Type yes to continue: " answer || answer=""
  if [ "$answer" != "yes" ]; then
    echo "Nothing was run."
    return 0
  fi
  uv run --frozen --project "$AGENTDOJO_DIR" --extra transformers python analysis/run_live.py "${CASE[@]}" --samples "$LIVE_SAMPLES" --model "$model"
  say "Done. Now run ./run.sh results and ./run.sh pages to bring the numbers and pages up to date."
}

usage() {
  cat << 'EOF'
Usage: ./run.sh <step>

First time
  setup     Download AgentDojo and install the Python packages (once; needs internet)
  all       Do everything in order: setup, results, pages, check

One step at a time
  results   Recompute every number from the logs       -> analysis/results/
  pages     Rebuild the explainer page and the slides   -> gui/ and slides/
  sheet     Build the reproducibility sheet as a PDF    -> repro/
  check     Check that everything is in place and the key numbers come out right
  open      Open the explainer page and the slides in your browser
  example   Print one attack case from the logs, step by step
  test      Run the automated tests
  proof     Prove it from scratch: redo everything in a clean copy and compare

Costs money
  live      Re-run the live test on gpt-6-luna (it asks before it starts).
            For DeepSeek: ./run.sh live deepseek-v4-flash
EOF
}

main() {
  local step="${1:-help}"
  [ "$#" -gt 0 ] && shift
  case "$step" in
    setup) step_setup ;;
    all) step_all ;;
    results) step_results ;;
    pages) step_pages ;;
    sheet) step_sheet ;;
    check) step_check ;;
    open) step_open ;;
    example) step_example ;;
    test) step_test ;;
    proof) step_proof "$@" ;;
    live) step_live "$@" ;;
    help | -h | --help) usage ;;
    *)
      printf 'error: there is no step called "%s"\n\n' "$step" >&2
      usage >&2
      exit "$EXIT_USAGE"
      ;;
  esac
}

main "$@"
