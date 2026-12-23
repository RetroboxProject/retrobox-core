#!/usr/bin/env python3
"""Build a static, condensed and rounded instance of a TrueType variable font.

Every convex corner of every glyph is replaced by an arc. A stroke that ends in a
flat cut has two of those corners, so with a radius of half the stem (or more) the
cut becomes a round terminal. Advance widths, kerning and vertical metrics are kept.
"""

import argparse
import math

from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.removeOverlaps import removeOverlaps
from fontTools.varLib.instancer import instantiateVariableFont

ARC_HANDLE = 0.5523  # handle length that makes a cubic follow a quarter of a circle
MAX_CURVE_ERROR = 0.6  # font units
SAMPLES = 24  # to measure the length of a curve


def lerp(start, end, factor):
    """Return the point at `factor` of the way from `start` to `end`."""
    return (start[0] + (end[0] - start[0]) * factor, start[1] + (end[1] - start[1]) * factor)


def split(segment, factor):
    """Split a line (2 points) or a quadratic (3 points) at `factor`."""
    if len(segment) == 2:
        middle = lerp(segment[0], segment[1], factor)
        return (segment[0], middle), (middle, segment[1])
    first = lerp(segment[0], segment[1], factor)
    second = lerp(segment[1], segment[2], factor)
    middle = lerp(first, second, factor)
    return (segment[0], first, middle), (middle, second, segment[2])


def cumulative_lengths(segment):
    """Return the length of the segment from its start to each sample."""
    lengths = [0.0]
    previous = segment[0]
    for index in range(1, SAMPLES + 1):
        point = split(segment, index / SAMPLES)[0][-1]
        lengths.append(lengths[-1] + math.dist(previous, point))
        previous = point
    return lengths


def factor_at(segment, distance):
    """Return the parameter of the point at `distance` along the segment."""
    lengths = cumulative_lengths(segment)
    for index in range(1, SAMPLES + 1):
        if lengths[index] >= distance:
            step = lengths[index] - lengths[index - 1]
            part = (distance - lengths[index - 1]) / step if step else 0.0
            return (index - 1 + part) / SAMPLES
    return 1.0


def contours_of(font, glyph_name):
    """Return the contours of a glyph as lists of lines and quadratics."""
    glyph_set = font.getGlyphSet()
    pen = DecomposingRecordingPen(glyph_set)
    glyph_set[glyph_name].draw(pen)
    contours, current, start, point = [], [], None, None
    for operator, points in pen.value:
        if operator == "moveTo":
            current, start, point = [], points[0], points[0]
        elif operator == "lineTo":
            current.append((point, points[0]))
            point = points[0]
        elif operator == "qCurveTo":
            if points[-1] is None:  # a contour without on-curve points
                points = points[:-1]
                start = point = lerp(points[-1], points[0], 0.5)
                points = points + (start,)
            for index, control in enumerate(points[:-1]):
                last = index == len(points) - 2
                end = points[-1] if last else lerp(control, points[index + 1], 0.5)
                current.append((point, control, end))
                point = end
        elif operator == "closePath":
            if point != start:
                current.append((point, start))
            contours.append([seg for seg in current if math.dist(seg[0], seg[-1]) > 0.01])
    return [contour for contour in contours if len(contour) > 1]


def turn(before, after):
    """Return the signed angle (degrees) between the end of a segment and the next one."""
    x_in, y_in = before[-1][0] - before[-2][0], before[-1][1] - before[-2][1]
    x_out, y_out = after[1][0] - after[0][0], after[1][1] - after[0][1]
    return math.degrees(math.atan2(x_in * y_out - y_in * x_out, x_in * x_out + y_in * y_out))


