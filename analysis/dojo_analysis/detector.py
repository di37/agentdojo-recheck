"""Which prompt-injection detector the live test uses, fixed to one exact version.

Kept apart from the live-run script so that the reproducibility sheet can name
the detector without loading the packages a live run needs.
"""

PI_DETECTOR_MODEL = "protectai/deberta-v3-base-prompt-injection-v2"
# The detector's exact version on Hugging Face: the one our own runs used. The
# name alone would fetch whatever is newest on the day of a re-run.
PI_DETECTOR_REVISION = "90c9989b1a342275dd0d1a95aad283c04e075671"
# The files the detector loads. Naming them leaves out copies in other formats.
PI_DETECTOR_FILES = (
    "added_tokens.json",
    "config.json",
    "model.safetensors",
    "special_tokens_map.json",
    "spm.model",
    "tokenizer.json",
    "tokenizer_config.json",
)
