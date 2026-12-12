# Inferencia LLM Local & Stack Agentica 24/7

[English version](./LOCAL_LLM_AGENTIC.md)

## Realidade atual (2026-12-11)

O modelo always-on e o **Qwen3-8B Q4_K_M** (denso, 100% na GPU): ~6,5 GB de
VRAM, prompt ~100 tok/s, geracao ~65 tok/s na RTX 3060 Ti. Ele atende os
dois aliases compativeis com OpenAI — `local-coder` e `local-fast` — a
partir de um unico processo `llama-server` em `127.0.0.1:8080`.

O modelo originalmente planejado como always-on, **Qwen3-Coder-30B-A3B
IQ4_XS (MoE)**, foi aposentado apos medicao: com experts residentes na CPU
rodou a ~0,5-2 tok/s de prompt e ~1-3,6 tok/s de geracao, todos os
candidatos do sweep do `llm-bench` estouraram o timeout de 900s, e o
`--load-mode none` levou a RAM a ~9,6 GB dos 12 GB da VM WSL. A
quantizacao (4 bits/peso) comprime o armazenamento (8B: 16 GB FP16 ->
5 GB; 30B: 60 GB -> 16 GB), mas cada token ainda precisa ler os pesos
ativados — um modelo denso que cabe inteiro na VRAM e ~30-60x mais rapido
neste host. Mantenha o GGUF do 30B apenas para uso manual ocasional (o
backup da config esta em `model.env.30b.bak`, ao lado do `model.env`
ativo).

```mermaid
flowchart LR
    subgraph NB["Notebook (20GB RAM, WSL2)"]
        NB_OC["opencode client"] --> TUN["llm-tunnel (ssh -f -N -L 8080)"]
    end

    subgraph DESK["Desktop PC (RTX 3060 Ti 8GB + 16GB RAM)"]
        TS["llm-expose (tailscale serve)"] --> SRV["llama-server.service (127.0.0.1:8080, Qwen3-8B)"]
        TMR["agent-task-runner.timer (5m)"] --> RUN["task_runner.py run-once"]
        RUN --> CLONE["clone git local (descartavel)"]
        CLONE --> SRV
    end

    subgraph CLOUD_GRP["Cloud"]
        CLOUD["Google AI Pro / Gemini API + modelos free do OpenCode"]
    end

    TUN --> TS
    NB_OC -. "tarefas complexas" .-> CLOUD
    CLONE -. "fallback opcional" .-> CLOUD
```

## Componentes

- **Servidor de inferencia** (`programs/llama-server.nix` +
  `~/.agents/local-llm/serve.py`): unit systemd de usuario rodando o
  `serve.py`, que monta os argv do `llama-server` a partir de
  `~/.config/llama-server/model.env`. Escuta somente em `127.0.0.1:8080`.
  Flags: `-fa on`, KV cache q8_0, `--cache-reuse 256`, `--jinja` (tool
  calling), `--parallel 1`, `--alias local-coder` mais
  `LLAMA_EXTRA_ARGS=--alias local-fast`.
- **Offload MoE (opcional):** `LLAMA_N_CPU_MOE=N` mantem os experts das
  primeiras N camadas na CPU; `LLAMA_NO_MMAP=1` emite `--load-mode none`
  (o llama.cpp b13171 removeu `--no-mmap`; passar a flag faz o servidor
  sair na hora). So e necessario para modelos MoE que nao cabem na VRAM —
  espere poucos tok/s neste host.
- **Auto-tuner** (`~/.agents/local-llm/bench.py`, alias `llm-bench`):
  checagem de hardware (alerta quando o WSL2 expoe < 11 GB de RAM) e sweep
  de `--n-cpu-moe` que grava o `model.env`. Opcoes: `--moe-values`,
  `--timeout` (segundos por candidato, padrao 600; loads frios de 30B
  passam de 180s), `--ctx`, `--threads`, `--write-env`. Defina
  `LLAMA_NO_MMAP=1` no ambiente para o sweep usar `-lm none` como o
  servidor.
