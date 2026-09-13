"""
Snapshots ("Arbeitsstände"): a copy of everything a project has produced so
far, so that a few steps can be taken back.

    <project>/history/<YYYYmmdd-HHMMSS>_<label>/
      snapshot.json     label, time, step status at that moment
      project.json      the project file as it was
      config/           edits.json, plant.yaml
      out/              the outputs of the three steps

A snapshot is taken by the app whenever a step completes and on request.
Restoring a snapshot first takes a safety snapshot of the current state, so
nothing is ever lost by going back.  A cleanup deletes several at once and
suggests the automatic ones beyond the newest few.
"""

from __future__ import annotations

import json
import shutil
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.project import CONFIG_DIR, OUT_DIR, PROJECT_FILE, STEPS, Project, slug

SNAPSHOT_FILE = "snapshot.json"
COPIED = (CONFIG_DIR, OUT_DIR)
KEEP_AUTOMATIC = 3            # the newest automatic snapshots a cleanup leaves alone


@dataclass
class Snapshot:
    folder: Path
    label: str
    at: str
    steps: dict[str, str]
    automatic: bool = False

    @property
    def when(self) -> str:
        try:
            return datetime.fromisoformat(self.at).strftime("%d.%m.%Y %H:%M:%S")
        except ValueError:
            return self.at


def take_snapshot(project: Project, label: str, automatic: bool = False) -> Snapshot:
    at = datetime.now()
    stamp = at.strftime("%Y%m%d-%H%M%S")
    folder = project.history_dir / f"{stamp}_{slug(label)[:40]}"
    n = 2
    while folder.exists():
        folder = project.history_dir / f"{stamp}_{slug(label)[:40]}_{n}"
        n += 1
    folder.mkdir(parents=True)
    for sub in COPIED:
        source = project.path(sub)
        if source.exists():
            shutil.copytree(source, folder / sub, ignore=shutil.ignore_patterns("*.bak"))
    if project.file.exists():
        shutil.copy2(project.file, folder / PROJECT_FILE)
    snapshot = Snapshot(folder=folder, label=label, at=at.isoformat(timespec="seconds"),
                        steps={s: project.status_of(s) for s in STEPS},
                        automatic=automatic)
    (folder / SNAPSHOT_FILE).write_text(json.dumps({
        "label": snapshot.label, "at": snapshot.at, "steps": snapshot.steps,
        "automatic": automatic}, indent=2, ensure_ascii=False), encoding="utf-8")
    return snapshot


def list_snapshots(project: Project) -> list[Snapshot]:
    """Newest first."""
    out = []
    if not project.history_dir.exists():
        return out
    for folder in sorted(project.history_dir.iterdir(), reverse=True):
        meta = folder / SNAPSHOT_FILE
        if not folder.is_dir() or not meta.exists():
            continue
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append(Snapshot(folder=folder, label=data.get("label", folder.name),
                            at=data.get("at", ""), steps=data.get("steps") or {},
                            automatic=bool(data.get("automatic"))))
    return out


def _empty_folder(folder: Path) -> None:
    """Removes the contents of a folder but keeps the folder itself.  Windows
    refuses to remove a folder somebody else has a handle on (an explorer
    window, the indexer), and the folder is about to be filled again anyway."""
    if not folder.exists():
        folder.mkdir(parents=True, exist_ok=True)
        return
    for entry in folder.iterdir():
        if entry.is_dir():
            shutil.rmtree(entry, ignore_errors=True)
        else:
            for _ in range(3):
                try:
                    entry.unlink()
                    break
                except PermissionError:
                    time.sleep(0.1)


def restore_snapshot(project: Project, snapshot: Snapshot) -> Project:
    """Puts config/, out/ and project.json back as they were.  Returns the
    reloaded project.  The current state is saved first."""
    take_snapshot(project, "vor Wiederherstellung", automatic=True)
    for sub in COPIED:
        target = project.path(sub)
        _empty_folder(target)
        source = snapshot.folder / sub
        if source.exists():
            shutil.copytree(source, target, dirs_exist_ok=True)
    saved = snapshot.folder / PROJECT_FILE
    if saved.exists():
        shutil.copy2(saved, project.file)
    restored = Project.load(project.folder)
    restored.touch()
    restored.save()
    return restored


def delete_snapshot(snapshot: Snapshot) -> None:
    shutil.rmtree(snapshot.folder, ignore_errors=True)


def snapshot_size(snapshot: Snapshot) -> int:
    """The bytes a snapshot takes on disk."""
    return sum(p.stat().st_size for p in snapshot.folder.rglob("*") if p.is_file())


def cleanup_candidates(snapshots: list[Snapshot], keep: int = KEEP_AUTOMATIC) -> list[Snapshot]:
    """What a cleanup suggests: the automatic snapshots beyond the newest
    `keep` of them.  A snapshot saved under a name is never suggested, and
    the newest automatic ones stay as the usual way back after a step."""
    automatic = sorted((s for s in snapshots if s.automatic),
                       key=lambda s: (s.at, s.folder.name), reverse=True)
    return automatic[keep:]


def delete_snapshots(snapshots: list[Snapshot]) -> int:
    """Deletes several snapshots and returns the bytes freed."""
    freed = 0
    for snapshot in snapshots:
        freed += snapshot_size(snapshot)
        delete_snapshot(snapshot)
    return freed
