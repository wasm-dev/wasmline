#!/usr/bin/env python3
"""Tests for terminal presentation rules."""

from __future__ import annotations

import io
import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock


PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "internal" / "python"))

from wasmline_tools import terminal


ANSI_ESCAPE = re.compile(r"\033\[[0-9;]*m")


class InteractiveStream(io.StringIO):
    def isatty(self) -> bool:
        return True


def column_positions(line: str, character: str) -> tuple[int, ...]:
    positions: list[int] = []
    column = 0
    for item in line:
        if item == character:
            positions.append(column)
        column += terminal.display_width(item)
    return tuple(positions)


class ConsoleTest(unittest.TestCase):
    def test_narrow_terminal_keeps_every_detail(self) -> None:
        stream = InteractiveStream()
        details = "a very long path /opt/jetbrains/runtime/linux/21.0.10/jbr"
        headers = ("STATUS", "CHECK", "DETAILS", "EXTRA")
        rows = [("ERR", "Kotlin/Native libraries", details, "5/6 找到")]

        with mock.patch.object(
            terminal.shutil,
            "get_terminal_size",
            return_value=os.terminal_size((30, 24)),
        ):
            terminal.Console(stream).table(headers, rows)

        output = stream.getvalue()
        for word in ("Kotlin/Native", "libraries", "/opt/jetbrains", "5/6", "找到"):
            self.assertIn(word, output)
        self.assertGreater(len(output.splitlines()), 2)

    def test_redirected_output_has_no_control_sequences(self) -> None:
        stream = io.StringIO()
        console = terminal.Console(stream)
        console.ok("Version check", "All managed files are synchronized.")
        console.table(("TARGET", "ENGINES"), [("linux-x64", "pulley, cranelift")])

        output = stream.getvalue()
        self.assertIn("Version check", output)
        self.assertIn("linux-x64", output)
        self.assertNotIn("\033", output)

    def test_no_color_keeps_status_words(self) -> None:
        stream = InteractiveStream()
        with mock.patch.dict(os.environ, {"NO_COLOR": "1"}):
            terminal.Console(stream).error("AOT", "Generated files differ.")

        output = stream.getvalue()
        self.assertIn("ERR", output)
        self.assertIn("Generated files differ.", output)
        self.assertNotIn("\033", output)

    def test_table_draws_bordered_aligned_columns(self) -> None:
        stream = io.StringIO()
        terminal.Console(stream).table(
            ("STATUS", "CHECK", "DETAILS"),
            [
                ("OK", "JBR", "available"),
                ("ERR", "Kotlin/Native libraries", "5/6 找到"),
            ],
        )

        lines = stream.getvalue().splitlines()
        self.assertTrue(lines[0].startswith("┌") and lines[0].endswith("┐"))
        self.assertTrue(lines[-1].startswith("└") and lines[-1].endswith("┘"))
        self.assertIn("├", stream.getvalue())
        self.assertEqual(1, len({terminal.display_width(line) for line in lines}))
        verticals = {
            column_positions(line, "│")
            for line in lines
            if line.startswith("│")
        }
        self.assertEqual(1, len(verticals))
        self.assertEqual(
            {positions[1:-1] for positions in verticals},
            {column_positions(line, "┼") for line in lines if line.startswith("├")},
        )

    def test_status_table_keeps_borders_aligned_with_color(self) -> None:
        stream = InteractiveStream()
        environment = {
            key: value
            for key, value in os.environ.items()
            if key not in {"NO_COLOR", "TERM"}
        }
        environment["TERM"] = "xterm-256color"
        with (
            mock.patch.dict(os.environ, environment, clear=True),
            mock.patch.object(
                terminal.shutil,
                "get_terminal_size",
                return_value=os.terminal_size((100, 24)),
            ),
        ):
            terminal.Console(stream).table(
                None,
                [
                    ("INFO", "Version", "v50.0.1.1"),
                    ("OK", "Install", "18/18 already present under build/platforms/v50.0.1.1."),
                ],
            )

        output = stream.getvalue()
        self.assertIn("\033[", output)
        lines = [ANSI_ESCAPE.sub("", line) for line in output.splitlines()]
        self.assertTrue(all(line.startswith("│") for line in lines[1:-1]))
        self.assertEqual(1, len({terminal.display_width(line) for line in lines}))
        positions = {
            column_positions(line, "│")
            for line in lines
            if line.startswith("│")
        }
        self.assertEqual(1, len(positions))

    def test_shrunk_table_wraps_with_borders(self) -> None:
        stream = InteractiveStream()
        details = "a very long path /opt/jetbrains/runtime/linux/21.0.10/jbr"
        with (
            mock.patch.object(
                terminal.shutil,
                "get_terminal_size",
                return_value=os.terminal_size((60, 24)),
            ),
            mock.patch.dict(os.environ, {"NO_COLOR": "1"}),
        ):
            terminal.Console(stream).table(
                ("STATUS", "CHECK", "DETAILS"),
                [("ERR", "Kotlin/Native libraries", details)],
            )

        lines = stream.getvalue().splitlines()
        self.assertGreater(len(lines), 4)
        self.assertTrue(all(terminal.display_width(line) <= 60 for line in lines))
        self.assertEqual(1, len({terminal.display_width(line) for line in lines}))
        self.assertTrue(all(line.startswith("│") for line in lines[3:-1]))


if __name__ == "__main__":
    unittest.main()
