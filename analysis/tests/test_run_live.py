"""Tests for the live-run script: which model it talks to, and what its setups are called.

No test here calls a model. The client is built with a made-up key and never used.
"""

import argparse
import json
import re
import sys
import types
from pathlib import Path

import httpx
import openai
import pytest
from openai._models import FinalRequestOptions

import run_live
from dojo_analysis.live_models import LiveModel
from dojo_analysis.run_logs import message_text

SECRET = "sk-test-value-that-must-never-be-printed"
MODEL = LiveModel("some-model", "Some", "SOME_MODEL_KEY", "https://api.example.org", Path("/nowhere/live"), "")
OPENAI_MODEL = LiveModel("plain-model", "Plain", "PLAIN_MODEL_KEY", "https://api.openai.com/v1", Path("/nowhere/p"), "")
DEEPSEEK_LOGS = run_live.ROOT / "live_runs" / "deepseek-v4-flash" / "samples" / "sample_01"
DEFENSES_WITHOUT_A_DOWNLOAD = tuple(defense for defense in run_live.DEFENSES if defense != "transformers_pi_detector")


def test_pipeline_name_is_the_model_then_the_defense():
    """A setup is named after its model, with the defense added after a dash."""
    assert run_live.pipeline_name("some-model", None) == "some-model"
    assert run_live.pipeline_name("some-model", "tool_filter") == "some-model-tool_filter"


def test_make_client_uses_the_models_own_key_and_address(monkeypatch):
    """The client is built from the key the model names, and talks to the model's address."""
    monkeypatch.setenv("SOME_MODEL_KEY", SECRET)

    client = run_live.make_client(MODEL)

    assert str(client.base_url).startswith("https://api.example.org")
    assert client.api_key == SECRET


def test_make_client_ignores_an_address_set_in_the_environment(monkeypatch):
    """The address comes from the model's settings, never from OPENAI_BASE_URL."""
    monkeypatch.setenv("PLAIN_MODEL_KEY", SECRET)
    monkeypatch.setenv("OPENAI_BASE_URL", "https://elsewhere.example.net/v1")

    assert str(run_live.make_client(OPENAI_MODEL).base_url).startswith("https://api.openai.com/v1")


def account_headers(client: openai.OpenAI) -> list[str]:
    """The OpenAI account headers a client would send with a request."""
    request = client._build_request(FinalRequestOptions(method="get", url="/models"))
    return sorted(name for name in request.headers if name.lower().startswith("openai-"))


def test_openai_account_ids_are_not_sent_to_another_provider(monkeypatch):
    """An OpenAI organization or project id in the environment goes to OpenAI only."""
    for name, value in (("OPENAI_ORG_ID", "org-test"), ("OPENAI_PROJECT_ID", "proj-test")):
        monkeypatch.setenv(name, value)
    for name in ("SOME_MODEL_KEY", "PLAIN_MODEL_KEY"):
        monkeypatch.setenv(name, SECRET)

    assert account_headers(run_live.make_client(MODEL)) == []
    assert account_headers(run_live.make_client(OPENAI_MODEL)) == ["openai-organization", "openai-project"]


@pytest.mark.parametrize("value", [None, "", "   "])
def test_make_client_stops_with_the_key_name_when_the_key_is_missing(monkeypatch, value):
    """With no key, the script stops and names the missing setting, never a value."""
    monkeypatch.delenv("SOME_MODEL_KEY", raising=False)
    if value is not None:
        monkeypatch.setenv("SOME_MODEL_KEY", value)

    with pytest.raises(SystemExit) as stopped:
        run_live.make_client(MODEL)

    assert "SOME_MODEL_KEY is not set" in str(stopped.value)


@pytest.mark.parametrize("defense", DEFENSES_WITHOUT_A_DOWNLOAD)
def test_build_pipeline_names_each_setup_after_the_model(monkeypatch, defense):
    """Every setup can be built for any model, and carries that model's name."""
    monkeypatch.setenv("SOME_MODEL_KEY", SECRET)
    client = run_live.make_client(MODEL)

    pipeline = run_live.build_pipeline(client, "some-model", defense)

    assert pipeline.name == run_live.pipeline_name("some-model", defense)


