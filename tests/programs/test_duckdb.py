def test_duckdb_installed(home_manager_build):
    """Verifies that the duckdb binary is installed."""
    duckdb_bin = home_manager_build / "home-path/bin/duckdb"
    assert duckdb_bin.exists()
