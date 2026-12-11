def test_antigravity_installed(home_manager_build):
    assert (home_manager_build / "home-path/bin/agy").exists()


def test_antigravity_configs_generated(home_manager_build):
    """Verifies that antigravity-cli config files and mcp_config.json are generated."""
    settings = home_manager_build / "home-files/.gemini/antigravity-cli/settings.json"
    mcp_config = (
        home_manager_build / "home-files/.gemini/antigravity-cli/mcp_config.json"
    )
    global_mcp_config = home_manager_build / "home-files/.gemini/config/mcp_config.json"

    assert settings.exists()
    assert mcp_config.exists()
    assert global_mcp_config.exists()

    import json

    settings_data = json.loads(settings.read_text())
    mcp_data = json.loads(mcp_config.read_text())

    assert settings_data["security"]["auth"]["selectedType"] == "oauth-personal"
    assert settings_data["gcp"]["project"] == "gen-lang-client-0451999214"
    assert settings_data["gcp"]["location"] == "global"

    servers = mcp_data["mcpServers"]
    assert "github" in servers
    assert "discourse" in servers
    assert "google-workspace" in servers
    assert "classroom" in servers
    assert "command" in servers["classroom"]
    assert "serverUrl" not in servers["classroom"]
    assert servers["classroom"]["args"][0].endswith(".agents/mcp/classroom_mcp.py")
    assert "google-developer-knowledge" in servers
    assert "notion" in servers
    assert "math" in servers
    assert "audioscrape" in servers
    assert "rss-reader" in servers
    assert "linkedin" in servers
    assert "eventbrite" in servers
    assert "opengraph" in servers
    assert "grep" in servers
    assert "huggingface" in servers
    assert "supabase" in servers
    assert "figma" in servers
    assert "stripe" in servers
    assert "cocoindex-code" in servers
    assert "qdrant-memory" in servers
    assert "serverUrl" in servers["github"]

    # Check trustedWorkspaces
    assert "/home/brantes" in settings_data["trustedWorkspaces"]


def test_antigravity_hooks_generated(home_manager_build):
    """Verifies global ~/.gemini/config/hooks.json is generated with expected lifecycle hooks."""
    import json

    hooks_file = home_manager_build / "home-files/.gemini/config/hooks.json"
    assert hooks_file.exists()

    hooks_data = json.loads(hooks_file.read_text())
    expected_hooks = {
        "session-context": "SessionStart",
        "budget-guard": "PreInvocation",
        "safety-guard": "PreToolUse",
        "token-guard": "PreToolUse",
        "engineering-guard": "PreToolUse",
        "auto-format": "PostToolUse",
        "audit-telemetry": "PostToolUse",
        "quality-hygiene-gate": "Stop",
        "handoff-and-notify": "Stop",
    }
    for name, event_key in expected_hooks.items():
        assert name in hooks_data, f"Missing hook: {name}"
        assert event_key in hooks_data[name], f"Hook {name} missing event {event_key}"
        assert ".agents/hooks/dispatch.py --agent agy --hook " in json.dumps(
            hooks_data[name]
        )


def test_antigravity_shared_subagents_linked(home_manager_build):
    """Verifies shared specialist subagents are symlinked into ~/.gemini/config/agents/."""
    for name in ("code-reviewer", "security-auditor", "test-triage"):
        agent_link = (
            home_manager_build / f"home-files/.gemini/config/agents/{name}/agent.md"
        )
        assert agent_link.is_symlink(), f"Missing Antigravity subagent symlink: {name}"