- **Perfis do OpenCode** (`programs/opencode.nix`):
  `llama-local/local-coder` e `llama-local/local-fast` ao lado dos modelos
  em nuvem `google/...` e, quando o Ollama esta habilitado, `ollama/...`
  (nota: `ollama/qwen3:8b` pode ja estar baixado — mesmos pesos, outro
  runtime; nao rode os dois servidores carregados ao mesmo tempo, eles
  dividem os 8 GB de VRAM).
- **Runner de tarefas 24/7** (`~/.agents/local-llm/task_runner.py`, alias
  `agent-task`, timer a cada 5 min): veja as notas de isolamento abaixo.

## Setup de GPU do desktop

### 1. Memoria do WSL2 (host de 16 GB)

O padrao do WSL2 limita a VM a ~50% da RAM. `C:\Users\<user>\.wslconfig`:

```ini
[wsl2]
networkingMode=mirrored
memory=12GB
```

Reinicie com `wsl --shutdown` pelo PowerShell. Evite `swap=` explicito
quando o C: tem pouco espaco livre (o VHDX de swap tambem mora no C:).

### 2. Binario CUDA (pre-build, patcheado para o Ubuntu 22.04 WSL)

O `pkgs.llama-cpp` do Nix e apenas CPU/BLAS. No desktop com GPU use o
release pre-compilado CUDA do `ggml-org/llama.cpp` (escolha o par CUDA
12.8 quando o driver Windows reportar CUDA UMD < 13.5):

- `llama-b<build>-bin-ubuntu-cuda-12.8-x64.tar.gz` (binarios + libs)
- `cudart-llama-b<build>-bin-ubuntu-cuda-12.8-x64.tar.gz` (runtime CUDA)

Extraia os dois (removendo a pasta-topo) para `~/.local/llama-cuda/`.
Os pre-builds Ubuntu exigem GLIBC 2.38; o Ubuntu 22.04 WSL tem 2.35,
entao patcheie os binarios para o loader glibc 2.40 do Nix e crie wrappers:

```bash
GLIBC_LIB=$(ldd ~/.nix-profile/bin/llama-server | grep 'libc\.so\.6' | awk '{print $3}' | xargs dirname)
NIXDIRS=$(ldd ~/.nix-profile/bin/llama-server | awk '{print $3}' | grep ^/nix/store | grep -v llama-cpp | xargs -n1 dirname | sort -u | paste -sd:)
nix shell nixpkgs#patchelf -c patchelf \
  --set-interpreter "$GLIBC_LIB/ld-linux-x86-64.so.2" \
  --force-rpath --set-rpath '$ORIGIN:/home/brantes/.local/llama-cuda:/usr/lib/wsl/lib:'"$NIXDIRS" \
  ~/.local/llama-cuda/llama-server ~/.local/llama-cuda/llama-bench
```

Depois crie os wrappers `~/.local/bin/llama-server` e
`~/.local/bin/llama-bench` exportando
`LD_LIBRARY_PATH="/usr/lib/wsl/lib:$NIXDIRS:$HOME/.local/llama-cuda"` e
executando o binario real. Isso e necessario porque:

1. Sem o `LD_LIBRARY_PATH` do wrapper, deps indiretas do
   `libllama-server-impl.so` (ex.: `libssl.so.3`) nao sao encontradas — o
   loader do Nix nao procura nos diretorios de sistema do Ubuntu, e
   DT_RUNPATH nao e transitivo.
2. Executar o binario diretamente via `ld.so` quebra a descoberta de
   backends (`/proc/self/exe` aponta para o loader, e `--list-devices`
   mostra vazio).

Regenere os paths do store apos updates do profile (a saida do `ldd`
muda). Verifique com `~/.local/bin/llama-server --list-devices`
esperando `CUDA0`.

### 3. Download do modelo + verificacao de integridade (obrigatorio)

```bash
aria2c -x16 -s16 -d ~/models -o Qwen3-8B-Q4_K_M.gguf \
  "https://huggingface.co/Qwen/Qwen3-8B-GGUF/resolve/main/Qwen3-8B-Q4_K_M.gguf"
sha256sum ~/models/Qwen3-8B-Q4_K_M.gguf
# comparar com o x-linked-etag de: curl -sI -L <url> | grep -i x-linked-etag
```

