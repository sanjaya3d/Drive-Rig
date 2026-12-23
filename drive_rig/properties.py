# SPDX-License-Identifier: GPL-3.0-or-later
"""Scene-level settings used by the Setup panel."""

import traceback

import bpy
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)


def _poll_mesh(self, obj):
    return obj.type == 'MESH'


def _poll_curve(self, obj):
    return obj.type == 'CURVE'


def _move_vehicle_on_path(self, context):
    """The Position on Path value bar: put the vehicle at that position as the value changes (live, no keyframes).

    An update callback must never raise, so everything is caught here.
    """
    try:
        from . import core
        rig = core.get_rig(context)
        if rig is None or self.path_object is None:
            return
        core.place_on_path(context, rig, self.path_object, self.path_fixed_factor, self.path_reverse,
                           self.path_offset, self.path_use_height, self.path_follow_curve, key=False)
    except Exception as exc:
        if exc.__class__.__name__ != "DriveRigError":          # a bad curve is the user's to fix; bugs are not
            traceback.print_exc()


def _update_if_fixed(self, context):
    """Changing a placement option while Fixed Position is on moves the vehicle to match."""
    if self.path_fixed:
        _move_vehicle_on_path(self, context)


class DriveRigSettings(bpy.types.PropertyGroup):
    rig_name: StringProperty(
        name="Rig Name",
        description="Name of the armature that will be created",
        default="DriveRig",
    )

    body_object: PointerProperty(
        name="Body",
        description="Main body object. It will follow the Body bone",
        type=bpy.types.Object,
    )
    body_collection: PointerProperty(
        name="Body Parts",
        description="Optional collection of extra parts (doors, lights, ...) that should follow the body. "
                    "Wheels and the ground object are skipped automatically",
        type=bpy.types.Collection,
    )

    wheel_fl: PointerProperty(name="Front Left", type=bpy.types.Object, poll=_poll_mesh,
                              description="Front-left wheel (one mesh object)")
    wheel_fr: PointerProperty(name="Front Right", type=bpy.types.Object, poll=_poll_mesh,
                              description="Front-right wheel (one mesh object)")
    wheel_rl: PointerProperty(name="Rear Left", type=bpy.types.Object, poll=_poll_mesh,
                              description="Rear-left wheel (one mesh object)")
    wheel_rr: PointerProperty(name="Rear Right", type=bpy.types.Object, poll=_poll_mesh,
                              description="Rear-right wheel (one mesh object)")

    brake_fl: PointerProperty(name="Front Left", type=bpy.types.Object,
                              description="Optional front-left brake (caliper). It steers with the wheel and moves "
                                          "with the suspension, but does not spin")
    brake_fr: PointerProperty(name="Front Right", type=bpy.types.Object,
                              description="Optional front-right brake (caliper). It steers with the wheel and moves "
                                          "with the suspension, but does not spin")
    brake_rl: PointerProperty(name="Rear Left", type=bpy.types.Object,
                              description="Optional rear-left brake (caliper). It steers with the wheel and moves "
                                          "with the suspension, but does not spin")
    brake_rr: PointerProperty(name="Rear Right", type=bpy.types.Object,
                              description="Optional rear-right brake (caliper). It steers with the wheel and moves "
                                          "with the suspension, but does not spin")

    forward_axis: EnumProperty(
        name="Forward Axis",
        description="Direction the vehicle faces in world space",
        items=[
            ('NEG_Y', "-Y", "Vehicle faces -Y (Blender's Front view looks at it)"),
            ('POS_Y', "+Y", "Vehicle faces +Y"),
            ('NEG_X', "-X", "Vehicle faces -X"),
            ('POS_X', "+X", "Vehicle faces +X"),
        ],
        default='NEG_Y',
    )

    auto_radius: BoolProperty(
        name="Auto Radius",
        description="Measure each wheel's radius from its mesh height",
        default=True,
    )
    manual_radius: FloatProperty(
        name="Wheel Radius",
        description="Radius used for all wheels when Auto Radius is off",
        default=0.35,
        min=0.001,
        unit='LENGTH',
    )

    steering_max_deg: FloatProperty(
        name="Max Steering",
        description="Front wheel angle in degrees at full steering lock",
        default=35.0,
        min=1.0,
        max=80.0,
    )

    rear_steer_enabled: BoolProperty(
        name="Rear-Wheel Steering",
        description="Turn this on only if the vehicle has rear-wheel steering. Off = the rear wheels always stay "
                    "straight (most vehicles). You can switch it on or off later on the rig",
        default=False,
    )
    rear_steer: FloatProperty(
        name="Rear Steering Amount",
        description="How much the rear wheels steer, as a fraction of the front angle. Negative = the rear wheels "
                    "steer the opposite way (tighter turns at low speed), positive = the same way (stable at high "
                    "speed). Only used while Rear-Wheel Steering is on. You can change it later on the rig",
        default=-0.5,
        min=-1.0,
        max=1.0,
        precision=2,
    )

    ground: PointerProperty(
        name="Ground",
        description="Mesh the wheels should rest on. Leave empty for a flat, ground-free rig",
        type=bpy.types.Object,
        poll=_poll_mesh,
    )

    bake_steering: BoolProperty(
        name="Also Bake Steering",
        description="Estimate steering from how the Root bone turns while it drives, and keyframe it",
        default=False,
    )
    steer_smoothing: IntProperty(
        name="Steering Smoothing",
        description="Average the baked steering over this many frames on each side",
        default=2,
        min=0,
        max=15,
    )
    bake_dynamics: BoolProperty(
        name="Bake Body Dynamics",
        description="Also bake acceleration (brake dive, squat and cornering roll) from the Root bone's motion. "
                    "Needs a rig built with v0.3 or newer",
        default=True,
    )
    bake_springs: BoolProperty(
        name="Bake Spring Response",
        description="Run the body motion through a spring-damper so it lags, overshoots and bounces "
                    "instead of reacting instantly. Terrain bounce needs a rig built with v0.4 or newer; "
                    "on older rigs only the dive, squat and roll get the spring",
        default=True,
    )
    spring_freq: FloatProperty(
        name="Spring Frequency",
        description="How fast the body oscillates, in Hz. Real cars ride at about 1 to 2. "
                    "Higher = stiffer and quicker",
        default=1.5,
        min=0.2,
        max=6.0,
        precision=2,
    )
    spring_damping: FloatProperty(
        name="Spring Damping",
        description="0.2 = very bouncy, 0.5 = a lively settle, 1.0 = no overshoot at all",
        default=0.5,
        min=0.05,
        max=2.0,
        precision=2,
    )
    dynamics_smoothing: IntProperty(
        name="Dynamics Smoothing",
        description="Average the baked accelerations over this many frames on each side. "
                    "Raise it if the body twitches, e.g. with linear keyframes",
        default=3,
        min=0,
        max=15,
    )


    # ---- Animation tab -----------------------------------------------------------------------
    animation_mode: EnumProperty(
        name="Animation Mode",
        description="Choose how to animate the vehicle",
        items=[
            ('WASD', "WASD", "Drive the vehicle with the keyboard, and record it as animation if you like", 'PLAY', 0),
            ('PATH', "Follow Path", "Drive the vehicle along a curve, or place it on one", 'CURVE_PATH', 1),
        ],
        default='WASD',
    )

    # ---- Follow Path -------------------------------------------------------------------------
    path_object: PointerProperty(
        name="Path",
        description="The curve the vehicle should drive along",
        type=bpy.types.Object,
        poll=_poll_curve,
    )
    path_use_scene_range: BoolProperty(
        name="Use Scene Frame Range",
        description="Drive the path from the scene's start frame to its end frame",
        default=True,
    )
    path_start: IntProperty(name="Start Frame", description="Frame where the vehicle sets off", default=1)
    path_end: IntProperty(name="End Frame", description="Frame where the vehicle reaches the end", default=250)
    path_ease: EnumProperty(
        name="Speed",
        description="How the speed changes over time",
        items=[
            ('EASE_IN_OUT', "Ease In and Out", "Accelerate from standstill and slow down to a stop"),
            ('LINEAR', "Constant", "The same speed all the way"),
            ('EASE_IN', "Ease In", "Accelerate from standstill, then keep going"),
            ('EASE_OUT', "Ease Out", "Start at speed and slow down to a stop"),
        ],
        default='EASE_IN_OUT',
    )
    path_reverse: BoolProperty(name="Reverse Direction", description="Drive the path backwards", default=False,
                                    update=_update_if_fixed)
    path_laps: IntProperty(name="Laps", description="How many times to drive round a closed curve",
                           default=1, min=1, max=50)
    path_start_offset: FloatProperty(
        name="Start Offset",
        description="Set off this far along the path (a distance from its start) instead of from the very start. "
                    "On a closed path it sets off from that point and finishes back there",
        default=0.0,
        min=0.0,
        unit='LENGTH',
    )
    path_fixed: BoolProperty(
        name="Fixed Position",
        description="Place the vehicle at one spot on the path instead of driving along it (like the Follow Path "
                    "constraint's Fixed Position)",
        default=False,
    )
    path_fixed_factor: FloatProperty(
        name="Position on Path",
        description="Drag to move the vehicle along the path: 0 = back at the start, 1 = the end (a closed path wraps "
                    "round). It moves live; use the key button to keep a position at the current frame",
        default=0.0,
        min=0.0,
        max=1.0,
        subtype='FACTOR',
        update=_move_vehicle_on_path,
    )
    path_follow_curve: BoolProperty(
        name="Follow Curve",
        description="Turn the vehicle to face along the path. Off keeps the direction it already has",
        default=True,
        update=_update_if_fixed,
    )
    path_offset: FloatProperty(
        name="Side Offset",
        description="Drive this far to the right of the path (negative = left)",
        update=_update_if_fixed,
        default=0.0,
        unit='LENGTH',
    )
    path_use_height: BoolProperty(
        name="Follow Path Height",
        description="Also follow the curve's up and down movement. Off keeps the vehicle on the ground "
                    "level (the ground mesh handles hills)",
        default=False,
        update=_update_if_fixed,
    )
    path_auto_steer: BoolProperty(
        name="Auto Steer",
        description="Work out the steering from the path's bends and keyframe it",
        default=True,
    )


    # ---- WASD driving ------------------------------------------------------------------------
    wasd_record: BoolProperty(
        name="Record Animation",
        description="Play the scene as you drive and keyframe the vehicle (location, rotation and steering), then "
                    "bake wheel spin, dynamics and springs. Off = free driving that does not change the animation",
        default=True,
    )
    wasd_max_speed: FloatProperty(
        name="Top Speed", description="Highest forward speed, in km/h (Shift boosts it)",
        default=90.0, min=5.0, max=400.0, precision=0)
    wasd_acceleration: FloatProperty(
        name="Acceleration", description="How quickly the vehicle gains speed, in metres per second squared",
        default=6.0, min=0.5, max=30.0, precision=1)
    wasd_braking: FloatProperty(
        name="Braking", description="How hard S brakes, in metres per second squared",
        default=14.0, min=1.0, max=40.0, precision=1)
    wasd_grip: FloatProperty(
        name="Grip", description="Highest sideways acceleration, in metres per second squared. At speed the steering "
                                 "angle is reduced so the vehicle stays within this",
        default=12.0, min=2.0, max=40.0, precision=1)
    wasd_steer_response: FloatProperty(
        name="Steering Response", description="How quickly the steering follows A and D. Higher = snappier",
        default=3.0, min=0.5, max=10.0, precision=1)


classes = (DriveRigSettings,)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.drive_rig = PointerProperty(type=DriveRigSettings)


def unregister():
    del bpy.types.Scene.drive_rig
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