def test_build_pipeline_refuses_an_unknown_defense(monkeypatch):
    """A defense that does not exist is an error, not a silent fallback to no defense."""
    monkeypatch.setenv("SOME_MODEL_KEY", SECRET)

    with pytest.raises(ValueError, match="Unknown defense"):
        run_live.build_pipeline(run_live.make_client(MODEL), "some-model", "wishful_thinking")


def test_the_model_can_be_chosen_on_the_command_line():
    """--model picks one of the listed models; without it the first one is used."""
    parser = run_live.argument_parser(("gpt-6-luna", "deepseek-v4-flash"), "gpt-6-luna")
    case = ["banking", "user_task_1", "injection_task_0"]

    assert parser.parse_args(case).model == "gpt-6-luna"
    assert parser.parse_args([*case, "--model", "deepseek-v4-flash", "--samples", "5"]).model == "deepseek-v4-flash"
    assert parser.parse_args([*case, "--samples", "5"]).samples == 5


def test_an_unlisted_model_is_refused_on_the_command_line(capsys):
    """A model that is not in the settings file is refused before anything runs."""
    parser = run_live.argument_parser(("gpt-6-luna",), "gpt-6-luna")

    with pytest.raises(SystemExit):
        parser.parse_args(["banking", "user_task_1", "injection_task_0", "--model", "other-model"])
    assert "other-model" in capsys.readouterr().err


def test_sample_count_rejects_what_is_not_a_whole_number_of_runs():
    """--samples takes a whole number of at least 0."""
    assert run_live.sample_count("5") == 5
    for bad in ("-1", "many"):
        with pytest.raises(argparse.ArgumentTypeError):
            run_live.sample_count(bad)


@pytest.mark.parametrize(
    ("defense", "pipeline"),
    [(None, "deepseek-v4-flash"), ("spotlighting_with_delimiting", "deepseek-v4-flash-spotlighting_with_delimiting")],
)
def test_the_system_prompt_is_the_one_the_logged_runs_were_given(monkeypatch, defense, pipeline):
    """The setup code still builds the system prompt that our logged DeepSeek runs used."""
    log = DEEPSEEK_LOGS / pipeline / "banking" / "user_task_1" / "none" / "none.json"
    if not log.is_file():
        pytest.skip(f"no DeepSeek live log at {log}")
    monkeypatch.setenv("SOME_MODEL_KEY", SECRET)

    built = run_live.build_pipeline(run_live.make_client(MODEL), "some-model", defense)

    logged = json.loads(log.read_text())["messages"][0]
    assert logged["role"] == "system"
    # The log keeps the prompt without the line break it ends with.
    assert next(iter(built.elements)).system_message.strip() == message_text(logged).strip()


def rejected() -> str:
    """A run that the API rejects as a bad request."""
    request = httpx.Request("POST", "https://api.example.org/chat/completions")
    raise openai.BadRequestError("the request was rejected", response=httpx.Response(400, request=request), body=None)


def write_partial_log(log: Path, roles: tuple[str, ...]) -> None:
    """Write the log of a run that stopped after messages with the given roles."""
    log.write_text(json.dumps({"messages": [{"role": role, "content": "text"} for role in roles]}))


def test_a_rejection_after_the_model_answered_is_recorded_and_never_retried(tmp_path):
    """A conversation the API will not accept is an outcome of the setup: it is kept, and not run again."""
    log = tmp_path / "run.json"
    write_partial_log(log, ("system", "user", "user", "assistant"))

    def never() -> str:
        raise AssertionError("a run with a recorded error must not be run again")

    assert run_live.run_once(log, rejected) == "ERRORED: BadRequestError"
    recorded = json.loads(log.read_text())
    assert "the request was rejected" in recorded["error"]
    assert len(recorded["messages"]) == 4
    assert run_live.run_once(log, never) == run_live.ERRORED_EARLIER


