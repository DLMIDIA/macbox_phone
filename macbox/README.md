# MacBox Phone — Adaptações Locais (macOS + Android + Google Antigravity)

Esta pasta reúne todos os scripts criados para transformar qualquer **smartphone ou tablet Android (7.0+)** em um painel lateral dedicado para **macOS** com foco exclusivo no **Google Antigravity / Gemini** *(testado em referência no Samsung Galaxy A36)*.

## Scripts incluídos

| Arquivo | Função |
|---|---|
| [antigravity-phonebox-hook.py](antigravity-phonebox-hook.py) | Hook do Antigravity (`SessionStart` e `Stop`) em `~/.gemini/config/hooks.json`. Lê o resumo real do último turno no `transcriptPath`, mantém histórico das 5 últimas execuções, atualiza `/api/push/antigravity` e envia notificação com `"page": "work"` para abrir automaticamente a aba **Antigravity Live** no celular. |
| [phonebox-monitor.py](phonebox-monitor.py) | Serviço executado a cada 60s via `launchd` (`com.phonebox.monitor.plist`). Monitora o SSD principal (`/`) com alerta automático quando ultrapassa `90%`, verifica as cotas do Antigravity e dispara **alerta automático quando qualquer cota atinge `95%`** (para avisar antes de acabar e trocar de conta). |
| [phonebox-speedtest.py](phonebox-speedtest.py) | Executa o comando nativo `networkQuality -c` do macOS para medir Download/Upload (Mbps), Responsiveness (RPM) e latência, publicando em `/api/push/speedtest`. |
| [phonebox-water-goal.py](phonebox-water-goal.py) | Recebe o valor em ml escolhido pelo botão **Meta Água (ml)** no celular, atualiza `goalMl` do widget `water-intake` no `config.json` e recarrega o painel imediatamente. |
| [agy-keychain-bridge.sh](agy-keychain-bridge.sh) | Ponte para `~/.gemini/bin/agy` que preserva a autenticação do macOS Keychain quando o agente consulta as cotas do CLI `agy`. |

## Recursos ativos no Galaxy A36

- **Google Antigravity exclusivo:** apenas `"antigravity"` em `codexBar.providers`, com histórico de sessões (`antigravity.sessions = true`) e títulos visíveis (`shareSessionTitles = true`).
- **Mudança automática para a aba do Antigravity:** ao concluir qualquer tarefa (`Stop`), o painel muda automaticamente para a aba **Antigravity Live** exibindo o resumo em tempo real do que foi executado.
- **Alerta de cota em 95%:** quando a cota de 5h ou semanal atinge `95%`, o celular vibra, toca som e exibe o aviso para troca de conta.
- **Clima e fuso:** configurado para **Goiânia (`-16.67861, -49.25389`)**, horário de **Brasília (`America/Sao_Paulo`)** e idioma **`pt-BR`**.
- **Foco & Água:** Pomodoro (`25/5/15 min`), controle nativo de **Hidratação** (com lembrete a cada 60 min), botão **Meta Água (ml)** editável direto pelo celular (`500` a `6000` ml) e inbox de notificações.
- **SSD, Speedtest e Tela:** monitoramento do SSD com alerta em `90%`, Speedtest por toque, botões **Desligar Tela** e **Ligar Tela** (`caffeinate -u -t 2`), rotação automática a cada `15s`, proteção OLED (`pixelShift`) e modo launcher (`HomeAlias`).
