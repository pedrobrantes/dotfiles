# Handoff — Local LLM Agentic Stack (`docs/LOCAL_LLM_AGENTIC.md`)

## Goal
Bring the documented llama.cpp + 24/7 task-runner stack live on `x86_64.wsl.desktop` (RTX 3060 Ti 8GB), expose it to the notebook via Tailscale (`llm-tunnel`).

## Done
- Code from the doc already existed and was verified: `programs/llama-server.nix`, `programs/opencode.nix` (`llama-local/local-coder|local-fast`), `~/.agents/local-llm/{config,serve,bench,task_runner}.py`; machines `wsl/desktop` + `linux/desktop` enable `custom-llama-server`.
- CUDA: Nix `llama-cpp` is CPU/BLAS-only. Installed prebuilt llama.cpp **b13171 CUDA 12.8** (`llama-...-ubuntu-cuda-12.8-x64` + matching cudart tarballs) into `~/.local/llama-cuda/`; tarballs kept in `~/.local/llama-cuda-dl/`.
- Ubuntu 22.04 WSL has glibc 2.35 < required 2.38: `patchelf --set-interpreter <nix glibc 2.40 ld> --force-rpath` on `llama-server`/`llama-bench`, plus wrappers `~/.local/bin/llama-{server,bench}` exporting `LD_LIBRARY_PATH` (nix lib dirs from `ldd ~/.nix-profile/bin/llama-server`, excl. the nix llama-cpp lib dir, plus `/usr/lib/wsl/lib` and `~/.local/llama-cuda`). Verified: `--list-devices` shows `CUDA0: RTX 3060 Ti (8191 MiB)`; `bench.py` resolves `~/.local/bin/*`.
- Model: `~/models/Qwen3-Coder-30B-A3B-IQ4_XS.gguf` (16GB, unsloth IQ4_XS) downloaded OK via aria2c.
- `.wslconfig` (`C:\Users\pedro\.wslconfig`): added `memory=12GB` (kept `networkingMode=mirrored`); deliberately no `swap=8GB` (C: had <10GB free). Now detected as 11.68 GB RAM, no WSL warning.
- Repo fixes: `machines/x86_64/linux/desktop/default.nix` gets `programs.custom-tailscale.enableService = true;` (was missing, `llm-expose` could not work there); `programs/openssh.nix` adds `desktop`/`notebook` SSH devices (`brantes-desktop`/`brantes-notebook`, port 22, `tailscale nc` proxy — same pattern as smartphone/tablet), so the default `remoteHost = "desktop"` in `llm-tunnel` resolves via the Host alias. (An earlier `remoteHost="brantes"` notebook override was reverted: actual MagicDNS name is `brantes-desktop`, IP `100.116.221.104`.)
- `~/.agents/local-llm/bench.py`: added `--timeout` (default 600s/candidate; was hardcoded 180s, all 30B cold-load candidates timed out). Uncommitted in `~/.agents`.
- Builds verified: current target HM tests 3/3 (`test_llama-server`, `test_opencode`), `./switch.sh` full suite passed and applied; `linux/desktop` and `wsl/notebook` activationPackages build (notebook bashrc has `ssh -N -L 8080:... brantes@brantes`, no local service).
- `~/.agents/local-llm` unit tests: 6/6 passed.

## Current State
- `git -C ~/.config/home-manager status --short`: modified `linux/desktop`, `wsl/notebook` machine files; untracked this `HANDOFF.md`. `~/.agents`: modified `local-llm/bench.py`.
- A bench sweep was launched in background: `bench.py --model ... --moe-values 32,36,40,44 --timeout 900 --write-env`. Note: this machine suspends between interactions (WSL wall clock jumps hours); foreground bench loads get frozen by suspend. Prefer background/detached runs.
- `~/.config/llama-server/model.env` may not exist yet (written only if sweep succeeds); service stays inactive meanwhile (`ConditionPathExists`), timer `agent-task-runner` is active.

## Next Steps
1. Check sweep outcome / `~/.config/llama-server/model.env`. If missing or all candidates failed, rerun in background with `--moe-values 36,40,44 --timeout 900 --write-env`, or hand-write env from `model.env.example` with `LLAMA_N_CPU_MOE=36`.
2. `systemctl --user restart llama-server.service`; verify `curl 127.0.0.1:8080/health`, `/v1/models`, one chat completion; then `opencode run -m llama-local/local-coder` smoke test.
3. Tailscale: user logged in (`brantes-desktop`, `100.116.221.104`); `tailscale serve --bg --tcp=8080 tcp://127.0.0.1:8080` already active (equivalent to `llm-expose`). Remaining: run `./switch.sh` on the notebook to get the new SSH config + `llm-tunnel` alias, then test `llm-tunnel` + `curl 127.0.0.1:8080/health` there once the server is up. Note: notebook sshd is inactive (reverse ssh desktop->notebook gets connection refused); only notebook->desktop direction is needed for the tunnel, and desktop sshd :22 is active.
4. Commits done in-session and pushed: HM feat (linux tailscale + openssh devices) + docs (this handoff); `~/.agents` feat (`bench.py` `--timeout`).
