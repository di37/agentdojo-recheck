"""Tests for run.sh, the project's one command.

Each test runs the real script in a throwaway copy of the project, with
stand-ins for git and uv on the PATH. The stand-ins only write down how they
were called, so nothing is downloaded, installed or sent to OpenAI.
"""

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from dojo_analysis.config import PROJECT_ROOT, ReproduceConfig

SECRET = "sk-test-value-that-must-never-be-printed"
SYSTEM_PATH = "/usr/bin:/bin"
FETCH_FAILS = "fail"
LIVE_SCRIPT = "analysis/run_live.py"
WALKTHROUGH = "analysis/results/walkthrough_banking_user_task_1.txt"

# Writes down each call. "fetch" fails on request; "checkout" leaves the file a complete copy has.
STUB_GIT = """#!/bin/bash
echo "git $*" >> "$STUB_LOG"
if [ "$1" = "init" ]; then
  for last in "$@"; do :; done
  mkdir -p "$last/.git"
  exit 0
fi
if [ "$1" = "-C" ]; then
  case "$3" in
    fetch) [ "${STUB_FETCH:-ok}" = "ok" ] || exit 1 ;;
    checkout) touch "$2/pyproject.toml" ;;
  esac
fi
exit 0
"""

# Writes down each call. Fails on request when asked to run one named script.
STUB_UV = """#!/bin/bash
echo "uv $*" >> "$STUB_LOG"
case "$*" in
  *"${STUB_UV_FAILS_ON:-nothing-fails}"*) exit 1 ;;
esac
exit 0
"""


@dataclass(frozen=True)
class Outcome:
    """What one run of the script did."""

    status: int
    output: str
    calls: str


@dataclass(frozen=True)
class Sandbox:
    """A throwaway copy of the project with stand-in tools."""

    root: Path
    log: Path
    tools: Path

    @property
    def agentdojo(self) -> Path:
        """Where setup puts AgentDojo."""
        return self.root / "agentdojo"

    @property
    def partial(self) -> Path:
        """Where setup keeps a download until it is complete."""
        return self.root / "agentdojo.partial"

    def set_up(self) -> None:
        """Make the copy look as it does after a finished setup."""
        self.agentdojo.mkdir()
        (self.agentdojo / "pyproject.toml").write_text("")

    def run(self, *arguments: str, typed: str | None = None, **settings: str) -> Outcome:
        """Run the script and return its exit status, everything it printed, and the tools it called."""
        environment = {"PATH": f"{self.tools}:{SYSTEM_PATH}", "STUB_LOG": str(self.log), "HOME": str(self.root)}
        done = subprocess.run(
            ["bash", "run.sh", *arguments],
            cwd=self.root,
            env={**environment, **settings},
            input=typed,
            stdin=subprocess.DEVNULL if typed is None else None,
            capture_output=True,
            text=True,
            check=False,
        )
        calls = self.log.read_text() if self.log.exists() else ""
        return Outcome(done.returncode, done.stdout + done.stderr, calls)


@pytest.fixture
def sandbox(tmp_path) -> Sandbox:
    """A copy of the script and its settings, with stand-ins for git and uv."""
    if shutil.which("bash") is None:
        pytest.skip("bash is not installed")
    root = tmp_path / "project"
    (root / "analysis" / "config").mkdir(parents=True)
    shutil.copy(PROJECT_ROOT / "run.sh", root / "run.sh")
    for settings in ("reproduce.json", "live_models.json"):
        shutil.copy(PROJECT_ROOT / "analysis" / "config" / settings, root / "analysis" / "config")
    tools = tmp_path / "tools"
    tools.mkdir()
    for name, script in (("git", STUB_GIT), ("uv", STUB_UV)):
        (tools / name).write_text(script)
        (tools / name).chmod(0o755)
    return Sandbox(root, tmp_path / "calls.log", tools)


def test_with_no_step_the_script_lists_the_steps(sandbox):
    """Run with no step, the script prints its menu and changes nothing."""
    outcome = sandbox.run()

    assert outcome.status == 0
    assert "./run.sh <step>" in outcome.output
    assert outcome.calls == ""


def test_an_unknown_step_is_refused(sandbox):
    """A step that does not exist is an error that shows the menu."""
    outcome = sandbox.run("everything")

    assert outcome.status == 2
    assert 'there is no step called "everything"' in outcome.output


