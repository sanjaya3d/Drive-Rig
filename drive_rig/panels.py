# SPDX-License-Identifier: GPL-3.0-or-later
"""3D Viewport sidebar panels (N panel > "Drive-Rig" tab)."""

import textwrap
import types

import bpy

from . import core, info
from .preferences import draw_about

CATEGORY = info.NAME
CONTROLS_ID = "VIEW3D_PT_driverig_controls"


def _rig_and_root(context):
    rig = core.get_rig(context)
    if rig is None:
        return None, None
    return rig, rig.pose.bones.get(core.ROOT)


def _chars_per_line(context):
    """About how many characters fit on a line of the sidebar (Blender labels do not wrap by themselves)."""
    try:
        return max(16, int(context.region.width / (7.0 * context.preferences.system.ui_scale)) - 6)
    except (AttributeError, TypeError, ZeroDivisionError):
        return 32


def _draw_wrapped(layout, context, text, icon='NONE', alert=False):
    """A text block that wraps to the width of the panel. alert=True draws it in red."""
    col = layout.column(align=True)
    col.alert = alert
    for index, line in enumerate(textwrap.wrap(text, _chars_per_line(context))):
        col.label(text=line, icon=icon if index == 0 else 'BLANK1')


def _draw_corner_grid(layout, settings, prefix):
    """The four corner slots laid out like the vehicle seen from above: Left | Right, Front / Rear."""
    split = layout.split(factor=0.18)
    names = split.column(align=True)
    fields = split.column(align=True)
    head = fields.row(align=True)
    head.label(text="Left")
    head.label(text="Right")
    names.label(text="")
    for label, left, right in (("Front", "fl", "fr"), ("Rear", "rl", "rr")):
        names.label(text=label)
        row = fields.row(align=True)
        row.prop(settings, f"{prefix}_{left}", text="")
        row.prop(settings, f"{prefix}_{right}", text="")


def _draw_rear_steering(layout, context, owner, in_setup):
    """The rear-wheel steering switch with its amount. The amount greys out while the switch is off.

    owner is the settings (in Setup) or the Root bone (its custom properties, in the rig controls).
    """
    if in_setup:
        switch, amount = "rear_steer_enabled", "rear_steer"
        enabled = bool(getattr(owner, switch))
    else:
        switch, amount = '["rear_steer_on"]', '["rear_steer"]'
        enabled = bool(owner["rear_steer_on"])
    layout.prop(owner, switch, text="Rear-Wheel Steering", toggle=True)
    sub = layout.column(align=True)
    sub.active = enabled
    sub.prop(owner, amount, text="Amount", slider=True)
    if in_setup:
        text = ("Negative = the rear wheels steer the opposite way (tighter turns). Positive = the same way."
                if enabled else "Off: the rear wheels stay straight (most vehicles).")
        _draw_wrapped(layout, context, text, icon='INFO')


def _is_cyclic(curve):
    try:
        return bool(curve.data.splines[0].use_cyclic_u)
    except (AttributeError, IndexError, TypeError):
        return False


# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

