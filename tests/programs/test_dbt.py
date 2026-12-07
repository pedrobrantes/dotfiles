from conftest import get_flake_target


def test_dbt_configured_on_desktop_and_wsl(home_manager_build):
    """Verifies dbt CLI with adapters on non-Android hosts."""
    dbt_bin = home_manager_build / "home-path/bin/dbt"
    if "android" in get_flake_target():
        assert not dbt_bin.exists()
        return

    assert dbt_bin.exists()
