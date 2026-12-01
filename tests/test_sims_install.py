from zipfile import ZipFile

import pytest

from download_organizer import getDownloadCategory
from sims_install import install, install_plan


def test_mac_zip_metadata_is_not_categorized_or_installed(tmp_path):
    source = tmp_path / "bundle.zip"
    with ZipFile(source, "w") as archive:
        archive.writestr("Content/dress.package", b"mod")
        archive.writestr("__MACOSX/Content/._house.trayitem", b"metadata")
        archive.writestr("Content/._dress.package", b"metadata")

    assert getDownloadCategory(str(source)) == ("Mod Files", "CAS")
    plan = install_plan(source, tmp_path)
    assert [target.name for _, target, _, _ in plan] == ["dress.package"]
    install(source, plan)
    assert (tmp_path / "Mods" / "dress.package").read_bytes() == b"mod"
    assert not (tmp_path / "Tray").exists()


def test_mac_zip_with_only_metadata_has_no_installable_files(tmp_path):
    source = tmp_path / "bundle.zip"
    with ZipFile(source, "w") as archive:
        archive.writestr("__MACOSX/Content/._dress.package", b"metadata")

    with pytest.raises(ValueError, match="No supported Sims 4 files"):
        install_plan(source, tmp_path)