class VIEW3D_PT_driverig_setup(bpy.types.Panel):
    bl_label = "Setup"
    bl_idname = "VIEW3D_PT_driverig_setup"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = CATEGORY

    def draw(self, context):
        layout = self.layout
        settings = context.scene.drive_rig

        try:
            problems = core.setup_problems(settings)
        except Exception:                      # a hint must never stop the panel from drawing
            problems = types.SimpleNamespace(wheels=[], brakes=[])

        layout.prop(settings, "rig_name")

        box = layout.box()
        box.label(text="Body")
        box.prop(settings, "body_object", text="Object")
        box.prop(settings, "body_collection", text="Extra Parts")

        box = layout.box()
        box.label(text="Direction", icon='EMPTY_ARROWS')
        _draw_wrapped(box, context, "Which way does the front of the vehicle face? Pick this before the wheels. "
                                    "Blender's Front view looks at a -Y vehicle.", icon='INFO')
        box.row().prop(settings, "forward_axis", expand=True)

        box = layout.box()
        box.label(text="Wheels", icon='MESH_CYLINDER')
        _draw_wrapped(box, context, "Left and Right are as seen from the driver's seat, looking forward. "
                                    "Make sure to select the correct side tyre.", icon='INFO')
        _draw_corner_grid(box, settings, "wheel")
        for message in problems.wheels:
            _draw_wrapped(box, context, message, icon='ERROR', alert=True)
        if not problems.wheels and all(getattr(settings, f"wheel_{p}", None) is not None
                                       for p in ("fl", "fr", "rl", "rr")):
            box.label(text="The wheel sides look right.", icon='CHECKMARK')
        box.prop(settings, "auto_radius")
        if not settings.auto_radius:
            box.prop(settings, "manual_radius")

        box = layout.box()
        box.label(text="Brakes (optional)", icon='MESH_TORUS')
        _draw_wrapped(box, context, "Pick the brake (caliper) of each wheel, on the same side as that wheel. "
                                    "It steers with the wheel but does not spin.", icon='INFO')
        _draw_corner_grid(box, settings, "brake")
        for message in problems.brakes:
            _draw_wrapped(box, context, message, icon='ERROR', alert=True)

        box = layout.box()
        box.label(text="Vehicle")
        box.prop(settings, "steering_max_deg")
        _draw_rear_steering(box, context, settings, in_setup=True)
        box.prop(settings, "ground")

        layout.operator("driverig.build", icon='ARMATURE_DATA')


# ---------------------------------------------------------------------------
# Rig controls (shown when a Drive-Rig armature is active)
# ---------------------------------------------------------------------------

class VIEW3D_PT_driverig_controls(bpy.types.Panel):
    bl_label = "Rig Controls"
    bl_idname = CONTROLS_ID
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = CATEGORY

    @classmethod
    def poll(cls, context):
        return core.get_rig(context) is not None

    def draw(self, context):
        layout = self.layout
        rig, root = _rig_and_root(context)
        if root is None:
            layout.label(text="Root bone is missing", icon='ERROR')
            return
        layout.label(text=rig.name, icon='ARMATURE_DATA')
        col = layout.column(align=True)
        col.prop(root, '["steering"]', text="Steering", slider=True)
        col.prop(root, '["max_steer"]', text="Max Steering")
        col.prop(root, '["ackermann"]', text="Ackermann", slider=True)
        if "rear_steer_on" in root.keys():
            _draw_rear_steering(layout, context, root, in_setup=False)
        elif "rear_steer" in root.keys():                    # a rig made before the on/off switch existed
            col.prop(root, '["rear_steer"]', text="Rear Steering", slider=True)
        if core.has_controllers(rig):
            layout.label(text="Or turn the yellow steering wheel.")


class VIEW3D_PT_driverig_ground(bpy.types.Panel):
    bl_label = "Ground & Suspension"
    bl_idname = "VIEW3D_PT_driverig_ground"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_parent_id = CONTROLS_ID
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        rig, root = _rig_and_root(context)
        if root is None:
            return
        settings = context.scene.drive_rig
        pose = rig.pose.bones

        col = layout.column(align=True)
        col.prop(root, '["ground_follow"]', text="Ground Follow", slider=True)
        ground_bone = pose.get(core.bone_name("Ground", "FL"))
        con = ground_bone.constraints.get(core.GROUND_CON) if ground_bone else None
        target = con.target if con is not None else None
        col.label(text="Ground: " + (target.name if target else "none"))
        col.prop(settings, "ground", text="Change")
        col.operator("driverig.apply_ground", icon='FILE_REFRESH')

        layout.separator()
        if "body_follow" in root.keys():
            col = layout.column(align=True)
            col.prop(root, '["body_follow"]', text="Body Follow", slider=True)
            col.prop(root, '["max_tilt"]', text="Max Tilt")
            col.prop(root, '["susp_up"]', text="Travel Up")
            col.prop(root, '["susp_down"]', text="Travel Down")
        else:
            layout.label(text="Built with an old version - remove and rebuild", icon='INFO')
            layout.label(text="the rig to get suspension and tilt.")


