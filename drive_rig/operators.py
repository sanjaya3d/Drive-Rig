# SPDX-License-Identifier: GPL-3.0-or-later
"""Operators for Drive-Rig."""

import time
import traceback

import bpy

from . import core


class _RigOperator(bpy.types.Operator):
    """Base class for operators that need an active vehicle rig."""

    @classmethod
    def poll(cls, context):
        return core.get_rig(context) is not None


class DRIVERIG_OT_build(bpy.types.Operator):
    bl_idname = "driverig.build"
    bl_label = "Build Drive-Rig"
    bl_description = "Create a rig from the body, wheels and ground assigned in the panel"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        settings = context.scene.drive_rig
        try:
            rig = core.build_rig(context, settings)
        except core.DriveRigError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        except Exception as exc:  # unexpected: keep the traceback for bug reports
            traceback.print_exc()
            self.report({'ERROR'}, f"Rig build failed: {exc} (see the system console)")
            return {'CANCELLED'}
        self.report({'INFO'}, f"Built '{rig.name}'. Enter Pose mode and move the Root bone.")
        return {'FINISHED'}


class DRIVERIG_OT_bake_motion(_RigOperator):
    bl_idname = "driverig.bake_motion"
    bl_label = "Bake Motion"
    bl_description = ("Sample the Root bone over the scene frame range and keyframe the travel distance, "
                      "and optionally steering and body dynamics (brake dive, squat, cornering roll). "
                      "Needed for curved paths, reversing and body dynamics")
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        rig = core.get_rig(context)
        settings = context.scene.drive_rig
        try:
            result = core.bake_motion(
                context, rig, settings.bake_steering, settings.steer_smoothing,
                settings.bake_dynamics, settings.dynamics_smoothing,
                settings.bake_springs, settings.spring_freq, settings.spring_damping)
        except core.DriveRigError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        except Exception as exc:
            traceback.print_exc()
            self.report({'ERROR'}, f"Bake failed: {exc} (see the system console)")
            return {'CANCELLED'}
        frames = context.scene.frame_end - context.scene.frame_start + 1
        extras = []
        if result.dynamics:
            extras.append("body dynamics")
        if result.springs:
            extras.append("spring response")
        summary = f"Baked {frames} frames ({result.total:.2f} units travelled"
        summary += (", " + ", ".join(extras) + ")") if extras else ")"

        notes = []
        if settings.bake_dynamics and not result.dynamics:
            notes.append("This rig was built before v0.3 and has no body dynamics")
        if settings.bake_springs and not result.terrain:
            notes.append("Terrain bounce needs a rig built with v0.4")
        if notes:
            self.report({'WARNING'}, summary + ". " + "; ".join(notes) + " - remove and rebuild the rig to use these features")
        else:
            self.report({'INFO'}, summary)
        return {'FINISHED'}


class DRIVERIG_OT_clear_bake(_RigOperator):
    bl_idname = "driverig.clear_bake"
    bl_label = "Clear Bake"
    bl_description = "Delete baked keyframes and go back to live wheel rotation from the Root bone's Y location"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        core.clear_bake(core.get_rig(context))
        self.report({'INFO'}, "Baked keys removed; live driver restored")
        return {'FINISHED'}


class DRIVERIG_OT_apply_ground(_RigOperator):
    bl_idname = "driverig.apply_ground"
    bl_label = "Apply Ground"
    bl_description = "Use the Ground object from the Setup panel for this rig (empty = no ground)"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        settings = context.scene.drive_rig
        core.apply_ground(core.get_rig(context), settings.ground)
        return {'FINISHED'}


