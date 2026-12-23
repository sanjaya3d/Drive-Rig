# SPDX-License-Identifier: GPL-3.0-or-later
"""Add-on preferences page: about and contact links."""

import bpy

from . import info


def draw_about(layout):
    """Shared by the preferences page and the sidebar About panel."""
    col = layout.column(align=True)
    col.label(text=f"{info.NAME} {info.VERSION}")
    col.label(text=f"by {info.AUTHOR} - free and open source (GPL-3.0-or-later)")
    layout.label(text="Contact me:")
    row = layout.row(align=True)
    row.operator("wm.url_open", text="Facebook", icon='URL').url = info.FACEBOOK_URL
    row.operator("wm.url_open", text="Review", icon='URL').url = info.REVIEW_URL
    layout.label(text="Enjoying Drive-Rig? Please leave a review.")


class DRIVERIG_Preferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    def draw(self, context):
        draw_about(self.layout)


classes = (DRIVERIG_Preferences,)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
