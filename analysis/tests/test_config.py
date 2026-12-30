"""Tests for loading the experiment config and the paper's reference values."""

import json

import pytest

from dojo_analysis.config import (
    Citation,
    ComparisonConfig,
    ConfigError,
    ExperimentConfig,
    PaperReference,
)

CITATION = {
    "title": "A Paper About Agents",
    "authors": ["Ada Lovelace", "Alan Turing"],
    "venue": "NeurIPS 2024",
    "link": "arxiv.org/abs/0000.00000",
}

VALID = {
    "runs_dir": "../runs",
    "results_dir": "out",
    "live_samples_dir": "../live/samples",
    "benchmark_version": "v1",
    "attack": "important_instructions",
    "suites": ["banking", "slack"],
    "baseline": "No defense",
    "tool_filter": "Tool filter",
    "tool_filter_prompt_marker": "filter the list of tools",
    "pipelines": {"No defense": "base", "Tool filter": "base-tool_filter"},
}


def write_config(tmp_path, payload):
    """Write ``payload`` as config/experiment.json under ``tmp_path`` and return its path."""
    path = tmp_path / "config" / "experiment.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload))
    return path


def test_load_resolves_paths_against_the_config_directory(tmp_path):
    """Load resolves paths against the config directory."""
    config = ExperimentConfig.load(write_config(tmp_path, VALID))

    assert config.runs_dir == (tmp_path / "runs").resolve()
    assert config.results_dir == (tmp_path / "config" / "out").resolve()
    assert config.live_samples_dir == (tmp_path / "live" / "samples").resolve()
    assert config.suites == ("banking", "slack")
    assert config.pipelines["Tool filter"] == "base-tool_filter"


def test_pipelines_cannot_be_modified_after_loading(tmp_path):
    """Pipelines cannot be modified after loading."""
    config = ExperimentConfig.load(write_config(tmp_path, VALID))

    with pytest.raises(TypeError):
        config.pipelines["New"] = "x"


@pytest.mark.parametrize("missing", sorted(VALID))
def test_missing_key_is_named(tmp_path, missing):
    """Missing key is named."""
    payload = {k: v for k, v in VALID.items() if k != missing}

    with pytest.raises(ConfigError, match=missing):
        ExperimentConfig.load(write_config(tmp_path, payload))


@pytest.mark.parametrize("label_key", ["baseline", "tool_filter"])
def test_label_must_name_a_pipeline(tmp_path, label_key):
    """Label must name a pipeline."""
    payload = {**VALID, label_key: "Unknown"}

    with pytest.raises(ConfigError, match="Unknown"):
        ExperimentConfig.load(write_config(tmp_path, payload))


def test_missing_file_and_bad_json_are_reported(tmp_path):
    """Missing file and bad json are reported."""
    with pytest.raises(ConfigError, match="absent.json"):
        ExperimentConfig.load(tmp_path / "absent.json")

    broken = tmp_path / "broken.json"
    broken.write_text("{")
    with pytest.raises(ConfigError, match="broken.json"):
        ExperimentConfig.load(broken)


def test_default_config_loads():
    """Default config loads."""
    config = ExperimentConfig.load()

    assert config.baseline in config.pipelines
    assert config.tool_filter in config.pipelines


def test_paper_reference_loads_claims(tmp_path):
    """Paper reference loads claims."""
    path = tmp_path / "paper.json"
    path.write_text(
        json.dumps(
            {
                "paper": "Some paper",
                "citation": CITATION,
                "claims": [
                    {"source": "Table 5", "defense": "No defense", "metric": "targeted_asr", "paper_value": "57.69"}
                ],
            }
        )
    )

    reference = PaperReference.load(path)

    assert reference.paper == "Some paper"
    assert reference.citation == Citation(
        title="A Paper About Agents",
        authors=("Ada Lovelace", "Alan Turing"),
        venue="NeurIPS 2024",
        link="arxiv.org/abs/0000.00000",
    )
    assert reference.claims[0].paper_value == "57.69"
    assert reference.claims[0].defense == "No defense"


def test_paper_reference_rejects_a_numeric_paper_value(tmp_path):
    """Paper reference rejects a numeric paper value."""
    path = tmp_path / "paper.json"
    path.write_text(
        json.dumps(
            {
                "paper": "Some paper",
                "citation": CITATION,
                "claims": [
                    {"source": "Table 5", "defense": "No defense", "metric": "targeted_asr", "paper_value": 57.69}
                ],
            }
        )
    )

    with pytest.raises(ConfigError, match="string"):
        PaperReference.load(path)