class DRIVERIG_OT_follow_path(_RigOperator):
    bl_idname = "driverig.follow_path"
    bl_label = "Follow Path"
    bl_description = ("Drive the vehicle along the chosen curve: keyframes the Root bone along it, then bakes "
                      "wheel spin, steering (if Auto Steer is on) and the body motion")
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        rig = core.get_rig(context)
        settings = context.scene.drive_rig
        curve = settings.path_object
        if curve is None:
            self.report({'ERROR'}, "Pick the path curve first")
            return {'CANCELLED'}
        scene = context.scene
        if settings.path_use_scene_range:
            start, end = scene.frame_start, scene.frame_end
        else:
            start, end = settings.path_start, settings.path_end
        try:
            length = core.follow_path(
                context, rig, curve, start, end, settings.path_ease, settings.path_reverse,
                settings.path_laps, settings.path_offset, settings.path_use_height,
                settings.path_start_offset, settings.path_follow_curve)
            result = core.bake_motion(
                context, rig, settings.path_auto_steer, settings.steer_smoothing,
                settings.bake_dynamics, settings.dynamics_smoothing,
                settings.bake_springs, settings.spring_freq, settings.spring_damping,
                frame_range=(start, end))
        except core.DriveRigError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        except Exception as exc:
            traceback.print_exc()
            self.report({'ERROR'}, f"Follow Path failed: {exc} (see the system console)")
            return {'CANCELLED'}
        extras = ["wheel spin"]
        if settings.path_auto_steer:
            extras.append("steering")
        if result.dynamics:
            extras.append("body dynamics")
        if result.springs:
            extras.append("spring response")
        self.report({'INFO'}, f"Following '{curve.name}' over frames {start}-{end} "
                              f"({length:.1f} units). Baked: {', '.join(extras)}")
        return {'FINISHED'}


class DRIVERIG_OT_place_on_path(_RigOperator):
    bl_idname = "driverig.place_on_path"
    bl_label = "Key Position"
    bl_description = ("Key the vehicle at the chosen Position on the path at the current frame, so it stays there. "
                      "(Dragging the Position bar only moves the vehicle, it does not key it)")
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        rig = core.get_rig(context)
        settings = context.scene.drive_rig
        curve = settings.path_object
        if curve is None:
            self.report({'ERROR'}, "Pick the path curve first")
            return {'CANCELLED'}
        try:
            core.place_on_path(context, rig, curve, settings.path_fixed_factor, settings.path_reverse,
                               settings.path_offset, settings.path_use_height, settings.path_follow_curve)
        except core.DriveRigError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        except Exception as exc:
            traceback.print_exc()
            self.report({'ERROR'}, f"Place on Path failed: {exc} (see the system console)")
            return {'CANCELLED'}
        self.report({'INFO'}, f"Keyed on '{curve.name}' at {settings.path_fixed_factor:.0%} of the path "
                              f"(frame {context.scene.frame_current})")
        return {'FINISHED'}


THROTTLE_UP = {'W', 'UP_ARROW'}
THROTTLE_DOWN = {'S', 'DOWN_ARROW'}
STEER_LEFT = {'A', 'LEFT_ARROW'}
STEER_RIGHT = {'D', 'RIGHT_ARROW'}
HANDBRAKE = {'SPACE'}
BOOST = {'LEFT_SHIFT', 'RIGHT_SHIFT'}
DRIVE_KEYS = THROTTLE_UP | THROTTLE_DOWN | STEER_LEFT | STEER_RIGHT | HANDBRAKE | BOOST