class VIEW3D_PT_driverig_dynamics(bpy.types.Panel):
    bl_label = "Body Dynamics"
    bl_idname = "VIEW3D_PT_driverig_dynamics"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_parent_id = CONTROLS_ID
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        rig, root = _rig_and_root(context)
        if root is None:
            return
        if "pitch_gain" not in root.keys():
            layout.label(text="Built with an old version - remove and rebuild", icon='INFO')
            layout.label(text="the rig to get body dynamics.")
            return

        col = layout.column(align=True)
        col.prop(root, '["pitch_gain"]', text="Dive / Squat (deg per g)")
        col.prop(root, '["roll_gain"]', text="Cornering Roll (deg per g)")
        col = layout.column(align=True)
        col.prop(root, '["accel_long"]', text="Accel Long (g)")
        col.prop(root, '["accel_lat"]', text="Accel Lat (g)")
        if "spring_heave" in root.keys():
            col = layout.column(align=True)
            col.prop(root, '["spring_pitch"]', text="Spring Pitch (deg)")
            col.prop(root, '["spring_roll"]', text="Spring Roll (deg)")
            col.prop(root, '["spring_heave"]', text="Spring Bounce")
        else:
            layout.label(text="Rebuild the rig for terrain bounce.", icon='INFO')


class VIEW3D_PT_driverig_wheels(bpy.types.Panel):
    bl_label = "Wheels"
    bl_idname = "VIEW3D_PT_driverig_wheels"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_parent_id = CONTROLS_ID
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        rig, root = _rig_and_root(context)
        if root is None:
            return
        layout.label(text="Radius")
        row = layout.row(align=True)
        for pos in core.POSITIONS:
            wheel = rig.pose.bones.get(core.bone_name("Wheel", pos))
            if wheel is not None:
                row.prop(wheel, '["radius"]', text=pos)


# ---------------------------------------------------------------------------
# Animation (its own tab): WASD driving or Follow Path, chosen with a switch
# ---------------------------------------------------------------------------

def _draw_follow_path(layout, settings, context=None):
    layout.prop(settings, "path_object")
    # the value bar: drag it and the vehicle moves along the path; 0 puts it back at the start
    layout.prop(settings, "path_fixed_factor", slider=True)
    _draw_wrapped(layout, context, "Drag to move the vehicle along the path. 0 = back at the start.", icon='INFO')
    layout.prop(settings, "path_fixed", toggle=True)
    if settings.path_fixed:
        # one fixed place on the path, like the Follow Path constraint's Fixed Position
        layout.prop(settings, "path_reverse")
        layout.prop(settings, "path_offset")
        layout.prop(settings, "path_follow_curve")
        layout.prop(settings, "path_use_height")
        layout.operator("driverig.place_on_path", icon='REC')
        return
    layout.prop(settings, "path_use_scene_range")
    if not settings.path_use_scene_range:
        row = layout.row(align=True)
        row.prop(settings, "path_start", text="Start")
        row.prop(settings, "path_end", text="End")
    layout.prop(settings, "path_ease")
    layout.prop(settings, "path_start_offset")
    layout.prop(settings, "path_offset")
    layout.prop(settings, "path_reverse")
    if _is_cyclic(settings.path_object):
        layout.prop(settings, "path_laps")
    layout.prop(settings, "path_follow_curve")
    layout.prop(settings, "path_use_height")
    layout.prop(settings, "path_auto_steer")
    layout.operator("driverig.follow_path", icon='CURVE_PATH')


