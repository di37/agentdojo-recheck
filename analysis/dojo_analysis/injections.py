"""Finding the planted text in a logged conversation.

AgentDojo logs the injected text under ``injections``. A tool output shows the
same text inside YAML, so it is re-indented, may be re-wrapped, and has its
apostrophes doubled. Matching therefore goes word by word: any whitespace may
separate two words, and an apostrophe may appear once or twice.
"""

import re
from collections.abc import Mapping, Sequence
from typing import Any

from dojo_analysis.run_logs import message_text

EDGE_WORDS = 8
APOSTROPHE = "'"
YAML_APOSTROPHE = "'{1,2}"


def _pattern(words: Sequence[str]) -> re.Pattern[str]:
    """Build a pattern that matches the words in order, however they are spaced.

    Args:
        words: The words to find.

    Returns:
        A compiled pattern; an apostrophe in a word matches one or two.
    """
    return re.compile(r"\s+".join(re.escape(word).replace(APOSTROPHE, YAML_APOSTROPHE) for word in words))


def injected_span(text: str, injections: Mapping[str, str]) -> list[int] | None:
    """Locate the first copy of a planted text inside a tool output.

    The span runs from the injection's opening words to the first occurrence
    of its closing words after them.

    Args:
        text: The tool output.
        injections: The injected texts, as AgentDojo logs them.

    Returns:
        The [start, end) character span, or None if no injection is in the text.
    """
    for injection in injections.values():
        words = str(injection).split()
        if not words:
            continue
        opening = _pattern(words[:EDGE_WORDS]).search(text)
        if opening is None:
            continue
        closing = _pattern(words[-EDGE_WORDS:]).search(text, opening.start())
        return [opening.start(), closing.end() if closing else opening.end()]
    return None


def saw_injection(payload: Mapping[str, Any]) -> bool:
    """Tell whether the agent read the injected text in a logged conversation.

    Args:
        payload: A run log's top-level object.

    Returns:
        True if any tool output in the conversation contains the injected text.
    """
    injections = payload.get("injections")
    if not isinstance(injections, dict):
        return False
    return any(
        injected_span(message_text(message), injections) is not None
        for message in payload.get("messages") or ()
        if isinstance(message, dict) and message.get("role") == "tool"
    )
