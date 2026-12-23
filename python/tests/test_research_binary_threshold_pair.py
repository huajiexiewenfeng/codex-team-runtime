"""Complete observations at an exact rate-gap threshold and one basis point above."""
from copy import deepcopy
from fractions import Fraction
import unittest

from codex_team_context.research_front import binary


class TestBinaryThresholdPair(unittest.TestCase):
    def check_pair(self, direction, counts, boundary_bps):
        high, low = direction.split(">")
        gap = Fraction(*counts[high]) - Fraction(*counts[low])
        self.assertEqual(gap, Fraction(boundary_bps, 10_000))
        self.assertLess(gap, Fraction(boundary_bps + 1, 10_000))

        rows = [
            {"ref": f"{group}-{index}", "group": group, "value": int(index < positives)}
            for group, (positives, total) in counts.items()
            for index in range(total)
        ]
        original = deepcopy(rows)
        base = dict(template="binary-rate-v1", question="Does the gap reach the threshold?",
                    hypothesis="At or above", alternative="Below", falsifier="Smaller gap",
                    baseline="Complete observations", direction=direction, minKnown=5)
        for bps, expected in ((boundary_bps, "supports"), (boundary_bps + 1, "against")):
            with self.subTest(direction=direction, bps=bps):
                plan = dict(base, minGapBps=bps)
                before = deepcopy(plan)
                result = binary(plan, rows)
                self.assertEqual(plan, before)
                self.assertEqual(rows, original)
                for group, (positives, total) in counts.items():
                    observed = result["B0"][group]
                    self.assertEqual(observed["missing"], [])
                    self.assertEqual(observed["known"], total)
                    self.assertGreaterEqual(observed["known"], plan["minKnown"])
                    self.assertEqual(len(observed["positive"]), positives)
                self.assertEqual(result["B1"]["gapBounds"], [float(gap), float(gap)])
                self.assertEqual(result["B1"]["signal"], expected)

    def test_subtraction_rounds_below_boundary(self):
        self.assertLess(7 / 10 - 3 / 5, 1_000 / 10_000)
        self.check_pair("A>B", {"A": (7, 10), "B": (3, 5)}, 1_000)

    def test_reverse_direction_exact_binary_fractions(self):
        self.check_pair("B>A", {"A": (1, 8), "B": (11, 16)}, 5_625)
