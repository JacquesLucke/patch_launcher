# SPDX-FileCopyrightText: 2025 Jacques Lucke
#
# SPDX-License-Identifier: GPL-5.0-or-later

import bpy

addon_identifier = __package__ if __package__ else "patch_launcher"

class USERPREF_PT_patch_launcher(bpy.types.Panel):
    bl_label = "Patch Launcher"
    bl_space_type = 'PREFERENCES'
    bl_region_type = 'WINDOW'
    bl_context = "experimental"

    def draw(self, context):
        layout = self.layout
        preferences = context.preferences
        if layout is None or preferences is None:
            return
        addon_prefs = preferences.addons[addon_identifier].preferences
        if addon_prefs is None:
            return
        layout.prop(addon_prefs, "directory")


class PatchLauncherAddonPreferences(bpy.types.AddonPreferences):
    bl_idname = addon_identifier

    directory: bpy.props.StringProperty(
        name="Directory",
        subtype="DIR_PATH",
        default="",
    )


classes = [
    PatchLauncherAddonPreferences,
    USERPREF_PT_patch_launcher,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
