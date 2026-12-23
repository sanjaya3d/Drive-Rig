# SPDX-License-Identifier: GPL-3.0-or-later
"""Friendly setup checks (plain Python, no Blender needed).

They look at where the objects the user picked actually are and warn about the mistakes that are easy to
make: a tyre in the wrong side slot, front and rear mixed up, the same object used twice, a brake that sits
by a different wheel than the slot it was put in. The messages are short and say what to do.

"Left" and "right" are as seen from the driver's seat, looking forward.
"""

import math

NAMES = {"FL": "Front Left", "FR": "Front Right", "RL": "Rear Left", "RR": "Rear Right"}
LEFT = ("FL", "RL")
RIGHT = ("FR", "RR")
FRONT = ("FL", "FR")
REAR = ("RL", "RR")


def axes(forward):
    """Unit forward and right vectors (x, y) for a horizontal forward direction. right = forward x up."""
    fx, fy = forward[0], forward[1]
    n = math.hypot(fx, fy) or 1.0
    fx, fy = fx / n, fy / n
    return (fx, fy), (fy, -fx)


def _coords(center, fwd, right):
    """(along, lateral): how far forward, and how far to the right, a point is."""
    return (center[0] * fwd[0] + center[1] * fwd[1], center[0] * right[0] + center[1] * right[1])


def _span(points):
    best = 0.0
    for a in points:
        for b in points:
            best = max(best, math.dist(a[:2], b[:2]))
    return best


def _join(slots):
    names = [NAMES[s] for s in slots]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def check_wheels(centers, forward, body=None, objects=None):
    """Warnings about the wheel slots.

    centers: {slot: (x, y, z)} world-space centre of the wheel in each slot that has one
    forward: horizontal forward direction (x, y)
    body:    optional ((x, y), horizontal_size) - the body's centre and its largest horizontal extent
    objects: optional {slot: object} to spot one object used in two slots
    Returns a list of short messages (empty when everything looks right).
    """
    warnings = []
    if objects:
        groups = {}
        for slot, obj in objects.items():
            groups.setdefault(obj, []).append(slot)
        for slots in groups.values():
            if len(slots) > 1:
                warnings.append(f"{_join(slots)} use the same object. Each wheel needs its own.")
    if not centers:
        return warnings

    fwd, right = axes(forward)
    pos = {slot: _coords(c, fwd, right) for slot, c in centers.items()}
    tol = 0.02 * max(_span(list(centers.values())), 1e-6)

    # ---- front wheels must be ahead of the rear wheels, or the Forward Axis is wrong
    front = [pos[s][0] for s in FRONT if s in pos]
    rear = [pos[s][0] for s in REAR if s in pos]
    if front and rear and (sum(front) / len(front)) < (sum(rear) / len(rear)) - tol:
        warnings.append("The front wheels are behind the rear wheels. Check the Forward Axis "
                        "(or swap the front and rear tyres).")
        return warnings                       # left and right cannot be judged when the direction is wrong

    # ---- left and right
    if body is not None:
        (bx, by), size = body
        _, body_lateral = _coords((bx, by), fwd, right)
        margin = max(0.04 * size, tol)
        for slot in ("FL", "FR", "RL", "RR"):
            if slot not in pos:
                continue
            offset = pos[slot][1] - body_lateral
            if slot in LEFT and offset > margin:
                warnings.append(f"{NAMES[slot]} is on the RIGHT side of the body. Pick the left tyre.")
            elif slot in RIGHT and offset < -margin:
                warnings.append(f"{NAMES[slot]} is on the LEFT side of the body. Pick the right tyre.")
    else:
        for left, right_slot in (("FL", "FR"), ("RL", "RR")):
            if left in pos and right_slot in pos and pos[left][1] > pos[right_slot][1] + tol:
                warnings.append(f"{NAMES[left]} and {NAMES[right_slot]} look swapped. "
                                "Left is the driver's left, looking forward.")

    # ---- front and rear on the same side
    for front_slot, rear_slot in (("FL", "RL"), ("FR", "RR")):
        if front_slot in pos and rear_slot in pos and pos[front_slot][0] < pos[rear_slot][0] - tol:
            warnings.append(f"{NAMES[front_slot]} and {NAMES[rear_slot]} look swapped (front and rear).")
    return warnings


def check_brakes(brake_centers, wheel_centers, brakes=None, wheels=None):
    """Warnings about the brake slots.

    brake_centers / wheel_centers: {slot: (x, y, z)}
    brakes / wheels: optional {slot: object}, to catch a brake that is also a wheel or used twice
    """
    warnings = []
    if brakes:
        groups = {}
        for slot, obj in brakes.items():
            groups.setdefault(obj, []).append(slot)
        for slots in groups.values():
            if len(slots) > 1:
                warnings.append(f"{_join(slots)} brakes use the same object. Each brake needs its own.")
        if wheels:
            wheel_objects = set(wheels.values())
            for slot, obj in brakes.items():
                if obj in wheel_objects:
                    warnings.append(f"The {NAMES[slot]} brake is also used as a wheel. Brakes are separate objects.")

    for slot, center in brake_centers.items():
        if slot not in wheel_centers or len(wheel_centers) < 2:
            continue
        distance = {s: math.dist(center, c) for s, c in wheel_centers.items()}
        nearest = min(distance, key=distance.get)
        if nearest != slot and distance[nearest] < 0.8 * distance[slot]:
            warnings.append(f"The {NAMES[slot]} brake is closest to the {NAMES[nearest]} wheel. "
                            "Check the side.")
    return warnings