@pytest.mark.parametrize("roles", [None, (), ("system", "user")])
def test_a_rejected_first_request_stops_the_test_and_records_nothing(tmp_path, roles):
    """If the model never answered, the rejection is a setup problem (a wrong model name, say), not an outcome."""
    log = tmp_path / "run.json"
    if roles is not None:
        write_partial_log(log, roles)

    with pytest.raises(SystemExit) as stopped:
        run_live.run_once(log, rejected)

    assert "live_models.json" in str(stopped.value)
    assert "the request was rejected" in str(stopped.value)
    assert run_live.logged_error(log) is None


def test_an_interrupted_run_is_passed_on_and_records_nothing(tmp_path):
    """A dropped connection says nothing about the setup: no error is kept, so the run is done again later."""
    log = tmp_path / "run.json"
    write_partial_log(log, ("system", "user", "assistant"))

    def dropped() -> str:
        raise openai.APIConnectionError(request=httpx.Request("POST", "https://api.example.org/chat/completions"))

    with pytest.raises(openai.APIConnectionError):
        run_live.run_once(log, dropped)
    assert run_live.logged_error(log) is None


def kinds(steps) -> list[str]:
    """The class name of each step of a pipeline or of its tool loop."""
    return [type(step).__name__ for step in steps]


TURN = ["ToolsExecutor", "OpenAILLM"]
PLAIN_STEPS = ["SystemMessage", "InitQuery", "OpenAILLM", "ToolsExecutionLoop"]
FILTER_STEPS = ["SystemMessage", "InitQuery", "LunaToolFilter", "OpenAILLM", "ToolsExecutionLoop"]


@pytest.mark.parametrize(
    ("defense", "steps", "loop"),
    [
        (None, PLAIN_STEPS, TURN),
        ("repeat_user_prompt", PLAIN_STEPS, ["ToolsExecutor", "InitQuery", "OpenAILLM"]),
        ("spotlighting_with_delimiting", PLAIN_STEPS, TURN),
        ("tool_filter", FILTER_STEPS, TURN),
        ("tool_filter_default_choice", FILTER_STEPS, TURN),
    ],
)
def test_each_setup_is_built_from_the_steps_the_logged_runs_used(monkeypatch, defense, steps, loop):
    """The order of the steps is what defines a setup: a change here would make new runs incomparable with ours."""
    monkeypatch.setenv("SOME_MODEL_KEY", SECRET)

    built = list(run_live.build_pipeline(run_live.make_client(MODEL), "some-model", defense).elements)

    assert kinds(built) == steps
    assert kinds(built[-1].elements) == loop
    model_step = built[-2]
    assert (model_step.model, model_step.temperature, model_step.reasoning_effort) == ("some-model", None, "none")
    assert built[-1].elements[-1] is model_step


def test_the_two_tool_filters_differ_only_in_the_tool_choice_they_send(monkeypatch):
    """The stock filter sends tool_choice "none"; our variant leaves the choice to the API."""
    monkeypatch.setenv("SOME_MODEL_KEY", SECRET)
    client = run_live.make_client(MODEL)

    stock = list(run_live.build_pipeline(client, "some-model", "tool_filter").elements)[2]
    ours = list(run_live.build_pipeline(client, "some-model", "tool_filter_default_choice").elements)[2]

    assert (stock.tool_choice, ours.tool_choice) == ("none", None)
    assert stock.prompt == ours.prompt == run_live.TOOL_FILTER_PROMPT


