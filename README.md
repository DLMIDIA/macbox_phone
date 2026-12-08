<p align="center"><img src="agent/PhoneBox.Agent/phonebox.ico" width="72" alt="Ícone MacBox Phone"></p>

<h1 align="center">MacBox Phone</h1>

<p align="center">
  <b>Painel de mesa em tempo real no Samsung Galaxy A36 para macOS (Apple Silicon) e Google Antigravity / Gemini</b><br>
  Monitoramento de hardware, cotas e resumos em tempo real do Antigravity, alertas de 95% de cota e SSD, Speedtest nativo, Pomodoro e hidratação — 100% local via Wi-Fi ou USB, sem nuvem.
</p>

<p align="center">
  <img src="docs/screenshots/macbox-hero.jpg" width="900" alt="MacBox Phone rodando em um Galaxy A36 ao lado do Mac">
</p>

---

## Visão Geral do Sistema

O **MacBox Phone** transforma um smartphone Android dedicado (configurado no **Samsung Galaxy A36** com tela Super AMOLED e modo launcher) em uma central de comando e observabilidade ao lado do Mac:

| Módulo | O que exibe e faz | Implementação |
|---|---|---|
| **Antigravity Live (Troca Automática)** | Sempre que uma tarefa termina (`Stop`), lê o resumo real do último turno, registra histórico das 5 últimas execuções e muda automaticamente o celular para a aba **Antigravity Live** | [antigravity-phonebox-hook.py](macbox/antigravity-phonebox-hook.py) |
| **Cotas Antigravity & Alerta 95%** | Exibe consumo das janelas de **5 horas** e **semanal** do Gemini com horário de reset e dispara alerta sonoro/vibratório quando qualquer cota Gemini atinge **95%** | [phonebox-monitor.py](macbox/phonebox-monitor.py) + [agy-keychain-bridge.sh](macbox/agy-keychain-bridge.sh) |
| **Monitor de SSD & Alerta 90%** | Acompanha uso do SSD principal (`/`) e volumes extras, alertando automaticamente quando o armazenamento atinge **90%** | [phonebox-monitor.py](macbox/phonebox-monitor.py) |
| **Speedtest da Rede de Casa** | Mede Download/Upload (Mbps), Responsiveness (RPM) e latência via `networkQuality` nativo do macOS com 1 toque | [phonebox-speedtest.py](macbox/phonebox-speedtest.py) |
| **Foco, Pomodoro & Meta de Água** | Timer Pomodoro (`25/5/15 min`), controle de ingestão diária de água com lembretes a cada 60 min e botão **Meta Água (ml)** ajustável direto do celular (`500` a `6000 ml`) | [phonebox-water-goal.py](macbox/phonebox-water-goal.py) |
| **Clima, Fuso & Controles de Tela** | Clima de **Goiânia**, fuso de **Brasília (`America/Sao_Paulo`)**, mídia (Spotify), processos pesados, rotação automática a cada `15s`, proteção AMOLED (`pixelShift`), **Desligar Tela** e **Ligar Tela** (`caffeinate`) | [macbox/README.md](macbox/README.md) |
| **Estudo: Comandos Remotos Antigravity** | Arquitetura detalhada para aprovar comandos (`PreToolUse`) e enviar novas instruções ao Antigravity pelo celular | [docs/ANTIGRAVITY-REMOTE-CONTROL.md](docs/ANTIGRAVITY-REMOTE-CONTROL.md) |
| **Estudo: Gestos pela Câmera Frontal** | Análise técnica com **CameraX + MediaPipe GestureRecognizer** para trocar páginas com movimento da mão no ar | [docs/GESTURE-CONTROL-STUDY.md](docs/GESTURE-CONTROL-STUDY.md) |

---

## Arquitetura do Sistema

<p align="center">
  <img src="docs/screenshots/macbox-architecture.jpg" width="900" alt="Arquitetura MacBox Phone entre macOS e Galaxy A36">
</p>

