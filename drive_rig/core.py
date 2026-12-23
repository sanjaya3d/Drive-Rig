# SPDX-License-Identifier: GPL-3.0-or-later
"""Rig building, baking and clean-up logic for Drive-Rig.

Operators and panels stay thin; everything that creates or edits Blender data
lives here. The finished rig only uses standard Blender features (bones,
constraints, drivers and custom properties), so it keeps working in files where
this add-on is not installed.

Rig layout (all bones are children of Root, directly or indirectly):

    Root                      master control - move/rotate this to drive the vehicle
    SteerCtrl                 steering handle ahead of the vehicle - rotate it to steer
    Ground_<FL|FR|RL|RR>      vertical contact bones, shrinkwrapped onto the ground object
                              (head = ground contact, tail = wheel centre)
    BodyBase                  body solver: rides at the average contact height and pitches/rolls
                              with the plane through the contacts, plus brake dive / squat and
                              cornering roll from the baked accelerations
      Body                    body parts are parented here; adds the sprung bounce (heave offset)
        Coil_<pos>            spring graphics: stretches between the body and the suspension
        Susp_<pos>            suspension: slides up/down (body-local Z) to keep the wheel on
                              the ground, limited by the travel settings
          Steer_<FL|FR>       front wheels only, driven by the Root "steering" property
            Wheel_<pos>       spins from the Root "travel" property

The spring response (lag, overshoot, bounce) is baked: a second-order spring-damper filter is
run over the ground heights and accelerations, and the result is stored in custom properties
that the drivers add on top of the instant response.
"""

import math
from types import SimpleNamespace

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import checks
from . import driving
from . import path as pathlib
from . import shapes

# ---------------------------------------------------------------------------
# Names and constants
# ---------------------------------------------------------------------------

POSITIONS = ("FL", "FR", "RL", "RR")  # front-left, front-right, rear-left, rear-right
FRONT = ("FL", "FR")
LEFT = ("FL", "RL")

ROOT = "Root"
BASE = "BodyBase"
BODY = "Body"
STEER_CTRL = "SteerCtrl"
SHAPES_COLLECTION = "DriveRig_Shapes"
GROUND_CON = "VR_Ground"
RIG_MARKER = "drive_rig"
LEGACY_RIG_MARKERS = ("open_vehicle_rig",)  # rigs made by the early 0.x builds
RIG_VERSION = 6  # 1 = v0.1, 2 = suspension, 3 = dynamics, 4 = springs, 5 = controllers, 6 = neon controllers, brakes, rear steering

# Horizontal "forward" directions the user can choose from.
FORWARD_VECTORS = {
    'NEG_Y': (0.0, -1.0, 0.0),
    'POS_Y': (0.0, 1.0, 0.0),
    'NEG_X': (-1.0, 0.0, 0.0),
    'POS_X': (1.0, 0.0, 0.0),
}

DEG_TO_RAD = 0.01745329  # used inside driver expressions
SPRING_PROPS = ("spring_pitch", "spring_roll", "spring_heave")

# controller colours (RGB)
ROOT_COLOR = (0.29, 0.56, 1.00)      # Root outline and arrows: blue
STEER_COLOR = (1.00, 0.90, 0.15)     # steering wheel icon and springs: yellow
WHEEL_COLOR = (0.30, 1.00, 0.35)     # wheel arrows and body arrows: green
GROUND_COLOR = (1.00, 0.55, 0.10)    # ground brackets: orange
MECH_COLOR = (0.55, 0.55, 0.70)      # mechanical bones (shown on request): grey-blue
MIN_STEP = 1e-4          # ignore smaller per-frame movement when estimating curvature
GRAVITY = 9.81           # m/s^2, used to express acceleration in g


class DriveRigError(Exception):
    """A problem the user can fix (bad setup). Reported without a traceback."""


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def bone_name(kind, pos):
    return f"{kind}_{pos}"


def prop_path(bone, prop):
    """RNA path of a custom property on a pose bone."""
    return f'pose.bones["{bone}"]["{prop}"]'


def get_rig(context):
    """Return the active object if it is a rig made by this add-on, else None."""
    ob = context.object
    if ob is not None and ob.type == 'ARMATURE':
        if any(ob.get(marker) for marker in (RIG_MARKER,) + LEGACY_RIG_MARKERS):
            return ob
    return None


def ensure_object_mode(context):
    ob = context.object
    if ob is not None and ob.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')


def _add_prop(pose_bone, name, value, **ui):
    """Create a float custom property and (best effort) set its UI limits."""
    pose_bone[name] = float(value)
    try:
        pose_bone.id_properties_ui(name).update(default=float(value), **ui)
    except Exception:
        pass  # purely cosmetic


def _add_bool(pose_bone, name, value, **ui):
    """Create an on/off custom property (shown as a checkbox / toggle) and, best effort, set its UI text."""
    pose_bone[name] = bool(value)
    try:
        pose_bone.id_properties_ui(name).update(default=bool(value), **ui)
    except Exception:
        pass  # purely cosmetic


def effective_rear_ratio(root):
    """The rear steering ratio that is really in force: the amount, or 0 when rear-wheel steering is off.

    Rigs made before the on/off switch existed have no switch and always use the amount.
    """
    ratio = float(root.get("rear_steer", 0.0))
    if "rear_steer_on" in root.keys() and not root["rear_steer_on"]:
        return 0.0
    return ratio


def _configure_driver(fcurve, expression, variables, target_obj):
    """Turn an F-curve into a scripted driver reading custom properties.

    variables: {name: spec}, where spec is either
        - an RNA path string (a custom property on target_obj), or
        - a (bone_name, transform_channel) tuple, e.g. ("Ground_FL", "LOC_Z"),
          read in world space from a bone of target_obj.
    Only "simple expressions" are used, so no Python auto-execution is needed.
    """
    while len(fcurve.modifiers):
        fcurve.modifiers.remove(fcurve.modifiers[0])
    driver = fcurve.driver
    driver.type = 'SCRIPTED'
    for name, spec in variables.items():
        var = driver.variables.new()
        var.name = name
        target = var.targets[0]
        if isinstance(spec, str):
            var.type = 'SINGLE_PROP'
            target.id_type = 'OBJECT'
            target.id = target_obj
            target.data_path = spec
        else:
            bone, channel = spec
            var.type = 'TRANSFORMS'
            # (id_type is read-only for transform-channel variables - it is always OBJECT)
            target.id = target_obj
            target.bone_target = bone
            target.transform_type = channel
            target.transform_space = 'WORLD_SPACE'
    driver.expression = expression


# ---------------------------------------------------------------------------
# Measuring objects
# ---------------------------------------------------------------------------

def world_bounds(context, obj):
    """World-space (min, max) corners of an object, including modifiers."""
    depsgraph = context.evaluated_depsgraph_get()
    ob_eval = obj.evaluated_get(depsgraph)
    matrix = np.array(ob_eval.matrix_world, dtype=np.float64)

    coords = None
    if obj.type == 'MESH':
        mesh = ob_eval.to_mesh()
        try:
            count = len(mesh.vertices)
            if count:
                buf = np.empty(count * 3, dtype=np.float32)
                mesh.vertices.foreach_get("co", buf)
                coords = buf.reshape(count, 3).astype(np.float64)
        finally:
            ob_eval.to_mesh_clear()
    if coords is None:
        coords = np.array([tuple(c) for c in ob_eval.bound_box], dtype=np.float64)

    world = coords @ matrix[:3, :3].T + matrix[:3, 3]
    lo = world.min(axis=0)
    hi = world.max(axis=0)
    return Vector(lo.tolist()), Vector(hi.tolist())


def object_center(obj):
    """World-space centre of an object's bounding box. Cheap: it does not evaluate modifiers."""
    matrix = obj.matrix_world
    corners = [matrix @ Vector(tuple(c)) for c in (obj.bound_box or ())]
    if not corners:                                  # some object types have no bounding box
        origin = matrix.translation
        return (origin.x, origin.y, origin.z)
    n = float(len(corners))
    return (sum(c.x for c in corners) / n, sum(c.y for c in corners) / n, sum(c.z for c in corners) / n)


