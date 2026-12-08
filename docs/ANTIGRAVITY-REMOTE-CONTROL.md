# Controle Remoto do Google Antigravity pelo Celular (Estudo Técnico)

Este documento descreve a arquitetura recomendada para estender o **PhoneBox (`PhoneBox.Agent` + painel web/Android)** e permitir **aprovação de ferramentas** e **envio de novas instruções remotas** para sessões do **Google Antigravity** diretamente pela tela do Galaxy A36.

---

## 1. Primitivas que já existem no projeto

O código atual já traz quase toda a infraestrutura necessária no `PhoneBox.Agent`:

| Componente existente | Arquivo | Papel atual |
|---|---|---|
| Fila de decisões e respostas em tempo real | [ApprovalStore.cs](../agent/PhoneBox.Agent/ApprovalStore.cs) | Mantém solicitações pendentes (`permission` e `question`), emite eventos SSE (`approval`, `approval-done`) para o celular e aguarda a decisão (`Allow` / `Deny` / texto livre via `Custom` e `Reply`). |
| Modelo de hook síncrono | [ClaudeHook.cs](../agent/PhoneBox.Agent/ClaudeHook.cs) | Recebe payload de lifecycle hook via `POST`, bloqueia até o celular responder (ou expirar o timeout) e devolve o JSON esperado pelo CLI. |
| Monitoramento de sessões e cotas | [SessionMonitor.Antigravity.cs](../agent/PhoneBox.Agent/SessionMonitor.Antigravity.cs) / [QuotaMonitor.Antigravity.cs](../agent/PhoneBox.Agent/QuotaMonitor.Antigravity.cs) | Descobre sessões em `~/.gemini/antigravity/brain` e `~/.gemini/antigravity-cli/brain`, lê `conversationId`, modelo, última ferramenta e cotas via `agy -p /usage`. |
| Ponte de hooks do Antigravity | [antigravity-phonebox-hook.py](../macbox/antigravity-phonebox-hook.py) | Já escuta `SessionStart` e `Stop` em `~/.gemini/config/hooks.json`. |

---

## 2. Arquitetura Proposta (2 Modos Complementares)

```mermaid
sequenceDiagram
    autonumber
    participant Agy as Google Antigravity (Mac)
    participant Hook as Hook / Bridge Local
    participant Agent as PhoneBoxAgent (127.0.0.1:8765)
    participant Phone as Galaxy A36 (Wi-Fi / USB)

    rect rgb(17, 24, 39)
    Note over Agy,Phone: Modo A — Aprovação remota de comando em andamento (PreToolUse)
    Agy->>Hook: stdin JSON {toolCall, conversationId, cwd}
    Hook->>Agent: POST /api/antigravity/approval
    Agent-->>Phone: SSE event "approval" (cartão Allow / Deny)
    Phone->>Agent: POST /api/approval/{id} ("allow" | "deny")
    Agent-->>Hook: {"decision": "allow" | "deny"}
    Hook-->>Agy: stdout JSON
    end

    rect rgb(15, 35, 30)
    Note over Agy,Phone: Modo B — Envio de nova instrução pelo celular
    Phone->>Agent: POST /api/antigravity/prompt {conversationId, text}
    Agent->>Agy: agy --conversation <id> -p "<text>" (ou ConversationService)
    Agy-->>Agent: Atualiza transcript / cota / notificação Stop
    Agent-->>Phone: Toast + atualização da sessão
    end
```

---

## 3. Alterações Necessárias no Código

### A) Novo módulo `AntigravityHook.cs` em `agent/PhoneBox.Agent/`
1. **Endpoint `POST /api/antigravity/approval` (apenas loopback `127.0.0.1`):**
   - Recebe o JSON do hook `PreToolUse` do Antigravity (`conversationId`, `cwd`, `toolCall.name`, `toolCall.args`).
   - Verifica se `cfg.Antigravity.PhoneApprovals` está ativo e se há celular conectado (`ApprovalStore.PhoneConnected`).
   - Registra um `Approval` no `ApprovalStore` (marcando `HighRisk = true` para comandos destrutivos ou gravações sensíveis, exigindo duplo toque no celular).
   - Se o celular não responder antes do timeout, devolve `"decision": "ask"` para o fluxo voltar ao terminal/IDE normalmente sem travar o agente.

2. **Endpoint `POST /api/antigravity/prompt` (instruções remotas do celular):**
   - Protegido por `RequestGate.PhoneAllowed(...)` + opt-in explícito em `config.json` (`antigravity.remotePrompts: true`).
   - Aceita `{ "conversationId": "<uuid>", "text": "<instrução>" }` (com limite de tamanho e validação de `conversationId` em formato UUID).
   - Executa em processo desacoplado sem shell (`ProcessStartInfo` com `UseShellExecute = false` e `ArgumentList`):
     - **Conversa existente:** `agy --conversation <conversationId> -p <text>` (ou envia para `product.v1.ConversationService` se o servidor local estiver exposto).
     - **Nova conversa:** `agy -p <text>` no workspace configurado.

### B) Hooks do Antigravity (`~/.gemini/config/hooks.json`)
Adicionar o gatilho `PreToolUse` (ex.: `matcher: "run_command|edit_file|write_file"`) apontando para um script Python que posta em `http://127.0.0.1:8765/api/antigravity/approval` e imprime na `stdout`:
- `{ "decision": "allow" }` ou `{ "decision": "deny", "reason": "Negado pelo painel PhoneBox" }` (ou `{ "decision": "ask" }` em fallback).

### C) Painel Android / Web (`www/`)
- Na lista de sessões do widget **`sessions`** (ao tocar em uma sessão Antigravity), habilitar o bloco de **resposta/instrução rápida** (reaproveitando o mesmo componente de texto/ditado já usado em `Approval.Reply` para Claude Code).
- Opcionalmente, um botão **"Nova instrução Antigravity"** na aba de sessões para disparar tarefas curtas pelo teclado ou voz (**Dictation**) direto do Galaxy A36.

---

## 4. Segurança e Guardrails

- **Opt-in obrigatório:** `antigravity.phoneApprovals` e `antigravity.remotePrompts` devem vir `false` por padrão em `config.json`.
- **Somente dispositivos pareados:** `RequestGate` garante que apenas conexões USB (`127.0.0.1`) ou telefones pareados com token TLS no Wi-Fi/Tailscale possam enviar comandos.
- **Sem interpolação em shell:** nunca passar texto vindo do celular para `sh -c`; usar sempre `ArgumentList` e validar `conversationId` como UUID.
- **Fallback automático:** se o celular desconectar ou não responder no prazo (`timeoutSec`), `PreToolUse` devolve `"ask"` para o terminal/IDE do Mac assumir imediatamente.