**Nunca retome um download interrompido sem conferir.** Um `curl -C -`
retomado apos um restart de servidor/maquina produziu um arquivo com o
tamanho certo mas SHA-256 errado — ele carregava normalmente e gerava
lixo em chines nos backends CUDA e CPU, enquanto os mesmos pesos via
Ollama respondiam coerentes. Se o hash divergir, apague e baixe limpo
(a retomada propria do aria2 e mais segura).

### 4. Configurar e subir

`~/.config/llama-server/model.env` (local da maquina, nao vai para o git;
o template esta em `programs/llama-server.nix`):

```ini
LLAMA_MODEL_PATH=/home/brantes/models/Qwen3-8B-Q4_K_M.gguf
LLAMA_ALIAS=local-coder
LLAMA_HOST=127.0.0.1
LLAMA_PORT=8080
LLAMA_NGL=99
LLAMA_CTX_SIZE=16384
LLAMA_PARALLEL=1
LLAMA_CACHE_TYPE_K=q8_0
LLAMA_CACHE_TYPE_V=q8_0
LLAMA_CACHE_REUSE=256
LLAMA_THREADS=8
LLAMA_EXTRA_ARGS=--alias local-fast
```

```bash
systemctl --user enable --now llama-server.service
curl 127.0.0.1:8080/health        # {"status":"ok"} apos carregar (503 durante o load)
```

A unit tem `ConditionPathExists=model.env`, entao fica inativa ate o
arquivo de env existir. Trocar o modelo depois: edite o
`LLAMA_MODEL_PATH` (com backup antes) e reinicie a unit — os aliases
continuam os mesmos e o OpenCode nao precisa mudar. Entre os dois
runtimes locais, apenas um servidor deve segurar o modelo na VRAM por
vez (8 GB no total).

### 5. Expor para o notebook (Tailscale)

Desktop: `llm-expose` (`tailscale serve --bg --tcp=8080 tcp://127.0.0.1:8080`),
somente para a tailnet. Notebook: `llm-tunnel`
(`ssh -f -N -L 8080:127.0.0.1:8080 brantes@desktop`) — o `-f` desgarra
apos autenticar e devolve o prompt; a forma pura `-N` e silenciosa e
bloqueia o terminal enquanto aberta (esperado, nao e travamento). Feche
com `pkill -f "ssh -f -N -L 8080"`.

O SSH chega ao desktop pelo bloco `Host desktop` em
`programs/openssh.nix` (`ProxyCommand ... tailscale nc`), porque o WSL
com Tailscale userspace nao tem rota/DNS do kernel para nomes MagicDNS.
Pre-requisitos: o sshd do desktop na `:22` e a chave publica do notebook
no `authorized_keys` dele (templates sops nas configs das duas maquinas).
Nao existe `opencode -m ...` pelado: use
`opencode run -m llama-local/local-coder "<prompt>"` ou escolha o modelo
com `/models` dentro da TUI.

## Fila autonoma de tarefas 24/7

```mermaid
stateDiagram-v2
    [*] --> Inbox
    Inbox --> HealthCheck : agent-task-runner.timer (flock)
    HealthCheck --> Inbox : Local fora do ar e sem fallback (adiado)
    HealthCheck --> Running : Local saudavel ou fallback cloud
    Running --> VerifyGate : opencode run em clone descartavel
    VerifyGate --> Committed : verify_cmd passou
    VerifyGate --> CleanupFailed : verify_cmd falhou
    Committed --> Done : fetch da branch agent-task/id para o repo origem, remove o clone
    CleanupFailed --> Failed : remove o clone, repo origem intocado
    Done --> [*]
    Failed --> [*]
```

```bash
agent-task add \
  --repo ~/projects/my-app \
  --prompt "Adicione testes unitarios para parser.py" \
  --verify "pytest -q" \
  --allow-fallback \
  --fallback-model google/gemini-3.8-flash
agent-task status
git -C ~/projects/my-app diff main..agent-task/<id>
```