class DRIVERIG_OT_drive(_RigOperator):
    bl_idname = "driverig.drive"
    bl_label = "Drive with WASD"
    bl_description = ("Drive the vehicle in the viewport: W gas, S brake and reverse, A and D steer, Space handbrake, "
                      "Shift boost. Esc finishes, right-click discards. Can record the drive as animation")
    bl_options = {'REGISTER', 'UNDO'}

    _session = None
    _timer = None

    def invoke(self, context, event):
        rig = core.get_rig(context)
        try:
            self._session = core.DriveSession(context, rig, context.scene.drive_rig)
        except core.DriveRigError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        except Exception as exc:
            traceback.print_exc()
            self.report({'ERROR'}, f"Could not start driving: {exc} (see the system console)")
            return {'CANCELLED'}
        self._keys = set()
        self._last = time.monotonic()
        wm = context.window_manager
        step = 1.0 / self._session.fps if self._session.record else 1.0 / 60.0
        self._timer = wm.event_timer_add(step, window=context.window)
        wm.modal_handler_add(self)
        self._show_status(context)
        return {'RUNNING_MODAL'}

    # ---- helpers --------------------------------------------------------------------------
    def _controls(self):
        keys = self._keys
        throttle = (1.0 if keys & THROTTLE_UP else 0.0) - (1.0 if keys & THROTTLE_DOWN else 0.0)
        steer = (1.0 if keys & STEER_LEFT else 0.0) - (1.0 if keys & STEER_RIGHT else 0.0)
        return throttle, steer, bool(keys & HANDBRAKE), bool(keys & BOOST)

    def _show_status(self, context):
        session = self._session
        mode = f"REC frame {session.frame}" if session.record else "free drive"
        text = (f"Drive-Rig ({mode})   W gas   S brake/reverse   A D steer   Space handbrake   Shift boost   "
                f"Esc finish   Right-click discard   |   {session.speed_kmh:+.0f} km/h")
        try:
            context.workspace.status_text_set(text)
        except Exception:
            pass

    def _cleanup(self, context):
        wm = context.window_manager
        if self._timer is not None:
            wm.event_timer_remove(self._timer)
            self._timer = None
        try:
            context.workspace.status_text_set(None)
        except Exception:
            pass

    # ---- the modal loop -------------------------------------------------------------------
    def modal(self, context, event):
        session = self._session
        if event.type == 'TIMER':
            now = time.monotonic()
            dt = min(max(now - self._last, 0.0), 0.1)
            self._last = now
            try:
                session.tick(dt, *self._controls())
            except Exception as exc:
                traceback.print_exc()
                self._cleanup(context)
                self.report({'ERROR'}, f"Driving stopped: {exc} (see the system console)")
                return {'CANCELLED'}
            self._show_status(context)
            if context.area is not None:
                context.area.tag_redraw()
            return {'RUNNING_MODAL'}

        if event.type in DRIVE_KEYS:
            if event.value == 'PRESS':
                self._keys.add(event.type)
            elif event.value == 'RELEASE':
                self._keys.discard(event.type)
            return {'RUNNING_MODAL'}

        if event.type in {'ESC', 'RET', 'NUMPAD_ENTER'} and event.value == 'PRESS':
            return self._finish(context)
        if event.type == 'RIGHTMOUSE' and event.value == 'PRESS':
            return self._discard(context)
        return {'PASS_THROUGH'}          # let the mouse orbit, zoom and pan the view while driving

    def _finish(self, context):
        session = self._session
        self._cleanup(context)
        try:
            result = session.finish()
        except core.DriveRigError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        except Exception as exc:
            traceback.print_exc()
            self.report({'ERROR'}, f"Could not finish the drive: {exc} (see the system console)")
            return {'CANCELLED'}
        if session.record:
            frames = session.frame - session.start_frame + 1
            extras = ["wheel spin"]
            if result is not None and result.dynamics:
                extras.append("body dynamics")
            if result is not None and result.springs:
                extras.append("spring response")
            self.report({'INFO'}, f"Recorded {frames} frames ({session.start_frame}-{session.frame}). "
                                  f"Baked: {', '.join(extras)}")
        else:
            self.report({'INFO'}, "Stopped driving")
        return {'FINISHED'}

    def _discard(self, context):
        session = self._session
        self._cleanup(context)
        session.cancel()
        self.report({'INFO'}, "Drive discarded")
        return {'CANCELLED'}

    def cancel(self, context):
        """Blender calls this if the modal operator is cancelled from outside (e.g. a file is loaded)."""
        self._cleanup(context)


