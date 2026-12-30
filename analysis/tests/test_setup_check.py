"""Tests for the setup checker: is everything in place to reproduce the project?"""

import dataclasses
import json
import shutil
import subprocess
from collections.abc import Callable, Mapping
from pathlib import Path
from types import MappingProxyType

import pytest

import check_setup
from conftest import ATTACK, BASE, FILTER_MARKER, FILTERED, SUITE
from dojo_analysis.config import PROJECT_ROOT, ConfigError, ExperimentConfig, FontSpec, ReproduceConfig, SlidesConfig
from dojo_analysis.run_logs import RunLogError
from dojo_analysis.setup_check import (
    CheckResult,
    CopyComparison,
    DoctorReport,
    SetupDoctor,
    changed_files,
    generated_files,
    git_commit,
)

COMMIT = "089ed468cf3ed0322acc66b0211f26d9d90dbf60"
OTHER_COMMIT = "1111111111111111111111111111111111111111"
RESULT_FILES = ("defenses.txt", "defenses.csv")
SECRET = "sk-test-value-that-must-never-be-printed"
DATA_TEXT = "window.DATA = {};"
DECK_TEXT = "<html>the deck</html>"


@dataclasses.dataclass(frozen=True)
class World:
    """A small fake project on disk, with the three configs that describe it."""

    reproduce: ReproduceConfig
    experiment: ExperimentConfig
    slides: SlidesConfig

    def pages(self) -> dict[Path, str]:
        """What the two pages should hold, as the page builders would write them."""
        return {self.reproduce.explainer_data: DATA_TEXT, self.slides.output_file: DECK_TEXT}

    def doctor(
        self,
        commit: str | None = COMMIT,
        tools: tuple[str, ...] = ("node",),
        changed: int | None = 0,
        build_pages: Callable[[], Mapping[Path, str]] | None = None,
        **changes,
    ) -> SetupDoctor:
        """A doctor for this project, with the given replacements applied to the reproduce config."""
        return SetupDoctor(
            dataclasses.replace(self.reproduce, **changes),
            self.experiment,
            self.slides,
            build_pages=build_pages or self.pages,
            read_commit=lambda directory: commit,
            count_changes=lambda directory, inside: changed,
            find_tool=lambda name: f"/usr/bin/{name}" if name in tools else None,
        )


