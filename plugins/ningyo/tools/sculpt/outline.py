"""Chooses the points of the design sheet outline that the body reference is fitted to. Used by the tool that fits the body reference (fit.py).

Which end at which height is fitted to where depends only on the design sheets, the bones and the settings, not on the shape of the reference.
It is written with the standard library only, so that it can be tested without installing dependencies (the test is outline_test.py).
"""

import math
from typing import NamedTuple

SIDES = ("left", "right")
STEP = 0.02


class Aim(NamedTuple):
    """One point where an end of a cross section of the reference is fitted to the outline of the design sheet. Lengths are in m."""

    part: str  # body part
    pick: str  # the set of vertices in which to look for the end. For a part with a left and a right, write it like "legs left"
    axis: int  # the axis to fit (0: left-right, 1: up-down, 2: front-back)
    sign: int  # which side of the axis the end is on
    at: float  # position of the cross section, measured along the axis in by
    target: float
    weight: float
    inside: bool = False  # fit only when it sticks out
    by: int = 1


def steps(low, high):
    """Positions every 2cm from low up to just before high. When the distance divides evenly, high may also be included because of rounding error (same as arange in numpy)."""
    return [low + i * STEP for i in range(math.ceil((high - low) / STEP))]


def between(x, points):
    """The y at x of the polyline points ([(x, y)], in increasing order of x). Outside it, the value of the end."""
    if x <= points[0][0]:
        return points[0][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


def legs(drawing, ys, cloth=0):
    for y in ys:
        two = [q for q in drawing.row("front", y, 0.25) if q[1] - q[0] > 0.04]
        if len(two) == 2:
            for s, (a, b) in zip(("right", "left"), two):
                yield Aim("legs", f"legs {s}", 0, -1, y, a + cloth, 30, cloth > 0)
                yield Aim("legs", f"legs {s}", 0, 1, y, b - cloth, 30, cloth > 0)
        one = [q for q in drawing.row("left", y, 0.20) if q[1] - q[0] > 0.04]
        if len(one) == 1:  # in the view of the character's left, the front is on the left of the image
            for s in SIDES:
                yield Aim("legs", f"legs {s}", 2, 1, y, -one[0][0] - cloth, 15, cloth > 0)
                yield Aim("legs", f"legs {s}", 2, -1, y, -one[0][1] + cloth, 15, cloth > 0)


def trunk(drawing, ys, cloth=0, widths=()):
    """With widths measured by hand, [(height, width of the body without clothes)], the width is not read from the drawing. The depth always is."""
    for y, width in widths:
        for sign in (1, -1):
            yield Aim("torso", "torso", 0, sign, y, sign * width / 2, 20)
    for y in ys:
        side = [q for q in drawing.row("left", y, 0.25) if q[1] - q[0] > 0.10]
        if len(side) == 1:
            yield Aim("torso", "torso", 2, 1, y, -side[0][0] - cloth, 20, cloth > 0)
            yield Aim("torso", "torso", 2, -1, y, -side[0][1] + cloth, 20, cloth > 0)
        front = [] if widths else [q for q in drawing.row("front", y, 0.25) if q[0] < 0 < q[1]]
        if front and front[0][1] - front[0][0] < 0.27:  # the width is used only at heights where the arms appear apart from the body
            yield Aim("torso", "torso", 0, 1, y, front[0][1] - cloth, 20, cloth > 0)
            yield Aim("torso", "torso", 0, -1, y, front[0][0] + cloth, 20, cloth > 0)


def arm_line(want, s):
    """The line that connects the shoulder, elbow and wrist. [(distance from the middle, height)]"""
    return [(abs(want[s + b][0]), want[s + b][1]) for b in ("UpperArm", "LowerArm", "Hand")]


def arms(drawing, want, part, xs, cloth=0):
    """The arms are fitted at each distance from the middle."""
    for x in xs:
        for s, sign in zip(SIDES, (1, -1)):
            y = between(x, arm_line(want, s))
            hit = [q for q in drawing.column("front", sign * x, y - 0.09, y + 0.09) if q[0] < y < q[1]]
            if hit and hit[0][1] - hit[0][0] < 0.14:
                yield Aim(part, f"arms {s}", 1, 1, sign * x, hit[0][1] - cloth, 20, cloth > 0, by=0)
                yield Aim(part, f"arms {s}", 1, -1, sign * x, hit[0][0] + cloth, 20, cloth > 0, by=0)


def checked(fit):
    """The widths of the torso measured by hand. Stops with the reason when they cannot be used."""
    for part in fit:
        assert part == "torso" or "widths" not in fit[part], f"{part} of body.fit has widths, but only torso can have them"
    torso = fit.get("torso", {})
    widths = torso.get("widths", ())
    for y, width in widths:
        low, high = torso["range"]
        assert low <= y <= high, f"the height {y} in widths of body.fit is outside the range of torso, {low} to {high}"
        assert width > 0, f"the width {width} at the height {y} in widths of body.fit is not larger than 0"
    return widths


def aims(drawing, want, fit):
    """List the points to fit. want has the bone positions, and fit is body.fit of the settings.

    For each body part, fit has the section to fit (range) and the thickness of the cloth that covers it (cloth). Without cloth, the reference fits the outline exactly. With cloth, it is kept inside.
    The torso can also have widths measured by hand (widths), for where hair or a bow hides its outline.
    Parts that are not in the settings are not fitted.
    """
    widths = checked(fit)
    span = lambda part: (steps(*fit[part]["range"]), fit[part].get("cloth", 0)) if part in fit else ((), 0)
    yield from legs(drawing, *span("legs"))
    yield from trunk(drawing, *span("torso"), widths)
    for part in ("upper_arms", "forearms"):
        xs, cloth = span(part)
        yield from arms(drawing, want, part, xs, cloth)
    neck = want["neck"][1]
    for y in (neck + 0.047, neck + 0.053):  # neck: the skin visible between the hair and the collar
        hit = [q for q in drawing.skin("front", y, 0.10) if q[0] < 0 < q[1]]
        if hit:
            yield Aim("neck", "neck", 0, 1, y, hit[0][1], 30)
            yield Aim("neck", "neck", 0, -1, y, hit[0][0], 30)
    ys, cloth = span("chest")
    for y in ys:  # The front of the chest is where the clothes are tightest. The body supports the clothes there, so fit exactly to the outline moved inside by the thickness
        side = [q for q in drawing.row("left", y, 0.25) if q[1] - q[0] > 0.10]
        if len(side) == 1:
            yield Aim("chest", "torso", 2, 1, y, -side[0][0] - cloth, 15)
    xs, cloth = span("shoulders")
    for x in xs:  # the shoulders are kept below the upper line of the clothes, at each distance from the middle
        for s, sign in zip(SIDES, (1, -1)):
            hit = drawing.column("front", sign * x, neck - 0.138, neck + 0.032)
            if hit:
                yield Aim("shoulders", f"shoulders {s}", 1, 1, sign * x, hit[-1 if hit[-1][1] > hit[0][1] else 0][1] - cloth, 25, cloth > 0, by=0)


def bare_legs(drawing, bottom, top):
    """The heights between bottom and top where the line of the leg is directly visible. Every 1cm.

    The width changes suddenly where a hem or a shoe covers the leg, so split there and take the longest continuous part.
    """
    found, last = [[]], None
    for i in range(math.ceil((top - bottom) * 100)):
        y = bottom + i / 100
        two = [b - a for a, b in drawing.row("front", y, 0.25) if b - a > 0.04]
        one = [b - a for a, b in drawing.row("left", y, 0.20) if b - a > 0.04]
        wide = [*two, *one] if (len(two), len(one)) == (2, 1) else None
        if not (wide and last and all(abs(a / b - 1) < 0.15 for a, b in zip(wide, last))):
            found.append([])
        if wide:
            found[-1].append(y)
        last = wide
    return max(found, key=len)


def outside(drawing, want, fit, parts):
    """The points where skin or thin cloth is visible but which are not in the ranges to fit. Every 1cm. They are not used for fitting. They are measured only to show the error.

    The visible places are read from the heights of the `skin` parts in body.parts of the settings, and the part names come from there too. The names are free, so whether a part is a leg or a forearm is decided by the heights of the bones.
    The heights in the settings also include cuffs, hems and shoes. So the legs are limited to where the width does not change suddenly, and the forearms to where the color is skin from end to end. The neck is always fitted where it is visible.
    """
    shown = {name: p["height"] for name, p in parts.items() if p["kind"] == "skin" and "height" in p}
    free = lambda at, part: part not in fit or all(abs(at - q) > STEP * 0.75 for q in steps(*fit[part]["range"]))
    _, (elbow, high), (wrist, low) = arm_line(want, "left")
    for name, (bottom, top) in shown.items():
        if top <= want["leftUpperLeg"][1]:
            yield from (a._replace(part=name) for a in legs(drawing, [y for y in bare_legs(drawing, bottom, top) if free(y, "legs")]))
        elif low <= bottom and top <= high:
            start, end = (between(y, [(low, wrist), (high, elbow)]) for y in (top, bottom))
            xs = [x for i in range(math.ceil((end - start) * 100)) if free(x := start + i / 100, "forearms")]
            pairs = zip(*[arms(drawing, want, name, xs)] * 2)  # the upper and lower end of each cross section
            yield from (a for upper, lower in pairs if drawing.bare("front", upper.at, lower.target, upper.target) > 0.85 for a in (upper, lower))
