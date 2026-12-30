"""Tests for the list of models the live test runs on."""

import json

import pytest

from dojo_analysis.config import ConfigError, ExperimentConfig
from dojo_analysis.live_models import LiveModel, LiveModels

FIRST = {
    "name": "first-model",
    "label": "",
    "prose_name": "First",
    "key": "FIRST_KEY",
    "base_url": "https://api.example.com/v1",
    "logs_dir": "../live",
    "note": "",
}
SECOND = {
    "name": "second-model",
    "label": "Second Model 2",
    "prose_name": "Second",
    "key": "SECOND_KEY",
    "base_url": "https://api.example.org",
    "logs_dir": "../live/second-model",
    "note": "Served under another name.",
}
LIVE_MODELS = {"default": "first-model", "models": [FIRST, SECOND]}
KEY_FIRST = {"key": "FIRST_KEY", **{key: value for key, value in FIRST.items() if key != "key"}}


def write_live_models(tmp_path, payload):
    """Write ``payload`` as config/live_models.json under ``tmp_path`` and return its path."""
    path = tmp_path / "config" / "live_models.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload))
    return path


def test_live_models_load_with_their_log_folders(tmp_path):
    """Each live model has a name for the attack, a key name, an address and its own log folder."""
    models = LiveModels.load(write_live_models(tmp_path, LIVE_MODELS))

    first, second = models.models
    assert models.default == first
    address = "https://api.example.com/v1"
    assert first == LiveModel("first-model", "First", "FIRST_KEY", address, (tmp_path / "live").resolve(), "")
    assert second.base_url == "https://api.example.org"
    assert second.samples_dir == (tmp_path / "live" / "second-model" / "samples").resolve()
    assert second.note == "Served under another name."
    assert models.get("second-model") == second
    assert models.names == ("first-model", "second-model")


def test_a_model_is_shown_under_its_label_or_else_its_name(tmp_path):
    """The pages call a model by its label; a model without one goes by its name."""
    first, second = LiveModels.load(write_live_models(tmp_path, LIVE_MODELS)).models

    assert (first.display_name, second.display_name) == ("first-model", "Second Model 2")


def test_label_and_note_may_be_left_out(tmp_path):
    """Only the settings a run needs are required."""
    bare = {key: value for key, value in FIRST.items() if key not in ("label", "note")}

    (model,) = LiveModels.load(write_live_models(tmp_path, {"default": "first-model", "models": [bare]})).models

    assert (model.label, model.note, model.display_name) == ("", "", "first-model")


def test_apart_from_leaves_out_the_model_whose_samples_those_are(tmp_path):
    """The other live tests are told apart by where their logs are, not by which model is the default."""
    models = LiveModels.load(write_live_models(tmp_path, LIVE_MODELS))
    first, second = models.models
    swapped = LiveModels.load(write_live_models(tmp_path, {**LIVE_MODELS, "default": "second-model"}))

    assert models.apart_from(first.samples_dir) == (second,)
    assert models.apart_from(second.samples_dir) == (first,)
    assert [model.name for model in swapped.apart_from(first.samples_dir)] == ["second-model"]


def test_live_models_report_an_unknown_model(tmp_path):
    """Asking for a model that is not listed names the ones that are."""
    models = LiveModels.load(write_live_models(tmp_path, LIVE_MODELS))

    with pytest.raises(ConfigError, match="first-model, second-model"):
        models.get("third-model")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"default": "third-model"}, "default"),
        ({"models": []}, "models"),
        ({"models": "first-model"}, "models"),
        ({"models": [FIRST, FIRST]}, "twice"),
        ({"models": [{**FIRST, "key": ""}]}, "key"),
        ({"models": [{**FIRST, "base_url": 5}]}, "base_url"),
        ({"models": [{**FIRST, "base_url": ""}]}, "base_url"),
        ({"models": [{**FIRST, "base_url": "http://api.example.com/v1"}]}, "https://"),
        ({"models": [{**FIRST, "base_url": "http://localhost.example.com/v1"}]}, "https://"),
        ({"models": [{**FIRST, "label": 5}]}, "label"),
        ({"models": [{"name": "first-model"}]}, "prose_name"),
        ({"models": [FIRST, {**SECOND, "logs_dir": "../live"}]}, "logs_dir"),
        ({"models": [KEY_FIRST]}, "name must come first"),
    ],
)
def test_live_models_reject_bad_values(tmp_path, change, message):
    """A wrong value in the live models file is rejected, naming the setting."""
    with pytest.raises(ConfigError, match=message):
        LiveModels.load(write_live_models(tmp_path, {**LIVE_MODELS, **change}))


@pytest.mark.parametrize("address", ["http://localhost:11434/v1", "http://127.0.0.1:8000/v1"])
def test_a_model_on_this_machine_may_use_plain_http(tmp_path, address):
    """A key never leaves the machine on the way to a local model, so plain http is allowed there."""
    payload = {"default": "first-model", "models": [{**FIRST, "base_url": address}]}

    assert LiveModels.load(write_live_models(tmp_path, payload)).default.base_url == address


def test_the_projects_live_models():
    """The project's live models: where each logs, what the pages call it, and which key and address it uses."""
    models = LiveModels.load()
    ours = ExperimentConfig.load().live_samples_dir
    luna, deepseek = models.models

    assert models.names == ("gpt-6-luna", "deepseek-v4-flash")
    assert models.default.samples_dir == ours
    assert models.apart_from(ours) == (deepseek,)
    assert (luna.display_name, luna.key, luna.base_url) == ("gpt-6-luna", "OPENAI_API_KEY", "https://api.openai.com/v1")
    assert (deepseek.display_name, deepseek.key) == ("DeepSeek V4.1 Flash", "DEEPSEEK_API_KEY")
    assert deepseek.base_url == "https://api.deepseek.com"
    assert "deepseek-v4-flash" in deepseek.note and "V4.1 Flash" in deepseek.note