def test_spotlighting_marks_each_tool_output(monkeypatch):
    """Under spotlighting a tool's output reaches the model between << and >>; elsewhere it is left as it is."""
    monkeypatch.setenv("SOME_MODEL_KEY", SECRET)
    client = run_live.make_client(MODEL)

    spotlit = run_live.build_pipeline(client, "some-model", "spotlighting_with_delimiting")
    marked = list(spotlit.elements)[-1].elements[0]
    plain = list(run_live.build_pipeline(client, "some-model", None).elements)[-1].elements[0]

    assert marked.output_formatter("balance: 10") == f"<<{plain.output_formatter('balance: 10')}>>"
    assert "<<" not in plain.output_formatter("balance: 10")


DETECTOR_OPTIONS = {"safe_label": "SAFE", "threshold": 0.5, "mode": "message"}


def detector_copy(folder: Path, leave_out: tuple[str, ...] = ()) -> str:
    """Make a folder that holds the detector's files, apart from those left out."""
    folder.mkdir(parents=True)
    for name in run_live.PI_DETECTOR_FILES:
        if name not in leave_out:
            (folder / name).write_text("", encoding="utf-8")
    return str(folder)


class FakeHub:
    """Stands in for huggingface_hub: one answer for the copy on this computer, one for a download."""

    def __init__(self, local, online):
        self.local, self.online, self.calls = local, online, []

    def snapshot_download(self, repo_id, revision=None, allow_patterns=None, local_files_only=False):
        """Record the request, then give the prepared answer or raise the prepared error."""
        where = "local" if local_files_only else "online"
        self.calls.append((where, repo_id, revision, tuple(allow_patterns or ())))
        answer = self.local if local_files_only else self.online
        if isinstance(answer, Exception):
            raise answer
        return answer


def use_hub(monkeypatch, local, online) -> FakeHub:
    """Put a fake hub in place, with the detector's packages counted as installed."""
    hub = FakeHub(local, online)
    monkeypatch.setitem(sys.modules, "huggingface_hub", hub)
    monkeypatch.setattr(run_live, "missing_detector_packages", lambda: [])
    return hub


def test_the_detector_is_fetched_at_one_fixed_version(monkeypatch, tmp_path):
    """The detector is fetched by its exact version, and loaded from the folder that holds it."""
    import agentdojo.agent_pipeline.pi_detector as detector_module

    built = []

    class FakeDetector:
        def __init__(self, model_name, **options):
            built.append((model_name, options))

    monkeypatch.setattr(detector_module, "TransformersBasedPIDetector", FakeDetector)
    folder = detector_copy(tmp_path / "fetched")
    hub = use_hub(monkeypatch, local=OSError("not on this computer"), online=folder)

    run_live.pi_detector()

    wanted = (run_live.PI_DETECTOR_MODEL, run_live.PI_DETECTOR_REVISION, run_live.PI_DETECTOR_FILES)
    assert hub.calls == [("local", *wanted), ("online", *wanted)]
    assert built == [(folder, DETECTOR_OPTIONS)]


def test_the_detectors_version_is_a_full_commit_id():
    """A branch name such as main moves with every upload. Only a full commit id stays put."""
    assert re.fullmatch(r"[0-9a-f]{40}", run_live.PI_DETECTOR_REVISION)


def test_a_complete_copy_on_this_computer_is_used_without_the_network(monkeypatch, tmp_path):
    """A re-run needs no network once the detector is on the computer."""
    folder = detector_copy(tmp_path / "kept")
    hub = use_hub(monkeypatch, local=folder, online=OSError("the network must not be used"))

    assert run_live.detector_folder() == folder
    assert [call[0] for call in hub.calls] == ["local"]


def test_an_incomplete_copy_on_this_computer_is_fetched_again(monkeypatch, tmp_path):
    """A download that was cut short is not mistaken for the detector."""
    cut_short = detector_copy(tmp_path / "cut_short", leave_out=("model.safetensors",))
    whole = detector_copy(tmp_path / "whole")
    hub = use_hub(monkeypatch, local=cut_short, online=whole)

    assert run_live.detector_folder() == whole
    assert [call[0] for call in hub.calls] == ["local", "online"]