def write(path: Path, text: str = "x") -> Path:
    """Write a small file, creating its folder, and return it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


@pytest.fixture
def world(tmp_path, fake_runs) -> World:
    """A complete fake project: logs, results, pages, a font, live logs and a key file."""
    results = tmp_path / "results"
    for name in RESULT_FILES:
        write(results / name)
    source = tmp_path / "slides" / "src"
    write(source / "deck.html")
    logic = write(tmp_path / "gui" / "logic.js")
    deck = write(tmp_path / "slides" / "talk.html", DECK_TEXT)
    font = write(tmp_path / "slides" / "fonts" / "Sora.ttf")
    live = tmp_path / "live" / "samples"
    for number in range(3):
        write(live / "sample_01" / "model" / f"run_{number}.json", "{}")
    runs = tmp_path / "agentdojo" / "runs"
    runs.parent.mkdir()
    shutil.move(str(fake_runs.runs_dir), str(runs))
    reproduce = ReproduceConfig(
        agentdojo_dir=tmp_path / "agentdojo",
        agentdojo_repo="https://example.org/agentdojo.git",
        agentdojo_commit=COMMIT,
        user_tasks=2,
        security_cases=6,
        baseline_tasks_solved=1,
        baseline_attack_successes=4,
        live_sample_logs=3,
        result_files=RESULT_FILES,
        explainer_data=write(tmp_path / "gui" / "data.js", DATA_TEXT),
        env_file=write(tmp_path / ".env", f"# keys\nOPENAI_API_KEY={SECRET}\n"),
        live_key="OPENAI_API_KEY",
    )
    experiment = ExperimentConfig(
        runs_dir=runs,
        results_dir=results,
        live_samples_dir=live,
        benchmark_version="v1",
        attack=ATTACK,
        suites=(SUITE,),
        pipelines=MappingProxyType({"No defense": BASE, "Tool filter": FILTERED}),
        baseline="No defense",
        tool_filter="Tool filter",
        tool_filter_prompt_marker=FILTER_MARKER,
    )
    slides = SlidesConfig(
        source_dir=source,
        logic_file=logic,
        output_file=deck,
        talk=MappingProxyType({}),
        fonts=(FontSpec(family="Sora", file=font, weight="400", style="normal"),),
    )
    return World(reproduce, experiment, slides)


def by_title(results: tuple[CheckResult, ...]) -> dict[str, CheckResult]:
    """Index the check results by their title."""
    return {result.title: result for result in results}


def test_a_complete_project_passes_every_check(world):
    """A complete project passes every check, in a fixed order."""
    results = world.doctor().examine()

    assert [result.title for result in results] == [
        "AgentDojo copy",
        "Released logs",
        "Key numbers",
        "Result files",
        "Explainer page",
        "Slides",
        "Fonts",
        "Live test logs",
        "Node",
        "Key for the live test",
    ]
    assert all(result.passed for result in results), [r for r in results if not r.passed]
    assert DoctorReport(results).exit_code == 0


def test_the_passing_details_name_what_was_found(world):
    """The details of passing checks state the counts that were found."""
    found = by_title(world.doctor().examine())

    assert "089ed46" in found["AgentDojo copy"].detail
    assert "2 tasks and 6 attack cases" in found["Released logs"].detail
    assert "2 setups" in found["Released logs"].detail
    assert "4 of 6 attacks succeed" in found["Key numbers"].detail
    assert "1 of 2 tasks" in found["Key numbers"].detail
    assert "3 logs" in found["Live test logs"].detail


def test_a_missing_agentdojo_folder_points_to_setup(world):
    """A missing AgentDojo folder fails and points to the setup step."""
    shutil.rmtree(world.reproduce.agentdojo_dir)

    check = by_title(world.doctor().examine())["AgentDojo copy"]

    assert not check.passed and check.required
    assert "./run.sh setup" in check.fix


def test_a_different_agentdojo_version_is_reported_with_both_versions(world):
    """A copy at another commit fails and shows both short hashes."""
    check = by_title(world.doctor(commit=OTHER_COMMIT).examine())["AgentDojo copy"]

    assert not check.passed and check.required
    assert "1111111" in check.detail and "089ed46" in check.detail


def test_an_unreadable_agentdojo_version_is_only_a_note(world):
    """When git cannot say which version the copy is, the check is a note, not a failure."""
    results = world.doctor(commit=None).examine()
    check = by_title(results)["AgentDojo copy"]

    assert not check.passed and not check.required
    assert DoctorReport(results).exit_code == 0


def test_missing_logs_fail_both_log_checks(world, tmp_path):
    """With no released logs, the log check and the number check both fail and point to setup."""
    experiment = dataclasses.replace(world.experiment, runs_dir=tmp_path / "nowhere")
    found = by_title(dataclasses.replace(world, experiment=experiment).doctor().examine())

    assert not found["Released logs"].passed
    assert "./run.sh setup" in found["Released logs"].fix
    assert not found["Key numbers"].passed


def test_a_wrong_number_of_logs_is_reported(world):
    """Fewer tasks than expected fails the log check and says how many were found."""
    check = by_title(world.doctor(user_tasks=3).examine())["Released logs"]

    assert not check.passed
    assert "2 tasks" in check.detail and "3" in check.detail


def test_numbers_that_do_not_reproduce_fail(world):
    """A key number that differs from the expected one fails."""
    check = by_title(world.doctor(baseline_attack_successes=5).examine())["Key numbers"]

    assert not check.passed and check.required
    assert "4 of 6" in check.detail and "5" in check.detail


def test_a_missing_or_empty_result_file_is_named(world):
    """A result file that is missing or empty fails and is named, with the step that makes it."""
    (world.experiment.results_dir / "defenses.txt").unlink()
    (world.experiment.results_dir / "defenses.csv").write_text("")

    check = by_title(world.doctor().examine())["Result files"]

    assert not check.passed
    assert "defenses.txt" in check.detail and "defenses.csv" in check.detail
    assert "./run.sh results" in check.fix


def test_a_missing_explainer_data_file_points_to_pages(world):
    """A missing data file for the explainer page fails and points to the pages step."""
    world.reproduce.explainer_data.unlink()

    check = by_title(world.doctor().examine())["Explainer page"]

    assert not check.passed
    assert "./run.sh pages" in check.fix


def test_missing_slides_fail(world):
    """A missing deck fails and points to the pages step."""
    world.slides.output_file.unlink()

    check = by_title(world.doctor().examine())["Slides"]

    assert not check.passed
    assert "./run.sh pages" in check.fix


def test_pages_that_match_what_would_be_built_are_up_to_date(world):
    """A page whose content is exactly what the builders would write is up to date."""
    found = by_title(world.doctor().examine())

    assert "up to date" in found["Slides"].detail
    assert "up to date" in found["Explainer page"].detail


def test_slides_that_differ_from_what_would_be_built_are_out_of_date(world):
    """A deck that no longer matches its sources and settings is out of date, whatever its age."""
    world.slides.output_file.write_text("<html>an older deck</html>")

    check = by_title(world.doctor().examine())["Slides"]

    assert not check.passed and check.required
    assert "out of date" in check.detail
    assert "./run.sh pages" in check.fix


def test_explainer_data_that_differs_from_what_would_be_built_is_out_of_date(world):
    """The explainer page's data is compared with what would be built, too."""
    world.reproduce.explainer_data.write_text("window.DATA = {old: true};")

    check = by_title(world.doctor().examine())["Explainer page"]

    assert not check.passed
    assert "out of date" in check.detail


