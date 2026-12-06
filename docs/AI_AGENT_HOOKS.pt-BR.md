# Hooks de Ciclo de Vida para Agentes de IA

[English version](./AI_AGENT_HOOKS.md)

## Visao Geral

Os hooks seguem o padrao de adaptador fino:

- **Logica principal** fica no repositorio `~/.agents` (`~/.agents/hooks/`, apenas Python 3 stdlib). Veja o README de la para detalhes.
- **Conexao com o agente** fica aqui. `programs/antigravity.nix` gera `~/.gemini/config/hooks.json`, que chama:

```text
${pkgs.python3}/bin/python3 ~/.agents/hooks/dispatch.py --agent agy --hook <name>
```

### Arquitetura Adaptador Fino e Core

```mermaid
flowchart LR
    AGY["~/.gemini/config/hooks.json"] --> DISP["~/.agents/hooks/dispatch.py"]
    CC["Claude Code settings.json"] --> DISP
    GCLI["Gemini CLI settings.json"] --> DISP
    DISP --> ADP["adapters/ (agy, claude, gemini)"]
    ADP --> CORE["core/ (safety, token, budget, engineering, stop)"]
    CORE --> DATA["~/.local/share/agent-hooks/ (audit JSONL, budget, handoffs)"]
```

### Ciclo de Turno e Interceptacao dos Hooks

```mermaid
sequenceDiagram
    participant User as Usuario
    participant Agent as Agente (agy)
    participant Dispatch as dispatch.py
    participant Tool as Ferramenta (Shell / FS)

    Agent->>Dispatch: SessionStart (session-context)
    Dispatch-->>Agent: systemMessage compacto (branch, status, HANDOFF.md)
    User->>Agent: Prompt
    Agent->>Dispatch: PreInvocation (budget-guard)
    Dispatch-->>Agent: Telemetria / anti-loop / aviso de /compact
    Agent->>Dispatch: PreToolUse (safety, token, engineering)
    Dispatch-->>Agent: allow / deny / force_ask / overwrite (compact_cmd.py)
    Agent->>Tool: Executa chamada da ferramenta
    Tool-->>Agent: Resultado da ferramenta
    Agent->>Dispatch: PostToolUse (auto-format, audit-telemetry)
    Dispatch-->>Agent: Formatacao silenciosa + log JSONL redigido
    Agent->>Dispatch: Stop (quality-hygiene-gate, handoff-and-notify)
    Dispatch-->>Agent: allow ou continue 1x (continuationActive) + notify-send
```

## Hooks Ativos (agy)

| Hook | Evento | Funcao |
| :--- | :--- | :--- |
| `session-context` | `SessionStart` | Injeta branch, `git status` e trechos de `HANDOFF.md`/`PROGRESS.md` (max. 30 linhas). |
| `budget-guard` | `PreInvocation` | Registra gasto estimado (aviso `$5/dia`), anti-loop por turno (`25` chamadas) e lembretes de `/compact` (bloqueio duro opt-in via `AGENT_HOOKS_ENFORCE_BUDGET=1`). |
| `safety-guard` | `PreToolUse` | Espelha a denylist do `opencode.nix`, bloqueia segredos hardcoded, exige confirmacao em push/deploy. Falha fechado. |
| `token-guard` | `PreToolUse` | Bloqueia leitura de pastas de build/cache e lockfiles, comandos explosivos e compacta saidas verbosas de testes/diff. |
| `engineering-guard` | `PreToolUse` | Bloqueia `./switch.sh` com arquivos untracked ou sem `tests/programs/test_<name>.py`; bloqueia emojis em Markdown. |
| `auto-format` | `PostToolUse` | Formata o arquivo editado (ruff, gofmt, rustfmt, nixfmt, prettier) quando disponivel. |
| `audit-telemetry` | `PostToolUse` | Log JSONL com redacao e estimativa de tokens em `~/.local/share/agent-hooks/` (retencao de 30 dias). |
| `quality-hygiene-gate` | `Stop` | Lint e higiene sobre o diff, no maximo 1x por turno. |
| `handoff-and-notify` | `Stop` | Notificacao desktop e snapshot de auto-handoff sem criar arquivos untracked. |

## Como Alterar

1. Edite logica e testes em `~/.agents/hooks/`, rode `uv run --with pytest pytest ~/.agents/hooks/tests -q`, faca commit e push.
2. Para adicionar, remover ou ajustar timeout de um hook, edite `antigravityHooks` em `programs/antigravity.nix` e atualize `tests/programs/test_antigravity.py`.
3. Aplique com `./switch.sh`.

## Valvulas de Escape

- `AGENT_HOOKS_DAILY_BUDGET_USD=5`: ajusta o teto diario estimado em USD.
- `AGENT_HOOKS_MAX_TRANSCRIPT_KB=450`: ajusta o tamanho maximo do transcript antes de exigir `/compact`.
- `AGENT_HOOKS_MAX_INVOCATIONS_PER_TURN=25`: ajusta o limite anti-loop por turno.
- `AGENT_HOOKS_BUDGET_OVERRIDE=1`: libera bloqueios do budget-guard na sessao.
- `AGENT_HOOKS_DISABLE_COMPACT=1`: desativa a compactacao de saida.
- `AGENT_HOOKS_DISABLE_NOTIFY=1`: desativa notificacoes desktop.
- `ALLOW_MD_EMOJI=1`: permite emojis em Markdown.
- Para desativar um hook, remova-o de `antigravityHooks` (ou use `"enabled": false`).