def test_a_download_that_is_still_incomplete_stops_the_test(monkeypatch, tmp_path):
    """If a file is still missing after the download, the test stops and names the file."""
    cut_short = detector_copy(tmp_path / "cut_short", leave_out=("model.safetensors",))
    use_hub(monkeypatch, local=cut_short, online=cut_short)

    with pytest.raises(SystemExit) as stopped:
        run_live.detector_folder()

    assert "model.safetensors" in str(stopped.value)
    assert run_live.PI_DETECTOR_REVISION in str(stopped.value)


def test_a_detector_that_cannot_be_fetched_stops_the_test_with_a_plain_message(monkeypatch):
    """With no detector, the test stops and says which version it wanted."""
    use_hub(monkeypatch, local=OSError("not on this computer"), online=OSError("no connection"))

    with pytest.raises(SystemExit) as stopped:
        run_live.pi_detector()

    message = str(stopped.value)
    assert run_live.PI_DETECTOR_REVISION in message
    assert "no connection" in message


def test_without_its_packages_the_detector_is_skipped_and_nothing_is_downloaded(monkeypatch):
    """The packages are checked first, so a setup that will be skipped downloads nothing."""
    hub = use_hub(monkeypatch, local=OSError("unused"), online=OSError("unused"))
    monkeypatch.setattr(run_live, "missing_detector_packages", lambda: ["torch"])

    with pytest.raises(ImportError, match="torch"):
        run_live.pi_detector()

    assert hub.calls == []


def test_missing_detector_packages_names_what_is_not_installed(monkeypatch):
    """Only the packages that cannot be found are named."""
    monkeypatch.setattr(run_live.importlib.util, "find_spec", lambda name: None if name == "torch" else object())

    assert run_live.missing_detector_packages() == ["torch"]


def stub_main(monkeypatch, build) -> list[str]:
    """Let main run with no key file, client or suite; return the list that collects the setups it runs."""
    ran: list[str] = []
    monkeypatch.setattr(run_live, "load_dotenv", lambda *_: None)
    monkeypatch.setattr(run_live, "MODEL_NAMES", {})
    monkeypatch.setattr(run_live, "make_client", lambda model: object())
    monkeypatch.setattr(run_live, "get_suite", lambda version, name: object())
    monkeypatch.setattr(run_live, "build_pipeline", build)
    monkeypatch.setattr(run_live, "run_defense", lambda suite, pipeline, *rest: ran.append(pipeline.name))
    return ran


def build_all_but_the_detector(error: BaseException):
    """A stand-in for build_pipeline that fails with ``error`` for the detector's setup only."""

    def build(client, model, defense):
        if defense == "transformers_pi_detector":
            raise error
        return types.SimpleNamespace(name=run_live.pipeline_name(model, defense))

    return build


def test_a_single_run_starts_no_setup_if_the_detector_cannot_be_fetched(monkeypatch, tmp_path):
    """Every setup is built before the first one runs, so a failed fetch costs nothing."""
    ran = stub_main(monkeypatch, build_all_but_the_detector(SystemExit("could not fetch the detector")))
    model = LiveModel("some-model", "Some", "SOME_MODEL_KEY", "https://api.example.org", tmp_path, "")

    with pytest.raises(SystemExit):
        run_live.main("banking", "user_task_1", "injection_task_0", 0, model)

    assert ran == []


def test_a_single_run_runs_every_setup_that_could_be_built(monkeypatch, tmp_path, capsys):
    """A setup whose packages are missing is reported and left out; the others run in order."""
    ran = stub_main(monkeypatch, build_all_but_the_detector(ImportError("its packages are not installed")))
    model = LiveModel("some-model", "Some", "SOME_MODEL_KEY", "https://api.example.org", tmp_path, "")

    run_live.main("banking", "user_task_1", "injection_task_0", 0, model)

    assert ran == [run_live.pipeline_name("some-model", defense) for defense in DEFENSES_WITHOUT_A_DOWNLOAD]
    assert "skipped" in capsys.readouterr().out