def setup_problems(settings):
    """Friendly warnings about the objects picked in the Setup panel.

    Returns a namespace with two lists of short messages: .wheels and .brakes (empty = looks fine).
    Safe to call on every redraw.
    """
    def picked(prefix):
        slots = {}
        for pos in POSITIONS:
            obj = getattr(settings, f"{prefix}_{pos.lower()}", None)
            if obj is not None:
                slots[pos] = obj
        return slots

    wheels = picked("wheel")
    brakes = picked("brake")
    wheel_centers = {pos: object_center(obj) for pos, obj in wheels.items()}
    brake_centers = {pos: object_center(obj) for pos, obj in brakes.items()}
    forward = FORWARD_VECTORS.get(getattr(settings, "forward_axis", 'NEG_Y'), FORWARD_VECTORS['NEG_Y'])[:2]

    body = None
    body_obj = getattr(settings, "body_object", None)
    if body_obj is not None:
        matrix = body_obj.matrix_world
        corners = [matrix @ Vector(tuple(c)) for c in (body_obj.bound_box or ())]
        if corners:
            xs = [c.x for c in corners]
            ys = [c.y for c in corners]
            body = (((min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0),
                    max(max(xs) - min(xs), max(ys) - min(ys)))

    return SimpleNamespace(
        wheels=checks.check_wheels(wheel_centers, forward, body, wheels),
        brakes=checks.check_brakes(brake_centers, wheel_centers, brakes, wheels))


def collect_body_parts(settings, wheels, brakes=None):
    """Objects that should follow the Body bone.

    Children of other body parts (or of wheels) are skipped, because they will
    follow their parent automatically.
    """
    excluded = set(wheels.values())
    if brakes:
        excluded.update(brakes.values())
    if settings.ground is not None:
        excluded.add(settings.ground)

    candidates = []
    if settings.body_object is not None:
        candidates.append(settings.body_object)
    if settings.body_collection is not None:
        candidates.extend(settings.body_collection.all_objects)

    unique = []
    seen = set()
    for ob in candidates:
        if ob in seen or ob in excluded or ob.type == 'ARMATURE':
            continue
        seen.add(ob)
        unique.append(ob)

    return [ob for ob in unique
            if ob.parent is None or (ob.parent not in seen and ob.parent not in excluded)]


def parent_to_bone(obj, arm_obj, bone):
    """Parent obj to a bone without moving it (at rest pose)."""
    world = obj.matrix_world.copy()
    if obj.parent is not None:
        obj.parent = None
        obj.matrix_world = world
    obj.parent = arm_obj
    obj.parent_type = 'BONE'
    obj.parent_bone = bone
    b = arm_obj.data.bones[bone]
    # Blender's bone parenting is relative to the bone's TAIL, so the inverse
    # has to include that offset for the child to stay where it is.
    rest = arm_obj.matrix_world @ b.matrix_local @ Matrix.Translation((0.0, b.length, 0.0))
    obj.matrix_parent_inverse = rest.inverted()


# ---------------------------------------------------------------------------
# Building the rig
# ---------------------------------------------------------------------------

class _Layout:
    """Plain container for measured vehicle geometry."""


def _measure_layout(context, settings, wheels):
    fwd = Vector(FORWARD_VECTORS[settings.forward_axis])
    up = Vector((0.0, 0.0, 1.0))
    right = fwd.cross(up)

    centers = {}
    radii = {}
    half_widths = {}
    lateral_axis = 0 if abs(right.x) > 0.5 else 1      # the world axis that runs across the vehicle
    for pos, obj in wheels.items():
        lo, hi = world_bounds(context, obj)
        centers[pos] = (lo + hi) * 0.5
        radius = (hi.z - lo.z) * 0.5 if settings.auto_radius else settings.manual_radius
        if radius < 1e-4:
            raise DriveRigError(
                f"Could not measure a wheel radius for '{obj.name}'. "
                "Turn off Auto Radius and enter one manually.")
        radii[pos] = radius
        half_widths[pos] = max(abs((hi - lo)[lateral_axis]) * 0.5, 0.05 * radius)

    def along(pos):
        return centers[pos].dot(fwd)

    def across(pos):
        return centers[pos].dot(right)

    wheelbase = (along("FL") + along("FR")) * 0.5 - (along("RL") + along("RR")) * 0.5
    if wheelbase < 1e-3:
        raise DriveRigError(
            f"With Forward Axis set to {settings.forward_axis}, the front wheels are not in front "
            "of the rear wheels. Check the Forward Axis or swap the wheel assignments.")
    if across("FL") >= across("FR") or across("RL") >= across("RR"):
        raise DriveRigError(
            f"With Forward Axis set to {settings.forward_axis}, the left and right wheels look "
            "swapped. Check the Forward Axis or swap the wheel assignments.")

    lay = _Layout()
    lay.fwd = fwd
    lay.up = up
    lay.centers = centers
    lay.radii = radii
    lay.ground_z = {pos: centers[pos].z - radii[pos] for pos in POSITIONS}
    lay.right = right
    lay.wheelbase = wheelbase
    lay.track = across("FR") - across("FL")                   # front track
    lay.track_rear = across("RR") - across("RL")
    lay.track_mean = (lay.track + lay.track_rear) * 0.5

    mean_x = sum(c.x for c in centers.values()) / 4.0
    mean_y = sum(c.y for c in centers.values()) / 4.0
    mean_ground = sum(lay.ground_z.values()) / 4.0
    mean_radius = sum(radii.values()) / 4.0
    lay.pivot = Vector((mean_x, mean_y, mean_ground))
    lay.mean_radius = mean_radius
    lay.half_widths = half_widths
    lay.coil_radius = {pos: 0.18 * radii[pos] for pos in POSITIONS}
    lay.coil_height = {pos: 1.75 * radii[pos] for pos in POSITIONS}
    # the suspension bone (and its coil graphics) sit just outboard of the wheel, where they can be seen
    lay.susp_offset = {pos: half_widths[pos] + 0.25 * radii[pos] + lay.coil_radius[pos] for pos in POSITIONS}
    lay.root_len = max(wheelbase * 0.7, mean_radius)
    lay.body_len = max(wheelbase * 0.35, mean_radius * 0.5)
    return lay


def _finalize_layout(lay, body_local):
    """Size the controllers so they sit outside the body (they are not drawn through the car).

    body_local is the body's bounding box in the Body bone's space, or None.
    """
    r = lay.mean_radius
    tyre_half_w = lay.track_mean * 0.5 + max(lay.half_widths.values())
    if body_local is not None:
        mins, maxs = body_local
        half_w = max(tyre_half_w, abs(mins[0]), abs(maxs[0]))
        half_l = max(maxs[1], -mins[1], lay.wheelbase * 0.5 + r)
        top = maxs[2]
    else:
        half_w = tyre_half_w
        half_l = lay.wheelbase * 0.5 + 1.9 * r
        top = 4.0 * r
    margin = 0.55 * r
    lay.root_half_w = half_w + margin
    lay.root_half_l = half_l + margin
    lay.roof_height = top + 0.7 * r                  # the steering wheel icon floats above the roof
    lay.steer_radius = min(max(0.30 * lay.track_mean, 1.2 * r), 2.5 * r)
    return lay


def _create_armature(context, name):
    arm_data = bpy.data.armatures.new(name)
    arm_obj = bpy.data.objects.new(name, arm_data)
    context.collection.objects.link(arm_obj)
    arm_obj.show_in_front = False     # controllers are hidden behind the vehicle, not drawn through it
    for ob in context.selected_objects:
        ob.select_set(False)
    context.view_layer.objects.active = arm_obj
    arm_obj.select_set(True)
    return arm_obj, arm_data


def _add_bone(edit_bones, name, head, tail, parent=None):
    eb = edit_bones.new(name)
    eb.head = head
    eb.tail = tail
    eb.roll = 0.0
    if parent is not None:
        eb.parent = edit_bones[parent]
        eb.use_connect = False
    return eb


def _create_bones(arm_obj, lay):
    # With roll = 0, a horizontal bone has local Y = forward, Z = up and
    # X = right, which is what the wheel-spin, tilt and suspension setups rely on.
    # Steer bones point straight up, so their local Y is the vertical axis.
    # Ground bones are vertical too: head on the ground, tail at the wheel centre.
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        bones = arm_obj.data.edit_bones
        pivot = lay.pivot
        _add_bone(bones, ROOT, pivot, pivot + lay.fwd * lay.root_len)
        steer_head = pivot + lay.up * lay.roof_height          # the steering wheel icon floats above the roof
        _add_bone(bones, STEER_CTRL, steer_head, steer_head + lay.fwd * (lay.mean_radius * 0.8), parent=ROOT)
        _add_bone(bones, BASE, pivot, pivot + lay.fwd * (lay.body_len * 0.5), parent=ROOT)
        _add_bone(bones, BODY, pivot, pivot + lay.fwd * lay.body_len, parent=BASE)
        for pos in POSITIONS:
            center = lay.centers[pos]
            radius = lay.radii[pos]
            contact = Vector((center.x, center.y, lay.ground_z[pos]))
            _add_bone(bones, bone_name("Ground", pos), contact, center, parent=ROOT)

            # Suspension bone: at the wheel-centre height, just outboard of the wheel, pointing at the wheel.
            inward = lay.right * (1.0 if pos in LEFT else -1.0)
            susp = bone_name("Susp", pos)
            susp_head = center - inward * lay.susp_offset[pos]
            _add_bone(bones, susp, susp_head, susp_head + inward * (radius * 0.5), parent=BODY)
            # Spring graphics: from above the wheel arch down to the suspension bone.
            _add_bone(bones, bone_name("Coil", pos), susp_head + lay.up * lay.coil_height[pos],
                      susp_head, parent=BODY)
            # Every wheel has a steering bone (rear ones stay still unless rear steering is used);
            # brakes hang from it, so they steer and move with the suspension but do not spin.
            steer = bone_name("Steer", pos)
            _add_bone(bones, steer, center, center + lay.up * (radius * 0.8), parent=susp)
            _add_bone(bones, bone_name("Wheel", pos), center,
                      center + lay.fwd * (radius * 0.6), parent=steer)
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')


def _setup_properties(arm_obj, lay, settings):
    pose = arm_obj.pose.bones
    root = pose[ROOT]
    root.rotation_mode = 'XYZ'
    pose[BASE].rotation_mode = 'XYZ'
    pose[BODY].rotation_mode = 'XYZ'
    pose[STEER_CTRL].rotation_mode = 'XYZ'
    _add_prop(root, "travel", 0.0, precision=3,
              description="Distance travelled, in scene units. Drives wheel spin. "
                          "Live from the Root bone's local Y location until you bake")
    _add_prop(root, "steering", 0.0, min=-1.0, max=1.0, precision=2,
              description="Steering input: +1 = full lock left, -1 = full lock right")
    _add_prop(root, "max_steer", settings.steering_max_deg, min=1.0, max=80.0, precision=1,
              description="Front wheel angle in degrees at full lock")
    _add_prop(root, "ackermann", 1.0, min=0.0, max=1.0, precision=2,
              description="0 = parallel steering, 1 = full Ackermann geometry")
    _add_bool(root, "rear_steer_on", settings.rear_steer_enabled,
              description="Turn on only if the vehicle has rear-wheel steering. Off = the rear wheels stay straight")
    _add_prop(root, "rear_steer", settings.rear_steer, min=-1.0, max=1.0, precision=2,
              description="How much the rear wheels steer, as a fraction of the front angle. Negative = opposite way "
                          "(tighter turns at low speed), positive = same way (stable at speed). "
                          "Only used while rear_steer_on is on")
    _add_prop(root, "rear_ratio", settings.rear_steer if settings.rear_steer_enabled else 0.0, precision=2,
              description="The rear steering ratio in force (driven: rear_steer when rear_steer_on is on, else 0). "
                          "Do not edit")
    _add_prop(root, "ground_follow", 1.0, min=0.0, max=1.0, precision=2,
              description="How strongly the wheels snap to the ground object")
    _add_prop(root, "body_follow", 1.0, min=0.0, max=1.0, precision=2,
              description="How much the body pitches and rolls with the ground. "
                          "Lower values let the suspension absorb more of the terrain")
    _add_prop(root, "max_tilt", 30.0, min=0.0, max=90.0, precision=1,
              description="Largest pitch or roll angle (degrees) the body may take")
    _add_prop(root, "accel_long", 0.0, precision=3,
              description="Longitudinal acceleration in g (+ = speeding up, - = braking). "
                          "Filled in by Bake Motion")
    _add_prop(root, "accel_lat", 0.0, precision=3,
              description="Lateral acceleration in g (+ = towards the left). Filled in by Bake Motion")
    _add_prop(root, "pitch_gain", 4.0, min=0.0, max=30.0, precision=2,
              description="Degrees of body pitch per g of longitudinal acceleration "
                          "(brake dive and acceleration squat). 0 turns it off")
    _add_prop(root, "roll_gain", 6.0, min=0.0, max=30.0, precision=2,
              description="Degrees of body roll per g of lateral acceleration. 0 turns it off")
    _add_prop(root, "spring_pitch", 0.0, precision=3,
              description="Pitch offset in degrees from the baked spring response (terrain). "
                          "Filled in by Bake Motion")
    _add_prop(root, "spring_roll", 0.0, precision=3,
              description="Roll offset in degrees from the baked spring response (terrain). "
                          "Filled in by Bake Motion")
    _add_prop(root, "spring_heave", 0.0, precision=4,
              description="Vertical body offset in scene units from the baked spring response "
                          "(bounce). Filled in by Bake Motion")
    travel = lay.mean_radius * 0.4
    _add_prop(root, "susp_up", travel, min=0.0, precision=3,
              description="How far a wheel may move UP relative to the body (compression)")
    _add_prop(root, "susp_down", travel, min=0.0, precision=3,
              description="How far a wheel may move DOWN relative to the body (droop)")

    for pos in POSITIONS:
        wheel = pose[bone_name("Wheel", pos)]
        wheel.rotation_mode = 'XYZ'
        _add_prop(wheel, "radius", lay.radii[pos], min=0.001, precision=3,
                  description="Wheel radius used to convert travel into rotation")
        if pos in FRONT:
            pose[bone_name("Steer", pos)].rotation_mode = 'XYZ'


def add_travel_driver(arm_obj):
    """Live travel: the Root bone's local Y location (straight-line motion)."""
    root = arm_obj.pose.bones[ROOT]
    fcurve = root.driver_add('["travel"]')
    _configure_driver(fcurve, "ty", {"ty": f'pose.bones["{ROOT}"].location[1]'}, arm_obj)


def _setup_drivers(arm_obj, lay):
    pose = arm_obj.pose.bones
    add_travel_driver(arm_obj)

    # Wheel spin. Positive rotation about local X would roll a wheel backwards,
    # hence the minus sign.
    for pos in POSITIONS:
        wheel = bone_name("Wheel", pos)
        fcurve = pose[wheel].driver_add("rotation_euler", 0)
        _configure_driver(
            fcurve, "0 - travel / radius",
            {"travel": prop_path(ROOT, "travel"), "radius": prop_path(wheel, "radius")},
            arm_obj)

    # Steering with Ackermann geometry, including optional rear-wheel steering.
    # The centre angle d is the steering slider plus the rotation of the SteerCtrl handle, limited to
    # the maximum steering angle; t = tan(d). q is the rear steering ratio (rear centre angle as a
    # fraction of the front one, negative = opposite way). The wheels' perpendiculars then all meet in
    # one point, the turn centre:
    #   front wheels:  tan(angle) = t / (1 -/+ k_front * (1 - q) * t)     k_front = front track / (2 * wheelbase)
    #   rear wheels:   tan(angle) = q * t / (1 -/+ k_rear * (1 - q) * t)  k_rear  = rear track / (2 * wheelbase)
    # (positive angles turn left; the minus sign is for left wheels, so the inner wheel turns more)
    # With q = 0 the rear wheels stay straight and this is the classic front-steer Ackermann formula.
    angle = f"clamp(s * m * {DEG_TO_RAD} + hz, 0 - m * {DEG_TO_RAD}, m * {DEG_TO_RAD})"
    # rear_ratio is the amount while rear-wheel steering is on, 0 while it is off
    _configure_driver(pose[ROOT].driver_add('["rear_ratio"]'), "rs * on",
                      {"rs": prop_path(ROOT, "rear_steer"), "on": prop_path(ROOT, "rear_steer_on")}, arm_obj)
    for pos in POSITIONS:
        front = pos in FRONT
        k = (lay.track if front else lay.track_rear) / (2.0 * lay.wheelbase)
        sign = "-" if pos in LEFT else "+"
        numerator = f"tan({angle})" if front else f"q * tan({angle})"
        expression = f"atan({numerator} / (1 {sign} ack * {k:.5f} * (1 - q) * tan({angle})))"
        steer = bone_name("Steer", pos)
        fcurve = pose[steer].driver_add("rotation_euler", 1)
        _configure_driver(
            fcurve, expression,
            {"s": prop_path(ROOT, "steering"),
             "m": prop_path(ROOT, "max_steer"),
             "ack": prop_path(ROOT, "ackermann"),
             "q": prop_path(ROOT, "rear_ratio"),
             "hz": f'pose.bones["{STEER_CTRL}"].rotation_euler[2]'},
            arm_obj)

    # Body pitch and roll from the plane through the four contact points.
    #   pitch (local X, nose up = +) = atan((front height - rear height) / wheelbase)
    #   roll  (local Y, right side down = +) = atan((left height - right height) / track)
    # The terrain part (plus its baked spring offset spring_pitch / spring_roll) is scaled by
    # body_follow. On top of it comes the dynamic part from the baked accelerations:
    #   pitch += pitch_gain * accel_long      (braking = negative = nose down)
    #   roll  += roll_gain  * accel_lat       (turning left = positive = right side down)
    # The sum is clamped to +/- max_tilt. The bounce (spring_heave) lifts the Body bone.
    heights = {f"z{pos.lower()}": (bone_name("Ground", pos), 'LOC_Z') for pos in POSITIONS}
    tilt_vars = dict(heights)
    tilt_vars["bf"] = prop_path(ROOT, "body_follow")
    tilt_vars["mt"] = prop_path(ROOT, "max_tilt")
    tilt_vars["al"] = prop_path(ROOT, "accel_long")
    tilt_vars["alat"] = prop_path(ROOT, "accel_lat")
    tilt_vars["pg"] = prop_path(ROOT, "pitch_gain")
    tilt_vars["rg"] = prop_path(ROOT, "roll_gain")
    tilt_vars["sp"] = prop_path(ROOT, "spring_pitch")
    tilt_vars["sr"] = prop_path(ROOT, "spring_roll")
    limit = f"mt * {DEG_TO_RAD}"
    base = pose[BASE]
    for index, slope, spring, dynamic in (
            (0, f"((zfl + zfr) - (zrl + zrr)) / {2.0 * lay.wheelbase:.5f}", "sp", f"pg * al * {DEG_TO_RAD}"),
            (1, f"((zfl + zrl) - (zfr + zrr)) / {2.0 * lay.track_mean:.5f}", "sr", f"rg * alat * {DEG_TO_RAD}")):
        fcurve = base.driver_add("rotation_euler", index)
        expression = (f"clamp(bf * (atan({slope}) + {spring} * {DEG_TO_RAD}) + {dynamic}, "
                      f"0 - {limit}, {limit})")
        _configure_driver(fcurve, expression, tilt_vars, arm_obj)

    # Bounce: the sprung heave offset lifts the Body bone along its local Z. The suspension
    # bones below it keep the wheels on the ground, so the wheels extend and compress.
    _configure_driver(pose[BODY].driver_add("location", 2), "sh",
                      {"sh": prop_path(ROOT, "spring_heave")}, arm_obj)


def _setup_constraints(arm_obj, ground, lay):
    pose = arm_obj.pose.bones

    # Each wheel's contact bone is projected straight down onto the ground.
    for pos in POSITIONS:
        con = pose[bone_name("Ground", pos)].constraints.new('SHRINKWRAP')
        con.name = GROUND_CON
        con.shrinkwrap_type = 'PROJECT'
        con.project_axis = 'NEG_Z'
        con.project_axis_space = 'WORLD'
        con.use_project_opposite = True
        con.distance = 0.0
        con.target = ground
        fcurve = con.driver_add("influence")
        _configure_driver(fcurve, "follow", {"follow": prop_path(ROOT, "ground_follow")}, arm_obj)

    # The body rides at the average height of the four contact points. Stacking
    # Copy Location constraints with influences 1, 1/2, 1/3, 1/4 averages them.
    base = pose[BASE]
    for index, pos in enumerate(POSITIONS, start=1):
        con = base.constraints.new('COPY_LOCATION')
        con.name = f"VR_Heave_{pos}"
        con.target = arm_obj
        con.subtarget = bone_name("Ground", pos)
        con.use_x = False
        con.use_y = False
        con.use_z = True
        con.owner_space = 'WORLD'
        con.target_space = 'WORLD'
        con.influence = 1.0 / index

    # Suspension: each wheel's Susp bone copies the height of its ground bone's
    # tail (the wheel centre that touches the ground), then travel is limited
    # in the body's local space.
    for pos in POSITIONS:
        susp = pose[bone_name("Susp", pos)]
        con = susp.constraints.new('COPY_LOCATION')
        con.name = "VR_Follow"
        con.target = arm_obj
        con.subtarget = bone_name("Ground", pos)
        con.head_tail = 1.0
        con.use_x = False
        con.use_y = False
        con.use_z = True
        con.owner_space = 'WORLD'
        con.target_space = 'WORLD'

        limit = susp.constraints.new('LIMIT_LOCATION')
        limit.name = "VR_Travel"
        limit.owner_space = 'LOCAL'
        limit.use_min_z = True
        limit.use_max_z = True
        _configure_driver(limit.driver_add("max_z"), "up",
                          {"up": prop_path(ROOT, "susp_up")}, arm_obj)
        _configure_driver(limit.driver_add("min_z"), "0 - down",
                          {"down": prop_path(ROOT, "susp_down")}, arm_obj)

        # The coil bone points at the suspension bone and stretches with it.
        coil = pose[bone_name("Coil", pos)].constraints.new('STRETCH_TO')
        coil.name = "VR_Coil"
        coil.target = arm_obj
        coil.subtarget = bone_name("Susp", pos)
        coil.volume = 'NO_VOLUME'
        coil.rest_length = lay.coil_height[pos]


# ---------------------------------------------------------------------------
# Controllers (custom bone shapes)
# ---------------------------------------------------------------------------

def mechanical_bones():
    """Bones that do the work but are not meant to be touched. Hidden by default."""
    return [BASE] + [bone_name("Susp", p) for p in POSITIONS] + [bone_name("Steer", p) for p in POSITIONS]


def has_controllers(arm_obj):
    return bool(arm_obj.get("vr_shape_prefix"))


def mechanical_visible(arm_obj):
    return bool(arm_obj.get("vr_show_mech"))


def set_mechanical_visible(arm_obj, visible):
    """Show or hide the mechanical bones (BodyBase, Susp, Steer)."""
    for name in mechanical_bones():
        bone = arm_obj.data.bones.get(name)
        if bone is not None:
            bone.hide = not visible
    arm_obj["vr_show_mech"] = 1 if visible else 0


def _shape_collection(context):
    """The hidden collection that holds the controller shape objects."""
    collection = bpy.data.collections.get(SHAPES_COLLECTION)
    if collection is None:
        collection = bpy.data.collections.new(SHAPES_COLLECTION)
    if collection.name not in context.scene.collection.children:
        context.scene.collection.children.link(collection)
    collection.hide_viewport = True
    collection.hide_render = True
    return collection


def _make_shape(collection, name, data):
    """Create a wire-only mesh object from (vertices, edges)."""
    verts, edges = data
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, edges, [])
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj


def _remove_shapes(prefix):
    """Delete the controller shape objects of one rig (and the collection if it ends up empty)."""
    if not prefix:
        return
    collection = bpy.data.collections.get(SHAPES_COLLECTION)
    if collection is None:
        return
    meshes = []
    for obj in list(collection.objects):
        if obj.name.startswith(prefix + "-"):
            meshes.append(obj.data)
            bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in meshes:
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)
    if len(collection.objects) == 0:
        bpy.data.collections.remove(collection)


def _set_color(pose_bone, rgb):
    """Give a bone a custom colour (purely cosmetic, so failures are ignored)."""
    try:
        pose_bone.color.palette = 'CUSTOM'
        custom = pose_bone.color.custom
        custom.normal = rgb
        custom.select = tuple(min(1.0, c + 0.35) for c in rgb)
        custom.active = tuple(min(1.0, c + 0.60) for c in rgb)
    except Exception:
        pass


def _style_bone(pose_bone, shape=None, scale=(1.0, 1.0, 1.0), color=None,
                lock_location=True, lock_rotation=(True, True, True), lock_scale=True, wire=3.0):
    """Assign a controller shape, colour and transform locks to a pose bone."""
    if shape is not None:
        pose_bone.custom_shape = shape
        pose_bone.use_custom_shape_bone_size = False       # shape sizes are in scene units
        pose_bone.custom_shape_scale_xyz = scale
        try:
            pose_bone.custom_shape_wire_width = wire
        except (AttributeError, TypeError, ValueError):
            pass
    if color is not None:
        _set_color(pose_bone, color)
    pose_bone.lock_location = (lock_location,) * 3
    pose_bone.lock_rotation = tuple(lock_rotation)
    pose_bone.lock_scale = (lock_scale,) * 3