class DRIVERIG_OT_toggle_mechanical(_RigOperator):
    bl_idname = "driverig.toggle_mechanical"
    bl_label = "Show / Hide Mechanical Bones"
    bl_description = ("Show or hide the bones that do the work behind the scenes (body solver, suspension, "
                      "wheel steering). They are hidden by default so only the controllers remain")
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        rig = core.get_rig(context)
        return rig is not None and core.has_controllers(rig)

    def execute(self, context):
        rig = core.get_rig(context)
        core.set_mechanical_visible(rig, not core.mechanical_visible(rig))
        return {'FINISHED'}


class DRIVERIG_OT_update_rig(_RigOperator):
    bl_idname = "driverig.update_rig"
    bl_label = "Update Rig"
    bl_description = ("Rebuild the rig from the current Setup settings. Use it after changing the wheels, the "
                      "direction, rear-wheel steering or other Setup values. Animation on the old rig is lost")
    bl_options = {'REGISTER', 'UNDO'}

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=380)

    def draw(self, context):
        col = self.layout.column(align=True)
        for line in ("Rebuild the rig from the current Setup settings.",
                     "The old rig is removed, so animation on it is lost.",
                     "Your suspension and dynamics tuning is kept.",
                     "Ctrl+Z brings the old rig back."):
            col.label(text=line)

    def execute(self, context):
        settings = context.scene.drive_rig
        missing = core.missing_setup_items(settings)
        if missing:                                           # never remove a rig that cannot be replaced
            self.report({'ERROR'}, "Fill in these in Setup first: " + ", ".join(missing))
            return {'CANCELLED'}
        old = core.get_rig(context)
        tuning = core.snapshot_tuning(old)
        try:
            core.remove_rig(context, old)
        except Exception as exc:
            traceback.print_exc()
            self.report({'ERROR'}, f"Could not remove the old rig: {exc} (see the system console)")
            return {'CANCELLED'}
        try:
            rig = core.build_rig(context, settings)
        except core.DriveRigError as exc:
            # The old rig is gone, so this step must stay on the undo stack: FINISHED lets one Ctrl+Z bring it back.
            self.report({'ERROR'}, f"The old rig was removed but the new one could not be built: {exc} "
                                   "Fix the Setup and press Build, or press Ctrl+Z to get the old rig back.")
            return {'FINISHED'}
        except Exception as exc:
            traceback.print_exc()
            self.report({'ERROR'}, f"The old rig was removed but the new one failed: {exc} "
                                   "(see the system console). Press Ctrl+Z to get the old rig back.")
            return {'FINISHED'}
        core.restore_tuning(rig, tuning)
        self.report({'INFO'}, f"Updated '{rig.name}' from the Setup settings. Your suspension and dynamics tuning was kept.")
        return {'FINISHED'}


class DRIVERIG_OT_remove(_RigOperator):
    bl_idname = "driverig.remove"
    bl_label = "Remove Rig"
    bl_description = "Unparent the body and wheels (back to their rest positions) and delete the armature"
    bl_options = {'REGISTER', 'UNDO'}

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        try:
            core.remove_rig(context, core.get_rig(context))
        except Exception as exc:
            traceback.print_exc()
            self.report({'ERROR'}, f"Could not remove rig: {exc}")
            return {'CANCELLED'}
        self.report({'INFO'}, "Rig removed")
        return {'FINISHED'}


classes = (
    DRIVERIG_OT_build,
    DRIVERIG_OT_bake_motion,
    DRIVERIG_OT_clear_bake,
    DRIVERIG_OT_apply_ground,
    DRIVERIG_OT_follow_path,
    DRIVERIG_OT_place_on_path,
    DRIVERIG_OT_drive,
    DRIVERIG_OT_toggle_mechanical,
    DRIVERIG_OT_update_rig,
    DRIVERIG_OT_remove,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
