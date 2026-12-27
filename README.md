# 🏐 VolleyBound

**Jogo de vôlei 2D (3v3)** feito em Python com Pygame — disponível para **PC (Windows)** e **Android**!

<p align="center">
  <img src="docs/screenshots/gameplay.gif" alt="VolleyBound Gameplay" width="660" />
</p>

---

## 📸 Capturas de Tela

### Novidades da v2.3 (Eventos, Loja e Seleção em Quadra)

| Evento de Natal | Evento de Halloween |
|---|---|
| ![Evento de Natal](docs/screenshots/05_evento_natal.png) | ![Evento de Halloween](docs/screenshots/06_evento_halloween.png) |

| Desafio Vôlei de Areia (2v2) | Loja de Acessórios |
|---|---|
| ![Desafio Vôlei de Areia 2v2](docs/screenshots/07_evento_praia_2x2.png) | ![Loja de Acessórios](docs/screenshots/08_loja_acessorios.png) |

| Seleção em Quadra (Estilo *The Spike*) | Partida 3v3 (Praia) |
|---|---|
| ![Seleção em Quadra](docs/screenshots/09_selecao_quadra.png) | ![Partida 3v3 na Praia](docs/screenshots/02_partida_praia.png) |

| Ataque Crítico (Ginásio) | Chaveamento do Torneio |
|---|---|
| ![Ataque Crítico](docs/screenshots/03_ataque_critico.png) | ![Chaveamento do Torneio](docs/screenshots/01_torneio_chave.png) |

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
| Recepção / Largadinha no ar | `S` | `↓` |
| Peixinho | `Q` | `Ctrl Dir` |
| Saque Viagem / Flutuante (`S`/`↓` no ar) / Set | `Espaço` | `Shift Dir` |
| Mira do Levantador | Clique esquerdo na quadra | — |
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

### Eventos Temáticos (Natal, Halloween e Vôlei de Areia 2x2)
Em **Partida → Eventos**, jogue no **Evento de Natal** (4 personagens natalinos na neve), **Evento de Halloween** (4 personagens sombrios na mansão) ou no **Desafio Vôlei de Areia 2x2** clássico na praia.

### Loja e Moedas
Vença rodadas e títulos no **Torneio** para ganhar moedas e desbloquear **Joelheiras, Manguitos, Óculos e Bonés** na **Loja**, equipando os itens liberados direto na seleção do seu time.

---

## ⚙️ Mecânicas (v2.3)

- **Sistema 3v3 completo e Levantador jogável**: Ponteiro, Central (bola rápida colada na rede) e Levantador (com mira de pico pelo mouse no PC ou toque na quadra no Android) com rotação em quadra, bloqueio na rede pela posição e prioridade de recepção para o fundo.
- **10 Times com Características Únicas**: cada cor tem estilo próprio (Ataque Forte, Time Alto, Baixo/Pulo Alto, Time Rápido, Peixinho Longo, Ataque Rápido, Peixinho Rápido, Time Agressivo, Levantador Agressivo e Defesa Pura).
- **Novas Variações e Animações Suavizadas**: **Largadinha** (`S`/`↓` no ar), **Exploração do Bloqueio** (`EXPLOROU!`), **Saque Flutuante** e sprites suavizados com animações dedicadas de pulo, recepção e levantamento.
- **Barra de Stamina e Configurações**: recepções em pé gastam stamina proporcional à força da bola (**Peixinho** custa `0`); na engrenagem você configura **Sons**, **Preparo para Ataque**, **Assistência na Recepção**, **Pontos por Set** e **Sets para Vencer**.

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
