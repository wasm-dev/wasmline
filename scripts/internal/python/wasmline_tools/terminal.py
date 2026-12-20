"""Terminal presentation shared by every repository command.

Colour and progress need an interactive stream; redirected output stays plain
text. Narrow terminals switch to a vertical layout instead of cutting text.
"""

from __future__ import annotations

import os
import shutil
import sys
import unicodedata
from collections.abc import Sequence
from threading import Lock
from typing import TextIO

STATUS_WORDS = ("OK", "ERR", "SKIP", "INFO")
COLORS = {"OK": "1;32", "ERR": "1;31", "SKIP": "1;33", "INFO": "1;36"}
MIN_COLUMN = 8
COMFORTABLE = 16
GAP = "  "


def display_width(text: str) -> int:
    """Measure one line, counting wide characters as two columns."""

    width = 0
    for character in text:
        if unicodedata.combining(character):
            continue
        width += 2 if unicodedata.east_asian_width(character) in {"W", "F"} else 1
    return width


def _split(text: str, width: int) -> list[str]:
    """Wrap one cell on spaces, falling back to a hard cut for long tokens."""

    lines: list[str] = []
    for paragraph in text.splitlines() or [""]:
        remaining = paragraph
        while display_width(remaining) > width:
            consumed = 0
            last_space = 0
            hard_cut = len(remaining)
            for index, character in enumerate(remaining):
                consumed += 2 if unicodedata.east_asian_width(character) in {"W", "F"} else 1
                if consumed > width:
                    hard_cut = index
                    break
                if character == " ":
                    last_space = index
            cut = max(last_space or hard_cut, 1)
            lines.append(remaining[:cut].rstrip())
            remaining = remaining[cut:].lstrip()
        lines.append(remaining)
    return lines


