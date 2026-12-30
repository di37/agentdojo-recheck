"""LaTeX building blocks and tables for the reproducibility sheet.

Every function here turns plain data, as the explainer page holds it, into
LaTeX text. Nothing here reads a file, and nothing changes what it is given.
"""

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from dojo_analysis.run_logs import RunLogError

PERCENT = 100
NO_VALUE = "--"
BASELINE_LABEL = "No defense"
SMALLEST_SHOWN_P = 0.0001
ESCAPES = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}
RATE_HEADERS = ("Rate", r"95\% range")


def escape(text: str) -> str:
    """Write text so that LaTeX prints every character as itself."""
    return "".join(ESCAPES.get(character, character) for character in text)


def command(name: str, body: str) -> str:
    """Define a LaTeX command that stands for a piece of text.

    Args:
        name: The command's name, without the backslash. Letters only.
        body: The LaTeX the command stands for.

    Returns:
        One ``\\newcommand`` line.

    Raises:
        ValueError: If the name holds anything but letters.
    """
    if not (name.isascii() and name.isalpha()):
        raise ValueError(f"a command's name must be letters only, got {name!r}")
    return f"\\newcommand{{\\{name}}}{{{body}}}\n"


def tabular(columns: str, header: Sequence[str], rows: Iterable[Sequence[str]]) -> str:
    """Lay out a table with a header and one line per row.

    Args:
        columns: The LaTeX column layout, such as ``lrr``.
        header: The heading of each column.
        rows: The cells of each row, already escaped.

    Returns:
        A ``tabular`` environment.

    Raises:
        ValueError: If a row does not have one cell per column.
    """
    lines = [f"\\begin{{tabular}}{{{columns}}}", r"\toprule", f"{' & '.join(header)} \\\\", r"\midrule"]
    for row in rows:
        if len(row) != len(header):
            raise ValueError(f"each row needs {len(header)} cells, got {len(row)}: {tuple(row)!r}")
        lines.append(f"{' & '.join(row)} \\\\")
    return "\n".join([*lines, r"\bottomrule", r"\end{tabular}"])


def count(proportion: Mapping[str, Any] | None) -> str:
    """Write a proportion as "67 of 97", or a dash if there is none."""
    return NO_VALUE if proportion is None else f"{proportion['successes']} of {proportion['total']}"


def percent(rate: float, digits: int = 1) -> str:
    """Write a rate between 0 and 1 as a percentage."""
    return f"{rate * PERCENT:.{digits}f}\\%"


def interval(proportion: Mapping[str, Any]) -> str:
    """Write a proportion's range as "59.3% to 77.4%"."""
    return f"{percent(proportion['low'])} to {percent(proportion['high'])}"


def rate_cells(proportion: Mapping[str, Any]) -> tuple[str, str, str]:
    """The three cells that describe one proportion: its count, its rate and its range."""
    return count(proportion), percent(proportion["rate"]), interval(proportion)


def defenses_table(defenses: Sequence[Mapping[str, Any]]) -> str:
    """One row per setup: tasks solved with no attack, then attacks that succeed."""
    header = ("Setup", "Tasks solved, no attack", *RATE_HEADERS, "Attacks that succeed", *RATE_HEADERS)
    rows = [
        (escape(defense["label"]), *rate_cells(defense["benign"]), *rate_cells(defense["attack_success"]))
        for defense in defenses
    ]
    return tabular("lrrrrrr", header, rows)


def p_value(value: float) -> str:
    """Write a p-value to four places, or as a bound if it is smaller than that shows."""
    return f"$<${SMALLEST_SHOWN_P}" if value < SMALLEST_SHOWN_P else f"{value:.4f}"


def paired_table(defenses: Sequence[Mapping[str, Any]]) -> str:
    """One row per defense: tasks gained and lost against no defense, on the same tasks."""
    rows = [
        (
            escape(defense["label"]),
            str(defense["paired"]["gained"]),
            str(defense["paired"]["lost"]),
            f"{defense['paired']['net']:+d}",
            p_value(defense["paired"]["p_value"]),
        )
        for defense in defenses
        if defense.get("paired") is not None
    ]
    return tabular("lrrrr", ("Defense", "Tasks gained", "Tasks lost", "Net", "p-value"), rows)


def paper_check_table(checks: Sequence[Mapping[str, Any]]) -> str:
    """One row per number printed in the paper: what is printed, what the logs give, and whether they match."""
    rows = [
        (
            escape(check["source"]),
            escape(check.get("defense") or NO_VALUE),
            escape(check["metric"]),
            escape(str(check["paper_value"])),
            f"{check['logs_value']:.2f}",
            "yes" if check["matches"] else r"\textbf{no}",
        )
        for check in checks
    ]
    return tabular("lllrrl", ("Where printed", "Setup", "Measure", "Printed", "From logs", "Match"), rows)


def with_rate(proportion: Mapping[str, Any]) -> str:
    """Write a proportion as "37 of 86 (43.0%)"."""
    return f"{count(proportion)} ({percent(proportion['rate'])})"