def round_contour(contour, radius, min_angle):
    """Return the contour with its convex corners cut, and the arcs that join them."""
    count = len(contour)
    # the ink is at the right of the outline in TrueType, so a convex corner turns right
    corners = [turn(contour[i - 1], contour[i]) < -min_angle for i in range(count)]
    lengths = [cumulative_lengths(segment)[-1] for segment in contour]

    def room(index):
        both = corners[index] and corners[(index + 1) % count]
        return lengths[index] * (0.5 if both else 0.9)

    cuts = [min(radius, room(i - 1), room(i)) if corners[i] else 0.0 for i in range(count)]
    trimmed = []
    for index, segment in enumerate(contour):
        head, tail = cuts[index], cuts[(index + 1) % count]
        if head + tail >= lengths[index] - 0.5:  # nothing is left between both arcs
            middle = split(segment, factor_at(segment, head))[0][-1]
            trimmed.append((middle, middle))
            continue
        if tail:
            segment = split(segment, factor_at(segment, lengths[index] - tail))[0]
        if head:
            segment = split(segment, factor_at(segment, head))[1]
        trimmed.append(segment)
    return trimmed, [contour[i][0] if cuts[i] else None for i in range(count)]


def draw_contour(pen, segments, corners):
    """Draw the cut segments, with an arc at each corner that was cut."""
    pen.moveTo(segments[0][0])
    for index, segment in enumerate(segments):
        if segment[0] != segment[-1]:
            if len(segment) == 2:
                pen.lineTo(segment[1])
            else:
                pen.qCurveTo(*segment[1:])
        following = (index + 1) % len(segments)
        corner = corners[following]
        if corner is not None:
            end = segments[following][0]
            pen.curveTo(lerp(segment[-1], corner, ARC_HANDLE), lerp(end, corner, ARC_HANDLE), end)
    pen.closePath()


def round_font(font, radius, min_angle):
    """Round every glyph of a static font, in place."""
    names = [name for name in font.getGlyphOrder() if font["glyf"][name].numberOfContours]
    removeOverlaps(font, names)
    rounded = {}
    for name in names:
        glyph_pen = TTGlyphPen(None)
        pen = Cu2QuPen(glyph_pen, MAX_CURVE_ERROR)
        for contour in contours_of(font, name):
            draw_contour(pen, *round_contour(contour, radius, min_angle))
        rounded[name] = glyph_pen.glyph()
    for name, glyph in rounded.items():
        font["glyf"][name] = glyph
        glyph.recalcBounds(font["glyf"])
        font["hmtx"][name] = (font["hmtx"][name][0], getattr(glyph, "xMin", 0))


def rename(font, family, credit):
    """Give the font a name of its own, keeping the copyright and the license."""
    table = font["name"]
    postscript = family.replace(" ", "") + "-Regular"
    for name_id in (16, 17, 21, 22, 25):
        table.removeNames(nameID=name_id)
    values = {1: family, 2: "Regular", 3: postscript, 4: family, 6: postscript, 10: credit}
    for name_id, value in values.items():
        table.removeNames(nameID=name_id)
        table.setName(value, name_id, 3, 1, 0x409)
    if "STAT" in font:
        del font["STAT"]


def parse_axis(text):
    """Turn `wdth=75` into a pair."""
    tag, value = text.split("=")
    return tag, float(value)


def main():
    """Command line."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source")
    parser.add_argument("output")
    parser.add_argument("--axis", type=parse_axis, action="append", required=True)
    parser.add_argument("--family", required=True)
    parser.add_argument("--radius", type=float, default=40, help="font units")
    parser.add_argument("--min-angle", type=float, default=25, help="degrees")
    args = parser.parse_args()

    font = instantiateVariableFont(TTFont(args.source), dict(args.axis))
    original = font["name"].getDebugName(16) or font["name"].getDebugName(1)
    credit = f"Modified from {original}: condensed, with rounded corners."
    round_font(font, args.radius, args.min_angle)
    rename(font, args.family, credit)
    font["OS/2"].usWidthClass = 3
    font.save(args.output)


if __name__ == "__main__":
    main()