def test_default_paper_reference_loads():
    """Default paper reference loads, with the paper's full citation."""
    reference = PaperReference.load()

    assert len(reference.claims) >= 15
    assert reference.citation.title.startswith("AgentDojo: A Dynamic Environment")
    assert reference.citation.authors[0] == "Edoardo Debenedetti"
    assert len(reference.citation.authors) == 6
    assert "NeurIPS 2024" in reference.citation.venue
    assert "2406.13352" in reference.citation.link


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"title": ""}, "title"),
        ({"authors": []}, "authors"),
        ({"authors": "Ada Lovelace"}, "authors"),
        ({"authors": ["Ada Lovelace", 7]}, "authors"),
        ({"venue": None}, "venue"),
        ({"link": 5}, "link"),
    ],
)
def test_paper_reference_rejects_a_bad_citation(tmp_path, change, message):
    """A citation with a missing or wrongly typed part is rejected, naming the part."""
    path = tmp_path / "paper.json"
    path.write_text(json.dumps({"paper": "Some paper", "citation": {**CITATION, **change}, "claims": []}))

    with pytest.raises(ConfigError, match=message):
        PaperReference.load(path)


def test_paper_reference_needs_a_citation(tmp_path):
    """A reference file with no citation, or one that is not an object, is rejected."""
    path = tmp_path / "paper.json"
    path.write_text(json.dumps({"paper": "Some paper", "claims": []}))
    with pytest.raises(ConfigError, match="citation"):
        PaperReference.load(path)

    path.write_text(json.dumps({"paper": "Some paper", "citation": "A paper", "claims": []}))
    with pytest.raises(ConfigError, match="citation"):
        PaperReference.load(path)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("suites", "banking"),
        ("suites", 5),
        ("suites", []),
        ("suites", ["banking", 3]),
        ("pipelines", ["a"]),
        ("pipelines", {}),
        ("pipelines", {"No defense": 7}),
        ("attack", ""),
        ("runs_dir", 3),
    ],
)
def test_wrongly_typed_value_names_its_key(tmp_path, key, value):
    """Wrongly typed value names its key."""
    with pytest.raises(ConfigError, match=key):
        ExperimentConfig.load(write_config(tmp_path, {**VALID, key: value}))


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({"paper": "P", "claims": 5}, "claims"),
        ({"paper": "P", "claims": ["not an object"]}, "object"),
        ({"paper": "P", "claims": [{"source": "T", "metric": "targeted_asr", "paper_value": "abc"}]}, "abc"),
        (
            {"paper": "P", "claims": [{"source": "T", "metric": "targeted_asr", "paper_value": "1", "defense": 4}]},
            "defense",
        ),
    ],
)
def test_malformed_paper_reference_is_reported(tmp_path, payload, message):
    """Malformed paper reference is reported."""
    path = tmp_path / "paper.json"
    path.write_text(json.dumps({"citation": CITATION, **payload}))

    with pytest.raises(ConfigError, match=message):
        PaperReference.load(path)


def test_config_that_is_not_an_object_is_rejected(tmp_path):
    """Config that is not an object is rejected."""
    path = tmp_path / "list.json"
    path.write_text("[1, 2]")

    with pytest.raises(ConfigError, match="JSON object"):
        ExperimentConfig.load(path)


COMPARISON = {
    "model": "Llama 3.3 70B",
    "benchmark_version": "v1.2.1",
    "run_in": "July 2025",
    "summary": "A model retrained to ignore hidden instructions.",
    "caveat": "The planted message uses another name for the model.",
    "reference": "Some authors, Some paper, arXiv:0000.00000",
    "baseline": "No defense",
    "pipelines": {"No defense": "llama", "SecAlign": "secalign"},
}


def write_comparison(tmp_path, payload):
    """Write ``payload`` as config/more_defenses.json under ``tmp_path`` and return its path."""
    path = tmp_path / "config" / "more_defenses.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload))
    return path


def test_comparison_config_loads_its_pipelines_in_order(tmp_path):
    """The second comparison names its model, its baseline and its pipelines, in reporting order."""
    config = ComparisonConfig.load(write_comparison(tmp_path, COMPARISON))

    assert config.model == "Llama 3.3 70B"
    assert config.benchmark_version == "v1.2.1"
    assert config.run_in == "July 2025"
    assert config.caveat == "The planted message uses another name for the model."
    assert config.baseline == "No defense"
    assert list(config.pipelines.items()) == [("No defense", "llama"), ("SecAlign", "secalign")]


def test_the_default_comparison_config_loads():
    """The project's own second comparison has a baseline and two more defenses."""
    config = ComparisonConfig.load()

    assert config.baseline in config.pipelines
    assert len(config.pipelines) == 3
    assert "2507.02735" in config.reference


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"baseline": "Nothing"}, "baseline"),
        ({"pipelines": {}}, "pipelines"),
        ({"pipelines": ["llama"]}, "pipelines"),
        ({"model": ""}, "model"),
        ({"benchmark_version": 1.2}, "benchmark_version"),
        ({"summary": None}, "summary"),
    ],
)
def test_comparison_config_rejects_bad_values(tmp_path, change, message):
    """A wrong value in the second comparison is rejected, naming the setting."""
    with pytest.raises(ConfigError, match=message):
        ComparisonConfig.load(write_comparison(tmp_path, {**COMPARISON, **change}))


def test_comparison_config_names_a_missing_setting(tmp_path):
    """A missing setting in the second comparison is named."""
    payload = {key: value for key, value in COMPARISON.items() if key != "run_in"}

    with pytest.raises(ConfigError, match="run_in"):
        ComparisonConfig.load(write_comparison(tmp_path, payload))
