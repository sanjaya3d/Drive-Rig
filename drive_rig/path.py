# SPDX-License-Identifier: GPL-3.0-or-later
"""Path maths for Follow Path (plain Python, no Blender needed).

A path is a polyline: a list of (x, y, z) points, optionally closed. The sampler walks along it by
arc length, so the vehicle moves at the speed the chosen easing gives, however the curve's points are
spaced. The heading is the horizontal direction of travel.
"""

import bisect
import math

EASE_MODES = ('LINEAR', 'EASE_IN_OUT', 'EASE_IN', 'EASE_OUT')


class PathError(Exception):
    """The path cannot be used (too short, all points equal, ...)."""


def ease(mode, t):
    """Map time 0..1 to distance 0..1."""
    t = max(0.0, min(1.0, t))
    if mode == 'EASE_IN_OUT':
        return t * t * (3.0 - 2.0 * t)
    if mode == 'EASE_IN':
        return t * t
    if mode == 'EASE_OUT':
        return 1.0 - (1.0 - t) * (1.0 - t)
    return t


def bezier_point(p0, p1, p2, p3, t):
    """Point on a cubic Bezier segment (control points are (x, y, z) tuples)."""
    u = 1.0 - t
    a, b, c, d = u * u * u, 3.0 * u * u * t, 3.0 * u * t * t, t * t * t
    return tuple(a * p0[i] + b * p1[i] + c * p2[i] + d * p3[i] for i in range(3))


def sample_bezier_spline(points, closed, steps=24):
    """Polyline for a Bezier spline.

    points: one (co, handle_left, handle_right) triple of (x, y, z) tuples per control point.
    """
    count = len(points)
    if count < 2:
        raise PathError("The curve needs at least two points.")
    segments = count if closed else count - 1
    out = []
    for i in range(segments):
        a = points[i]
        b = points[(i + 1) % count]
        for k in range(steps):
            out.append(bezier_point(a[0], a[2], b[1], b[0], k / steps))
    if not closed:
        out.append(points[-1][0])
    return out


def _prepare(points, closed):
    pts = [tuple(p) for p in points]
    if closed:
        pts.append(pts[0])
    cumulative = [0.0]
    for a, b in zip(pts, pts[1:]):
        cumulative.append(cumulative[-1] + math.dist(a, b))
    return pts, cumulative


def _point_at(pts, cumulative, s, closed):
    total = cumulative[-1]
    s = s % total if closed else min(max(s, 0.0), total)
    i = min(bisect.bisect_right(cumulative, s) - 1, len(pts) - 2)
    seg = cumulative[i + 1] - cumulative[i]
    f = 0.0 if seg <= 0.0 else (s - cumulative[i]) / seg
    a, b = pts[i], pts[i + 1]
    return tuple(a[k] + (b[k] - a[k]) * f for k in range(3))


def path_length(points, closed):
    return _prepare(points, closed)[1][-1]


def _heading_at(pts, cumulative, s, delta, closed, last):
    """Unit horizontal direction of travel at distance s (keeps `last` where the path goes straight up or down)."""
    ahead = _point_at(pts, cumulative, s + delta, closed)
    behind = _point_at(pts, cumulative, s - delta, closed)
    hx, hy = ahead[0] - behind[0], ahead[1] - behind[1]
    norm = math.hypot(hx, hy)
    if norm < 1e-12:
        return last if last is not None else (0.0, 1.0)
    return (hx / norm, hy / norm)


def _prepare_path(points, reverse):
    points = list(points)
    if len(points) < 2:
        raise PathError("The curve needs at least two points.")
    if reverse:
        points.reverse()
    return points


def _look_distance(total, pts):
    """How far ahead and behind to look for the direction of travel. A few segments' worth smooths out the tiny
    kinks of a polyline (so the steering baked from it does not ripple); on a circular arc the chord across a
    symmetric window still points exactly along the tangent, so this costs no accuracy there."""
    mean_segment = total / (len(pts) - 1)
    return min(max(total * 0.004, 2.5 * mean_segment), 0.05 * total)


def driven_length(points, closed, laps=1, start_distance=0.0):
    """How far the vehicle drives: the whole path (times the laps on a closed one), less the start distance on an open one."""
    total = path_length(points, closed)
    if closed:
        return total * max(1, int(laps))
    return total - min(max(start_distance, 0.0), total)


def sample_path(points, closed, count, ease_mode='LINEAR', reverse=False, laps=1, offset=0.0, start_distance=0.0):
    """Positions and headings for `count` frames along a path.

    Returns a list of ((x, y, z), (hx, hy)): the point on the path (moved sideways by `offset`, + = to the
    right of the direction of travel) and the unit horizontal direction of travel.

    ease_mode: how the speed varies over time (see EASE_MODES).
    reverse: travel the path backwards.
    laps: how many times a closed path is driven round (ignored for open paths).
    start_distance: where along the path the vehicle sets off, as a distance from the start. On an open path it
        drives from there to the end; on a closed one it sets off from that point and finishes back at it.
    """
    if count < 2:
        raise PathError("The frame range needs at least two frames.")
    pts, cumulative = _prepare(_prepare_path(points, reverse), closed)
    total = cumulative[-1]
    if total < 1e-9:
        raise PathError("The curve has no length (all its points are in the same place).")
    laps = max(1, int(laps)) if closed else 1
    start = start_distance % total if closed else min(max(start_distance, 0.0), total)
    span = total * laps if closed else total - start
    delta = _look_distance(total, pts)

    samples = []
    last_heading = None
    for i in range(count):
        s = start + ease(ease_mode, i / (count - 1)) * span
        p = _point_at(pts, cumulative, s, closed)
        heading = _heading_at(pts, cumulative, s, delta, closed, last_heading)
        last_heading = heading
        if offset:
            p = (p[0] + heading[1] * offset, p[1] - heading[0] * offset, p[2])
        samples.append((p, heading))
    return samples


def sample_fixed(points, closed, factor, reverse=False, offset=0.0):
    """One fixed place on the path: factor 0 = the start, 1 = the end (on a closed path 1 is back at the start).

    Returns ((x, y, z), (hx, hy)) like one entry of sample_path.
    """
    pts, cumulative = _prepare(_prepare_path(points, reverse), closed)
    total = cumulative[-1]
    if total < 1e-9:
        raise PathError("The curve has no length (all its points are in the same place).")
    s = max(0.0, min(1.0, factor)) * total
    p = _point_at(pts, cumulative, s, closed)
    heading = _heading_at(pts, cumulative, s, _look_distance(total, pts), closed, None)
    if offset:
        p = (p[0] + heading[1] * offset, p[1] - heading[0] * offset, p[2])
    return p, heading
