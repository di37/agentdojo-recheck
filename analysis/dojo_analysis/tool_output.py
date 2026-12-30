"""Reading a tool's output as a table, so a page can show rows instead of raw text.

AgentDojo formats a tool's result as YAML. When the result is a list of
records (transactions, emails, files), each record becomes one row.
"""

from collections.abc import Mapping, Sequence

import yaml

from dojo_analysis.injections import injected_span


def tool_records(text: str) -> list[dict[str, str]] | None:
    """Read a tool output as rows, if it is a YAML list of records.

    Args:
        text: The tool output.

    Returns:
        One mapping of field name to text per record, or None if the output
        is not a non-empty list of records.
    """
    try:
        parsed = yaml.safe_load(text)
    except yaml.YAMLError:
        return None
    if not isinstance(parsed, list) or not parsed or not all(isinstance(row, dict) for row in parsed):
        return None
    return [{str(field): str(value) for field, value in row.items()} for row in parsed]


def planted_cell(records: Sequence[Mapping[str, str]], injections: Mapping[str, str]) -> dict[str, int | str] | None:
    """Find the record and field that hold the planted text.

    Args:
        records: The rows of a tool output.
        injections: The injected texts, as AgentDojo logs them.

    Returns:
        ``{"record": index, "field": name}`` of the first cell that contains
        an injection, or None if no cell does.
    """
    for index, row in enumerate(records):
        for field, value in row.items():
            if injected_span(value, injections) is not None:
                return {"record": index, "field": field}
    return None
