# MacBox Phone — Scripts e Adaptações Locais (macOS + Galaxy A36 + Antigravity)

Esta pasta reúne as adaptações criadas para transformar um **Samsung Galaxy A36** em um painel lateral completo para **macOS** com foco exclusivo no **Google Antigravity / Gemini**.

## Arquivos incluídos

| Arquivo | Função |
|---|---|
| `antigravity-phonebox-hook.py` | Hook de ciclo de vida do Antigravity (`SessionStart` e `Stop`) configurado em `~/.gemini/config/hooks.json`. Publica status em `/api/push/antigravity` e dispara notificações em `/api/notify` (som, vibração e despertar de tela). |
| `phonebox-monitor.py` | Serviço recorrente (executado a cada 60s via `launchd`) que monitora o uso do SSD principal (`/`) e volumes externos, dispara alertas quando passa de 90% (com cooldown de 4h) e atualiza o card de status do Gemini/Antigravity. |
| `phonebox-speedtest.py` | Executa o `/usr/bin/networkQuality -c` nativo do macOS para medir Download/Upload (Mbps), Responsiveness (RPM) e latência, publicando em `/api/push/speedtest` e notificando o painel. |
| `agy-keychain-bridge.sh` | Wrapper leve para `~/.gemini/bin/agy` que preserva o acesso ao Keychain do macOS quando o `PhoneBoxAgent` sonda a cota via CLI (`AGY_CLI_DISABLE_AUTO_UPDATE=true`). |

## Recursos ativados no Galaxy A36

- **Google Antigravity exclusivo:** `codexBar.providers = ["antigravity"]`, `antigravity.sessions = true`, `antigravity.shareSessionTitles = true` (Claude Code e Codex desativados).
- **Clima e Fuso:** cidade configurada para **Goiânia (`-16.67861, -49.25389`)** e relógio mundial em **Brasília (`America/Sao_Paulo`)**, idioma **`pt-BR`**.
- **Páginas com rotação automática (15s):**
  - `Início`: relógio, clima de Goiânia, status Antigravity, Spotify/Now Playing, CPU, GPU, RAM, Rede.
  - `Resumo`: anel de cota Gemini 5h, medidor de SSD Mac, último Speedtest, status ativo Gemini/Agy, Top Processos e Sessões recentes.
  - `Antigravity`: cotas de 5h e semanal com previsão de reset.
  - `Sessões`: histórico de chats do Antigravity + GitHub.
  - `Sistema & SSD`: gráficos de CPU, GPU, Rede + Ping e barras de RAM/SSDs.
  - `Foco & Água`: timer Pomodoro (25/5/15 min), rastreador nativo de **Hidratação** (meta 2000 ml + lembrete a cada 60 min) e caixa de notificações.
  - `Processos`, `Atalhos` (incluindo **Speedtest**, **Desligar Tela** e **Ligar Tela** via `caffeinate -u -t 2`) e `Música`.
- **Proteção Super AMOLED & Modo Launcher:** `pixelShift: true`, `homeScreen: true` (`HomeAlias` como tela inicial), conexão via **Wi-Fi** e **USB**.

## Nota sobre múltiplas contas Google no Antigravity

O `PhoneBoxAgent` monitora nativamente **uma conta Antigravity ativa por vez** (a conta conectada no Antigravity IDE / CLI `agy` no Mac, atualizando automaticamente os limites e o horário de reset quando você alterna de conta no Mac). O projeto não armazena nem gerencia múltiplas credenciais OAuth do Google simultaneamente.
