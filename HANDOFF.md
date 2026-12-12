# Handoff — Local LLM Agentic Stack (`docs/LOCAL_LLM_AGENTIC.md`)

## Goal
Local llama.cpp inference + 24/7 worktree task runner on `x86_64.wsl.desktop` (RTX 3060 Ti 8GB), exposed to the notebook via Tailscale (`llm-tunnel`). **Achieved** (see Current State); keep it stable.

## Done
- Declarative base already existed: `programs/llama-server.nix`, `programs/opencode.nix` (`llama-local/local-coder|local-fast`), `~/.agents/local-llm/{config,serve,bench,task_runner}.py`; desktops enable `custom-llama-server`.
- CUDA: Nix `llama-cpp` is CPU-only. Prebuilt llama.cpp **b13171 CUDA 12.8** installed in `~/.local/llama-cuda/`; Ubuntu 22.04 glibc 2.35 < required 2.38 fixed via `patchelf --set-interpreter <nix glibc 2.40> --force-rpath` + wrappers `~/.local/bin/llama-{server,bench}` setting `LD_LIBRARY_PATH` (nix dirs from `ldd ~/.nix-profile/bin/llama-server` excl. nix llama-cpp lib, plus `/usr/lib/wsl/lib`). `--list-devices` shows `CUDA0: RTX 3060 Ti`.
- `.wslconfig`: `memory=12GB` added (11.68 GB detected); no `swap=8GB` (C: full).
- Repo fixes pushed (`3fc19fe` HM, `5483e05` agents): linux/desktop `custom-tailscale.enableService`; `openssh.nix` desktop/notebook SSH devices (`brantes-desktop`/`brantes-notebook`, `tailscale nc` proxy) so `llm-tunnel` (`brantes@desktop`) works under userspace Tailscale; `bench.py --timeout`.
- Tailscale logged in as `brantes-desktop` (`100.116.221.104`, FQDN `brantes-desktop.tail598c7b.ts.net`); `tailscale serve --tcp=8080 -> 127.0.0.1:8080` active. User ran `./switch.sh` on notebook and `ssh brantes@desktop` works (key auth via proxy). Notebook sshd inactive (only notebook->desktop needed).
- **30B MoE retired as always-on model:** Qwen3-Coder-30B-A3B IQ4_XS measured ~0.5-2 tok/s prompt, ~1-3.6 tok/s gen (CPU experts), sweep candidates all timed out at 900s. Backup config: `~/.config/llama-server/model.env.30b.bak`; GGUF retained at `/mnt/d/models/` for manual use only.
- **Current model: Qwen3-8B Q4_K_M** (quantization = the "compression": 4 bits/weight, 16GB FP16 -> 5GB), fully on GPU: prompt ~100 tok/s, gen ~65 tok/s, VRAM 6.5/8GB. Aliases: `local-coder` + `local-fast` (extra `--alias`). `model.env.example` in `programs/llama-server.nix` updated accordingly.
- **Corrupted download lesson:** first 8B GGUF had correct size but wrong SHA-256 (curl resume after a server restart spliced the file) -> garbage output on both CUDA and CPU backends; Ollama's `qwen3:8b` (already pulled) was coherent. Re-downloaded clean via aria2, SHA verified (`d98cdcbd…`). Always SHA-check resumed downloads.
- **serve.py fix:** llama.cpp b13171 dropped `--no-mmap`; `LLAMA_NO_MMAP=1` now emits `--load-mode none`. `bench.py` mirrors it via `-lm none` when `LLAMA_NO_MMAP` is set and persists it in `--write-env`.
- **task_runner isolation fixes (e2e verified):** (1) linked git worktree replaced by independent local **clone** (opencode resolves project via git common dir and wrote into main checkout); branch fetched back into source repo after successful commit. (2) executor adds `--standalone` (private opencode server) and env `PWD=<clone>` (opencode derives project dir from `$PWD`, ignoring subprocess `cwd=`). Real task then succeeded: verify passed, commit on `agent-task/<id>`, `main` untouched. Unit tests 6/6.
- **Disk incident (root cause of repeated “catastrophic” WSL failures):** C: reached 1.3GB free; Ubuntu `ext4.vhdx` (256GB) had grown with models/caches/nix store. Freed inside VM: uv cache 27.8GiB (`uv cache clean`), pip cache ~7GB, `~/models` -> `/mnt/d/models` (symlink `~/models` preserved), nix generations expired + `nix-store --gc` 21GB. User then compacted vhdx from Windows (diskpart) -> C: back to **52GB free**. Docker `docker_data.vhdx` is another 51GB on C: (stale since Feb 2026; prune only if unused).

## Current State
- `llama-server.service`: **active**, Qwen3-8B on `127.0.0.1:8080`, `/health` 200, aliases `local-coder`/`local-fast`. `agent-task-runner.timer`: active. Queue: 3 failed historical test tasks (pre-fix isolation bugs), 1 done.
- Models (on D: via symlink): `Qwen3-8B-Q4_K_M.gguf` (active, SHA-verified). The retired 30B GGUF was deleted 2026-12-12 (backup env `model.env.30b.bak` retained; re-downloadable from HF if ever needed).
- Ollama also has `qwen3:8b` pulled (duplicate; `ollama/qwen3:8b` provider path works as alternative).
- Machine suspends between interactions (WSL clock jumps hours): long foreground loads/benches freeze; prefer background/detached runs and short health checks.

## Next Steps
1. Done since writing: follow-up fixes committed+pushed (agents `fa4cb9d`/`666c81a`, HM `6a7b4e7`/`d8948df`); notebook `llm-tunnel` verified end-to-end by user (`curl /health` ok, `opencode run -m llama-local/local-coder|local-fast` created files); `docs/LOCAL_LLM_AGENTIC.md` (+pt-BR) rewritten to the shipped 8B reality; retired 30B GGUF deleted.
2. User-only (cannot be done from the desktop session — notebook has no sshd): on the notebook, `git pull` + `./switch.sh` to pick up the `ssh -f -N` tunnel alias (`d8948df`), and comment the active `GSSAPIAuthentication` line in `/etc/ssh/ssh_config` to silence the parse warning.
3. User-only (Windows): Docker Desktop `docker_data.vhdx` (51GB, stale since Feb 2026, daemon currently stopped) — prune via Docker Desktop if unused.
4. Keep an eye on C: free space (was 52GB after compaction, 40GB shortly after); vhdx regrows with caches/store — re-run gc + compact periodically or move distro to D:. Windows power scheme already has standby/hibernate timeout 0 on AC/DC (verified via powercfg), nothing to change there.
