def test_jujutsu_installed_and_configured(home_manager_build):
    """Verifies that jj binary and config.toml are configured cleanly."""
    jj_bin = home_manager_build / "home-path/bin/jj"
    assert jj_bin.exists()

    cfg = home_manager_build / "home-files/.config/jj/config.toml"
    assert cfg.exists()
    assert "PedroBrantes" in cfg.read_text()
