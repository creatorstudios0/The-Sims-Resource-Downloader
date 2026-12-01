"""Check the folders used for downloaded mod files."""
import zipfile

import pytest

from download_organizer import organizeDownloadedFile


@pytest.mark.parametrize(("name", "members", "category"), [
    ("Dining_Chair.package", (), "Build Buy"),
    ("Portrait_Frame.package", (), "Package Mods"),
    ("Dining Set.zip", ("dining-chairs.package",), "Build Buy"),
    ("Evening Set.zip", ("evening-dress.package", "default-install-guide.txt"), "CAS"),
    ("Living Room.zip", ("chair.package", "hair-preview.png"), "Build Buy"),
    ("LongHair.package", (), "CAS"),
    ("Evening-Dresses.package", (), "CAS"),
    ("Gameplay.tS4script", (), "Script Mods"),
])
def test_organize_mod_download(tmp_path, name, members, category):
    source = tmp_path / name
    if members:
        with zipfile.ZipFile(source, "w") as archive:
            for member in members:
                archive.writestr(member, "sample archive entry")
    else:
        source.write_bytes(b"sample mod")

    original = source.read_bytes()
    expected = tmp_path / "Mod Files" / category / name
    assert organizeDownloadedFile(str(source), enabled=True) == str(expected)
    assert expected.read_bytes() == original
    assert not source.exists()
