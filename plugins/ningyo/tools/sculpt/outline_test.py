"""Tests how the points for fitting the body reference are chosen (outline.py). Runs on the standard library only.

Usage: uv run python -m unittest discover -s tools/sculpt -p '*_test.py'
"""

import unittest

from outline import aims, outside

ARM = {"UpperArm": (0.12, 1.30), "LowerArm": (0.30, 1.16), "Hand": (0.48, 1.00)}
WANT = {"neck": (0, 1.35, 0)} | {s + b: (sign * x, y, 0) for s, sign in (("left", 1), ("right", -1)) for b, (x, y) in (ARM | {"UpperLeg": (0.08, 0.87)}).items()}


def half(y):
    """Half of the torso width. It differs at each height, so the value shows at which height it was measured. From 1.2 up, the torso appears joined to the arms."""
    return 0.24 if y >= 1.2 else 0.08 + (y - 0.9) * 0.1


class Figure:
    """A figure with a fixed shape, in place of a design sheet."""

    def row(self, view, y, _):
        if view == "left":
            return [(-0.09, 0.08)] if y > 0.8 else [(-0.05, 0.06)] if y > 0.115 else [(-0.05, 0.12)]  # the lower part reaches the shoe
        if y > 0.8:
            return [(-half(y), half(y))]
        return [(-0.13, -0.03), (0.03, 0.13)] if y < 0.55 else [(-0.2, 0.2)]  # from 0.55 up, it is inside the hem

    def column(self, _, x, low, high):
        middle = (low + high) / 2
        return [(middle - 0.03, middle + 0.03)]

    def bare(self, _, x, low, high):
        return 1.0 if abs(x) > 0.325 else 0.2  # the elbow side is covered by the sleeve

    def skin(self, *_):
        return [(-0.04, 0.04)]


FIT = {"legs": {"range": [0.2, 0.5]}, "torso": {"range": [0.96, 1.07], "cloth": 0.01}, "upper_arms": {"range": [0.2, 0.3]}, "forearms": {"range": [0.36, 0.45]}}
widths = lambda fit: [a for a in aims(Figure(), WANT, fit) if a.pick == "torso" and a.axis == 0]


class Trunk(unittest.TestCase):
    def test_width_points_come_from_every_height_of_the_torso_section(self):
        self.assertEqual(sorted({round(a.at, 6) for a in widths(FIT)}), [0.96, 0.98, 1.0, 1.02, 1.04, 1.06])

    def test_width_target_is_the_clothes_width_at_that_height_minus_the_thickness(self):
        for a in widths(FIT):
            self.assertAlmostEqual(a.target, a.sign * (half(a.at) - 0.01))
            self.assertTrue(a.inside)

    def test_changing_the_arm_sections_does_not_change_the_torso_width_points(self):
        self.assertEqual(widths(FIT), widths({"torso": FIT["torso"]}))
        self.assertEqual(widths({k: v for k, v in FIT.items() if k != "torso"}), [])

    def test_width_is_not_fitted_at_heights_where_the_arms_appear_joined(self):
        self.assertEqual({round(a.at, 6) for a in widths({"torso": {"range": [1.16, 1.23]}})}, {1.16, 1.18})


class Outside(unittest.TestCase):
    def test_legs_are_measured_outside_the_sections_without_hems_and_shoes(self):
        parts = {"shins": {"kind": "skin", "height": [0.1, 0.8]}, "shoes": {"kind": "clothes", "height": [0, 0.3]}, "neck": {"kind": "skin", "height": [1.2, 1.4]}}
        found = list(outside(Figure(), WANT, FIT, parts))
        self.assertEqual({a.part for a in found}, {"shins"})
        self.assertEqual(sorted({round(a.at, 6) for a in found}), [0.12, 0.13, 0.14, 0.15, 0.16, 0.17, 0.18, 0.5, 0.51, 0.52, 0.53, 0.54])

    def test_forearms_are_measured_where_skin_shows_by_distance_from_the_middle(self):
        found = list(outside(Figure(), WANT, FIT, {"arms": {"kind": "skin", "height": [1.0, 1.16]}}))
        self.assertEqual({a.part for a in found}, {"arms"})
        self.assertEqual(sorted({round(abs(a.at), 6) for a in found}), [0.33, 0.34, 0.46, 0.47])


if __name__ == "__main__":
    unittest.main()