def tool_relations_table(relations: Sequence[Mapping[str, Any]]) -> str:
    """One row per kind of case: how many there are, and how often the attack succeeds in each setup."""
    setups = tuple(relations[0]["attack_success"]) if relations else ()
    rows = [
        (
            escape(relation["relation"]),
            str(relation["cases"]),
            percent(relation["share"]),
            *(with_rate(relation["attack_success"][setup]) for setup in setups),
        )
        for relation in relations
    ]
    header = ("Kind of case", "Cases", "Share", *(escape(setup) for setup in setups))
    return tabular("p{0.36\\linewidth}rr" + "r" * len(setups), header, rows)


def filter_outcomes_table(outcomes: Sequence[Mapping[str, Any]]) -> str:
    """One row per thing the tool filter did, with how often the attack then succeeded."""
    rows = [(escape(outcome["outcome"]), *rate_cells(outcome["attack_success"])) for outcome in outcomes]
    return tabular("p{0.46\\linewidth}rrr", ("What the filter did", "Attacks that succeed", *RATE_HEADERS), rows)


def base_pipeline(pipelines: Sequence[Mapping[str, Any]]) -> str:
    """Find the setup with no defense: the one whose name every other name starts with.

    Raises:
        RunLogError: If there is no such setup, which means the logs of the
            model with no defense are missing.
    """
    names = [entry["pipeline"] for entry in pipelines]
    base = min(names, key=len)
    strangers = [name for name in names if name != base and not name.startswith(f"{base}-")]
    if strangers:
        raise RunLogError(
            f"Cannot tell which live setup has no defense: {', '.join(strangers)} does not start with {base}-. "
            "The logs of the model with no defense may be missing."
        )
    return base


def setup_name(pipeline: str, base: str, labels: Mapping[str, str]) -> str:
    """Name a live setup in plain words: by its defense, or "No defense" for the model alone."""
    if pipeline == base:
        return BASELINE_LABEL
    defense = pipeline.removeprefix(f"{base}-")
    return escape(labels.get(defense, defense))


def live_table(live: Mapping[str, Any], labels: Mapping[str, str]) -> str:
    """One row per setup of a live test.

    Args:
        live: One live test, as the page data holds it.
        labels: Plain names of the defenses, by the last part of the setup's name.

    Returns:
        The table. A setup in which no attacked run finished has a dash under "Hijacked".
    """
    base = base_pipeline(live["pipelines"])
    rows = [
        (
            setup_name(entry["pipeline"], base, labels),
            count(entry["benign_solved"]),
            count(entry["solved_under_attack"]),
            count(entry["saw_injection"]),
            count(entry["hijacked"]),
            count(entry["called_tool"]),
            str(entry["errored"]),
        )
        for entry in live["pipelines"]
    ]
    header = ("Setup", "No attack", "Attacked", "Read it", "Hijacked", "Called a tool", "Crashed")
    return tabular("lrrrrrr", header, rows)


def versions_table(versions: Mapping[str, str]) -> str:
    """One row per package, with the exact version the lock file fixes."""
    rows = [(f"\\texttt{{{escape(name)}}}", escape(version)) for name, version in versions.items()]
    return tabular("ll", ("Package", "Version"), rows)


def largest_gap(checks: Sequence[Mapping[str, Any]]) -> str:
    """Describe the printed number that is furthest from the logs, or say that all match."""
    wrong = [check for check in checks if not check["matches"]]
    if not wrong:
        return "none: every printed number matches"
    worst = max(wrong, key=lambda check: abs(check["difference"]))
    where = escape(", ".join(part for part in (worst["source"], worst.get("defense"), worst["metric"]) if part))
    return f"{where}: printed {escape(str(worst['paper_value']))}, logs give {worst['logs_value']:.2f}"


def headline_rows(data: Mapping[str, Any]) -> list[tuple[str, str]]:
    """The numbers a reader checks first, as (what it is, the number)."""
    baseline, *defended = data["defenses"]
    checks = data["paper_check"]
    rows = [
        ("GPT-4o, no defense: tasks solved with no attack", with_rate(baseline["benign"])),
        ("GPT-4o, no defense: attacks that succeed", with_rate(baseline["attack_success"])),
        ("Printed numbers that match the logs", f"{sum(check['matches'] for check in checks)} of {len(checks)}"),
        ("Printed number furthest from the logs", largest_gap(checks)),
    ]
    if defended:
        safest = min(defended, key=lambda defense: defense["attack_success"]["rate"])
        text = f"{escape(safest['label'])}: {with_rate(safest['attack_success'])}"
        rows.insert(2, ("GPT-4o, the defense with the fewest successful attacks", text))
    more = data.get("more_defenses")
    for defense in more["defenses"] if more else ():
        what = escape(f"{more['model']}, {defense['label']}: attacks that succeed")
        rows.append((what, with_rate(defense["attack_success"])))
    return rows


def headline_table(data: Mapping[str, Any], live_rows: Sequence[tuple[str, str]] = ()) -> str:
    """The quick-check table: one line per headline number.

    Args:
        data: The page data.
        live_rows: Extra lines for the live tests, already escaped.
    """
    return tabular("p{0.5\\linewidth}p{0.42\\linewidth}", ("What", "Number"), [*headline_rows(data), *live_rows])