def _union_bounds(context, objects):
    """World-space (min, max) corners around several objects, or None."""
    lows, highs = [], []
    for ob in objects:
        lo, hi = world_bounds(context, ob)
        lows.append(lo)
        highs.append(hi)
    if not lows:
        return None
    return (Vector((min(v.x for v in lows), min(v.y for v in lows), min(v.z for v in lows))),
            Vector((max(v.x for v in highs), max(v.y for v in highs), max(v.z for v in highs))))


def _body_local_bounds(context, body_parts, lay):
    """The body's bounding box in the Body bone's space (x right, y forward, z up), with a small margin."""
    bounds = _union_bounds(context, body_parts)
    if bounds is None:
        return None
    lo, hi = bounds
    corners = [Vector((x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]
    local = []
    for c in corners:
        d = c - lay.pivot
        local.append((d.dot(lay.right), d.dot(lay.fwd), d.dot(lay.up)))
    mins = [min(p[i] for p in local) for i in range(3)]
    maxs = [max(p[i] for p in local) for i in range(3)]
    margin = 0.02 * max(maxs[i] - mins[i] for i in range(3))
    return tuple(v - margin for v in mins), tuple(v + margin for v in maxs)


def _create_controllers(context, arm_obj, lay):
    """Build the controller shapes, style the bones, and hide the mechanical ones.

    The look: thick, bright, colour-coded outlines that sit outside the body (so they stay visible when
    the viewport is not showing bones through the car): a blue outline with move and rotate arrows on the
    ground, a yellow steering wheel above the roof, green circular arrows and yellow springs at the outer
    side of each wheel, orange brackets on the ground, and a green double arrow beside the vehicle.
    """
    prefix = f"WGT-{arm_obj.name}"
    collection = _shape_collection(context)
    pose = arm_obj.pose.bones
    r = lay.mean_radius
    fwd_xy = (lay.fwd.x, lay.fwd.y)
    right_xy = (lay.right.x, lay.right.y)

    def make(key, data):
        return _make_shape(collection, f"{prefix}-{key}", data)

    # Root (blue): outline on the ground with move and rotate arrows. Free to move and rotate.
    _style_bone(pose[ROOT], make("Root", shapes.root_outline(lay.root_half_w, lay.root_half_l, r)),
                color=ROOT_COLOR, lock_location=False, lock_rotation=(False, False, False), wire=4.0)

    # Steering wheel icon (yellow) above the roof: only the vertical rotation is free.
    _style_bone(pose[STEER_CTRL], make("Steer", shapes.steering_wheel(lay.steer_radius)),
                color=STEER_COLOR, lock_rotation=(True, True, False))

    # Wheels: circular arrows (green) and springs (yellow) on the outer side, a bracket (orange) on the ground.
    coil = make("Coil", shapes.coil_spring())
    foot_half_w = 1.25 * max(lay.half_widths.values())
    brackets = {side: make("BracketL" if side < 0 else "BracketR",
                           shapes.ground_bracket(1.2 * r, foot_half_w, fwd_xy, right_xy, side, 0.8 * r, 1.3 * r))
                for side in (-1.0, 1.0)}
    for pos in POSITIONS:
        side = -1.0 if pos in LEFT else 1.0
        wheel_r = lay.radii[pos]
        outer = side * (lay.half_widths[pos] + 0.2 * wheel_r)        # bone-local X is "right"
        _style_bone(pose[bone_name("Wheel", pos)],
                    make(f"WheelArrows_{pos}", shapes.wheel_arrows(1.15 * wheel_r, outer)), color=WHEEL_COLOR)
        _style_bone(pose[bone_name("Coil", pos)], coil,
                    scale=(lay.coil_radius[pos], lay.coil_height[pos], lay.coil_radius[pos]),
                    color=STEER_COLOR)
        _style_bone(pose[bone_name("Ground", pos)], brackets[side], color=GROUND_COLOR)

    # Body (green): a double arrow on the ground beside the vehicle. Rotating it leans the body by hand.
    pair_len, pair_w, pair_gap = 2.6 * r, 0.9 * r, 0.35 * r
    centre_x = -(lay.root_half_w + 0.5 * r + 0.5 * (2.0 * pair_w + pair_gap))      # the left side
    _style_bone(pose[BODY], make("Body", shapes.translate(shapes.double_arrow(pair_len, pair_w, pair_gap),
                                                          centre_x, 0.0, 0.0)),
                color=WHEEL_COLOR, lock_rotation=(False, False, True))

    for name in mechanical_bones():
        _set_color(pose[name], MECH_COLOR)
        arm_obj.data.bones[name].hide = True

    arm_obj["vr_shape_prefix"] = prefix
    arm_obj["vr_show_mech"] = 0


def _discard_rig(arm_obj, arm_data):
    try:
        prefix = f"WGT-{arm_obj.name}"
        bpy.data.objects.remove(arm_obj, do_unlink=True)
        if arm_data.users == 0:
            bpy.data.armatures.remove(arm_data)
        _remove_shapes(prefix)
    except Exception:
        pass


def build_rig(context, settings):
    """Create the armature, drivers and constraints, then parent the geometry."""
    wheels = {
        "FL": settings.wheel_fl,
        "FR": settings.wheel_fr,
        "RL": settings.wheel_rl,
        "RR": settings.wheel_rr,
    }
    missing = [pos for pos, ob in wheels.items() if ob is None]
    if missing:
        raise DriveRigError("Assign all four wheel objects (missing: " + ", ".join(missing) + ").")
    if len(set(wheels.values())) != 4:
        raise DriveRigError("Each wheel slot needs its own object.")
    brakes = {pos: getattr(settings, f"brake_{pos.lower()}") for pos in POSITIONS}
    brakes = {pos: ob for pos, ob in brakes.items() if ob is not None}
    if any(ob in wheels.values() for ob in brakes.values()):
        raise DriveRigError("A brake slot holds a wheel object. Brakes must be separate objects from the wheels.")
    if len(set(brakes.values())) != len(brakes):
        raise DriveRigError("Each brake slot needs its own object.")
    body_parts = collect_body_parts(settings, wheels, brakes)
    if not body_parts:
        raise DriveRigError("Assign a Body object or a Body collection.")

    ensure_object_mode(context)
    context.view_layer.update()
    lay = _measure_layout(context, settings, wheels)
    body_local = _body_local_bounds(context, body_parts, lay)
    _finalize_layout(lay, body_local)

    arm_obj, arm_data = _create_armature(context, settings.rig_name.strip() or "DriveRig")
    try:
        _create_bones(arm_obj, lay)
        _setup_properties(arm_obj, lay, settings)
        _setup_drivers(arm_obj, lay)
        _setup_constraints(arm_obj, settings.ground, lay)
        _create_controllers(context, arm_obj, lay)

        for pos in POSITIONS:
            parent_to_bone(wheels[pos], arm_obj, bone_name("Wheel", pos))
        # Brakes follow the steering and the suspension but not the wheel's spin.
        for pos, ob in brakes.items():
            parent_to_bone(ob, arm_obj, bone_name("Steer", pos))
        for ob in body_parts:
            parent_to_bone(ob, arm_obj, BODY)

        arm_obj[RIG_MARKER] = 1
        arm_obj["vr_version"] = RIG_VERSION
        arm_obj["vr_wheelbase"] = float(lay.wheelbase)
        arm_obj["vr_track"] = float(lay.track)
        arm_obj["vr_track_rear"] = float(lay.track_rear)
        arm_obj["vr_track_mean"] = float(lay.track_mean)
    except Exception:
        _discard_rig(arm_obj, arm_data)
        raise

    context.view_layer.objects.active = arm_obj
    arm_obj.select_set(True)
    return arm_obj


# ---------------------------------------------------------------------------
# Ground, removal
# ---------------------------------------------------------------------------

def apply_ground(arm_obj, ground):
    """Point every wheel's ground constraint at `ground` (or clear it)."""
    for pos in POSITIONS:
        pb = arm_obj.pose.bones.get(bone_name("Ground", pos))
        if pb is None:
            continue
        con = pb.constraints.get(GROUND_CON)
        if con is not None:
            con.target = ground


# Values the user tunes on the rig itself (not in Setup). Update Rig carries them over to the new rig.
TUNED_PROPS = ("ackermann", "ground_follow", "body_follow", "max_tilt", "susp_up", "susp_down",
               "pitch_gain", "roll_gain")


def snapshot_tuning(arm_obj):
    """The tuning values on the Root bone, so a rebuilt rig can keep them."""
    root = arm_obj.pose.bones.get(ROOT)
    if root is None:
        return {}
    keys = root.keys()
    return {name: float(root[name]) for name in TUNED_PROPS if name in keys}


def restore_tuning(arm_obj, snapshot):
    """Put a snapshot back on the (new) Root bone. Values the new rig does not have are skipped."""
    root = arm_obj.pose.bones.get(ROOT)
    if root is None:
        return
    keys = root.keys()
    for name, value in snapshot.items():
        if name in keys:
            root[name] = value


def missing_setup_items(settings):
    """What still has to be picked in Setup before a rig can be built (empty list = ready)."""
    missing = []
    if getattr(settings, "body_object", None) is None and getattr(settings, "body_collection", None) is None:
        missing.append("Body")
    for pos in POSITIONS:
        if getattr(settings, f"wheel_{pos.lower()}", None) is None:
            missing.append(f"{checks.NAMES[pos]} wheel")
    return missing


def remove_rig(context, arm_obj):
    """Unparent everything (keeping rest-pose positions) and delete the armature."""
    ensure_object_mode(context)
    arm_data = arm_obj.data
    prefix = arm_obj.get("vr_shape_prefix")
    arm_data.pose_position = 'REST'
    context.view_layer.update()
    for ob in list(bpy.data.objects):
        if ob.parent == arm_obj:
            world = ob.matrix_world.copy()
            ob.parent = None
            ob.matrix_world = world
    bpy.data.objects.remove(arm_obj, do_unlink=True)
    if arm_data.users == 0:
        bpy.data.armatures.remove(arm_data)
    _remove_shapes(prefix)


# ---------------------------------------------------------------------------
# Baking travel distance (and optionally steering) from the Root bone's path
# ---------------------------------------------------------------------------

def _unit(v):
    length = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if length < 1e-12:
        return (0.0, 0.0, 0.0)
    return (v[0] / length, v[1] / length, v[2] / length)


def _wrap_angle(a):
    while a > math.pi:
        a -= 2.0 * math.pi
    while a <= -math.pi:
        a += 2.0 * math.pi
    return a


def moving_average(values, half_window):
    if half_window <= 0 or len(values) < 3:
        return list(values)
    out = []
    for i in range(len(values)):
        lo = max(0, i - half_window)
        hi = min(len(values), i + half_window + 1)
        out.append(sum(values[lo:hi]) / (hi - lo))
    return out


def analyze_path(samples, wheelbase=0.0, max_steer_rad=0.0, want_steering=False, smoothing=0, rear_ratio=0.0):
    """Turn a sampled path into travel distances and (optionally) steering.

    samples: one ((x, y, z), (fx, fy, fz)) per frame - position and forward
             direction of the Root bone.
    Returns (distances, steering). `distances` is signed (reversing counts
    down). `steering` is None or a list in -1..1 (positive = left).

    Steering uses the kinematic bicycle model: yaw change per metre driven
    along the heading equals tan(angle) / wheelbase. With rear-wheel steering
    (rear_ratio = rear angle / front angle) it is tan(angle) * (1 - rear_ratio) / wheelbase,
    so the front angle needed for the same path is smaller when the rear wheels help.
    """
    count = len(samples)
    distances = [0.0] * count
    steps = [0.0] * count
    yaw_deltas = [0.0] * count
    for i in range(1, count):
        p0, f0 = samples[i - 1]
        p1, f1 = samples[i]
        u0 = _unit(f0)
        u1 = _unit(f1)
        mid = _unit((u0[0] + u1[0], u0[1] + u1[1], u0[2] + u1[2]))
        step = ((p1[0] - p0[0]) * mid[0]
                + (p1[1] - p0[1]) * mid[1]
                + (p1[2] - p0[2]) * mid[2])
        steps[i] = step
        distances[i] = distances[i - 1] + step
        yaw_deltas[i] = _wrap_angle(math.atan2(u1[1], u1[0]) - math.atan2(u0[1], u0[0]))

    if not want_steering or count < 2 or wheelbase <= 0.0 or max_steer_rad <= 0.0:
        return distances, None

    curvature = [0.0] * count
    last = 0.0
    for i in range(1, count):
        if abs(steps[i]) > MIN_STEP:
            last = yaw_deltas[i] / steps[i]  # hold the last value while standing still
        curvature[i] = last
    curvature[0] = curvature[1]
    curvature = moving_average(curvature, smoothing)

    divisor = max(1.0 - rear_ratio, 0.05)
    steering = []
    for kappa in curvature:
        angle = math.atan(kappa * wheelbase / divisor)
        steering.append(max(-1.0, min(1.0, angle / max_steer_rad)))
    return distances, steering


def units_per_metre(scene):
    """How many Blender units make one metre (1 unless the scene's unit scale says otherwise)."""
    units = scene.unit_settings
    if units.system == 'NONE' or units.scale_length <= 0.0:
        return 1.0
    return 1.0 / units.scale_length


def gravity_in_scene_units(scene):
    """Gravity (9.81 m/s^2) expressed in Blender units per second squared."""
    return GRAVITY * units_per_metre(scene)


def analyze_dynamics(samples, fps, gravity, smoothing=0):
    """Longitudinal and lateral acceleration of the sampled path, in g.

    samples: one ((x, y, z), (fx, fy, fz)) per frame, in scene units (see analyze_path).
    Returns (accel_long, accel_lat): accel_long is + when speeding up along the heading,
    accel_lat is + towards the vehicle's left (centripetal acceleration of a left turn).
    Only horizontal motion counts; slopes are handled by the ground-plane tilt instead.
    """
    count = len(samples)
    if count < 3 or fps <= 0.0 or gravity <= 0.0:
        return [0.0] * count, [0.0] * count

    dt2 = (1.0 / fps) ** 2
    ax = [0.0] * count
    ay = [0.0] * count
    for i in range(1, count - 1):
        p0, p1, p2 = samples[i - 1][0], samples[i][0], samples[i + 1][0]
        ax[i] = (p2[0] - 2.0 * p1[0] + p0[0]) / dt2
        ay[i] = (p2[1] - 2.0 * p1[1] + p0[1]) / dt2
    ax[0], ay[0] = ax[1], ay[1]
    ax[-1], ay[-1] = ax[-2], ay[-2]
    ax = moving_average(ax, smoothing)
    ay = moving_average(ay, smoothing)

    longitudinal = []
    lateral = []
    for i in range(count):
        fx, fy = samples[i][1][0], samples[i][1][1]
        norm = math.hypot(fx, fy)
        if norm < 1e-9:
            longitudinal.append(0.0)
            lateral.append(0.0)
            continue
        fx /= norm
        fy /= norm
        longitudinal.append((ax[i] * fx + ay[i] * fy) / gravity)
        lateral.append((-ax[i] * fy + ay[i] * fx) / gravity)  # left = up x forward = (-fy, fx)
    return longitudinal, lateral


def spring_response(targets, fps, freq_hz, damping):
    """Run a signal through a second-order spring-damper.

        x'' = w^2 * (target - x) - 2 * damping * w * x'        with w = 2 * pi * freq_hz

    The spring starts at rest on the first value, so there is no jump at the start of a bake.
    damping < 1 overshoots and rings (bounce), 1 is critically damped, > 1 is sluggish.
    Sub-stepping keeps it stable even for fast springs at low frame rates.
    """
    count = len(targets)
    if count < 2 or freq_hz <= 0.0 or fps <= 0.0:
        return list(targets)
    w = 2.0 * math.pi * freq_hz
    dt = 1.0 / fps
    steps = max(1, int(math.ceil(w * dt / 0.05)))
    h = dt / steps
    damping = max(0.0, damping)

    x = targets[0]
    v = 0.0
    out = [x]
    for i in range(1, count):
        start, end = targets[i - 1], targets[i]
        for k in range(1, steps + 1):
            goal = start + (end - start) * k / steps  # input moves linearly within the frame
            v += (w * w * (goal - x) - 2.0 * damping * w * v) * h
            x += v * h
        out.append(x)
    return out


def terrain_targets(heights, wheelbase, track):
    """Instant body pose from the four ground contact heights.

    heights: {"FL": z, "FR": z, "RL": z, "RR": z} (world Z of the contact points).
    Returns (pitch, roll, heave) with angles in radians. This must stay identical to the
    expressions in the Body drivers, because the baked spring offsets are added on top.
    """
    pitch = math.atan(((heights["FL"] + heights["FR"]) - (heights["RL"] + heights["RR"]))
                      / (2.0 * wheelbase))
    roll = math.atan(((heights["FL"] + heights["RL"]) - (heights["FR"] + heights["RR"]))
                     / (2.0 * track))
    heave = (heights["FL"] + heights["FR"] + heights["RL"] + heights["RR"]) / 4.0
    return pitch, roll, heave


def analyze_terrain_spring(heights, wheelbase, track, fps, freq_hz, damping):
    """Spring offsets for body pitch, roll and heave over a bake.

    heights: one {"FL": z, ...} dict per frame. Returns (pitch_deg, roll_deg, heave) lists.
    Each is (sprung value - instant value): added to the instant response by the drivers it
    gives exactly the sprung motion, and it is zero wherever the ground is steady.
    """
    pitch, roll, heave = [], [], []
    for frame_heights in heights:
        p, r, h = terrain_targets(frame_heights, wheelbase, track)
        pitch.append(p)
        roll.append(r)
        heave.append(h)
    sprung = (spring_response(pitch, fps, freq_hz, damping),
              spring_response(roll, fps, freq_hz, damping),
              spring_response(heave, fps, freq_hz, damping))
    pitch_dev = [math.degrees(a - b) for a, b in zip(sprung[0], pitch)]
    roll_dev = [math.degrees(a - b) for a, b in zip(sprung[1], roll)]
    heave_dev = [a - b for a, b in zip(sprung[2], heave)]
    return pitch_dev, roll_dev, heave_dev


def _has_travel_driver(arm_obj):
    ad = arm_obj.animation_data
    if ad is None:
        return False
    path = prop_path(ROOT, "travel")
    return any(fc.data_path == path for fc in ad.drivers)


def _remove_travel_driver(arm_obj):
    try:
        arm_obj.pose.bones[ROOT].driver_remove('["travel"]')
    except (TypeError, RuntimeError, KeyError):
        pass


def restore_live_driver(arm_obj):
    if not _has_travel_driver(arm_obj):
        add_travel_driver(arm_obj)


def clear_bake(arm_obj, restore_driver=True):
    """Delete previously baked keys, zero the baked values, and (optionally) restore the driver."""
    root = arm_obj.pose.bones[ROOT]
    start = arm_obj.get("vr_bake_start")
    end = arm_obj.get("vr_bake_end")

    props = ["travel"]
    if arm_obj.get("vr_bake_steer"):
        props.append("steering")
    if arm_obj.get("vr_bake_dyn"):
        props += ["accel_long", "accel_lat"]
    if arm_obj.get("vr_bake_terrain"):
        props += list(SPRING_PROPS)

    if start is not None and end is not None:
        for frame in range(int(start), int(end) + 1):
            for prop in props:
                try:
                    root.keyframe_delete(f'["{prop}"]', frame=frame)
                except RuntimeError:
                    pass

    for key in ("vr_bake_start", "vr_bake_end", "vr_bake_steer", "vr_bake_dyn", "vr_bake_terrain"):
        if key in arm_obj.keys():
            del arm_obj[key]

    # Without keys the last baked value would stay behind, so put the neutral value back.
    for prop in props:
        if prop in root.keys():
            root[prop] = 0.0
    if restore_driver:
        restore_live_driver(arm_obj)


def bake_motion(context, arm_obj, bake_steering=False, smoothing=0,
                bake_dynamics=False, dynamics_smoothing=0,
                bake_springs=False, spring_freq=1.5, spring_damping=0.5, frame_range=None):
    """Bake the Root bone's motion over the scene frame range (or `frame_range` = (start, end)).

    The Root bone's path is sampled with Blender's real evaluation, so it works for curved
    paths, reversing, Follow Path constraints and animation on the armature object itself.

    Baked properties on the Root bone:
      travel                         always - drives the wheel spin
      steering                       if bake_steering
      accel_long, accel_lat          if bake_dynamics (rigs built with v0.3 or newer)
      spring_pitch/roll/heave        if bake_springs (rigs built with v0.4 or newer)

    With bake_springs the accelerations are also run through the spring-damper, so the
    dive, squat and roll lag, overshoot and settle instead of following instantly.

    Returns a namespace: total (distance), dynamics (bool), terrain (bool), springs (bool).
    """
    scene = context.scene
    root = arm_obj.pose.bones[ROOT]
    start, end = frame_range if frame_range else (scene.frame_start, scene.frame_end)
    if end - start < 1:
        raise DriveRigError("The frame range needs at least two frames.")
    original_frame = scene.frame_current
    root_keys = root.keys()
    want_terrain = bool(bake_springs and all(k in root_keys for k in SPRING_PROPS))

    clear_bake(arm_obj, restore_driver=False)
    _remove_travel_driver(arm_obj)

    window_manager = context.window_manager
    samples = []
    scales = []
    ground = []
    window_manager.progress_begin(0, end - start + 1)
    try:
        for index, frame in enumerate(range(start, end + 1)):
            scene.frame_set(frame)
            depsgraph = context.evaluated_depsgraph_get()
            rig_eval = arm_obj.evaluated_get(depsgraph)
            matrix = rig_eval.matrix_world @ rig_eval.pose.bones[ROOT].matrix
            scale = sum(rig_eval.matrix_world.to_scale()) / 3.0
            if abs(scale) < 1e-9:
                scale = 1.0
            loc = matrix.to_translation() / scale  # keep distances in rig units
            fwd = matrix.to_3x3() @ Vector((0.0, 1.0, 0.0))
            samples.append(((loc.x, loc.y, loc.z), (fwd.x, fwd.y, fwd.z)))
            scales.append(scale)

            if want_terrain:  # contact heights, exactly as the Body drivers see them (world Z)
                heights = {}
                for pos in POSITIONS:
                    bone = rig_eval.pose.bones.get(bone_name("Ground", pos))
                    if bone is None:
                        heights = None
                        break
                    heights[pos] = (rig_eval.matrix_world @ bone.head).z
                ground.append(heights)
            window_manager.progress_update(index)
    except Exception:
        window_manager.progress_end()
        scene.frame_set(original_frame)
        restore_live_driver(arm_obj)
        raise
    window_manager.progress_end()

    fps = scene.render.fps / scene.render.fps_base
    wheelbase = float(arm_obj.get("vr_wheelbase", 0.0))
    track = float(arm_obj.get("vr_track_mean", arm_obj.get("vr_track", 0.0)))
    max_steer = math.radians(float(root.get("max_steer", 35.0)))
    rear_ratio = effective_rear_ratio(root)
    distances, steering = analyze_path(samples, wheelbase, max_steer, bake_steering, smoothing, rear_ratio)

    # Acceleration is physical, so it uses world-scale distances (rig scale included).
    dynamics = None
    if bake_dynamics and "accel_long" in root_keys and "accel_lat" in root_keys:
        world = [((p[0] * k, p[1] * k, p[2] * k), f) for (p, f), k in zip(samples, scales)]
        dynamics = analyze_dynamics(world, fps, gravity_in_scene_units(scene), dynamics_smoothing)
        if bake_springs:
            dynamics = (spring_response(dynamics[0], fps, spring_freq, spring_damping),
                        spring_response(dynamics[1], fps, spring_freq, spring_damping))

    terrain = None
    if want_terrain and wheelbase > 0.0 and track > 0.0 and all(h is not None for h in ground):
        terrain = analyze_terrain_spring(ground, wheelbase, track, fps, spring_freq, spring_damping)

    for index, frame in enumerate(range(start, end + 1)):
        values = {"travel": distances[index]}
        if steering is not None:
            values["steering"] = steering[index]
        if dynamics is not None:
            values["accel_long"] = dynamics[0][index]
            values["accel_lat"] = dynamics[1][index]
        if terrain is not None:
            values["spring_pitch"] = terrain[0][index]
            values["spring_roll"] = terrain[1][index]
            values["spring_heave"] = terrain[2][index]
        for prop, value in values.items():
            root[prop] = value
            root.keyframe_insert(f'["{prop}"]', frame=frame)

    arm_obj["vr_bake_start"] = int(start)
    arm_obj["vr_bake_end"] = int(end)
    arm_obj["vr_bake_steer"] = 1 if steering is not None else 0
    arm_obj["vr_bake_dyn"] = 1 if dynamics is not None else 0
    arm_obj["vr_bake_terrain"] = 1 if terrain is not None else 0
    scene.frame_set(original_frame)
    return SimpleNamespace(total=distances[-1], dynamics=dynamics is not None,
                           terrain=terrain is not None,
                           springs=bool(bake_springs and (dynamics is not None or terrain is not None)))


# ---------------------------------------------------------------------------
# Follow Path: drive the Root bone along a curve
# ---------------------------------------------------------------------------

def curve_polyline(curve_obj, steps=24):
    """The curve's first spline as a world-space polyline: (points, closed).

    Bezier splines are sampled exactly; POLY splines use their points; NURBS splines are approximated by
    their control polygon (convert them to Bezier for an exact path).
    """
    if curve_obj is None or curve_obj.type != 'CURVE' or len(curve_obj.data.splines) == 0:
        raise DriveRigError("Pick a curve object (Add > Curve) as the path.")
    spline = curve_obj.data.splines[0]
    closed = bool(spline.use_cyclic_u)
    try:
        if spline.type == 'BEZIER':
            local = pathlib.sample_bezier_spline(
                [(tuple(bp.co), tuple(bp.handle_left), tuple(bp.handle_right)) for bp in spline.bezier_points],
                closed, steps)
        else:
            local = [tuple(pt.co)[:3] for pt in spline.points]
    except pathlib.PathError as exc:
        raise DriveRigError(str(exc)) from None
    if len(local) < 2:
        raise DriveRigError("The curve needs at least two points.")
    matrix = curve_obj.matrix_world
    points = []
    for p in local:
        w = matrix @ Vector((p[0], p[1], p[2]))
        points.append((w.x, w.y, w.z))
    return points, closed


class RootPoser:
    """Puts the Root bone at a place in the world by setting its location and rotation channels.

    The Root bone's rest pose and the armature object's own transform are taken into account, so it works
    wherever the rig was built and however the armature object has been moved or turned.
    """

    def __init__(self, arm_obj):
        self.root = arm_obj.pose.bones[ROOT]
        self.root.rotation_mode = 'XYZ'
        rest = arm_obj.data.bones[ROOT].matrix_local.copy()          # the Root bone's rest matrix (armature space)
        self.rest_inverse = rest.inverted()
        self.world_inverse = arm_obj.matrix_world.inverted()
        self.rest_z = (arm_obj.matrix_world @ rest).translation.z
        self.previous = None                                         # last Euler, so angles keep winding up

    def set(self, x, y, z, heading):
        """Place the Root at world (x, y, z), facing along the horizontal `heading` = (hx, hy)."""
        fwd = Vector((heading[0], heading[1], 0.0))
        right = fwd.cross(Vector((0.0, 0.0, 1.0)))
        # where the Root bone should be, in world space: X = right, Y = forward, Z = up
        target = Matrix(((right.x, fwd.x, 0.0, x),
                         (right.y, fwd.y, 0.0, y),
                         (right.z, fwd.z, 1.0, z),
                         (0.0, 0.0, 0.0, 1.0)))
        local = self.rest_inverse @ (self.world_inverse @ target)
        location, rotation, _scale = local.decompose()
        euler = rotation.to_euler('XYZ', self.previous) if self.previous is not None else rotation.to_euler('XYZ')
        self.previous = euler
        self.root.location = location
        self.root.rotation_euler = euler


def root_heading(context, arm_obj):
    """The Root bone's current horizontal heading (hx, hy), as Blender evaluates it."""
    depsgraph = context.evaluated_depsgraph_get()
    rig_eval = arm_obj.evaluated_get(depsgraph)
    matrix = rig_eval.matrix_world @ rig_eval.pose.bones[ROOT].matrix
    forward = matrix.to_3x3() @ Vector((0.0, 1.0, 0.0))
    norm = math.hypot(forward.x, forward.y)
    return (forward.x / norm, forward.y / norm) if norm > 1e-9 else (0.0, 1.0)


def _path_height(points, reverse, position_z, rest_z, use_height):
    """The Root's height: level ground by default, or the curve's rise and fall measured from its first point."""
    if not use_height:
        return rest_z
    first = points[-1] if reverse else points[0]
    return rest_z + (position_z - first[2])


def follow_path(context, arm_obj, curve_obj, frame_start, frame_end, ease_mode='EASE_IN_OUT',
                reverse=False, laps=1, offset=0.0, use_height=False, start_offset=0.0, follow_curve=True):
    """Keyframe the Root bone along a curve, one key per frame, so the vehicle drives the path.

    The vehicle sets off facing along the path, `start_offset` (a distance) along it, and travels at the speed the
    easing gives. Position and heading go into the Root's location and rotation keys (replacing any keys on those
    frames); run Bake Motion afterwards for wheel spin and steering.

    offset: drive this far to the right of the path (negative = left).
    follow_curve: turn the vehicle along the path. Off keeps the heading it has now.
    Returns the distance driven.
    """
    if frame_end - frame_start < 1:
        raise DriveRigError("The path range needs at least two frames.")
    points, closed = curve_polyline(curve_obj)
    try:
        samples = pathlib.sample_path(points, closed, frame_end - frame_start + 1,
                                      ease_mode, reverse, laps, offset, start_offset)
    except pathlib.PathError as exc:
        raise DriveRigError(str(exc)) from None

    fixed_heading = None if follow_curve else root_heading(context, arm_obj)
    poser = RootPoser(arm_obj)
    root = poser.root
    for index, (pos, heading) in enumerate(samples):
        frame = frame_start + index
        z = _path_height(points, reverse, pos[2], poser.rest_z, use_height)
        poser.set(pos[0], pos[1], z, fixed_heading or heading)
        root.keyframe_insert("location", frame=frame)
        root.keyframe_insert("rotation_euler", frame=frame)
    return pathlib.driven_length(points, closed, laps, start_offset)


def place_on_path(context, arm_obj, curve_obj, factor, reverse=False, offset=0.0, use_height=False,
                  follow_curve=True, key=True):
    """Put the vehicle at one fixed place on a curve (like the Follow Path constraint's Fixed Position).

    factor: 0 = the start of the path, 1 = the end.
    key: key the Root at the current frame so it stays there. The live Position slider passes False, so dragging it
         only moves the vehicle and leaves the animation alone.
    Returns the length of the path.
    """
    points, closed = curve_polyline(curve_obj)
    try:
        position, heading = pathlib.sample_fixed(points, closed, factor, reverse, offset)
    except pathlib.PathError as exc:
        raise DriveRigError(str(exc)) from None
    if not follow_curve:
        heading = root_heading(context, arm_obj)
    poser = RootPoser(arm_obj)
    poser.previous = poser.root.rotation_euler.copy()            # keep the rotation winding on from where it is now
    z = _path_height(points, reverse, position[2], poser.rest_z, use_height)
    poser.set(position[0], position[1], z, heading)
    if key:
        frame = context.scene.frame_current
        poser.root.keyframe_insert("location", frame=frame)
        poser.root.keyframe_insert("rotation_euler", frame=frame)
    return pathlib.path_length(points, closed)


# ---------------------------------------------------------------------------
# WASD driving
# ---------------------------------------------------------------------------

class DriveSession:
    """One WASD driving session. The modal operator feeds it key states and time; it moves the rig.

    Free drive (record off): the vehicle drives about and stays where it ends up.
    Record: the scene advances one frame per tick (so the result plays at the scene's frame rate), the Root's
    location, rotation and the steering are keyframed, and when you finish the wheel spin (and the body
    dynamics and spring response, as set in Motion & Bake) are baked for the recorded frames.
    """

    LIVE_PROPS = ("travel", "steering", "accel_long", "accel_lat")

    def __init__(self, context, arm_obj, settings):
        wheelbase = float(arm_obj.get("vr_wheelbase", 0.0))
        if wheelbase <= 0.0:
            raise DriveRigError("This rig has no wheelbase information. Remove it and build it again.")
        self.context = context
        self.scene = context.scene
        self.arm = arm_obj
        self.root = arm_obj.pose.bones[ROOT]
        self.settings = settings
        self.record = bool(settings.wasd_record)
        self.fps = self.scene.render.fps / self.scene.render.fps_base
        self.units = units_per_metre(self.scene)
        self.gravity = GRAVITY * self.units
        root_keys = self.root.keys()
        self.has_dynamics = "accel_long" in root_keys and "accel_lat" in root_keys
        self.max_steer = math.radians(float(self.root.get("max_steer", 35.0)))

        # where the vehicle stands now, as Blender evaluates it
        depsgraph = context.evaluated_depsgraph_get()
        rig_eval = arm_obj.evaluated_get(depsgraph)
        matrix = rig_eval.matrix_world @ rig_eval.pose.bones[ROOT].matrix
        position = matrix.to_translation()
        forward = matrix.to_3x3() @ Vector((0.0, 1.0, 0.0))
        self.scale = sum(rig_eval.matrix_world.to_scale()) / 3.0 or 1.0   # uniform armature scale
        self.z = position.z

        self.params = driving.DriveParams(
            max_speed=settings.wasd_max_speed / 3.6 * self.units,
            accel=settings.wasd_acceleration * self.units,
            brake=settings.wasd_braking * self.units,
            wheelbase=wheelbase * self.scale,
            max_steer=self.max_steer,
            grip=settings.wasd_grip * self.units,
            steer_rate=settings.wasd_steer_response,
            steer_return=settings.wasd_steer_response * 1.6,
            coast=1.5 * self.units,
            handbrake=22.0 * self.units,
            rear_ratio=effective_rear_ratio(self.root),
        )
        self.sim = driving.DriveSim(self.params, position.x, position.y, math.atan2(forward.y, forward.x))

        self.poser = RootPoser(arm_obj)
        self.poser.previous = self.root.rotation_euler.copy()
        self.saved = {"location": self.root.location.copy(), "rotation": self.root.rotation_euler.copy(),
                      "frame": self.scene.frame_current,
                      "props": {k: self.root[k] for k in self.LIVE_PROPS if k in root_keys}}
        self.had_driver = _has_travel_driver(arm_obj)
        _remove_travel_driver(arm_obj)          # wheel spin is set directly while driving

        self.start_frame = self.frame = self.scene.frame_current
        self._lag_long = self._lag_lat = 0.0
        if self.record:
            self._key(self.frame)

    # ---- helpers -------------------------------------------------------------------------
    @property
    def speed_kmh(self):
        return self.sim.speed / self.units * 3.6

    def _apply(self, dt):
        sim = self.sim
        root = self.root
        hx, hy = sim.heading
        self.poser.set(sim.x, sim.y, self.z, (hx, hy))
        if self.max_steer > 0.0:
            root["steering"] = max(-1.0, min(1.0, sim.steer_angle / self.max_steer))
        root["travel"] = sim.distance / self.scale
        if self.has_dynamics:           # a little lag so the body settles rather than snaps
            k = min(1.0, dt * 8.0)
            self._lag_long += (sim.accel_long / self.gravity - self._lag_long) * k
            self._lag_lat += (sim.accel_lat / self.gravity - self._lag_lat) * k
            root["accel_long"] = self._lag_long
            root["accel_lat"] = self._lag_lat

    def _key(self, frame):
        self.root.keyframe_insert("location", frame=frame)
        self.root.keyframe_insert("rotation_euler", frame=frame)
        self.root.keyframe_insert('["steering"]', frame=frame)

    # ---- the three things the operator calls ---------------------------------------------
    def tick(self, dt, throttle, steer, handbrake=False, boost=False):
        """Advance the car by dt seconds (a record session always advances exactly one frame)."""
        if self.record:
            self.frame += 1
            self.scene.frame_set(self.frame)
            dt = 1.0 / self.fps
        self.sim.update(dt, throttle, steer, handbrake, boost)
        self._apply(dt)
        if self.record:
            self._key(self.frame)

    def finish(self):
        """Stop driving. Returns the bake result when a recording was baked, else None."""
        root = self.root
        for prop in ("accel_long", "accel_lat"):
            if self.has_dynamics:
                root[prop] = 0.0
        settings = self.settings
        if self.record and self.frame > self.start_frame:
            if "vr_bake_steer" in self.arm.keys():
                self.arm["vr_bake_steer"] = 0          # keep the steering keys that were just recorded
            return bake_motion(
                self.context, self.arm, False, settings.steer_smoothing,
                settings.bake_dynamics, settings.dynamics_smoothing,
                settings.bake_springs, settings.spring_freq, settings.spring_damping,
                frame_range=(self.start_frame, self.frame))
        if self.had_driver:
            restore_live_driver(self.arm)
        return None

    def cancel(self):
        """Throw the drive away: remove what was recorded and put the vehicle back where it was."""
        root = self.root
        if self.record:
            for frame in range(self.start_frame, self.frame + 1):
                for path in ("location", "rotation_euler", '["steering"]'):
                    try:
                        root.keyframe_delete(path, frame=frame)
                    except RuntimeError:
                        pass
            self.scene.frame_set(self.saved["frame"])
        root.location = self.saved["location"]
        root.rotation_euler = self.saved["rotation"]
        for prop, value in self.saved["props"].items():
            root[prop] = value
        if self.had_driver:
            restore_live_driver(self.arm)