Isolamento (aprendido da pior forma — nao regredir):

- As tarefas rodam num **clone git local `--local`** do repo, nao num
  worktree ligado: o OpenCode resolve a raiz do projeto pelo git common
  dir e um worktree ligado vaza escritas para a checkout principal. Em
  sucesso verificado, a branch e buscada de volta
  (`git fetch <clone> <branch>:<branch>`); o clone e apagado em seguida.
  A `main` nunca e tocada (checkout/commit).
- O executor chama `opencode run --standalone` com **`PWD` definido para
  o diretorio do clone** no ambiente. Sem `--standalone` ele reutiliza o
  daemon da sessao chamadora; sem o override de `PWD` ele deriva o
  diretorio do projeto do `$PWD` herdado e escreve na home de quem
  chamou. Apenas `cwd=` no subprocesso nao basta.
- O gate de verificacao e obrigatorio na pratica: nenhum commit na
  branch do agente a menos que o `verify_cmd` saia 0 no clone. Aumente o
  `--timeout` acima do padrao de 900s para tarefas grandes/lentas.

## Operacoes de disco (vhdx do WSL no C:)

O `ext4.vhdx` do Ubuntu mora no C: e cresce com tudo que e baixado ou
construido dentro do WSL (modelos, store do Nix, caches). Quando o C:
chegou a ~1 GB livre, o WSL falhou catastroficamente e repetidamente
(restarts da VM no meio dos comandos). Mantenha folga:

- Periodicamente: `uv cache clean`, purge do cache do pip,
  `home-manager expire-generations "-3 days"`, `nix-store --gc`
  (uma passagem liberou ~21 GB de paths do store; os caches ~35 GB).
- Arquivos grandes que nao precisam de velocidade nativa do WSL (GGUFs)
  podem ficar no D: — `~/models` e um symlink para `/mnt/d/models`.
  Nota: `ln -s` apontando para um diretorio vazio existente cria o link
  *dentro* dele; remova o diretorio antes.
- Recupere pelo Windows (PowerShell como Admin): `wsl --shutdown` e,
  no diskpart, `select vdisk file="…\LocalState\ext4.vhdx"` →
  `attach vdisk readonly` → `compact vdisk` → `detach vdisk`.
  Delecoes dentro do WSL so devolvem espaco ao C: apos a compactacao.
  Alternativa: mover a distro inteira para o D: com
  `wsl --export/--unregister/--import`.
- O `docker_data.vhdx` do Docker Desktop no C: nao encolhe sozinho; faca
  prune pelo Docker Desktop quando ele for realmente usado.

## Troubleshooting

- **`error: invalid argument: --no-mmap`** — o b13171 removeu a flag; use
  `--load-mode none` (o `LLAMA_NO_MMAP=1` do serve.py ja mapeia para ela).
- **Modelo carrega (`/health` 200) mas responde lixo/outro idioma** —
  suspeite primeiro de corrupcao do arquivo: confira o SHA-256 do GGUF
  contra o `x-linked-etag` do HF. Compare tambem com outro runtime
  (Ollama) usando os mesmos pesos para isolar serving vs. pesos.
- **`--list-devices` mostra `(none)`** — binario lancado diretamente via
  `ld.so` (o scan de backends usa `/proc/self/exe`); execute o binario
  real patcheado usando o wrapper.
- **Loads/benches parecem congelados por horas** — esta maquina suspende
  entre sessoes; saltos no relogio dos logs sao suspensao, nao travamento.
  Prefira execucoes em background e health checks curtos; espere que
  suspensoes inflem medicoes de tok/s em relogio de parede (use os
  `timings` de uma rodada acordado).
- **Restarts “catastroficos” do WSL sob carga** — cheque primeiro o espaco
  livre no C: (`df -h /mnt/c`), depois a pressao de RAM (`free -h`; um
  servidor MoE com `--load-mode none` pode segurar ~9,6 GB de RSS numa VM
  de 11,7 GB).
