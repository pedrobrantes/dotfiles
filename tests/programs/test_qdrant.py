from conftest import get_flake_target


def test_qdrant_configured_on_desktop_and_wsl(home_manager_build):
    """Verifies Qdrant binary, localhost-bound config, and user service on non-Android hosts."""
    if "android" in get_flake_target():
        assert not (home_manager_build / "home-path/bin/qdrant").exists()
        return

    qdrant_bin = home_manager_build / "home-path/bin/qdrant"
    assert qdrant_bin.exists()

    cfg = home_manager_build / "home-files/.config/qdrant/config.yaml"
    assert cfg.exists()
    cfg_text = cfg.read_text()
    assert "host: 127.0.0.1" in cfg_text
    assert "http_port: 6333" in cfg_text
    assert "telemetry_disabled: true" in cfg_text

    unit = home_manager_build / "home-files/.config/systemd/user/qdrant.service"
    assert unit.exists()
    assert "--config-path" in unit.read_text()
