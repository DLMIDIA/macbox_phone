# Controle por Gestos pela Câmera Frontal (Estudo Técnico — Galaxy A36)

Este estudo avalia a viabilidade, as bibliotecas open-source no GitHub e a arquitetura recomendada para permitir **trocar páginas e controlar o MacBox Phone sem tocar na tela**, usando a câmera frontal do **Samsung Galaxy A36**.

---

## 1. Viabilidade no Galaxy A36

**Sim, funciona perfeitamente em tempo real no aparelho.**
- O Galaxy A36 roda **Android 15** com **Snapdragon 6 Gen 3**, suficiente para inferência local on-device a 600–700 ms/s de latência imperceptível em baixa resolução (`480×360` ou `640×480`), **sem depender de nuvem**.
- O código atual do app Android em [MainActivity.kt](../android/app/src/main/java/net/oxog/phonebox/deskpanel/MainActivity.kt) já implementa `SensorEventListener` com `Sensor.TYPE_LIGHT` e `Sensor.TYPE_PROXIMITY` (`proximityWake`), além de já possuir métodos de navegação entre páginas (como as teclas de volume em `VolumeKeys.kt`).

---

## 2. Referência Open-Source no GitHub

A base oficial mais madura e mantida para Android em Kotlin é:
- **Repositório:** [google-ai-edge/mediapipe-samples](https://github.com/google-ai-edge/mediapipe-samples)
- **Módulo de referência:** `examples/gesture_recognizer/android/`
- **Stack:** **Android CameraX** (`ImageAnalysis`) + **MediaPipe Tasks Vision** (`com.google.mediapipe:tasks-vision`) com o modelo embarcado `gesture_recognizer.task` em modo `RunningMode.LIVE_STREAM`.

### Dependências necessárias (`android/app/build.gradle.kts`)
```kotlin
val cameraxVersion = "1.3.4"
implementation("androidx.camera:camera-core:$cameraxVersion")
implementation("androidx.camera:camera-camera2:$cameraxVersion")
implementation("androidx.camera:camera-lifecycle:$cameraxVersion")

implementation("com.google.mediapipe:tasks-vision:0.10.21")
```

---

## 3. Como Detectar Passar de Página (Swipe no Ar)

O modelo padrão do MediaPipe reconhece **gestos estáticos** (mão aberta `Open_Palm`, punho fechado `Closed_Fist`, `Thumb_Up`, `Victory`) e entrega **21 pontos (landmarks) 3D da mão**.

Para detectar **movimento lateral (esquerda/direita)** e trocar de página no PhoneBox:
1. Acompanhar a coordenada horizontal `x` (normalizada entre `0.0` e `1.0`) do pulso (`landmark 0`) ou centro da palma (`landmark 9`) entre frames consecutivos.
2. Calcular o deslocamento $\Delta x = x_{\text{atual}} - x_{\text{inicial}}$ dentro de uma janela curta ($\Delta t < 350\text{ ms}$).
3. Aplicar **debounce / cooldown** de `800 ms` após cada disparo para evitar trocar duas páginas no mesmo movimento:
   - $\Delta x > +0.22$ → **próxima página** (chama o mesmo fluxo de navegação no `WebView` que `VolumeKeys`)
   - $\Delta x < -0.22$ → **página anterior**
   - Opcional (`Open_Palm` parado por `600 ms`) → **pausar/retomar rotação automática** ou **acender/escurecer tela**.

```mermaid
flowchart LR
    PROX["Sensor Proximidade<br/>(sempre ativo, consumo ~0)"] -->|"Mão próxima"| CAM["CameraX Front Camera<br/>(640x480 · ~8 FPS · janela 12s)"]
    CAM --> MP["MediaPipe GestureRecognizer<br/>(on-device .task)"]
    MP -->|"Δx > +0.22 em <350ms"| NEXT["Próxima Página"]
    MP -->|"Δx < -0.22 em <350ms"| PREV["Página Anterior"]
    MP -->|"Open_Palm 600ms"| PAUSE["Pausar / Retomar Rotação"]
    CAM -->|"Sem movimento por 12s"| SLEEP["Fecha câmera (economiza bateria e evita calor)"]
```

---

## 4. Pontos de Atenção (Bateria e Temperatura)

Como o aparelho fica em mesa por horas seguidas:
- **Não deixar a câmera ligada 24h:** câmera frontal + visão computacional contínua eleva a temperatura do aparelho (o próprio PhoneBox monitora `batteryTemp >= 40°C`).
- **Estratégia híbrida recomendada:** manter apenas o `TYPE_PROXIMITY` ativo (ou ativar por horário/botão no painel). Quando você aproxima a mão do aparelho, o `MainActivity` abre a `CameraX` por **12 segundos** a **8 FPS**; reconhecido o gesto (ou acabando a janela), a câmera fecha automaticamente.
- **Compilação própria:** exige permissão `CAMERA` no `AndroidManifest.xml`, inclusão do arquivo `gesture_recognizer.task` (~8 MB) nos `assets/` e geração de APK próprio via Gradle (`./gradlew assembleRelease`), pois o APK oficial não poderá ser sobrescrito sem a mesma assinatura (será preciso desinstalar o APK oficial e instalar o build customizado).
