from __future__ import annotations

import re
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path

SKILL_NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,80}")
MAX_ARCHIVE_BYTES = 10 * 1024 * 1024
MAX_EXTRACTED_BYTES = 25 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 512
_UNSAFE_NAME = re.compile(
    r"[<>:\"\\|?*\x00-\x1f]|^(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\.|$)",
    re.IGNORECASE,
)


def _safe_component(name: str) -> bool:
    return bool(name and not name.endswith((" ", ".")) and not _UNSAFE_NAME.search(name))


def _is_link(path: Path) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def skill_path(skills: Path, name: str) -> Path:
    if not SKILL_NAME.fullmatch(name) or not _safe_component(name):
        raise ValueError("Invalid skill name")
    target = skills / name
    if _is_link(skills) or _is_link(target) or target.resolve().parent != skills.resolve():
        raise ValueError("Skill directory must be inside the workspace and cannot be a link")
    return target


def install_skill_archive(skills: Path, archive: zipfile.ZipFile) -> str:
    members = archive.infolist()
    if not members or len(members) > MAX_ARCHIVE_MEMBERS:
        raise ValueError("Skill ZIP has an invalid number of entries")
    if sum(member.file_size for member in members) > MAX_EXTRACTED_BYTES:
        raise ValueError("Skill ZIP expands beyond the size limit")

    files: list[tuple[zipfile.ZipInfo, tuple[str, ...]]] = []
    names: set[tuple[str, ...]] = set()
    root = None
    for member in members:
        parts = tuple(member.orig_filename.removesuffix("/").split("/"))
        if not all(_safe_component(part) for part in parts):
            raise ValueError("Skill ZIP contains an unsafe path")
        root = root or parts[0]
        if parts[0] != root:
            raise ValueError("Skill ZIP must contain one root directory")
        key = tuple(part.casefold() for part in parts)
        kind = stat.S_IFMT(member.external_attr >> 16)
        expected = stat.S_IFDIR if member.is_dir() else stat.S_IFREG
        if key in names or kind not in {0, expected}:
            raise ValueError("Skill ZIP contains a duplicate path or a special file")
        names.add(key)
        if not member.is_dir():
            files.append((member, parts))

    if root is None or not any(parts == (root, "SKILL.md") for _, parts in files):
        raise ValueError("Missing SKILL.md in skill ZIP root")
    target = skill_path(skills, root)
    if target.exists() and not target.is_dir():
        raise ValueError("Skill directory conflicts with an existing file")

    skills.mkdir(parents=True, exist_ok=True)
    # Keep the temporary directory outside the skill loader's search path.
    with tempfile.TemporaryDirectory(prefix=".skill-import-", dir=skills.parent) as work:
        temporary = Path(work).resolve()
        staged = temporary / root
        for member, parts in files:
            destination = temporary.joinpath(*parts)
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, destination.open("xb") as output:
                shutil.copyfileobj(source, output)

        target = skill_path(skills, root)
        if not target.exists():
            staged.rename(target)
        else:
            backup_dir = Path(tempfile.mkdtemp(prefix=".skill-backup-", dir=skills.parent)).resolve()
            backup = backup_dir / "previous"
            try:
                target.rename(backup)
            except OSError:
                backup_dir.rmdir()
                raise
            try:
                staged.rename(target)
            except OSError:
                backup.rename(target)
                backup_dir.rmdir()
                raise
            if backup_dir.parent == skills.parent.resolve():
                shutil.rmtree(backup_dir)
    return root
