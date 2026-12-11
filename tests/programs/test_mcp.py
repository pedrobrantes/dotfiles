import json
from conftest import get_flake_target


def test_mcp_config_generated(home_manager_build):
    """Verifies that the shared MCP configuration is generated."""
    mcp_file = home_manager_build / "home-files/.config/mcp/mcp.json"
    assert mcp_file.exists()

    data = json.loads(mcp_file.read_text())
    servers = data.get("mcpServers", {})
    assert "context7" in servers
    assert "fetch" in servers
    assert "obsidian" in servers
    assert "github" in servers
    assert "classroom" in servers
    assert "url" not in servers["classroom"]
    assert servers["classroom"]["args"][0].endswith(".agents/mcp/classroom_mcp.py")
    assert servers["classroom"]["env"]["CLASSROOM_TIMEZONE"] == "America/Sao_Paulo"

    if "android" not in get_flake_target():
        assert "cocoindex-code" in servers
        assert "qdrant-memory" in servers
        assert "LD_LIBRARY_PATH" in servers["cocoindex-code"]["env"]
        assert servers["qdrant-memory"]["env"]["COLLECTION_NAME"] == "agent_memory"
