from conftest import get_flake_target


def test_agent_deterministic_tools_installed(home_manager_build):
    """Verifies deterministic quality and security scanners are installed on non-Android hosts."""
    expected_bins = [
        "gitleaks",
        "osv-scanner",
        "ruff",
        "shellcheck",
        "statix",
    ]

    if "android" in get_flake_target():
        for name in expected_bins:
            assert not (home_manager_build / f"home-path/bin/{name}").exists()
        return

    for name in expected_bins:
        binary = home_manager_build / f"home-path/bin/{name}"
        assert binary.exists(), f"Missing deterministic scanner binary: {name}"
