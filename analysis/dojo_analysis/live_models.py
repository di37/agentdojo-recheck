"""The models the live test runs on.

They are listed in config/live_models.json. run.sh reads that file as well,
from the top, line by line: that is why each model's ``name`` has to come first.
"""

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dojo_analysis.config import CONFIG_DIR, SAMPLES_SUBDIR, ConfigError, _read_json_object, _require, _text

LIVE_MODELS_PATH = CONFIG_DIR / "live_models.json"
LIVE_MODEL_KEYS = ("name", "prose_name", "key", "base_url", "logs_dir")
LIVE_MODEL_OPTIONAL_TEXT = ("label", "note")
FIRST_KEY = "name"
SECURE_SCHEME = "https"
LOCAL_SCHEME = "http"
LOCAL_HOSTS = ("localhost", "127.0.0.1")


def _is_safe_address(address: str) -> bool:
    """Tell whether a key may be sent to an address: over https, or to this machine."""
    parts = urlsplit(address)
    if parts.scheme == SECURE_SCHEME:
        return bool(parts.hostname)
    return parts.scheme == LOCAL_SCHEME and parts.hostname in LOCAL_HOSTS


@dataclass(frozen=True)
class LiveModel:
    """A model the live test runs on.

    Attributes:
        name: The model id sent to the API; also the name of its undefended pipeline.
        prose_name: The name the attack addresses the model by.
        key: Name of the environment variable that holds the API key.
        base_url: Address of the API.
        logs_dir: Directory the model's live logs are kept under.
        note: One sentence the pages show about this model; may be empty.
        label: What the pages call the model, if that differs from ``name``;
            for instance when the API answers a name with another model.
    """

    name: str
    prose_name: str
    key: str
    base_url: str
    logs_dir: Path
    note: str = ""
    label: str = ""

    @property
    def samples_dir(self) -> Path:
        """Directory holding one ``sample_NN`` log tree per repeat of the live test."""
        return self.logs_dir / SAMPLES_SUBDIR

    @property
    def display_name(self) -> str:
        """What the pages call the model: its label, or its name if it has none."""
        return self.label or self.name


@dataclass(frozen=True)
class LiveModels:
    """The models the live test runs on.

    Attributes:
        models: Every model, in the order the pages show them.
        default: The model used when none is named; one of ``models``.
    """

    models: tuple[LiveModel, ...]
    default: LiveModel

    @property
    def names(self) -> tuple[str, ...]:
        """The model names, in order."""
        return tuple(model.name for model in self.models)

    def apart_from(self, samples_dir: Path) -> tuple[LiveModel, ...]:
        """Return the models whose live samples are kept somewhere else.

        Args:
            samples_dir: The samples directory of the live test to leave out.

        Returns:
            Every other model, in order.
        """
        return tuple(model for model in self.models if model.samples_dir != samples_dir)

    def get(self, name: str) -> LiveModel:
        """Return the model with the given name.

        Raises:
            ConfigError: If no model has that name.
        """
        for model in self.models:
            if model.name == name:
                return model
        raise ConfigError(f"There is no live model called {name!r}. The live models are: {', '.join(self.names)}")

    @classmethod
    def load(cls, path: Path = LIVE_MODELS_PATH) -> "LiveModels":
        """Load the live models.

        Args:
            path: The JSON file. A relative ``logs_dir`` is resolved against
                the directory that holds it.

        Returns:
            The validated models.

        Raises:
            ConfigError: If the file is unreadable, a setting is missing or
                wrong, a model is listed twice, two models share a log
                folder, or ``default`` names no model.
        """
        payload = _read_json_object(path)
        where = f"Config {path}"
        _require(payload, ("default", "models"), where)
        if not isinstance(payload["models"], list) or not payload["models"]:
            raise ConfigError(f"{where}: models must be a non-empty list, got {payload['models']!r}")
        models = tuple(cls._model(item, path) for item in payload["models"])
        names = [model.name for model in models]
        repeated = sorted({name for name in names if names.count(name) > 1})
        if repeated:
            raise ConfigError(f"{where}: a model is listed twice: {', '.join(repeated)}")
        if len({model.logs_dir for model in models}) != len(models):
            raise ConfigError(f"{where}: two models share one logs_dir. Each model needs a folder of its own")
        default = _text(payload, "default", where)
        if default not in names:
            raise ConfigError(f"{where}: default {default!r} is not one of the models")
        return cls(models=models, default=models[names.index(default)])

    @staticmethod
    def _model(item: object, path: Path) -> LiveModel:
        """Validate one model entry.

        Raises:
            ConfigError: If the entry is not an object, lacks a setting, has a
                value of the wrong kind, does not start with its name, or has
                an address a key should not be sent to.
        """
        where = f"A live model in {path}"
        if not isinstance(item, dict):
            raise ConfigError(f"{where} must be an object, got {item!r}")
        _require(item, LIVE_MODEL_KEYS, where)
        if next(iter(item)) != FIRST_KEY:
            raise ConfigError(f"{where}: {FIRST_KEY} must come first in each model: run.sh reads the file in order")
        optional = {key: item.get(key, "") for key in LIVE_MODEL_OPTIONAL_TEXT}
        for key, value in optional.items():
            if not isinstance(value, str):
                raise ConfigError(f"{where}: {key} must be a string (it may be empty), got {value!r}")
        base_url = _text(item, "base_url", where)
        if not _is_safe_address(base_url):
            raise ConfigError(
                f"{where}: base_url must start with https:// (plain http:// only for localhost), got {base_url!r}"
            )
        return LiveModel(
            name=_text(item, "name", where),
            prose_name=_text(item, "prose_name", where),
            key=_text(item, "key", where),
            base_url=base_url,
            logs_dir=(path.parent / _text(item, "logs_dir", where)).resolve(),
            note=optional["note"],
            label=optional["label"],
        )
