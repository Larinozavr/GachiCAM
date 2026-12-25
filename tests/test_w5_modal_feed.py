"""Regression: keep exactly the v0.7 CNC motion and its effective feeds.

The original v0.7 .nc is a frozen fixture; v0.7.1 only removes redundant
F words in G1/G02/G03. It must not change any geometry or effective feed.
"""
from __future__ import annotations

from pathlib import Path
import re
import tempfile
import unittest

from gachicam.app import generate

ROOT = Path(__file__).resolve().parents[1]
FEED_RE = re.compile(r"(?:^|\s)F(-?\d+(?:\.\d+)?)\b")
CUT_RE = re.compile(r"^G(?:0?1|0?2|0?3)\b")


def feed_trace(text: str):
    """Return feed effective at each interpolation move, including plunges."""
    active = None
    trace = []
    for line in text.splitlines():
        match = FEED_RE.search(line)
        if match is not None:
            active = float(match.group(1))
        if CUT_RE.match(line):
            trace.append(active)
    return trace


def motion_stripped(text: str):
    lines = []
    for line in text.splitlines():
        if CUT_RE.match(line):
            line = FEED_RE.sub("", line)
        lines.append(line)
    return lines


class W5ModalFeedTest(unittest.TestCase):
    def test_modality_is_equivalent_to_v07(self):
        with tempfile.TemporaryDirectory() as td:
            _, outputs = generate(ROOT / "examples" / "gachicam_example.dxf", td, ["W5"])
            actual = Path(outputs["W5"]).read_text(encoding="utf-8")
        original = (ROOT / "tests" / "reference" / "v0_7_example_W5.nc").read_text(encoding="utf-8")
        # v0.8.5 intentionally rotates W5 -90 instead of +90.
        # This changes XY and the profile comment, but not motion modes,
        # depths, radii, tools, operation order, or modal feed semantics.
        def unaffected_words(text):
            rows=[]
            for line in motion_stripped(text):
                if line.startswith('//'): continue
                line=re.sub(r'\b[XY]-?\d+(?:\.\d+)?','',line)
                rows.append(' '.join(line.split()))
            return rows
        self.assertEqual(unaffected_words(original), unaffected_words(actual))
        self.assertEqual(feed_trace(original), feed_trace(actual))
        self.assertLess(actual.count(" F20000"), original.count(" F20000"))
        # W5 comments must never start with semicolon.
        self.assertFalse(any(line.lstrip().startswith(";") for line in actual.splitlines()))

    def test_F_word_is_only_emitted_on_a_feed_change(self):
        with tempfile.TemporaryDirectory() as td:
            _, outputs = generate(ROOT / "examples" / "gachicam_example.dxf", td, ["W5"])
            text = Path(outputs["W5"]).read_text(encoding="utf-8")
        active = None
        for line in text.splitlines():
            if not CUT_RE.match(line):
                continue
            m = FEED_RE.search(line)
            if m is not None:
                value = float(m.group(1))
                self.assertNotEqual(value, active, line)
                active = value
        self.assertEqual(active, 20000.0)


if __name__ == "__main__":
    unittest.main()
