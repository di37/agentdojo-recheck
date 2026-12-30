"""Assembles the slide deck into one self-contained HTML file.

The deck is written as a page plus several style and script files, so each
stays short and readable. For a live talk they are joined into a single file
together with the data, the shared page logic and the brand fonts, so the deck
opens by double-click and needs no network and no server.

Style files (``*.css``) and script files (``*.js``) in the source directory
are joined in name order, which is why their names start with a number.
"""

import base64
import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from dojo_analysis.config import FontSpec, SlidesConfig

PAGE_FILE = "deck.html"
STYLE_GLOB = "*.css"
SCRIPT_GLOB = "*.js"
FONT_TOKEN = "@@FONT_FACES@@"
STYLE_TOKEN = "@@CSS@@"
DATA_TOKEN = "@@DATA@@"
LOGIC_TOKEN = "@@LOGIC@@"
SCRIPT_TOKEN = "@@SCRIPT@@"
TOKENS = (FONT_TOKEN, STYLE_TOKEN, DATA_TOKEN, LOGIC_TOKEN, SCRIPT_TOKEN)
DATA_VARIABLE = "window.DOJO_DATA"
SCRIPT_END = "</script"
LESS_THAN = "<"
ESCAPED_LESS_THAN = "\\u003c"


class SlideDeckError(Exception):
    """The deck's sources are missing or cannot be assembled."""


class SlideDeckBuilder:
    """Joins the deck's sources, data and fonts into one HTML file."""

    def __init__(self, config: SlidesConfig, data: Mapping[str, Any]) -> None:
        """Create the builder.

        Args:
            config: Where the sources are, where the deck goes, and the talk's details.
            data: The page data, as ``GuiDataBuilder`` builds it.
        """
        self._config = config
        self._data = data

    def build(self) -> str:
        """Assemble the deck.

        Returns:
            The complete HTML document.

        Raises:
            SlideDeckError: If a source file is missing, a placeholder is not
                in the page exactly once, or a script would end its own block.
        """
        page = self._read(self._config.source_dir / PAGE_FILE)
        parts = {
            FONT_TOKEN: self._font_faces(),
            STYLE_TOKEN: "\n".join(self._read(path) for path in self._sources(STYLE_GLOB)),
            DATA_TOKEN: self._data_script(),
            LOGIC_TOKEN: self._script(self._config.logic_file),
            SCRIPT_TOKEN: "\n".join(self._script(path) for path in self._sources(SCRIPT_GLOB)),
        }
        for token in TOKENS:
            if page.count(token) != 1:
                raise SlideDeckError(f"{PAGE_FILE} must contain {token} exactly once, found {page.count(token)}")
        pattern = re.compile("|".join(re.escape(token) for token in TOKENS))
        return pattern.sub(lambda match: parts[match.group(0)], page)

    def write(self) -> Path:
        """Assemble the deck and write it to the configured output file.

        Returns:
            The path of the written deck.

        Raises:
            SlideDeckError: If the deck cannot be assembled.
        """
        output = self._config.output_file
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(self.build())
        return output

    def missing_fonts(self) -> tuple[str, ...]:
        """Return the families whose font file is not on this computer.

        Returns:
            Family names; the deck falls back to an installed font for each.
        """
        return tuple(font.family for font in self._config.fonts if not font.file.is_file())

    def _font_faces(self) -> str:
        """Build the font rules of the deck.

        Returns:
            One @font-face rule per font file that exists, with the font embedded.
        """
        return "\n".join(self._font_face(font) for font in self._config.fonts if font.file.is_file())

    @staticmethod
    def _font_face(font: FontSpec) -> str:
        """Build the rule of one font.

        Args:
            font: The font; its file must exist.

        Returns:
            The @font-face rule, with the font file embedded as base64.
        """
        encoded = base64.b64encode(font.file.read_bytes()).decode("ascii")
        return (
            f'@font-face {{ font-family: "{font.family}"; font-weight: {font.weight}; font-style: {font.style}; '
            f'font-display: swap; src: url("data:font/ttf;base64,{encoded}") format("truetype"); }}'
        )

    def _data_script(self) -> str:
        """Return the script that assigns the page data, safe to place inside a script block.

        Every ``<`` is written as a Unicode escape, so text from the logs
        (which an attacker planted) cannot close the block or open a comment.

        Returns:
            One JavaScript statement that assigns the data and the talk's details.
        """
        payload = {**self._data, "talk": dict(self._config.talk)}
        return f"{DATA_VARIABLE} = {json.dumps(payload).replace(LESS_THAN, ESCAPED_LESS_THAN)};"

    def _sources(self, pattern: str) -> list[Path]:
        """Return the source files that match a pattern, in name order.

        Args:
            pattern: A glob pattern, such as ``*.css``.

        Returns:
            The matching files in the source directory.

        Raises:
            SlideDeckError: If no file matches.
        """
        found = sorted(self._config.source_dir.glob(pattern))
        if not found:
            raise SlideDeckError(f"No {pattern} files in {self._config.source_dir}")
        return found

    def _script(self, path: Path) -> str:
        """Read a script source.

        Args:
            path: The script file.

        Returns:
            The script's text.

        Raises:
            SlideDeckError: If the file cannot be read, or contains the text
                that would end its own script block.
        """
        source = self._read(path)
        if SCRIPT_END in source.lower():
            raise SlideDeckError(f"{path.name} contains {SCRIPT_END!r}, which would end its script block")
        return source

    @staticmethod
    def _read(path: Path) -> str:
        """Read a source file.

        Args:
            path: The file.

        Returns:
            The file's text.

        Raises:
            SlideDeckError: If the file cannot be read.
        """
        try:
            return path.read_text()
        except OSError as exc:
            raise SlideDeckError(f"Cannot read the deck source {path.name}: {exc}") from exc
