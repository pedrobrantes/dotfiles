from conftest import get_flake_target


def test_llama_server_role_configuration(home_manager_build):
    """Verifies GPU server units on desktop, client tunnel alias on notebook, and disabled on android."""
    target = get_flake_target()

    if "android" in target:
        assert not (home_manager_build / "home-path/bin/llama-server").exists()
        assert not (home_manager_build / "home-files/.config/systemd/user/llama-server.service").exists()
        assert not (home_manager_build / "home-files/.config/systemd/user/llama-model-watch.timer").exists()
        return

    if "desktop" in target:
        assert (home_manager_build / "home-path/bin/llama-server").exists()
        assert (home_manager_build / "home-path/bin/llama-bench").exists()

        env_example = home_manager_build / "home-files/.config/llama-server/model.env.example"
        assert env_example.exists()
        assert "Qwen3-8B-Q4_K_M.gguf" in env_example.read_text()

        srv_unit = home_manager_build / "home-files/.config/systemd/user/llama-server.service"
        assert srv_unit.exists()
        assert "ConditionPathExists" in srv_unit.read_text()

        task_srv = home_manager_build / "home-files/.config/systemd/user/agent-task-runner.service"
        task_tmr = home_manager_build / "home-files/.config/systemd/user/agent-task-runner.timer"
        assert task_srv.exists()
        assert task_tmr.exists()

        watch_srv = home_manager_build / "home-files/.config/systemd/user/llama-model-watch.service"
        watch_tmr = home_manager_build / "home-files/.config/systemd/user/llama-model-watch.timer"
        assert watch_srv.exists()
        assert watch_tmr.exists()
        assert "model_watch.py" in watch_srv.read_text()
        return

    # Notebook / non-desktop client
    assert not (home_manager_build / "home-files/.config/systemd/user/llama-server.service").exists()
    assert (home_manager_build / "home-files/.config/systemd/user/llama-model-watch.timer").exists()
    bashrc = home_manager_build / "home-files/.bashrc"
    assert bashrc.exists()
    assert "llm-tunnel" in bashrc.read_text()