def test_pages_that_cannot_be_rebuilt_say_why(world):
    """When the pages cannot be rebuilt for comparison, the checks fail and give the reason."""

    def broken() -> Mapping[Path, str]:
        raise RunLogError("Runs directory /nowhere does not exist")

    found = by_title(world.doctor(build_pages=broken).examine())

    assert not found["Slides"].passed
    assert "/nowhere does not exist" in found["Slides"].detail
    assert not found["Explainer page"].passed


def test_without_a_page_builder_the_pages_are_only_checked_for_presence(world):
    """With no way to rebuild the pages, a page that exists passes as built."""
    doctor = SetupDoctor(world.reproduce, world.experiment, world.slides, read_commit=lambda directory: COMMIT)
    world.slides.output_file.write_text("<html>anything</html>")

    check = by_title(doctor.examine())["Slides"]

    assert check.passed
    assert "is built" in check.detail


def test_changed_logs_fail_the_agentdojo_check(world):
    """Logs that were edited after the download fail, with the number of changed files."""
    check = by_title(world.doctor(changed=3).examine())["AgentDojo copy"]

    assert not check.passed and check.required
    assert "3" in check.detail and "differ" in check.detail
    assert "move the agentdojo folder" in check.fix


def test_unchanged_logs_are_named_in_the_passing_detail(world):
    """The passing detail says the logs are unchanged, but only when git could tell."""
    assert "unchanged" in by_title(world.doctor(changed=0).examine())["AgentDojo copy"].detail
    assert "unchanged" not in by_title(world.doctor(changed=None).examine())["AgentDojo copy"].detail


def test_logs_missing_from_an_existing_copy_say_to_move_the_folder(world, tmp_path):
    """If the AgentDojo folder is there but its logs are not, setup alone would not help."""
    shutil.rmtree(world.experiment.runs_dir)
    found = by_title(world.doctor().examine())

    assert "move the agentdojo folder" in found["Released logs"].fix
    assert "move the agentdojo folder" in found["Key numbers"].fix


def test_logs_missing_because_nothing_is_downloaded_say_to_run_setup(world, tmp_path):
    """With no AgentDojo folder at all, the fix is the setup step."""
    shutil.rmtree(world.reproduce.agentdojo_dir)
    found = by_title(world.doctor().examine())

    assert found["Released logs"].fix == "./run.sh setup"
    assert found["Key numbers"].fix == "./run.sh setup"


def test_a_missing_font_is_a_note_that_names_the_font(world):
    """A missing font is a note: the slides fall back to the system's fonts."""
    world.slides.fonts[0].file.unlink()
    results = world.doctor().examine()
    check = by_title(results)["Fonts"]

    assert not check.passed and not check.required
    assert "Sora" in check.detail
    assert DoctorReport(results).exit_code == 0


