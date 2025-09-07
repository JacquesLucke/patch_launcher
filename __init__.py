# SPDX-FileCopyrightText: 2025 Jacques Lucke
#
# SPDX-License-Identifier: GPL-5.0-or-later

from __future__ import annotations
import json
import os
import signal
import time
import typing
import bpy
import sys
import tempfile
import subprocess
import glob
import uuid
from pathlib import Path
from dataclasses import dataclass

addon_identifier = __package__ if __package__ else "patch_launcher"
addon_path = Path(__file__).parent
path_list_name = "patch_list.json"


def get_addon_preferences() -> PatchLauncherAddonPreferences:
    preferences = bpy.context.preferences
    if preferences is None:
        raise RuntimeError("No preferences found")
    addon = preferences.addons.get(addon_identifier, None)
    if addon is None:
        raise RuntimeError(f"Addon preferences not found: {addon_identifier}")
    addon_prefs = addon.preferences
    if not isinstance(addon_prefs, PatchLauncherAddonPreferences):
        raise RuntimeError(
            f"Addon preferences is not of type {PatchLauncherAddonPreferences}: {addon}"
        )
    return addon_prefs


def get_main_directory() -> Path:
    # TODO: get from addon_prefs
    return Path("/home/jacques/blender/patch_launcher_cache")
    addon_prefs = get_addon_preferences()
    if addon_prefs.directory == "":
        raise RuntimeError("No directory set")
    return Path(addon_prefs.directory)


class USERPREF_PT_patch_launcher(bpy.types.Panel):
    bl_label = "Patch Launcher"
    bl_space_type = "PREFERENCES"
    bl_region_type = "WINDOW"
    bl_context = "experimental"

    def draw(self, context):
        layout = self.layout
        if layout is None:
            return
        addon_prefs = get_addon_preferences()
        layout.prop(addon_prefs, "directory")
        try:
            get_main_directory()
        except RuntimeError:
            layout.label(text="A directory must be set.")
            return

        layout.operator("patch_launcher.sync_patch_list")
        background_task_manager.sync()

        col = layout.column()
        for task in background_task_manager.ongoing_tasks:
            row = col.row()
            row.label(text=task.name)
            row.label(text=task.status)
            if task.pid is not None:
                row.operator(
                    "patch_launcher.cancel_task", text="Cancel", icon="CANCEL"
                ).pid = task.pid

        has_ongoing_task = len(background_task_manager.ongoing_tasks) > 0
        if has_ongoing_task:
            region = context.region
            bpy.app.timers.register(lambda: region.tag_redraw(), first_interval=0.1)
            return

        patch_list_manager.sync_from_disk()
        col = layout.column()
        for patch in patch_list_manager.patches:
            row = col.row()
            row.label(text=patch.url)


class PatchLauncherAddonPreferences(bpy.types.AddonPreferences):
    bl_idname = addon_identifier

    directory: bpy.props.StringProperty(
        name="Directory",
        subtype="DIR_PATH",
        default="",
    )


class PATCH_LAUNCHER_OT_sync_patch_list(bpy.types.Operator):
    bl_idname = "patch_launcher.sync_patch_list"
    bl_label = "Sync Patch List"

    @classmethod
    def poll(cls, context):
        try:
            get_main_directory()
            return True
        except RuntimeError:
            return False

    def execute(self, context):
        download(
            "https://builder.blender.org/download/patch/?format=json&v=1",
            get_main_directory() / path_list_name,
        )
        context.region.tag_redraw()
        return {"FINISHED"}


class PATCH_LAUNCHER_OT_cancel_task(bpy.types.Operator):
    bl_idname = "patch_launcher.cancel_task"
    bl_label = "Cancel Task"

    pid: bpy.props.IntProperty()

    def execute(self, context):
        os.kill(self.pid, signal.SIGTERM)
        return {"FINISHED"}


@dataclass
class BackgroundTask:
    name: str
    status: str
    pid: int | None


class BackgroundTaskManager:
    reports_directory_name = "reports"
    report_file_suffix = ".report.json"

    def __init__(self):
        self.ongoing_tasks = []

    def sync(self):
        self.ongoing_tasks.clear()
        try:
            main_directory = get_main_directory()
        except RuntimeError:
            return

        reports_dir = main_directory / self.reports_directory_name
        for report_path in glob.glob(str(reports_dir / "*.report.json")):
            report_path = Path(report_path)
            with open(report_path) as f:
                data = f.read()
                status = "pending"
                pid = None
                try:
                    report = json.loads(data)
                    status = report.get("status", "pending")
                    pid = report.get("pid", None)
                    if pid is not None:
                        pid = int(pid)
                except:
                    ...
                name = report_path.name[
                    len(str(uuid.uuid4())) + 1 : -len(self.report_file_suffix)
                ]
                self.ongoing_tasks.append(BackgroundTask(name, status, pid))

    def get_report_file_path(self, name: str) -> Path:
        id = uuid.uuid4()
        path = (
            get_main_directory()
            / self.reports_directory_name
            / f"{id}-{name}{self.report_file_suffix}"
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            f.write(json.dumps({"status": "pending"}))
        return path


class PatchListEntry(typing.TypedDict):
    url: str
    app: str
    version: str
    risk_id: str
    branch: str
    patch: str
    hash: str
    platform: str
    architecture: str
    bitness: int
    file_mtime: int
    file_name: str
    file_extension: str
    release_cycle: str


@dataclass
class Patch:
    url: str


class PatchListManager:
    def __init__(self):
        self.patches = []
        self.mtime = 0

    def sync_from_disk(self):
        old_patches = self.patches
        self.patches = []
        try:
            main_directory = get_main_directory()
        except RuntimeError:
            return

        patch_list_path = main_directory / path_list_name
        try:
            stat = patch_list_path.stat()
        except FileNotFoundError:
            return
        if stat.st_mtime == self.mtime:
            self.patches = old_patches
            return
        with open(patch_list_path) as f:
            raw_data = f.read()
        entries: list[PatchListEntry] = json.loads(raw_data)
        filter_platform = "linux"
        filter_architecture = "x86_64"
        filter_extension = "xz"
        for entry in entries:
            if entry["platform"] != filter_platform:
                continue
            if entry["architecture"] != filter_architecture:
                continue
            if entry["file_extension"] != filter_extension:
                continue
            self.patches.append(Patch(entry["url"]))
        self.mtime = stat.st_mtime


def download(url: str, dst: Path):
    report_file = background_task_manager.get_report_file_path(dst.name)
    subprocess.Popen(
        [
            sys.executable,
            addon_path / "patch_launcher_downloader.py",
            url,
            dst,
            report_file,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL,
        start_new_session=True,
        creationflags=subprocess.DETACHED_PROCESS if sys.platform == "win32" else 0,
    )


background_task_manager = BackgroundTaskManager()
patch_list_manager = PatchListManager()

classes = [
    PatchLauncherAddonPreferences,
    USERPREF_PT_patch_launcher,
    PATCH_LAUNCHER_OT_sync_patch_list,
    PATCH_LAUNCHER_OT_cancel_task,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
