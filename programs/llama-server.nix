{ config, lib, pkgs, ... }:

let
  cfg = config.programs.custom-llama-server;
  isAndroid = lib.hasInfix "android" config.custom.hostName;
  llamaPkg =
    if cfg.cudaSupport then
      pkgs.llama-cpp.override { cudaSupport = true; }
    else
      pkgs.llama-cpp;
in
{
  options.programs.custom-llama-server = {
    enable = lib.mkEnableOption "local llama.cpp inference server and 24/7 agent task runner";

    cudaSupport = lib.mkOption {
      type = lib.types.bool;
      default = false;
      description = "Build llama-cpp with CUDA via Nix (disabled by default to keep CI cached; use ~/.local/bin/llama-server for prebuilt CUDA binaries).";
    };

    port = lib.mkOption {
      type = lib.types.int;
      default = 8080;
      description = "Local OpenAI-compatible HTTP port for llama-server.";
    };

    remoteHost = lib.mkOption {
      type = lib.types.str;
      default = "desktop";
      description = "Tailscale/SSH hostname of the GPU desktop for llm-tunnel on client machines.";
    };
  };

  config = lib.mkMerge [
    (lib.mkIf (cfg.enable && !isAndroid) {
      home.packages = [
        llamaPkg
      ];

      xdg.configFile."llama-server/model.env.example".text = ''
        # Copy to ~/.config/llama-server/model.env or generate automatically with:
        #   llm-bench --model /path/to/model.gguf --write-env
        #
        # Tuned for RTX 3060 Ti (8GB VRAM) + 16GB RAM (WSL2 / Arch Linux):
        # dense Qwen3-8B Q4_K_M fully on GPU (~6.5GB VRAM, ~65 tok/s).
        # The former default Qwen3-Coder-30B-A3B MoE measured 1-3 tok/s with
        # CPU experts on this host and was retired as the always-on model.
        LLAMA_MODEL_PATH=${config.home.homeDirectory}/models/Qwen3-8B-Q4_K_M.gguf
        LLAMA_ALIAS=local-coder
        LLAMA_HOST=127.0.0.1
        LLAMA_PORT=${toString cfg.port}
        LLAMA_NGL=99
        LLAMA_CTX_SIZE=32768
        LLAMA_PARALLEL=1
        LLAMA_CACHE_TYPE_K=q4_0
        LLAMA_CACHE_TYPE_V=q4_0
        LLAMA_CACHE_REUSE=256
        LLAMA_THREADS=8
        LLAMA_EXTRA_ARGS=--alias local-fast
        # MoE models only (e.g. Qwen3-Coder-30B-A3B-IQ4_XS.gguf):
        # LLAMA_N_CPU_MOE=32
        # LLAMA_NO_MMAP=1
        # Optional: set LLAMA_SERVER_BIN=/path/to/cuda/llama-server or install into ~/.local/bin/
      '';

      systemd.user.services.llama-server = {
        Unit = {
          Description = "llama.cpp local OpenAI-compatible inference server";
          After = [ "default.target" ];
          ConditionPathExists = "${config.xdg.configHome}/llama-server/model.env";
        };
        Service = {
          Environment = [
            "PATH=${lib.makeBinPath [ llamaPkg pkgs.python3 pkgs.coreutils ]}:/usr/bin:/bin"
          ];
          ExecStart = "${pkgs.python3}/bin/python3 ${config.home.homeDirectory}/.agents/local-llm/serve.py";
          Restart = "on-failure";
          RestartSec = 5;
        };
        Install = {
          WantedBy = [ "default.target" ];
        };
      };

      systemd.user.services.agent-task-runner = {
        Unit = {
          Description = "Autonomous 24/7 agent worktree task runner (one task per tick)";
          After = [ "default.target" ];
        };
        Service = {
          Type = "oneshot";
          Environment = [
            "PATH=${config.home.profileDirectory}/bin:/usr/bin:/bin"
          ];
          ExecStart = "${pkgs.python3}/bin/python3 ${config.home.homeDirectory}/.agents/local-llm/task_runner.py run-once";
        };
      };

      systemd.user.timers.agent-task-runner = {
        Unit = {
          Description = "Run queued 24/7 agent tasks every 5 minutes";
        };
        Timer = {
          OnBootSec = "2m";
          OnUnitActiveSec = "5m";
          Persistent = true;
        };
        Install = {
          WantedBy = [ "timers.target" ];
        };
      };

      programs.bash.shellAliases = {
        llm-bench = "python3 ${config.home.homeDirectory}/.agents/local-llm/bench.py";
        llm-expose = "tailscale serve --bg --tcp=${toString cfg.port} tcp://127.0.0.1:${toString cfg.port}";
        agent-task = "python3 ${config.home.homeDirectory}/.agents/local-llm/task_runner.py";
        llm-chain = "python3 ${config.home.homeDirectory}/.agents/local-llm/model_chain.py";
      };
    })

    (lib.mkIf (!cfg.enable && !isAndroid) {
      programs.bash.shellAliases = {
        llm-tunnel = "ssh -f -N -L ${toString cfg.port}:127.0.0.1:${toString cfg.port} ${config.home.username}@${cfg.remoteHost}";
        agent-task = "python3 ${config.home.homeDirectory}/.agents/local-llm/task_runner.py";
        llm-chain = "python3 ${config.home.homeDirectory}/.agents/local-llm/model_chain.py";
      };
    })

    # Weekly catalog watch on every non-Android machine: diffs the OpenCode
    # free catalog + resolved preference chain against the last snapshot in
    # ~/.local/state/local-llm/model-watch.json and writes a report next to it.
    (lib.mkIf (!isAndroid) {
      systemd.user.services.llama-model-watch = {
        Unit = {
          Description = "Weekly OpenCode model catalog watch (diff vs last snapshot)";
          After = [ "default.target" ];
        };
        Service = {
          Type = "oneshot";
          Environment = [
            "PATH=${config.home.profileDirectory}/bin:/usr/bin:/bin"
          ];
          ExecStart = "${pkgs.python3}/bin/python3 ${config.home.homeDirectory}/.agents/local-llm/model_watch.py --quiet-if-unchanged";
        };
      };

      systemd.user.timers.llama-model-watch = {
        Unit = {
          Description = "Run weekly OpenCode model catalog watch";
        };
        Timer = {
          OnCalendar = "weekly";
          RandomizedDelaySec = "1h";
          Persistent = true;
        };
        Install = {
          WantedBy = [ "timers.target" ];
        };
      };
    })
  ];
}