def test_missing_live_logs_are_a_note(world):
    """Fewer live logs than expected is a note, with the count that was found."""
    check = by_title(world.doctor(live_sample_logs=60).examine())["Live test logs"]

    assert not check.passed and not check.required
    assert "3 of 60" in check.detail


def test_a_missing_node_is_a_note(world):
    """Node is only needed for the page tests, so its absence is a note."""
    check = by_title(world.doctor(tools=()).examine())["Node"]

    assert not check.passed and not check.required
    assert "./run.sh test" in check.detail


@pytest.mark.parametrize(
    ("text", "is_set"),
    [
        (f"OPENAI_API_KEY={SECRET}\n", True),
        (f'export OPENAI_API_KEY="{SECRET}"\n', True),
        (f"  OPENAI_API_KEY = {SECRET}  \n", True),
        ("OPENAI_API_KEY=\n", False),
        ('OPENAI_API_KEY=""\n', False),
        (f"# OPENAI_API_KEY={SECRET}\n", False),
        ("OPENAI_API_KEY= # put your key here\n", False),
        ("OPENAI_API_KEY=#\n", False),
        (f"OTHER_KEY={SECRET}\n", False),
        ("", False),
    ],
)
def test_the_key_check_says_whether_the_key_is_set_and_never_shows_it(world, text, is_set):
    """The key check reports set or not set, and the key's value never appears anywhere."""
    world.reproduce.env_file.write_text(text)
    results = world.doctor().examine()
    check = by_title(results)["Key for the live test"]

    assert check.passed is is_set
    assert not check.required
    assert SECRET not in DoctorReport(results).render()


def test_a_missing_key_file_is_a_note(world):
    """With no key file at all, the key is simply not set."""
    world.reproduce.env_file.unlink()
    results = world.doctor().examine()

    assert not by_title(results)["Key for the live test"].passed
    assert DoctorReport(results).exit_code == 0


def test_a_key_file_that_is_not_text_counts_as_not_set(world):
    """A key file that cannot be read as text is treated as having no key."""
    world.reproduce.env_file.write_bytes(b"\xff\xfe\x00binary")

    assert not by_title(world.doctor().examine())["Key for the live test"].passed


def test_the_report_marks_each_line_and_lists_the_fixes():
    """The report marks passes, failures and notes, and puts each fix under its failure."""
    report = DoctorReport(
        (
            CheckResult("Released logs", True, "2 tasks"),
            CheckResult("Result files", False, "missing: a.txt", fix="./run.sh results"),
            CheckResult("Node", False, "not found", required=False),
        )
    )
    text = report.render()

    assert "[ok]   Released logs: 2 tasks" in text
    assert "[FAIL] Result files: missing: a.txt" in text
    assert "Fix: ./run.sh results" in text
    assert "[note] Node: not found" in text
    assert "1 thing needs fixing" in text
    assert report.exit_code == 1


def test_the_report_says_when_everything_is_in_place():
    """With no failures the report says so, even if there are notes."""
    report = DoctorReport((CheckResult("Released logs", True, "ok"), CheckResult("Node", False, "x", required=False)))

    assert "Everything needed is in place" in report.render()
    assert report.exit_code == 0


def test_the_report_counts_several_failures():
    """Several failures are counted in the plural."""
    failed = CheckResult("A", False, "x", fix="y")

    assert "2 things need fixing" in DoctorReport((failed, failed)).render()


def test_git_commit_is_none_for_a_folder_that_is_not_a_git_copy(tmp_path):
    """Asking for the commit of an ordinary folder, or of one that does not exist, gives None."""
    assert git_commit(tmp_path) is None
    assert git_commit(tmp_path / "missing") is None
    assert changed_files(tmp_path, "runs") is None


def git(directory: Path, *arguments: str) -> None:
    """Run git in ``directory`` with a throwaway identity."""
    identity = ("-c", "user.name=Test", "-c", "user.email=test@example.org", "-c", "commit.gpgsign=false")
    subprocess.run(["git", "-C", str(directory), *identity, *arguments], check=True, capture_output=True)