class Console:
    """Write statuses, tables, and progress to one stream."""

    STATUS_WIDTH = 4

    def __init__(self, stream: TextIO | None = None) -> None:
        self.stream = sys.stderr if stream is None else stream
        self.color = (
            self.stream.isatty()
            and os.environ.get("TERM") != "dumb"
            and "NO_COLOR" not in os.environ
        )
        self._lock = Lock()
        self._progress_width = 0

    @property
    def interactive(self) -> bool:
        return self.stream.isatty()

    @property
    def width(self) -> int:
        if not self.interactive:
            return 0
        return max(shutil.get_terminal_size().columns, 20)

    def _status(self, value: str, width: int = STATUS_WIDTH) -> str:
        code = COLORS.get(value) if self.color else None
        body = f"\033[{code}m{value}\033[0m" if code else value
        return body + " " * max(0, width - display_width(value))

    def _write(self, text: str = "") -> None:
        print(text, file=self.stream)

    def title(self, text: str) -> None:
        with self._lock:
            self._write(text)
            self._write()

    def message(self, text: str = "") -> None:
        with self._lock:
            self._write(text)

    def table(self, headers: Sequence[str] | None, rows: Sequence[Sequence[str]]) -> None:
        """Render one bordered table, switching to labelled blocks when space is short."""

        cells = [[str(value) for value in row] for row in rows]
        header_cells = [str(value) for value in headers] if headers is not None else None
        column_count = len(header_cells) if header_cells is not None else (len(cells[0]) if cells else 0)
        if column_count == 0:
            return
        widths = [
            max(
                [display_width(header_cells[index]) if header_cells is not None else 0]
                + [display_width(row[index]) for row in cells]
            )
            for index in range(column_count)
        ]
        with self._lock:
            if self.interactive and self._table_width(widths) > self.width:
                if self.width < self._minimum_table(header_cells, widths) or not self._shrink(widths):
                    self._vertical(cells)
                    return
            self._write(self._border(widths, ("┌", "┬", "┐")))
            if header_cells is not None:
                self._write(self._table_line(header_cells, widths))
                if cells:
                    self._write(self._border(widths, ("├", "┼", "┤")))
            for row in cells:
                self._table_row(row, widths)
            self._write(self._border(widths, ("└", "┴", "┘")))

    @staticmethod
    def _table_width(widths: Sequence[int]) -> int:
        return sum(widths) + 3 * len(widths) + 1

    @staticmethod
    def _border(widths: Sequence[int], pieces: tuple[str, str, str]) -> str:
        left, joint, right = pieces
        return left + joint.join("─" * (width + 2) for width in widths) + right

    def _table_line(self, cells: Sequence[str], widths: Sequence[int]) -> str:
        parts: list[str] = []
        for index, text in enumerate(cells):
            if index == 0 and text in STATUS_WORDS:
                padded = self._status(text, widths[index])
            else:
                padded = text + " " * max(0, widths[index] - display_width(text))
            parts.append(f" {padded} ")
        return "│" + "│".join(parts) + "│"

    def _minimum_table(self, headers: Sequence[str] | None, widths: list[int]) -> int:
        """Width below which a table can no longer hold readable columns."""

        floors = [
            min(
                widths[index],
                max(
                    COMFORTABLE,
                    display_width(headers[index]) if headers is not None else 0,
                ),
            )
            for index in range(len(widths))
        ]
        return self._table_width(floors)

    def _shrink(self, widths: list[int]) -> bool:
        limit = self.width - (3 * len(widths) + 1)
        while sum(widths) > limit:
            widest = max(range(len(widths)), key=widths.__getitem__)
            if widths[widest] <= MIN_COLUMN:
                return False
            widths[widest] -= 1
        return True

    def _table_row(self, row: list[str], widths: list[int]) -> None:
        wrapped = [_split(cell, widths[index]) for index, cell in enumerate(row)]
        for line in range(max(len(cell) for cell in wrapped)):
            cells = [
                cell[line] if line < len(cell) else ""
                for cell in wrapped
            ]
            self._write(self._table_line(cells, widths))

    def _vertical(self, rows: Sequence[list[str]]) -> None:
        limit = max(self.width - 4, MIN_COLUMN)
        for row in rows:
            if row[0] in STATUS_WORDS:
                status, label, details = row[0], row[1], " ".join(row[2:])
                indent = " " * (self.STATUS_WIDTH + 2)
                head = _split(label, max(self.width - len(indent), MIN_COLUMN))
                self._write(f"{self._status(status)}  {head[0]}".rstrip())
                for line in head[1:]:
                    self._write(indent + line)
            else:
                head = _split(row[0], self.width)
                details = " ".join(row[1:])
                self._write(head[0])
                for line in head[1:]:
                    self._write(line)
            for line in _split(details, limit):
                self._write("    " + line)

    def row(self, status: str, label: str, details: str) -> None:
        with self._lock:
            if self.interactive and display_width(f"{status}    {label}    {details}") > self.width:
                self._write(f"{self._status(status)}  {label}".rstrip())
                for line in _split(details, max(self.width - 4, MIN_COLUMN)):
                    self._write("    " + line)
                return
            self._write(f"{self._status(status)}    {label}    {details}")

    def ok(self, label: str, details: str) -> None:
        self.row("OK", label, details)

    def error(self, label: str, details: str) -> None:
        self.row("ERR", label, details)

    def info(self, label: str, details: str) -> None:
        self.row("INFO", label, details)

    def skip(self, label: str, details: str) -> None:
        self.row("SKIP", label, details)

    def progress(self, label: str, details: str) -> None:
        if not self.interactive:
            return
        plain = f"{'INFO':<{self.STATUS_WIDTH}}    {label}    {details}"
        rendered = f"{self._status('INFO')}    {label}    {details}"
        limit = self.width
        if display_width(plain) > limit:
            plain = plain[: limit - 1] + "…"
            rendered = rendered[: limit - 1] + "…"
        with self._lock:
            padding = " " * max(0, self._progress_width - display_width(plain))
            print(f"\r{rendered}{padding}", end="", file=self.stream, flush=True)
            self._progress_width = display_width(plain)

    def end_progress(self) -> None:
        if not self.interactive:
            return
        with self._lock:
            print(file=self.stream, flush=True)
            self._progress_width = 0
