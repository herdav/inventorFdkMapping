"""
Stände («Arbeitsstände»): eine Kopie von allem, was ein Projekt bisher
erzeugt hat, damit sich ein paar Schritte zurücknehmen lassen.

    <projekt>/history/<YYYYmmdd-HHMMSS>_<label>/
      snapshot.json     Name, Zeitpunkt, Schrittstatus zu diesem Zeitpunkt
      project.json      die Projektdatei, wie sie war
      config/           edits.json, plant.yaml
      out/              die Ausgaben der drei Schritte

Die App legt einen Stand an, wenn ein Schritt abgeschlossen wird, und auf
Wunsch.  Beim Wiederherstellen wird zuerst ein Sicherheitsstand des aktuellen
Zustands angelegt, so geht beim Zurückgehen nie etwas verloren.  Das
Aufräumen löscht mehrere auf einmal und schlägt die automatischen über die
neuesten paar hinaus vor.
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
KEEP_AUTOMATIC = 3            # die neuesten automatischen Stände, die das Aufräumen stehen lässt


@dataclass
class Snapshot:
    """Ein gespeicherter Stand eines Projekts."""
    folder: Path
    label: str
    at: str
    steps: dict[str, str]
    automatic: bool = False

    @property
    def when(self) -> str:
        """Der Zeitpunkt als deutsches Datum mit Uhrzeit."""
        try:
            return datetime.fromisoformat(self.at).strftime("%d.%m.%Y %H:%M:%S")
        except ValueError:
            return self.at


def take_snapshot(project: Project, label: str, automatic: bool = False) -> Snapshot:
    """Kopiert config/, out/ und project.json in einen neuen Ordner unter history/."""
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
    """Neueste zuerst."""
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
    """Entfernt den Inhalt eines Ordners, behält aber den Ordner selbst.  Windows
    weigert sich, einen Ordner zu entfernen, auf den jemand anderes ein Handle
    hat (ein Explorer-Fenster, die Indizierung), und der Ordner wird ohnehin
    gleich wieder gefüllt."""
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
    """Setzt config/, out/ und project.json zurück, wie sie waren.  Gibt das neu
    geladene Projekt zurück.  Der aktuelle Stand wird vorher gesichert."""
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
    """Löscht einen Stand von der Platte."""
    shutil.rmtree(snapshot.folder, ignore_errors=True)


def snapshot_size(snapshot: Snapshot) -> int:
    """Die Bytes, die ein Stand auf der Platte belegt."""
    return sum(p.stat().st_size for p in snapshot.folder.rglob("*") if p.is_file())


def cleanup_candidates(snapshots: list[Snapshot], keep: int = KEEP_AUTOMATIC) -> list[Snapshot]:
    """Was das Aufräumen vorschlägt: die automatischen Stände über die neuesten
    `keep` hinaus.  Ein unter einem Namen gespeicherter Stand wird nie
    vorgeschlagen, und die neuesten automatischen bleiben als gewohnter Weg
    zurück nach einem Schritt."""
    automatic = sorted((s for s in snapshots if s.automatic),
                       key=lambda s: (s.at, s.folder.name), reverse=True)
    return automatic[keep:]


def delete_snapshots(snapshots: list[Snapshot]) -> int:
    """Löscht mehrere Stände und gibt die freigegebenen Bytes zurück."""
    freed = 0
    for snapshot in snapshots:
        freed += snapshot_size(snapshot)
        delete_snapshot(snapshot)
    return freed