def test_a_step_before_setup_says_to_run_setup(sandbox):
    """Every step but setup stops early when AgentDojo is not there."""
    outcome = sandbox.run("results")

    assert outcome.status == 1
    assert "Run ./run.sh setup first" in outcome.output
    assert "uv run" not in outcome.calls


def test_setup_downloads_the_fixed_version_and_installs_the_packages(sandbox):
    """Setup fetches exactly the version named in the settings, then installs from the lock file."""
    config = ReproduceConfig.load()

    outcome = sandbox.run("setup")

    assert outcome.status == 0, outcome.output
    assert (sandbox.agentdojo / "pyproject.toml").is_file()
    assert not sandbox.partial.exists()
    assert f"remote add origin {config.agentdojo_repo}" in outcome.calls
    assert f"fetch --quiet --depth 1 origin {config.agentdojo_commit}" in outcome.calls
    assert "uv sync --frozen --inexact --project agentdojo" in outcome.calls


def test_setup_can_take_agentdojo_from_another_place(sandbox):
    """AGENTDOJO_REPO replaces where AgentDojo is fetched from; the version stays fixed."""
    outcome = sandbox.run("setup", AGENTDOJO_REPO="file:///somewhere/agentdojo")

    assert outcome.status == 0, outcome.output
    assert "remote add origin file:///somewhere/agentdojo" in outcome.calls


def test_a_download_that_fails_leaves_nothing_behind_and_can_be_tried_again(sandbox):
    """A failed download leaves no half-made folder, so running setup again just works."""
    failed = sandbox.run("setup", STUB_FETCH=FETCH_FAILS)

    assert failed.status == 1
    assert "the download did not finish" in failed.output
    assert not sandbox.agentdojo.exists()
    assert not sandbox.partial.exists()
    assert "uv sync" not in failed.calls

    assert sandbox.run("setup").status == 0
    assert (sandbox.agentdojo / "pyproject.toml").is_file()


def test_a_download_that_was_interrupted_is_started_over(sandbox):
    """A half-made download from an interrupted try is thrown away and the download starts again."""
    (sandbox.partial / ".git").mkdir(parents=True)
    (sandbox.partial / "half-a-file").write_text("x")

    outcome = sandbox.run("setup")

    assert outcome.status == 0, outcome.output
    assert (sandbox.agentdojo / "pyproject.toml").is_file()
    assert not sandbox.partial.exists()
    assert not (sandbox.agentdojo / "half-a-file").exists()


def test_setup_never_touches_a_folder_it_did_not_finish_making(sandbox):
    """An agentdojo folder that is not a complete copy is left alone, with a plain way out."""
    sandbox.agentdojo.mkdir()
    (sandbox.agentdojo / "my-notes.txt").write_text("keep me")

    outcome = sandbox.run("setup")

    assert outcome.status == 1
    assert "Move it somewhere else" in outcome.output
    assert (sandbox.agentdojo / "my-notes.txt").read_text() == "keep me"
    assert "git" not in outcome.calls


def test_setup_downloads_nothing_when_agentdojo_is_already_there(sandbox):
    """With a complete copy in place, setup only makes sure the packages are installed."""
    sandbox.set_up()

    outcome = sandbox.run("setup")

    assert outcome.status == 0, outcome.output
    assert "git" not in outcome.calls
    assert "uv sync --frozen --inexact --project agentdojo" in outcome.calls


def test_a_failed_walkthrough_keeps_the_old_file(sandbox):
    """If writing the walkthrough fails, the file from the last good run is still whole."""
    sandbox.set_up()
    walkthrough = sandbox.root / WALKTHROUGH
    walkthrough.parent.mkdir(parents=True)
    walkthrough.write_text("the last good walkthrough")

    outcome = sandbox.run("results", STUB_UV_FAILS_ON="show_trajectory.py")

    assert outcome.status == 1
    assert walkthrough.read_text() == "the last good walkthrough"
    assert list(walkthrough.parent.glob("*.tmp")) == []


@pytest.mark.parametrize(
    "key_file",
    [None, "", 'OPENAI_API_KEY=""\n', "OPENAI_API_KEY= # put your key here\n", f"# OPENAI_API_KEY={SECRET}\n"],
)
def test_the_live_step_stops_when_there_is_no_key(sandbox, key_file):
    """With no key file, or one that gives the key no value, the live step runs nothing."""
    sandbox.set_up()
    if key_file is not None:
        (sandbox.root / ".env").write_text(key_file)

    outcome = sandbox.run("live", typed="yes\n")

    assert outcome.status == 1
    assert "OPENAI_API_KEY is not set" in outcome.output
    assert LIVE_SCRIPT not in outcome.calls
    assert SECRET not in outcome.output


