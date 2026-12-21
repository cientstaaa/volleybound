# 🏐 VolleyBound

**Jogo de vôlei 2D (3v3)** feito em Python com Pygame — disponível para **PC (Windows)** e **Android**!

<p align="center">
  <img src="docs/screenshots/gameplay.gif" alt="VolleyBound Gameplay" width="660" />
</p>

---

## 📸 Capturas de Tela

| Partida 3v3 (Praia) | Ataque Crítico (Ginásio) |
|---|---|
| ![Partida 3v3 na Praia](docs/screenshots/02_partida_praia.png) | ![Ataque Crítico](docs/screenshots/03_ataque_critico.png) |

| Chaveamento do Torneio | Modo Treino |
|---|---|
| ![Chaveamento do Torneio](docs/screenshots/01_torneio_chave.png) | ![Modo Treino](docs/screenshots/04_treino_ataque.png) |

---

## 📥 Download

| Plataforma | Download | Requisitos |
|------------|----------|------------|
| 🖥️ **Windows** | [Baixar ZIP](https://github.com/cientstaaa/volleybound/releases/latest) | Windows 10/11 (64-bit) |
| 📱 **Android** | [Baixar APK](https://github.com/cientstaaa/volleybound/releases/latest) | Android 5.0+ (arm64) |

> Vá para a página de [**Releases**](https://github.com/cientstaaa/volleybound/releases) e baixe o arquivo para sua plataforma.

---

## 🎮 Controles

### PC

| Ação | Jogador 1 | Jogador 2 |
|------|-----------|-----------|
| Mover | `A` / `D` | `←` / `→` |
| Passada / Pular / Atacar | `W` | `↑` |
| Recepção (segure p/ assistência) | `S` | `↓` |
| Peixinho | `Q` | `Ctrl Dir` |
| Saque Viagem / Set no ar | `Espaço` | `Shift Dir` |
| Pausar | `ESC` ou `P` | — |

### Android (Touch)
- **Joystick** horizontal na esquerda
- **Botões contextuais** na direita:
  - No saque: **Sacar** e **Viagem**
  - No chão: **Peixinho**, **Pular**, **Rec**
  - No ar: **Atacar**, **Set**

---

## 🏆 Modos de Jogo

### Partida Rápida (3v3)
Jogue em quadras com câmera 2D (Ginásio, Aeroporto, Praça e Praia — dia e noite) contra a CPU ou com um amigo no mesmo dispositivo, escolhendo entre **Ponteiro** ou **Central**.

### Torneio
Chaveamento eliminatório com **8 equipes** (Quartas de Final, Semifinal e Final), sorteio de chaves e botão de reset de chave. Vença todas as fases para levantar o troféu!

### Treino
Treine **Saque**, **Ataque** (com marcador de queda no chão) e **Defesa** sem pressão de placar.

---

## ⚙️ Mecânicas (v2.2)

- **Sistema 3v3 completo**: Ponteiro, Central (bola rápida colada na rede) e Levantador (alterna levantamento alto, rápido e bola de segunda) com rotação em quadra e troca de lado ao fim do set.
- **Passada e Ataque Dinâmico**: preparação em 3 toques (`Pattack` → pulo → cortada) com bônus de altura e potência; bater no pico do pulo aumenta a velocidade (`km/h`) e ataques fechados perto da rede ativam **Acerto Crítico** com impact frame.
- **Barra de Stamina**: recepções em pé gastam stamina proporcional à força da bola (se zerar, a defesa quebra); **Peixinho** custa `0` stamina.
- **Configurações**: acesse a engrenagem no Menu ou no Pause para ligar/desligar **Sons**, **Preparo para Ataque** e **Assistência na Recepção**.
- Primeiro a **15 pontos** (com 2 de diferença) vence o set; melhor de **3 sets** vence a partida.

---

## 🛠️ Para Desenvolvedores

### Estrutura do Projeto
```
volleybound/
├── bola.py              # Física da bola, ataques e colisões (compartilhado)
├── jogador.py           # Sprites, animações, passada e IA 3v3 (compartilhado)
├── constantes.py        # Constantes do jogo (compartilhado)
├── assets/              # Sprites, sons e fundos
├── docs/screenshots/    # Capturas de tela e GIF de gameplay
├── android/             # Versão Android
│   ├── main_android.py
│   ├── buildozer.spec
│   └── icon.png
├── pc/                  # Versão PC
│   ├── main.py
│   ├── COMO_JOGAR.txt
│   └── VolleyballGame.spec
└── .github/workflows/
    └── build_apk.yml    # Build automático do APK
```
---

## 📄 Licença

Projeto pessoal de estudo e diversão.
