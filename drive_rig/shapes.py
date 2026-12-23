# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometry of the controller shapes (custom bone shapes).

Everything here is plain Python: each function returns (vertices, edges) for a wire-only mesh.
The shapes are drawn in the *local space of the bone they are assigned to*:

- horizontal bones (Root, Body, SteerCtrl, Wheel): X = right, Y = forward, Z = up
- Ground bones are vertical: local Y = up, local X = world X, local Z = -world Y
- Coil bones point down towards the suspension, their local Y is the spring axis

The controllers are drawn outside the vehicle's body (on the ground around it, above the roof and
beside each wheel) so they stay visible when the viewport does not show them through the car.
All shapes are my own designs for Drive-Rig.
"""

import math


class _Wire:
    """Tiny helper that collects vertices and edges."""

    def __init__(self):
        self.verts = []
        self.edges = []

    def vert(self, p):
        self.verts.append((float(p[0]), float(p[1]), float(p[2])))
        return len(self.verts) - 1

    def line(self, a, b):
        self.edges.append((self.vert(a), self.vert(b)))

    def polyline(self, points, closed=False):
        ids = [self.vert(p) for p in points]
        self.edges.extend(zip(ids, ids[1:]))
        if closed and len(ids) > 2:
            self.edges.append((ids[-1], ids[0]))

    def result(self):
        return list(self.verts), list(self.edges)


def translate(shape, dx=0.0, dy=0.0, dz=0.0):
    """Move a (vertices, edges) shape."""
    verts, edges = shape
    return [(x + dx, y + dy, z + dz) for x, y, z in verts], list(edges)


# ---------------------------------------------------------------------------
# 2D building blocks (XY plane, z = 0)
# ---------------------------------------------------------------------------

def _arc_points(cx, cy, rho, a0_deg, a1_deg, steps):
    """Points along a circular arc, from a0 to a1 (degrees, counter-clockwise from +X)."""
    out = []
    for i in range(steps + 1):
        a = math.radians(a0_deg + (a1_deg - a0_deg) * i / steps)
        out.append((cx + rho * math.cos(a), cy + rho * math.sin(a)))
    return out


def _arrowhead(tip, tangent, size):
    """The two barb end points of an arrowhead at `tip` pointing along `tangent` (2D)."""
    tx, ty = tangent
    norm = math.hypot(tx, ty)
    tx, ty = tx / norm, ty / norm
    nx, ny = -ty, tx
    bx, by = tip[0] - tx * size, tip[1] - ty * size
    return (bx + nx * 0.6 * size, by + ny * 0.6 * size), (bx - nx * 0.6 * size, by - ny * 0.6 * size)


def _rounded_rect(half_x, half_y, radius, steps=6):
    """Rounded rectangle outline (x, y points, counter-clockwise, starting at the bottom edge)."""
    r = max(1e-6, min(radius, half_x * 0.95, half_y * 0.95))
    corners = ((half_x - r, -half_y + r, -90), (half_x - r, half_y - r, 0),
               (-half_x + r, half_y - r, 90), (-half_x + r, -half_y + r, 180))
    pts = []
    for cx, cy, start in corners:
        pts.extend(_arc_points(cx, cy, r, start, start + 90, steps))
    return pts


def _chamfered_rect(half_x, half_y, cut):
    """Rectangle with cut corners, as (x, y) points, counter-clockwise."""
    c = max(0.0, min(cut, half_x * 0.9, half_y * 0.9))
    return [(-half_x + c, -half_y), (half_x - c, -half_y), (half_x, -half_y + c), (half_x, half_y - c),
            (half_x - c, half_y), (-half_x + c, half_y), (-half_x, half_y - c), (-half_x, -half_y + c)]


def _block_arrow(wire, tail, direction, length, width):
    """A hollow block arrow (outline) in the XY plane.

    `tail` is the middle of the tail edge, `direction` a 2D vector, `width` the arrow head's width.
    """
    dx, dy = direction
    norm = math.hypot(dx, dy)
    ux, uy = dx / norm, dy / norm
    nx, ny = -uy, ux
    head_len = min(0.45 * length, 0.9 * width)
    shaft = 0.26 * width
    half = 0.5 * width

    def p(along, across):
        return (tail[0] + ux * along + nx * across, tail[1] + uy * along + ny * across, 0.0)

    wire.polyline([p(0.0, -shaft), p(length - head_len, -shaft), p(length - head_len, -half), p(length, 0.0),
                   p(length - head_len, half), p(length - head_len, shaft), p(0.0, shaft)], closed=True)


def _curved_arrow(wire, cx, cy, rho, a0_deg, a1_deg, head, steps=12):
    """Arc from a0 to a1 with an arrowhead at a1 (travelling counter-clockwise if a1 > a0)."""
    pts = _arc_points(cx, cy, rho, a0_deg, a1_deg, steps)
    wire.polyline([(x, y, 0.0) for x, y in pts])
    a = math.radians(a1_deg)
    sign = 1.0 if a1_deg >= a0_deg else -1.0
    tangent = (-math.sin(a) * sign, math.cos(a) * sign)
    barb1, barb2 = _arrowhead(pts[-1], tangent, head)
    wire.line((pts[-1][0], pts[-1][1], 0.0), (barb1[0], barb1[1], 0.0))
    wire.line((pts[-1][0], pts[-1][1], 0.0), (barb2[0], barb2[1], 0.0))


# ---------------------------------------------------------------------------
# Shapes
# ---------------------------------------------------------------------------

def root_outline(half_w, half_l, r):
    """Big rounded outline on the ground around the vehicle, with move and rotate arrows.

    XY plane, z = 0. half_w / half_l are the outline's half sizes, r the wheel radius (sets the sizes of
    the arrows). A block arrow points forward from the front edge, a smaller one backward from the rear
    edge, and two curved arrows at opposite corners show rotation.
    """
    w = _Wire()
    corner = min(1.1 * r, 0.3 * min(half_w, half_l))
    w.polyline([(x, y, 0.0) for x, y in _rounded_rect(half_w, half_l, corner)], closed=True)
    _block_arrow(w, (0.0, half_l), (0.0, 1.0), 1.9 * r, 1.3 * r)
    _block_arrow(w, (0.0, -half_l), (0.0, -1.0), 1.4 * r, 1.3 * r)
    rho = corner + 0.8 * r
    _curved_arrow(w, -(half_w - corner), half_l - corner, rho, 100.0, 170.0, 0.45 * r)
    _curved_arrow(w, half_w - corner, -(half_l - corner), rho, 280.0, 350.0, 0.45 * r)
    return w.result()


def steering_wheel(radius):
    """Steering-wheel icon lying flat (XY plane), for the SteerCtrl bone above the roof.

    A double ring with a hub and three spokes (the top one, towards the front, is left open) and a marker at
    the front. Curved arrows outside show the two turning directions. Rotating the bone about its local Z
    (up) steers; positive rotation turns left.
    """
    w = _Wire()
    segs = 48
    for k in (1.0, 0.80):
        w.polyline([(radius * k * math.cos(2 * math.pi * i / segs), radius * k * math.sin(2 * math.pi * i / segs), 0.0)
                    for i in range(segs)], closed=True)
    hub = 0.22 * radius
    w.polyline([(hub * math.cos(2 * math.pi * i / 16), hub * math.sin(2 * math.pi * i / 16), 0.0)
                for i in range(16)], closed=True)
    for angle in (0.0, 180.0, 270.0):                      # right, left and back spokes
        a = math.radians(angle)
        w.line((hub * math.cos(a), hub * math.sin(a), 0.0),
               (0.80 * radius * math.cos(a), 0.80 * radius * math.sin(a), 0.0))
    # front marker (a small triangle outside the ring, pointing forward)
    w.polyline([(-0.12 * radius, 1.10 * radius, 0.0), (0.12 * radius, 1.10 * radius, 0.0),
                (0.0, 1.32 * radius, 0.0)], closed=True)
    # turn arrows: left (counter-clockwise) and right (clockwise)
    _curved_arrow(w, 0.0, 0.0, 1.55 * radius, 105.0, 160.0, 0.30 * radius)
    _curved_arrow(w, 0.0, 0.0, 1.55 * radius, 75.0, 20.0, 0.30 * radius)
    return w.result()


def wheel_arrows(radius, x_offset):
    """Circular arrows around a wheel, in the bone's YZ plane at x = x_offset (put it on the outer side).

    A thin ring plus two curved arrows that point the way the wheel turns when the vehicle drives forward
    (the top moves towards +Y). Because the bone spins with the wheel, the arrows turn with it.
    """
    w = _Wire()

    def at(rho, deg):
        a = math.radians(deg)
        return (x_offset, rho * math.cos(a), rho * math.sin(a))

    segs = 48
    w.polyline([at(radius, 360.0 * i / segs) for i in range(segs)], closed=True)
    rho = 1.22 * radius
    head = 0.30 * radius
    for start, end in ((135.0, 40.0), (315.0, 220.0)):     # decreasing angle = forward spin
        steps = 14
        pts = [at(rho, start + (end - start) * i / steps) for i in range(steps + 1)]
        w.polyline(pts)
        a = math.radians(end)
        tangent = (math.sin(a), -math.cos(a))               # direction of decreasing angle, in (y, z)
        tip = (pts[-1][1], pts[-1][2])
        barb1, barb2 = _arrowhead(tip, tangent, head)
        w.line(pts[-1], (x_offset, barb1[0], barb1[1]))
        w.line(pts[-1], (x_offset, barb2[0], barb2[1]))
    return w.result()


def coil_spring(turns=6, points_per_turn=14, lead=0.08):
    """Unit coil spring: axis along +Y from 0 to 1, radius 1 in the XZ plane.

    Scale X/Z with the coil radius and Y with the rest length. When the bone is stretched along Y
    the coil stretches with it.
    """
    n = turns * points_per_turn
    pts = [(0.0, 0.0, 0.0), (0.0, lead, 0.0)]
    for i in range(n + 1):
        u = i / n
        angle = 2.0 * math.pi * turns * u
        pts.append((math.cos(angle), lead + (1.0 - 2.0 * lead) * u, math.sin(angle)))
    pts += [(0.0, 1.0 - lead, 0.0), (0.0, 1.0, 0.0)]
    w = _Wire()
    w.polyline(pts)
    return w.result()


def ground_bracket(half_len, half_width, fwd_xy, right_xy, side, leader, reach):
    """Tyre footprint with an L-shaped leader, flat on the ground, for a vertical Ground bone.

    The footprint lies in the horizontal plane. The vertical bone's local X is world X and its local Z is
    world -Y, so horizontal world offsets (dx, dy) become local (dx, 0, -dy); the outline is symmetric, so
    the sign of that mapping does not matter visually.

    side is -1 for a left wheel and +1 for a right one: the leader leaves the footprint on the outer side,
    runs `leader` outwards, then turns forward for `reach`.
    """
    def local(a, b):                      # a along the vehicle's forward, b along its right
        dx = fwd_xy[0] * a + right_xy[0] * b
        dy = fwd_xy[1] * a + right_xy[1] * b
        return (dx, 0.0, -dy)

    w = _Wire()
    rect = _chamfered_rect(half_width, half_len, 0.30 * half_width)    # (b, a) = (x, y) of the outline
    w.polyline([local(a, b) for b, a in rect], closed=True)
    out = side * (half_width + leader)
    w.polyline([local(0.0, side * half_width), local(0.0, out), local(reach, out)])
    return w.result()


def double_arrow(length, width, gap):
    """Two parallel hollow block arrows pointing opposite ways (along +Y and -Y), centred on the origin.

    XY plane, z = 0. Used for the Body control: lay it on the ground beside the vehicle.
    """
    w = _Wire()
    off = 0.5 * gap + 0.5 * width
    _block_arrow(w, (off, -0.5 * length), (0.0, 1.0), length, width)
    _block_arrow(w, (-off, 0.5 * length), (0.0, -1.0), length, width)
    return w.result()