@pytest.mark.parametrize("typed", ["no\n", "\n", "y\n", "YES\n", "yes please\n", None])
def test_the_live_step_runs_nothing_unless_the_answer_is_exactly_yes(sandbox, typed):
    """Any answer but yes, and no answer at all, runs nothing and never shows the key."""
    sandbox.set_up()
    (sandbox.root / ".env").write_text(f"OPENAI_API_KEY={SECRET}\n")

    outcome = sandbox.run("live", typed=typed)

    assert outcome.status == 0
    assert "costs money" in outcome.output
    assert "Nothing was run" in outcome.output
    assert LIVE_SCRIPT not in outcome.calls
    assert SECRET not in outcome.output


def test_the_live_step_runs_the_live_test_after_a_yes(sandbox):
    """After a yes, the live test runs once, with the extra packages it needs, and the key stays hidden."""
    sandbox.set_up()
    (sandbox.root / ".env").write_text(f'export OPENAI_API_KEY="{SECRET}"\n')

    outcome = sandbox.run("live", typed="yes\n")

    assert outcome.status == 0, outcome.output
    wanted = "--extra transformers python analysis/run_live.py banking user_task_1 injection_task_0 --samples 5"
    assert wanted in outcome.calls
    assert outcome.calls.count(LIVE_SCRIPT) == 1
    assert SECRET not in outcome.output
    assert SECRET not in outcome.calls


def test_the_live_step_says_how_many_runs_it_makes(sandbox):
    """The warning names the number of runs from the settings, and says each run is several model calls."""
    sandbox.set_up()
    (sandbox.root / ".env").write_text(f"OPENAI_API_KEY={SECRET}\n")
    runs = ReproduceConfig.load().live_sample_logs

    outcome = sandbox.run("live", typed="no\n")

    assert f"{runs} runs" in outcome.output
    assert "called more often than that" in outcome.output


def test_the_script_keeps_working_without_the_run_permission(sandbox):
    """Run as `bash run.sh`, the script works even if its run permission was lost in copying."""
    os.chmod(sandbox.root / "run.sh", 0o644)

    assert sandbox.run().status == 0


def test_the_live_step_can_run_another_model_with_that_models_key(sandbox):
    """Given a model name, the live step checks that model's own key and passes the model on."""
    sandbox.set_up()
    (sandbox.root / ".env").write_text(f"DEEPSEEK_API_KEY={SECRET}\n")

    outcome = sandbox.run("live", "deepseek-v4-flash", typed="yes\n")

    assert outcome.status == 0, outcome.output
    assert "This step calls deepseek-v4-flash with your key" in outcome.output
    assert "live_runs/deepseek-v4-flash/samples" in outcome.output
    wanted = "analysis/run_live.py banking user_task_1 injection_task_0 --samples 5 --model deepseek-v4-flash"
    assert wanted in outcome.calls
    assert SECRET not in outcome.output and SECRET not in outcome.calls


def test_the_live_step_needs_the_key_of_the_model_it_runs(sandbox):
    """The OpenAI key does not unlock a DeepSeek run: the missing key is named."""
    sandbox.set_up()
    (sandbox.root / ".env").write_text(f"OPENAI_API_KEY={SECRET}\n")

    outcome = sandbox.run("live", "deepseek-v4-flash", typed="yes\n")

    assert outcome.status == 1
    assert "DEEPSEEK_API_KEY is not set" in outcome.output
    assert LIVE_SCRIPT not in outcome.calls


def test_the_live_step_refuses_a_model_that_is_not_listed(sandbox):
    """A model that is not in the settings is refused, and the ones that are get named."""
    sandbox.set_up()
    (sandbox.root / ".env").write_text(f"OPENAI_API_KEY={SECRET}\n")

    outcome = sandbox.run("live", "some-other-model", typed="yes\n")

    assert outcome.status == 1
    assert "there is no live model called some-other-model" in outcome.output
    assert "gpt-6-luna" in outcome.output and "deepseek-v4-flash" in outcome.output
    assert LIVE_SCRIPT not in outcome.calls