```mermaid
flowchart LR
    subgraph MAC["Mac (Apple Silicon · 127.0.0.1:8765)"]
        AGY["Google Antigravity / Gemini<br/>Cotas + Sessões + Hooks (SessionStart / Stop)"]
        MON["phonebox-monitor.py (60s via launchd)<br/>SSD >= 90% · Cota Gemini >= 95%"]
        SPD["phonebox-speedtest.py<br/>Apple networkQuality -c"]
        H2O["phonebox-water-goal.py<br/>Meta diária de água (ml)"]
        AGENT["PhoneBoxAgent (.NET)<br/>API Local + SSE + Webhooks"]

        AGY -->|"POST /api/push/antigravity<br/>POST /api/notify (page: work)"| AGENT
        MON -->|"POST /api/push/ssd<br/>POST /api/notify (alertas)"| AGENT
        SPD -->|"POST /api/push/speedtest"| AGENT
        H2O -->|"Atualiza config.json + /api/refresh"| AGENT
    end

    AGENT <-->|"Wi-Fi TLS / USB adb reverse<br/>(Sem nuvem)"| PHONE

    subgraph PHONE["Samsung Galaxy A36 (Modo Launcher + Super AMOLED)"]
        PAGES["Rotação Automática (15s)<br/>Início · Resumo · Antigravity Live · Sessões<br/>Sistema & SSD · Foco & Água · Processos · Atalhos · Música"]
        UX["Clima Goiânia · Horário Brasília · Proteção Burn-in"]
    end
```

---

## Estrutura do Projeto

```text
macbox_phone/
├── README.md                          # Documentação principal em Português (Brasil)
├── setup.sh                           # Instalador oficial para macOS e Linux
├── macbox/                            # Scripts e adaptações locais (macOS + Antigravity)
│   ├── README.md                      # Guia detalhado dos scripts e ajustes locais
│   ├── antigravity-phonebox-hook.py   # Hook SessionStart/Stop com troca automática de aba e resumo
│   ├── phonebox-monitor.py            # Monitor contínuo de SSD (90%) e cota Gemini (95%)
│   ├── phonebox-speedtest.py          # Speedtest nativo via networkQuality
│   ├── phonebox-water-goal.py         # Botão de meta de água configurável pelo celular
│   └── agy-keychain-bridge.sh         # Ponte de autenticação do CLI agy no macOS Keychain
├── docs/
│   ├── ANTIGRAVITY-REMOTE-CONTROL.md  # Estudo: enviar comandos e aprovações ao Antigravity
│   ├── GESTURE-CONTROL-STUDY.md       # Estudo: controle de páginas por gestos na câmera frontal
│   └── screenshots/                   # Imagens de arquitetura e hero banner
├── agent/                             # Código-fonte do agente desktop (.NET 10)
└── android/                           # Código-fonte do app Android (Kotlin + WebView)
```

---

## Instalação Rápida no macOS

1. **Instalar o agente e o app no Android (cabo USB com depuração ativada):**
   ```sh
   curl -fsSL https://raw.githubusercontent.com/DLMIDIA/macbox_phone/main/setup.sh | bash
   ```
2. **Abrir o editor visual e configurações:** acesse `http://127.0.0.1:8765` no navegador do Mac (onde você ajusta páginas, widgets, cidade, proteção OLED e pareamento Wi-Fi).
3. **Instalar as automações locais da pasta `macbox/`:** consulte [macbox/README.md](macbox/README.md) para ativar os hooks em `~/.gemini/config/hooks.json` e o monitoramento contínuo via `launchd`.

---

## Créditos e Licença

- **Idealização, customização macOS/Antigravity, automações e implantação no Galaxy A36:** **Daniel Junior Barbosa da Silva** ([DLMIDIA](https://github.com/DLMIDIA))
- **Projeto base open-source (PhoneBox):** **Ersin Koç** ([ersinkoc/phonebox](https://github.com/ersinkoc/phonebox))
- **Licença:** MIT — consulte o arquivo [LICENSE](LICENSE).
