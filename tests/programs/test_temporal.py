from conftest import get_flake_target


def test_temporal_configured_on_desktop_and_wsl(home_manager_build):
    """Verifies temporal CLI binary on non-Android hosts."""
    temporal_bin = home_manager_build / "home-path/bin/temporal"
    if "android" in get_flake_target():
        assert not temporal_bin.exists()
        return

    assert temporal_bin.exists()