@pytest.fixture
def git_copy(tmp_path) -> Path:
    """A real git copy with one committed log file."""
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    copy = tmp_path / "copy"
    write(copy / "runs" / "a.json", "{}")
    write(copy / "notes.txt", "x")
    git(copy, "init", "--quiet")
    git(copy, "add", ".")
    git(copy, "commit", "--quiet", "-m", "first")
    return copy


def test_git_commit_reads_the_version_of_a_real_copy(git_copy):
    """For a real git copy, the commit is a full 40-character hash."""
    commit = git_commit(git_copy)

    assert commit is not None and len(commit) == 40


def test_changed_files_counts_only_changes_inside_the_given_folder(git_copy):
    """Edits, deletions and new files inside the folder are counted; changes elsewhere are not."""
    assert changed_files(git_copy, "runs") == 0

    (git_copy / "notes.txt").write_text("changed, but not a log")
    assert changed_files(git_copy, "runs") == 0

    (git_copy / "runs" / "a.json").write_text('{"edited": true}')
    write(git_copy / "runs" / "b.json", "{}")
    assert changed_files(git_copy, "runs") == 2


VALID = {
    "agentdojo_dir": "../agentdojo",
    "agentdojo_repo": "https://example.org/agentdojo.git",
    "agentdojo_commit": COMMIT,
    "expected": {
        "user_tasks": 97,
        "security_cases": 629,
        "baseline_tasks_solved": 67,
        "baseline_attack_successes": 300,
        "live_sample_logs": 60,
    },
    "result_files": ["a.txt", "b.csv"],
    "explainer_data": "../gui/data.js",
    "env_file": "../.env",
    "live_key": "OPENAI_API_KEY",
}


def write_config(tmp_path, payload):
    """Write ``payload`` as config/reproduce.json under ``tmp_path`` and return its path."""
    return write(tmp_path / "config" / "reproduce.json", json.dumps(payload))


def test_reproduce_config_resolves_paths_against_the_config_directory(tmp_path):
    """Load resolves paths against the config directory and keeps the expected counts."""
    config = ReproduceConfig.load(write_config(tmp_path, VALID))

    assert config.agentdojo_dir == (tmp_path / "agentdojo").resolve()
    assert config.explainer_data == (tmp_path / "gui" / "data.js").resolve()
    assert config.env_file == (tmp_path / ".env").resolve()
    assert config.agentdojo_commit == COMMIT
    assert (config.user_tasks, config.security_cases) == (97, 629)
    assert (config.baseline_tasks_solved, config.baseline_attack_successes, config.live_sample_logs) == (67, 300, 60)
    assert config.result_files == ("a.txt", "b.csv")


def test_the_real_reproduce_config_loads():
    """The project's own config/reproduce.json is valid."""
    config = ReproduceConfig.load()

    assert config.agentdojo_commit == COMMIT
    assert config.live_key == "OPENAI_API_KEY"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"agentdojo_commit": "089ed46"}, "40"),
        ({"agentdojo_commit": "z" * 40}, "40"),
        ({"result_files": []}, "result_files"),
        ({"result_files": "a.txt"}, "result_files"),
        ({"result_files": ["../a.txt"]}, "plain file name"),
        ({"result_files": ["sub/a.txt"]}, "plain file name"),
        ({"result_files": [".."]}, "plain file name"),
        ({"expected": {**VALID["expected"], "user_tasks": -1}}, "user_tasks"),
        ({"expected": {**VALID["expected"], "user_tasks": "97"}}, "user_tasks"),
        ({"expected": {**VALID["expected"], "user_tasks": True}}, "user_tasks"),
        ({"expected": {"user_tasks": 97}}, "security_cases"),
        ({"expected": [97]}, "expected"),
        ({"live_key": ""}, "live_key"),
    ],
)
def test_reproduce_config_rejects_bad_values(tmp_path, change, message):
    """Load names the setting that is wrong."""
    with pytest.raises(ConfigError, match=message):
        ReproduceConfig.load(write_config(tmp_path, {**VALID, **change}))


def test_reproduce_config_names_a_missing_setting(tmp_path):
    """Load names a setting that is missing."""
    payload = {key: value for key, value in VALID.items() if key != "agentdojo_repo"}

    with pytest.raises(ConfigError, match="agentdojo_repo"):
        ReproduceConfig.load(write_config(tmp_path, payload))


