from __future__ import annotations

import stat
import zipfile
from io import BytesIO

import pytest

from agent.web.skill_archive import install_skill_archive


def _archive(entries: dict) -> zipfile.ZipFile:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in entries.items():
            if isinstance(name, str) and "\\" in name:
                # zipfile normalizes a string name on Windows before writing.
                info = zipfile.ZipInfo(name)
                info.filename = name
                name = info
            archive.writestr(name, data)
    return zipfile.ZipFile(buffer)


@pytest.mark.parametrize(
    "unsafe",
    ["../SKILL.md", "sample/../escape", "sample/x\\escape", "another/file", "sample/NUL.txt"],
)
def test_unsafe_archive_cannot_remove_existing_project_or_skill(tmp_path, unsafe):
    existing = tmp_path / "skills" / "sample"
    existing.mkdir(parents=True)
    (existing / "SKILL.md").write_text("keep", encoding="utf-8")
    sentinel = tmp_path / "agent.py"
    sentinel.touch()
    with _archive({unsafe: "bad", "sample/SKILL.md": "new"}) as archive:
        with pytest.raises(ValueError):
            install_skill_archive(existing.parent, archive)
    assert sentinel.exists()
    assert (existing / "SKILL.md").read_text(encoding="utf-8") == "keep"


def test_skill_archive_rejects_symlink_and_expanded_size(tmp_path, monkeypatch):
    link = zipfile.ZipInfo("sample/link")
    link.create_system = 3
    link.external_attr = stat.S_IFLNK << 16
    with _archive({"sample/SKILL.md": "new", link: "../secret"}) as archive:
        with pytest.raises(ValueError, match="special file"):
            install_skill_archive(tmp_path / "skills", archive)
    monkeypatch.setattr("agent.web.skill_archive.MAX_EXTRACTED_BYTES", 2)
    with _archive({"sample/SKILL.md": "new"}) as archive:
        with pytest.raises(ValueError, match="size limit"):
            install_skill_archive(tmp_path / "skills", archive)


def test_valid_skill_replaces_previous_version(tmp_path):
    existing = tmp_path / "skills" / "sample"
    existing.mkdir(parents=True)
    (existing / "old.md").touch()
    with _archive({"sample/SKILL.md": "new", "sample/references/guide.md": "guide"}) as archive:
        assert install_skill_archive(existing.parent, archive) == "sample"
    assert (existing / "SKILL.md").read_text(encoding="utf-8") == "new"
    assert (existing / "references" / "guide.md").read_text(encoding="utf-8") == "guide"
    assert not (existing / "old.md").exists()
