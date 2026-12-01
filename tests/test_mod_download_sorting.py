"""Check the folders used for downloaded mod files."""
import zipfile

import pytest

from download_organizer import organizeDownloadedFile


@pytest.mark.parametrize(("name", "member", "category"), [
    ("Dining_Chair.package", None, "Build Buy"),
    ("Portrait_Frame.package", None, "Package Mods"),
    ("Dining Set.zip", "dining-chairs.package", "Build Buy"),
    ("LongHair.package", None, "CAS"),
    ("Evening-Dresses.package", None, "CAS"),
    ("Gameplay.tS4script", None, "Script Mods"),
])
def test_organize_mod_download(tmp_path, name, member, category):
    source = tmp_path / name
    if member:
        with zipfile.ZipFile(source, "w") as archive:
            archive.writestr(member, "sample mod")
    else:
        source.write_bytes(b"sample mod")

    original = source.read_bytes()
    expected = tmp_path / "Mod Files" / category / name
    assert organizeDownloadedFile(str(source), enabled=True) == str(expected)
    assert expected.read_bytes() == original
    assert not source.exists()