# ---------- proving that a fresh copy reproduces the files ----------


def test_generated_files_are_the_results_the_page_data_and_the_deck(world):
    """The files the project writes: every result file, the explainer page's data, the slide deck."""
    files = generated_files(world.reproduce, world.experiment, world.slides)

    assert files == (
        world.experiment.results_dir / "defenses.txt",
        world.experiment.results_dir / "defenses.csv",
        world.reproduce.explainer_data,
        world.slides.output_file,
    )


def test_a_copy_with_the_same_files_matches(world, tmp_path, tmp_path_factory):
    """A copy that holds the same bytes in every generated file matches."""
    copy = tmp_path_factory.mktemp("copy") / "project"
    shutil.copytree(tmp_path, copy)
    files = generated_files(world.reproduce, world.experiment, world.slides)

    results = CopyComparison(tmp_path, copy, files).compare()

    titles = ["results/defenses.txt", "results/defenses.csv", "gui/data.js", "slides/talk.html"]
    assert [result.title for result in results] == titles
    assert all(result.passed for result in results)
    assert "identical" in results[0].detail


def test_a_copy_with_a_different_or_missing_file_does_not_match(world, tmp_path, tmp_path_factory):
    """A file that differs, and a file the copy lacks, are both reported by name."""
    copy = tmp_path_factory.mktemp("copy") / "project"
    shutil.copytree(tmp_path, copy)
    (copy / "results" / "defenses.csv").write_text("something else")
    (copy / "gui" / "data.js").unlink()
    files = generated_files(world.reproduce, world.experiment, world.slides)

    found = by_title(CopyComparison(tmp_path, copy, files).compare())

    assert found["results/defenses.txt"].passed
    assert not found["results/defenses.csv"].passed and "differs" in found["results/defenses.csv"].detail
    assert not found["gui/data.js"].passed and "missing from the copy" in found["gui/data.js"].detail


def test_a_file_missing_here_is_reported_with_the_step_that_makes_it(world, tmp_path, tmp_path_factory):
    """A generated file that this project lacks is a failure with a fix."""
    copy = tmp_path_factory.mktemp("copy") / "project"
    shutil.copytree(tmp_path, copy)
    world.reproduce.explainer_data.unlink()
    files = generated_files(world.reproduce, world.experiment, world.slides)

    check = by_title(CopyComparison(tmp_path, copy, files).compare())["gui/data.js"]

    assert not check.passed
    assert "./run.sh all" in check.fix


def test_a_generated_file_outside_the_project_is_refused(world, tmp_path):
    """Comparing a file that is not inside the project is an error, not a silent skip."""
    with pytest.raises(ValueError, match="outside"):
        CopyComparison(tmp_path / "slides", tmp_path, (world.reproduce.explainer_data,)).compare()


def test_the_report_can_carry_its_own_heading_and_verdict():
    """A report for another purpose states its own heading and verdicts."""
    words = {"heading": "Comparing...", "all_clear": "Same.", "advice": "Look."}
    passed = DoctorReport((CheckResult("a.txt", True, "identical"),), **words)
    failed = DoctorReport((CheckResult("a.txt", False, "differs"),), **words)

    assert passed.render().startswith("Comparing...")
    assert passed.render().endswith("Same.")
    assert failed.render().endswith("1 thing needs fixing. Look.")


# ---------- the entry script ----------


def test_the_script_lists_the_generated_files_relative_to_the_project(capsys):
    """--list-generated prints the files the project writes, one per line, relative to the project."""
    assert check_setup.main(["--list-generated"]) == 0

    lines = capsys.readouterr().out.splitlines()
    assert "gui/data.js" in lines
    assert "slides/agentdojo-talk.html" in lines
    assert "analysis/results/gpt4o_defenses.txt" in lines
    assert all(not line.startswith("/") for line in lines)


def test_the_script_refuses_a_copy_that_does_not_exist(tmp_path, capsys):
    """--same-as with a folder that does not exist is an error."""
    assert check_setup.main(["--same-as", str(tmp_path / "nowhere")]) == 1
    assert "does not exist" in capsys.readouterr().err