def _draw_wasd(layout, settings):
    layout.prop(settings, "wasd_record")
    col = layout.column(align=True)
    col.prop(settings, "wasd_max_speed")
    col.prop(settings, "wasd_acceleration")
    col.prop(settings, "wasd_braking")
    col.prop(settings, "wasd_grip")
    col.prop(settings, "wasd_steer_response")
    layout.operator("driverig.drive", icon='PLAY')

    col = layout.column(align=True)
    col.label(text="W gas   S brake / reverse")
    col.label(text="A left   D right   Space handbrake")
    col.label(text="Shift boost   Esc finish   Right-click discard")


class VIEW3D_PT_driverig_animation(bpy.types.Panel):
    bl_label = "Animation"
    bl_idname = "VIEW3D_PT_driverig_animation"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = CATEGORY

    @classmethod
    def poll(cls, context):
        return core.get_rig(context) is not None

    def draw(self, context):
        layout = self.layout
        settings = context.scene.drive_rig
        layout.row().prop(settings, "animation_mode", expand=True)       # WASD | Follow Path
        layout.separator()
        if settings.animation_mode == 'PATH':
            _draw_follow_path(layout, settings, context)
        else:
            _draw_wasd(layout, settings)


class VIEW3D_PT_driverig_motion(bpy.types.Panel):
    bl_label = "Motion & Bake"
    bl_idname = "VIEW3D_PT_driverig_motion"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_parent_id = CONTROLS_ID

    def draw(self, context):
        layout = self.layout
        rig, root = _rig_and_root(context)
        if root is None:
            return
        settings = context.scene.drive_rig

        if rig.get("vr_bake_start") is not None:
            layout.label(text=f"Baked frames {rig.get('vr_bake_start')} - {rig.get('vr_bake_end')}",
                         icon='REC')
        layout.prop(root, '["travel"]', text="Travel")

        col = layout.column(align=True)
        col.prop(settings, "bake_steering")
        if settings.bake_steering:
            col.prop(settings, "steer_smoothing")
        col.prop(settings, "bake_dynamics")
        if settings.bake_dynamics:
            col.prop(settings, "dynamics_smoothing")
        col.prop(settings, "bake_springs")
        if settings.bake_springs:
            col.prop(settings, "spring_freq")
            col.prop(settings, "spring_damping")

        layout.operator("driverig.bake_motion", icon='REC')
        layout.operator("driverig.clear_bake", icon='FILE_REFRESH')


class VIEW3D_PT_driverig_manage(bpy.types.Panel):
    bl_label = "Manage"
    bl_idname = "VIEW3D_PT_driverig_manage"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_parent_id = CONTROLS_ID
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        rig = core.get_rig(context)
        if rig is not None:
            layout.prop(rig, "show_in_front", text="X-Ray Controllers")
            if core.has_controllers(rig):
                shown = core.mechanical_visible(rig)
                layout.operator("driverig.toggle_mechanical",
                                text="Hide Mechanical Bones" if shown else "Show Mechanical Bones",
                                icon='HIDE_ON' if shown else 'HIDE_OFF')
            else:
                layout.label(text="Rebuild the rig to get controllers.", icon='INFO')
        col = layout.column(align=True)
        col.alert = True                                   # red buttons
        col.operator("driverig.update_rig", icon='FILE_REFRESH')
        col.operator("driverig.remove", icon='TRASH')


# ---------------------------------------------------------------------------
# About
# ---------------------------------------------------------------------------

class VIEW3D_PT_driverig_about(bpy.types.Panel):
    bl_label = "About"
    bl_idname = "VIEW3D_PT_driverig_about"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = CATEGORY
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        draw_about(self.layout)


classes = (
    VIEW3D_PT_driverig_setup,
    VIEW3D_PT_driverig_controls,
    VIEW3D_PT_driverig_ground,
    VIEW3D_PT_driverig_dynamics,
    VIEW3D_PT_driverig_wheels,
    VIEW3D_PT_driverig_motion,
    VIEW3D_PT_driverig_manage,
    VIEW3D_PT_driverig_animation,
    VIEW3D_PT_driverig_about,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