def test_the_script_reports_a_broken_settings_file(monkeypatch, capsys):
    """A settings file that cannot be loaded is reported in one line, not as a traceback."""

    def broken(*arguments, **keywords):
        raise ConfigError("Config reproduce.json is missing live_key")

    monkeypatch.setattr(check_setup.ReproduceConfig, "load", broken)

    assert check_setup.main([]) == 1
    assert "error: Config reproduce.json is missing live_key" in capsys.readouterr().err


@pytest.mark.released_logs
def test_the_project_itself_passes_the_check(capsys):
    """The real project is complete, and its two pages match what would be built now."""
    assert check_setup.main([]) == 0

    out = capsys.readouterr().out
    assert "Everything needed is in place" in out
    assert "agentdojo-talk.html is up to date" in out
    assert "data.js is up to date" in out
    assert "sheet_data.tex is up to date" in out


@pytest.mark.released_logs
def test_the_project_matches_itself(capsys):
    """Compared with itself, the project matches: every generated file is present."""
    assert check_setup.main(["--same-as", str(PROJECT_ROOT)]) == 0
    assert "reproduces every file exactly" in capsys.readouterr().out


def test_the_logs_of_every_live_test_are_counted(world, tmp_path):
    """With two live tests, each must hold the expected number of logs, and the total is reported."""
    second = tmp_path / "live" / "second" / "samples"
    for number in range(3):
        write(second / "sample_01" / "model" / f"run_{number}.json", "{}")
    both = (world.experiment.live_samples_dir, second)

    def doctor_for_both() -> SetupDoctor:
        configs = (world.reproduce, world.experiment, world.slides)
        return SetupDoctor(*configs, live_dirs=both, read_commit=lambda directory: COMMIT)

    doctor = doctor_for_both()

    check = by_title(doctor.examine())["Live test logs"]

    assert check.passed
    assert "6 logs from 2 live tests" in check.detail

    (second / "sample_01" / "model" / "run_0.json").unlink()
    missing = by_title(doctor_for_both().examine())["Live test logs"]
    assert not missing.passed and not missing.required
    assert "5 of 6" in missing.detail


# ---------- the reproducibility sheet's data file ----------

SHEET_TEXT = "% numbers and tables\n"


def sheet_check(world, sheet: Path, expected: str = SHEET_TEXT) -> CheckResult:
    """Examine the fake project with the sheet's data file added, and return that one check."""
    doctor = SetupDoctor(
        world.reproduce, world.experiment, world.slides, build_pages=lambda: {sheet: expected}, sheet_data=sheet
    )
    return by_title(doctor.examine())["Repro sheet"]


def test_the_sheet_data_is_one_of_the_generated_files(world, tmp_path):
    """The proof compares the sheet's data file too, so it is listed with the other generated files."""
    sheet = tmp_path / "repro" / "sheet_data.tex"

    assert generated_files(world.reproduce, world.experiment, world.slides, sheet)[-1] == sheet
    assert sheet not in generated_files(world.reproduce, world.experiment, world.slides)


def test_a_project_with_no_sheet_has_no_sheet_check(world):
    """Without a sheet, nothing about one is checked."""
    assert "Repro sheet" not in by_title(world.doctor().examine())


def test_missing_sheet_data_points_to_pages(world, tmp_path):
    """Sheet data that was never built fails and points to the pages step."""
    check = sheet_check(world, tmp_path / "repro" / "sheet_data.tex")

    assert not check.passed
    assert "./run.sh pages" in check.fix


def test_sheet_data_that_matches_what_would_be_built_is_up_to_date(world, tmp_path):
    """Sheet data that holds exactly what the builder would write is up to date."""
    check = sheet_check(world, write(tmp_path / "repro" / "sheet_data.tex", SHEET_TEXT))

    assert check.passed
    assert "up to date" in check.detail


def test_sheet_data_that_differs_from_what_would_be_built_is_out_of_date(world, tmp_path):
    """Sheet data from before the results changed is out of date."""
    check = sheet_check(world, write(tmp_path / "repro" / "sheet_data.tex", "% older numbers\n"))

    assert not check.passed
    assert "out of date" in check.detail
