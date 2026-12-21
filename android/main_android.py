import sys
import os
import random
import traceback

ANDROID = (
    'ANDROID_ARGUMENT' in os.environ or
    'ANDROID_DATA'     in os.environ or
    'ANDROID_ROOT'     in os.environ
)

_LOG_PATH = None

def _dbg(msg):
    global _LOG_PATH
    if not ANDROID:
        return
    try:
        sys.stderr.write("[VB] " + msg + "\n")
        sys.stderr.flush()
    except Exception:
        pass
    if _LOG_PATH is None:
        for _p in [
            "/sdcard/Android/data/org.volleybound.volleybound/files/vb_debug.txt",
            "/sdcard/Android/data/org.volleybound/files/vb_debug.txt",
            "/data/user/0/org.volleybound.volleybound/files/vb_debug.txt",
            "/tmp/vb_debug.txt",
        ]:
            try:
                os.makedirs(os.path.dirname(_p), exist_ok=True)
                with open(_p, "w") as _f:
                    _f.write("=== VolleyBound Debug Log ===\n")
                _LOG_PATH = _p
                break
            except Exception:
                continue
    if _LOG_PATH:
        try:
            with open(_LOG_PATH, "a") as _f:
                _f.write(msg + "\n")
                _f.flush()
        except Exception:
            pass

if ANDROID:
    _app_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(_app_dir)
    if not os.path.isdir(os.path.join(_app_dir, "assets")):
        for _try_dir in ['/data/data/org.volleybound.volleybound/files/app',
                         '/data/user/0/org.volleybound.volleybound/files/app']:
            if os.path.isdir(os.path.join(_try_dir, 'assets')):
                os.chdir(_try_dir)
                break
else:
    _root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    if _root not in sys.path:
        sys.path.insert(0, _root)

import pygame
from constantes import LARGURA, ALTURA, BRANCO, FPS
from bola import Bola
from jogador import Jogador, _carregar_com_cor, _prever_pouso_x

_script_dir = os.path.dirname(os.path.abspath(__file__))
_ASSET_BASE = _script_dir if os.path.isdir(os.path.join(_script_dir, "assets")) else os.path.abspath(os.path.join(_script_dir, ".."))
def _asset(rel_path):
    return os.path.join(_ASSET_BASE, rel_path)

if getattr(sys, 'frozen', False):
    os.chdir(sys._MEIPASS)

try:
    pygame.mixer.pre_init(44100, -16, 1, 1024)
except Exception as _e:
    _dbg(f"mixer pre_init falhou: {_e}")

pygame.init()

if not pygame.mixer.get_init():
    try:
        pygame.mixer.init(44100, -16, 1, 1024)
    except Exception as _e:
        _dbg(f"mixer init fallback falhou: {_e}")

_dbg(f"mixer get_init={pygame.mixer.get_init()}")

if ANDROID:
    try:
        display_surf = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    except Exception:
        display_surf = pygame.display.set_mode((0, 0))
    REAL_W, REAL_H = display_surf.get_size()
    if REAL_W == 0 or REAL_H == 0:
        REAL_W, REAL_H = 1280, 720
        display_surf = pygame.display.set_mode((REAL_W, REAL_H))
else:
    display_surf = pygame.display.set_mode((LARGURA, ALTURA))
    REAL_W, REAL_H = LARGURA, ALTURA

tela = pygame.Surface((LARGURA, ALTURA))
pygame.display.set_caption("VolleyBound")
try:
    _icon = pygame.image.load(_asset("assets/bola_frame0.png")).convert_alpha()
    pygame.display.set_icon(_icon)
except Exception:
    pass

relogio = pygame.time.Clock()
fonte_titulo = pygame.font.Font(None, 110)
fonte_grande = pygame.font.Font(None, 80)
fonte_placar = pygame.font.Font(None, 60)
fonte_media  = pygame.font.Font(None, 40)
fonte_pequena = pygame.font.Font(None, 28)

class _SomSeguro:
    def __init__(self, caminho):
        self._snd = None
        try:
            if pygame.mixer.get_init():
                self._snd = pygame.mixer.Sound(_asset(caminho))
        except Exception as _e:
            _dbg(f"Erro som {caminho}: {_e}")
    def play(self):
        if self._snd is not None:
            try:
                self._snd.play()
            except Exception:
                pass

som_ponto = _SomSeguro("assets/ponto.wav")
som_bipe_menu = _SomSeguro("assets/bipe_menu.wav")
som_confirmar_menu = _SomSeguro("assets/confirmar_menu.wav")

# --- Controles Touch (Mobile) ---
class FakeKeyboard:
    def __init__(self):
        self._s = {}
    def set(self, k, v):
        if k is not None:
            self._s[k] = v
    def __getitem__(self, k):
        return self._s.get(k, False)

class CombinedKeys:
    def __init__(self, phys, fake):
        self._phys = phys
        self._fake = fake
    def __getitem__(self, k):
        return bool(self._phys[k]) or bool(self._fake[k])

class HorizontalJoystick:
    WIDTH = 200
    HEIGHT = 64
    THUMB_W = 52
    THUMB_H = 52
    DEAD_ZONE = 22
    def __init__(self, cx, cy):
        self.cx = cx
        self.cy = cy
        self.thumb_x = float(cx)
        self.finger_id = None
        self.rect = pygame.Rect(cx - self.WIDTH // 2, cy - self.HEIGHT // 2, self.WIDTH, self.HEIGHT)
    def handle_fingerdown(self, px, py, fid):
        hit = pygame.Rect(self.rect.x - 30, self.rect.y - 30, self.rect.w + 60, self.rect.h + 60)
        if hit.collidepoint(px, py):
            self.finger_id = fid
            half = self.WIDTH // 2
            self.thumb_x = max(self.cx - half, min(self.cx + half, float(px)))
            return True
        return False
    def handle_fingermotion(self, px, py, fid):
        if fid != self.finger_id:
            return
        half = self.WIDTH // 2
        self.thumb_x = max(self.cx - half, min(self.cx + half, float(px)))
    def handle_fingerup(self, fid):
        if fid == self.finger_id:
            self.finger_id = None
            self.thumb_x = float(self.cx)
    def get_direction(self):
        if self.finger_id is None:
            return False, False
        dx = self.thumb_x - self.cx
        return dx < -self.DEAD_ZONE, dx > self.DEAD_ZONE
    def draw(self, surface):
        track = pygame.Surface((self.WIDTH, self.HEIGHT), pygame.SRCALPHA)
        pygame.draw.rect(track, (20, 35, 70, 150), (0, 0, self.WIDTH, self.HEIGHT), border_radius=self.HEIGHT // 2)
        pygame.draw.rect(track, (60, 120, 200, 200), (0, 0, self.WIDTH, self.HEIGHT), 3, border_radius=self.HEIGHT // 2)
        ay = self.HEIGHT // 2
        pygame.draw.polygon(track, (100, 160, 220, 140), [(18, ay), (30, ay - 10), (30, ay + 10)])
        pygame.draw.polygon(track, (100, 160, 220, 140), [(self.WIDTH - 18, ay), (self.WIDTH - 30, ay - 10), (self.WIDTH - 30, ay + 10)])
        surface.blit(track, self.rect.topleft)
        tw, th = self.THUMB_W, self.THUMB_H
        ts = pygame.Surface((tw, th), pygame.SRCALPHA)
        pygame.draw.ellipse(ts, (80, 160, 255, 220), (0, 0, tw, th))
        pygame.draw.ellipse(ts, (180, 220, 255, 200), (tw // 4, th // 4, tw // 2, th // 2))
        surface.blit(ts, (int(self.thumb_x - tw // 2), int(self.cy - th // 2)))

class ActionButton:
    def __init__(self, key, rect, label, color):
        self.key = key
        self.rect = rect
        self.label = label
        self.color = color
        self.pressed = False
        self.visible = True
        self._font = None
    def hit(self, px, py):
        return self.visible and self.rect.collidepoint(px, py)
    def draw(self, surface):
        if not self.visible:
            return
        r = self.rect
        s = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
        alpha = 200 if self.pressed else 135
        pygame.draw.rect(s, (15, 25, 45, alpha), (0, 0, r.w, r.h), border_radius=14)
        pygame.draw.rect(s, (*self.color, 230), (0, 0, r.w, r.h), 3, border_radius=14)
        if self._font is None:
            self._font = pygame.font.Font(None, 24)
        txt = self._font.render(self.label, True, (255, 255, 255))
        s.blit(txt, (r.w // 2 - txt.get_width() // 2, r.h // 2 - txt.get_height() // 2))
        surface.blit(s, r.topleft)

class TouchControls:
    def __init__(self, teclas):
        self.teclas = teclas
        self.fake_keys = FakeKeyboard()
        self.joystick = HorizontalJoystick(135, ALTURA - 78)
        bw, bh, gap = 92, 68, 12
        rx = LARGURA - 22
        by = ALTURA - bh - 34
        self.btn_right  = ActionButton(teclas.get("recepcao"), pygame.Rect(rx - bw, by, bw, bh), "REC", (40, 200, 80))
        self.btn_center = ActionButton(teclas.get("pular"), pygame.Rect(rx - bw * 2 - gap, by, bw, bh), "PULAR", (255, 160, 0))
        self.btn_left   = ActionButton(teclas.get("peixinho"), pygame.Rect(rx - bw * 3 - gap * 2, by, bw, bh), "PEIXINHO", (0, 190, 230))
        self.buttons = [self.btn_left, self.btn_center, self.btn_right]
        self._finger_btn = {}
        self._modo = None
    def reset_keys(self):
        self._finger_btn.clear()
        for b in self.buttons:
            b.pressed = False
        self.joystick.finger_id = None
        self.joystick.thumb_x = float(self.joystick.cx)
        for k in self.teclas.values():
            self.fake_keys.set(k, False)
    def set_state(self, estado_jogo, no_chao=True):
        modo = (estado_jogo, no_chao if estado_jogo in ("jogando", "treino_espera") else True)
        if modo == self._modo:
            return
        self._modo = modo
        Kp = self.teclas.get("pular")
        Ks = self.teclas.get("bloquear")
        Kr = self.teclas.get("recepcao")
        Kpx = self.teclas.get("peixinho")
        if estado_jogo == "saque":
            self.btn_left.visible = False
            self.btn_center.label = "SACAR";  self.btn_center.key = Kp; self.btn_center.color = (255, 160, 0); self.btn_center.visible = True
            self.btn_right.label  = "VIAGEM"; self.btn_right.key  = Ks; self.btn_right.color  = (60, 180, 255); self.btn_right.visible = True
        elif estado_jogo == "saque_viagem":
            self.btn_left.visible = False
            self.btn_right.visible = False
            self.btn_center.label = "PULAR"; self.btn_center.key = Kp; self.btn_center.color = (230, 60, 60); self.btn_center.visible = True
        elif no_chao:
            self.btn_left.label = "PEIXINHO"; self.btn_left.key = Kpx; self.btn_left.color = (0, 190, 230); self.btn_left.visible = True
            self.btn_center.label = "PULAR";  self.btn_center.key = Kp; self.btn_center.color = (255, 160, 0); self.btn_center.visible = True
            self.btn_right.label = "REC";     self.btn_right.key = Kr; self.btn_right.color = (40, 200, 80); self.btn_right.visible = True
        else:
            self.btn_left.visible = False
            self.btn_center.label = "ATACAR"; self.btn_center.key = Kp; self.btn_center.color = (230, 60, 60); self.btn_center.visible = True
            self.btn_right.label = "SET";     self.btn_right.key = Ks; self.btn_right.color = (80, 100, 255); self.btn_right.visible = True
    def handle_fingerdown(self, px, py, fid):
        if px < LARGURA // 2:
            self.joystick.handle_fingerdown(px, py, fid)
            return
        for btn in self.buttons:
            if btn.hit(px, py):
                btn.pressed = True
                self._finger_btn[fid] = btn
                self.fake_keys.set(btn.key, True)
                return
    def handle_fingermotion(self, px, py, fid):
        self.joystick.handle_fingermotion(px, py, fid)
    def handle_fingerup(self, fid):
        self.joystick.handle_fingerup(fid)
        btn = self._finger_btn.pop(fid, None)
        if btn:
            btn.pressed = False
            if not any(b.key == btn.key for b in self._finger_btn.values()):
                self.fake_keys.set(btn.key, False)
    def update(self):
        left, right = self.joystick.get_direction()
        self.fake_keys.set(self.teclas.get("esquerda"), left)
        self.fake_keys.set(self.teclas.get("direita"), right)
    def get_fake_keys(self):
        return self.fake_keys
    def draw(self, surface):
        self.joystick.draw(surface)
        for btn in self.buttons:
            btn.draw(surface)

def _escalar_pos_mouse(pos):
    return (int(pos[0] * LARGURA / max(1, REAL_W)), int(pos[1] * ALTURA / max(1, REAL_H)))

def _escalar_pos_dedo(ev):
    return (int(ev.x * LARGURA), int(ev.y * ALTURA))

PONTOS_POR_SET = 15
SETS_PARA_VENCER = 2

CARGA_SAQUE_PASSO = 0.025
ANGULO_SAQUE_PASSO = 0.02
ANGULO_SAQUE_MAX = 0.6
SAQUE_CPU_DELAY = 50  # frames de espera antes do CPU sacar
CHANCE_SAQUE_VIAGEM_CPU = 0.3  # 30% de chance do CPU optar pelo saque de viagem
PAUSA_PONTO_FRAMES = 45  # ~0.75s de pausa depois de marcar ponto, antes do próximo saque
CARGA_MINIMA_EFETIVA = 0.35  # piso de força: mesmo soltando rápido, o saque sempre cruza a rede
SAQUE_VIAGEM_LIMIAR = 35  # frames segurando o botão pra virar saque de viagem (em vez do padrão)
SAQUE_VIAGEM_TOSS_VEL_Y = -13.0  # força base do "toss" da bola pra cima, no saque de viagem

teclas_j1 = {"esquerda": pygame.K_a, "direita": pygame.K_d, "pular": pygame.K_w, "bloquear": pygame.K_SPACE, "recepcao": pygame.K_s, "peixinho": pygame.K_q}
teclas_j2 = {"esquerda": pygame.K_LEFT, "direita": pygame.K_RIGHT, "pular": pygame.K_UP, "bloquear": pygame.K_RSHIFT, "recepcao": pygame.K_DOWN, "peixinho": pygame.K_RCTRL}
touch_controls = TouchControls(teclas_j1)

MUNDO_LARGURA = 2300   # esticado horizontalmente (espaco para 3 jogadores por lado)
MUNDO_ALTURA  = 690    # zoom 1.15x vertical (600 * 1.15) - menos perto, mostra mais cenario
CHAO_Y        = 542    # linha do chao no meio da faixa da quadra (pes dentro da quadra)
CAMERA_X_MAX  = MUNDO_LARGURA - LARGURA
CAMERA_Y_MAX  = MUNDO_ALTURA - ALTURA
CAMERA_SUAVIZACAO = 0.12
camera_x = CAMERA_X_MAX / 2
camera_y = float(CAMERA_Y_MAX)

def atualizar_camera(alvo_x, alvo_y=None, instantaneo=False):
    global camera_x, camera_y
    desejado_x = max(0.0, min(float(CAMERA_X_MAX), alvo_x - LARGURA / 2))
    if alvo_y is None:
        desejado_y = float(CAMERA_Y_MAX)
    else:
        desejado_y = max(0.0, min(float(CAMERA_Y_MAX), alvo_y - 200))
    if instantaneo:
        camera_x = desejado_x
        camera_y = desejado_y
    else:
        camera_x += (desejado_x - camera_x) * CAMERA_SUAVIZACAO
        camera_y += (desejado_y - camera_y) * CAMERA_SUAVIZACAO

REDE_X = MUNDO_LARGURA // 2 - 4   # 1146..1162 (alinhado ao poste da rede em 2300px)
REDE_Y = 452
REDE_LARGURA = 16
REDE_ALTURA = CHAO_Y - REDE_Y     # 90px (do topo da fita ate CHAO_Y)

CAMPO_X_MIN = 495                 # linha lateral esquerda na altura CHAO_Y (Praia, Ginasio, Aeroporto)
CAMPO_X_MAX = 1815                # linha lateral direita na altura CHAO_Y

# Quadras com desenho de linha lateral diferente do padrão
LIMITES_QUADRA = {
    "praca_dia":   (588, 1718),
    "praca_noite": (588, 1718),
}

def limites_campo_atual():
    return LIMITES_QUADRA.get(QUADRAS_DISPONIVEIS[quadra_idx], (CAMPO_X_MIN, CAMPO_X_MAX))

PAPEIS_POSICAO = ["ponteiro", "central", "levantador"]
NOMES_PAPEIS = {
    "ponteiro":   "Ponteiro",
    "central":    "Central",
    "levantador": "Levantador",
}
ROTULOS_PAPEL = {
    "ponteiro":   "PON",
    "central":    "CEN",
    "levantador": "LEV",
}

config_slots = [
    {"time": "esquerda", "posicao": 0, "papel": "ponteiro",   "ocupante": "Player 1"},
    {"time": "esquerda", "posicao": 1, "papel": "central",    "ocupante": "CPU"},
    {"time": "esquerda", "posicao": 2, "papel": "levantador", "ocupante": "CPU"},
    {"time": "direita",  "posicao": 0, "papel": "ponteiro",   "ocupante": "CPU"},
    {"time": "direita",  "posicao": 1, "papel": "central",    "ocupante": "CPU"},
    {"time": "direita",  "posicao": 2, "papel": "levantador", "ocupante": "CPU"},
]
slot_selecionado = 0
OPCOES_OCUPANTE = ["CPU", "Player 1"]  # Mobile

CORES_DISPONIVEIS = ["vermelho", "azul", "amarelo", "verde", "branco", "preto", "laranja", "roxo", "rosa", "ciano"]
NOMES_CORES = {
    "vermelho": "Vermelho", "azul": "Azul", "amarelo": "Amarelo",
    "verde": "Verde", "branco": "Branco", "preto": "Preto",
    "laranja": "Laranja", "roxo": "Roxo", "rosa": "Rosa", "ciano": "Ciano",
}
cor_time_esquerda_idx = 0  # vermelho
cor_time_direita_idx = 1   # azul

QUADRAS_DISPONIVEIS = ["ginasio_dia", "ginasio_noite", "aeroporto_dia", "aeroporto_noite", "praca_dia", "praca_noite", "praia_dia", "praia_noite"]
NOMES_QUADRAS = {
    "ginasio_dia": "Ginásio de Escola (Dia)",
    "ginasio_noite": "Ginásio de Escola (Noite)",
    "aeroporto_dia": "Aeroporto (Dia)",
    "aeroporto_noite": "Aeroporto (Noite)",
    "praca_dia": "Praça (Dia)",
    "praca_noite": "Praça (Noite)",
    "praia_dia": "Praia (Dia)",
    "praia_noite": "Praia (Noite)",
}
quadra_idx = 0

def ciclar_quadra(direcao):
    global quadra_idx
    quadra_idx = (quadra_idx + direcao) % len(QUADRAS_DISPONIVEIS)

# --- Modo Torneio ---
DIFICULDADE_IA_PADRAO = 1.0
dificuldade_ia_atual = DIFICULDADE_IA_PADRAO

NOMES_TIMES = {
    "vermelho": "Fúria Vermelha",
    "azul": "Tsunami Azul",
    "amarelo": "Raio Amarelo",
    "verde": "Furacão Verde",
    "branco": "Fantasmas Brancos",
    "preto": "Sombra Negra",
    "laranja": "Chama Laranja",
    "roxo": "Tornado Roxo",
    "rosa": "Tempestade Rosa",
    "ciano": "Céu Ciano",
}
DIFICULDADES_RODADA = [0.55, 0.8, 1.0]  # fácil -> difícil, uma por rodada

roster_torneio_atual = []  # preenchido por sortear_torneio() a cada novo torneio

# Indices de rotacao de posicao por time (atualizados a cada side-out)
rotacao_formacao_esquerda = 0
rotacao_formacao_direita  = 0
times_trocados_lado = False

modo_torneio = False
torneio_rodada = 0

TREINO_OPCOES = [
    ("saque",  "Saque",  "Treine saque normal e saque viagem"),
    ("ataque", "Ataque", "Bola saltando perto da rede para cortar"),
    ("defesa", "Defesa", "Defenda bolas vindas do outro lado"),
]
modo_treino = False
treino_opcao = 0
treino_tipo = "saque"
treino_timer_espera = 0
treino_feedback = ""
treino_defendeu = False

def sortear_torneio():
    """Sorteia 3 adversários diferentes entre si e diferentes da cor do jogador."""
    global roster_torneio_atual
    cor_jogador = CORES_DISPONIVEIS[cor_time_esquerda_idx]
    candidatas = [c for c in CORES_DISPONIVEIS if c != cor_jogador]
    escolhidas = random.sample(candidatas, 3)
    roster_torneio_atual = [
        {"nome": NOMES_TIMES[cor], "cor": cor, "dificuldade": dificuldade}
        for cor, dificuldade in zip(escolhidas, DIFICULDADES_RODADA)
    ]

def corrigir_conflitos_torneio():
    """Chamada depois que o jogador confirma sua própria cor: se ele tiver trocado
    a cor durante a tela de seleção e isso colidir com algum adversário já sorteado,
    troca a cor daquela rodada por outra ainda não usada."""
    global roster_torneio_atual
    cor_jogador = CORES_DISPONIVEIS[cor_time_esquerda_idx]
    usadas = {cor_jogador}
    for entrada in roster_torneio_atual:
        if entrada["cor"] in usadas:
            outras_em_uso = {e["cor"] for e in roster_torneio_atual}
            disponiveis = [c for c in CORES_DISPONIVEIS if c not in usadas and c not in outras_em_uso]
            if disponiveis:
                nova_cor = random.choice(disponiveis)
                entrada["cor"] = nova_cor
                entrada["nome"] = NOMES_TIMES[nova_cor]
        usadas.add(entrada["cor"])
    preparar_rodada_torneio()

def preparar_rodada_torneio():
    """Configura a cor, dificuldade e ocupantes do time adversário pra rodada atual do torneio."""
    global cor_time_direita_idx, dificuldade_ia_atual
    adversario = roster_torneio_atual[torneio_rodada]
    cor_time_direita_idx = CORES_DISPONIVEIS.index(adversario["cor"])
    dificuldade_ia_atual = adversario["dificuldade"]
    for slot in config_slots:
        if slot["time"] == "direita":
            slot["ocupante"] = "CPU"

CFG_JOG_Y_BASE = 155
CFG_JOG_ESPACO = 74
CFG_JOG_ALT    = 54

def slot_card_rect(pos):
    return pygame.Rect(LARGURA // 2 - 290, CFG_JOG_Y_BASE + pos * CFG_JOG_ESPACO, 580, CFG_JOG_ALT)

def slots_navegaveis():
    """Índices de config_slots que podem ser editados (Levantador é fixo como CPU)."""
    return [
        i for i, s in enumerate(config_slots)
        if s["papel"] != "levantador" and (not modo_torneio or s["time"] == "esquerda")
    ]

_cache_previews = {}

def obter_preview(cor):
    if cor not in _cache_previews:
        # Carrega o sprite base e aplica a cor do time via palette swap
        img = _carregar_com_cor(_asset("assets/jogador_base_idle_1.png"), 160, 160, cor)
        _cache_previews[cor] = img
    return _cache_previews[cor]

def ciclar_ocupante(indice_slot, direcao):
    slot = config_slots[indice_slot]
    opcao_atual = OPCOES_OCUPANTE.index(slot["ocupante"])
    nova_opcao = OPCOES_OCUPANTE[(opcao_atual + direcao) % len(OPCOES_OCUPANTE)]

    if nova_opcao in ("Player 1", "Player 2"):
        for i, outro_slot in enumerate(config_slots):
            if i != indice_slot and outro_slot["ocupante"] == nova_opcao:
                outro_slot["ocupante"] = "CPU"

    slot["ocupante"] = nova_opcao

def ciclar_cor(time_que_muda, direcao):
    """Troca a cor de um time, pulando qualquer cor que o outro time já esteja usando."""
    global cor_time_esquerda_idx, cor_time_direita_idx
    if time_que_muda == "esquerda":
        nova = (cor_time_esquerda_idx + direcao) % len(CORES_DISPONIVEIS)
        if nova == cor_time_direita_idx:
            nova = (nova + direcao) % len(CORES_DISPONIVEIS)
        cor_time_esquerda_idx = nova
    else:
        nova = (cor_time_direita_idx + direcao) % len(CORES_DISPONIVEIS)
        if nova == cor_time_esquerda_idx:
            nova = (nova + direcao) % len(CORES_DISPONIVEIS)
        cor_time_direita_idx = nova

def novo_jogo():
    global time_esquerda, time_direita
    global placar_esquerda, placar_direita, sets_esquerda, sets_direita
    global lado_atual, toques_lado_atual
    global servidor_idx_esquerda, servidor_idx_direita, lado_sacando_atual
    global posicoes_x_esquerda_base, posicoes_x_direita_base, times_trocados_lado

    campo_min, campo_max = limites_campo_atual()
    # Esquerda: [0]=fundo, [1]=meio, [2]=frente | Direita: [0]=frente, [1]=meio, [2]=fundo
    posicoes_x_esquerda = [campo_min + 45, REDE_X - 285, REDE_X - 200]
    posicoes_x_direita  = [REDE_X + REDE_LARGURA + 104, REDE_X + REDE_LARGURA + 189, campo_max - 140]
    # Salva as posicoes base para reposicionar corretamente apos rotacoes e troca de lado
    posicoes_x_esquerda_base = posicoes_x_esquerda[:]
    posicoes_x_direita_base  = posicoes_x_direita[:]

    cor_esquerda = CORES_DISPONIVEIS[cor_time_esquerda_idx]
    cor_direita = CORES_DISPONIVEIS[cor_time_direita_idx]

    time_esquerda = []
    time_direita = []

    # y inicial: base do sprite encostada no chão (CHAO_Y)
    Y_INICIAL = CHAO_Y - 96  # 96 = FRAME_ALTURA

    # Ordem inicial na quadra: Ponteiro no fundo, Central na frente, Levantador no meio
    _pos_ini_esq = {0: 0, 1: 2, 2: 1}
    _pos_ini_dir = {0: 2, 1: 0, 2: 1}

    for slot in config_slots:
        teclas = None
        if slot["ocupante"] == "Player 1":
            teclas = teclas_j1
        elif slot["ocupante"] == "Player 2":
            teclas = teclas_j2

        papel = slot["papel"]
        tag_papel = ROTULOS_PAPEL[papel]
        if slot["ocupante"] == "Player 1":
            rotulo = f"P1-{tag_papel}"
        elif slot["ocupante"] == "Player 2":
            rotulo = f"P2-{tag_papel}"
        else:
            rotulo = tag_papel

        if slot["time"] == "esquerda":
            p_idx = _pos_ini_esq[slot["posicao"]]
            x = posicoes_x_esquerda[p_idx]
            jogador = Jogador(x, Y_INICIAL, cor_esquerda, teclas, "esquerda", rotulo, papel=papel)
            jogador.velocidade = 8
            jogador.velocidade_deslize = 25
            jogador.forca_pulo = -10.0
            jogador.gravidade = 0.36
            jogador.x_inicial = x
            jogador.y_inicial = Y_INICIAL
            jogador.posicao_idx = p_idx
            time_esquerda.append(jogador)
        else:
            p_idx = _pos_ini_dir[slot["posicao"]]
            x = posicoes_x_direita[p_idx]
            jogador = Jogador(x, Y_INICIAL, cor_direita, teclas, "direita", rotulo, papel=papel)
            jogador.velocidade = 8
            jogador.velocidade_deslize = 25
            jogador.forca_pulo = -10.0
            jogador.gravidade = 0.36
            jogador.x_inicial = x
            jogador.y_inicial = Y_INICIAL
            jogador.posicao_idx = p_idx
            time_direita.append(jogador)

    placar_esquerda = 0
    placar_direita = 0
    sets_esquerda = 0
    sets_direita = 0
    lado_atual = None
    toques_lado_atual = 0
    servidor_idx_esquerda = 0
    servidor_idx_direita = 0
    lado_sacando_atual = None  # nenhum time sacando ainda (inicio de jogo)
    times_trocados_lado = False

    rotacao_formacao_esquerda = 0
    rotacao_formacao_direita  = 0

def iniciar_saque(lado_do_saque):
    """Prepara o próximo saque: reposiciona todos os jogadores nas posições iniciais
    e coloca a bola na mão do sacador atual do time que ganhou o ponto.
    Quando um time GANHA o saque (side-out), avança o índice — o próximo jogador
    da fila passa a sacar, igual à rotação do vôlei de verdade."""
    global bola, servidor, carga_saque, angulo_saque, timer_saque_cpu, estado, tempo_segurando_saque
    global lado_atual, toques_lado_atual, ultimo_toque_lado, jogador_primeiro_toque, juiz_pose
    global servidor_idx_esquerda, servidor_idx_direita, lado_sacando_atual
    global rotacao_formacao_esquerda, rotacao_formacao_direita
    global posicoes_x_esquerda_base, posicoes_x_direita_base

    # Rotacao de quadra dos 3 jogadores: no side-out, os 3 giram pelas posicoes
    # (fundo -> meio -> frente -> fundo), e quem passa pro fundo assume o saque.
    if lado_sacando_atual is not None and lado_sacando_atual != lado_do_saque:
        if lado_do_saque == "esquerda":
            for j in time_esquerda:
                j.posicao_idx = (j.posicao_idx + 1) % len(time_esquerda)
                j.x_inicial = posicoes_x_esquerda_base[j.posicao_idx]
        else:
            for j in time_direita:
                j.posicao_idx = (j.posicao_idx + 1) % len(time_direita)
                j.x_inicial = posicoes_x_direita_base[j.posicao_idx]
    lado_sacando_atual = lado_do_saque

    # Todos os jogadores voltam pra posição inicial e limpam estado
    for jogador in time_esquerda + time_direita:
        jogador.x = jogador.x_inicial
        jogador.y = jogador.y_inicial
        jogador.vel_x = 0
        jogador.vel_y = 0
        jogador.no_chao = True
        jogador.atacando = False
        jogador.bloqueando = False
        jogador.mergulhando = False
        jogador.deslizando = False
        jogador.preparando_pulo = False
        jogador.sacando_anim = False
        jogador._anim_serve_frame = 0
        jogador._anim_serve_tick = 0
        jogador.tempo_recuperacao = 0
        jogador.pode_tocar = False
        jogador.tipo_toque_ativo = None
        jogador.ultimo_tipo_levantamento = None
        jogador.jogada_planejada = None
        jogador.timer_corte = 0

    time = time_esquerda if lado_do_saque == "esquerda" else time_direita
    pos_fundo = 0 if lado_do_saque == "esquerda" else len(time) - 1
    servidor = next((j for j in time if j.posicao_idx == pos_fundo), time[0])

    # Posiciona o sacador atrás da linha de fundo da própria quadra
    campo_min, campo_max = limites_campo_atual()
    MARGEM_FUNDO = 140
    if lado_do_saque == "esquerda":
        servidor.x = campo_min - servidor.largura - MARGEM_FUNDO
    else:
        servidor.x = campo_max + MARGEM_FUNDO
    servidor.y = CHAO_Y - servidor.altura
    servidor.vel_x = 0
    servidor.vel_y = 0
    servidor.no_chao = True

    # Bola começa na mão do sacador
    pos_mao_x, pos_mao_y = posicao_mao_saque(servidor)
    bola = Bola(pos_mao_x, pos_mao_y)
    bola.vel_x = 0
    bola.vel_y = 0
    bola.velocidade_maxima = 24
    bola.escala_vel = 1.12
    atualizar_camera(bola.x, bola.y, instantaneo=True)

    carga_saque = 0.0
    saque_normal_carga = 0.0
    carga_toss_viagem = 0.0
    tempo_segurando_viagem = 0
    saque_viagem_manual = False
    angulo_saque = 0.0
    timer_saque_cpu = 0
    tempo_segurando_saque = 0
    global critico_impact_frames, critico_slowmo_frames, critico_texto_timer
    critico_impact_frames = 0
    critico_slowmo_frames = 0
    critico_texto_timer = 0

    lado_atual = None
    toques_lado_atual = 0
    ultimo_toque_lado = lado_do_saque  # o saque conta como o "toque" inicial, pra fins de falta por bola fora
    jogador_primeiro_toque = None
    juiz_pose = "neutro"

    touch_controls.reset_keys()
    estado = "saque"

def posicao_mao_saque(jogador):
    """Retorna (x, y) da mão do sacador para segurar a bola na altura do tronco."""
    offset_x = 16 if jogador._virado_direita else -16
    return jogador.x + jogador.largura // 2 + offset_x, jogador.y + int(jogador.altura * 0.63)

def executar_saque(carga_override=None):
    """Lança a bola a partir da posição e força atuais do saque.
    Usa um piso de força mínima pra garantir que o saque sempre cruze a rede,
    mesmo se a tecla for solta quase imediatamente."""
    global bola, estado
    direcao_base = 1 if servidor.lado == "esquerda" else -1
    campo_min, campo_max = limites_campo_atual()
    if servidor.lado == "esquerda":
        dist_extra = max(0.0, (campo_min - servidor.largura) - servidor.x)
    else:
        dist_extra = max(0.0, servidor.x - campo_max)
    carga_usada = carga_saque if carga_override is None else carga_override
    carga_efetiva = CARGA_MINIMA_EFETIVA + carga_usada * (1 - CARGA_MINIMA_EFETIVA)
    magnitude_x = 17.5 + carga_efetiva * 4.5 + angulo_saque * 3.5 + min(3.5, dist_extra * 0.009)
    bola.vel_x = direcao_base * magnitude_x
    bola.vel_y = -(12.5 + carga_efetiva * 2.5 + min(4.2, dist_extra * 0.011))
    servidor.vel_x = 0
    servidor._virado_direita = (servidor.lado == "esquerda")
    # Empurra a bola pra cima do sprite do sacador para evitar colisão imediata
    bola.x = servidor.x + servidor.largura // 2 + (14 if servidor.lado == "esquerda" else -14)
    bola.y = servidor.hitbox_y - bola.raio - 5
    # Registra o sacador como último tocador (evita duplo toque imediato)
    bola.ultimo_tocador_id = id(servidor)
    estado = "jogando"

def iniciar_saque_normal_anim():
    """Inicia a animacao de saque normal (8 frames):
    - Inicia no frame 0 e lanca a bola de leve pra cima.
    - Bloqueia controle do jogador ate a batida na queda da bola."""
    global bola, estado, saque_normal_carga
    saque_normal_carga = carga_saque
    servidor.vel_x = 0
    servidor.vel_y = 0
    servidor._virado_direita = (servidor.lado == "esquerda")
    servidor.sacando_anim = True
    servidor._anim_serve_frame = 0
    servidor._anim_serve_tick = 0
    bola.x, bola.y = posicao_mao_saque(servidor)
    bola.vel_x = 0
    bola.vel_y = -6.5
    estado = "saque_normal_anim"

def iniciar_saque_viagem(pular_ja_solta=False, carga_toss=0.0, manual=False):
    """Saque de viagem: lanca a bola para cima ('toss').
    - Toque rapido: altura padrao e pulo automatico no apice.
    - Segurando: quanto maior carga_toss, mais alto vai o toss e o jogador controla o pulo."""
    global bola, estado, saque_viagem_tecla_liberada, saque_viagem_manual
    servidor._virado_direita = (servidor.lado == "esquerda")
    bola.x, bola.y = posicao_mao_saque(servidor)
    # Toss mais baixo com arco horizontal longo ate proximo da linha
    campo_min, campo_max = limites_campo_atual()
    if servidor.lado == "esquerda":
        dist_ate_linha = max(0.0, (campo_min - servidor.largura) - servidor.x)
    else:
        dist_ate_linha = max(0.0, servidor.x - campo_max)
    frames_voo = (46.0 + carga_toss * 16.0) * bola.escala_vel
    vel_frente = max(0.7, min(2.6, (dist_ate_linha + 10.0) / frames_voo))
    bola.vel_x = vel_frente if servidor.lado == "esquerda" else -vel_frente
    bola.vel_y = SAQUE_VIAGEM_TOSS_VEL_Y - carga_toss * 5.5
    # O jogador FICA no chão — ele vai pular no estado "saque_viagem"
    servidor.no_chao = True
    servidor.vel_x = 0
    servidor.vel_y = 0
    servidor._virado_direita = (servidor.lado == "esquerda")
    servidor.atacando = False
    servidor.bloqueando = False
    servidor._pular_pressionado_antes = False
    # Só aceita pulo manual depois que a tecla de pulo estiver solta ao menos uma vez.
    saque_viagem_tecla_liberada = pular_ja_solta
    saque_viagem_manual = manual
    estado = "saque_viagem"

_cache_fundos = {}
_cache_fundos_menu = {}

def obter_fundo(nome_quadra, completo=False):
    cache = _cache_fundos_menu if completo else _cache_fundos
    tamanho = (LARGURA, ALTURA) if completo else (MUNDO_LARGURA, MUNDO_ALTURA)
    if nome_quadra not in cache:
        img = pygame.image.load(_asset(f"assets/fundo_{nome_quadra}.png")).convert()
        if img.get_size() != tamanho:
            img = pygame.transform.scale(img, tamanho)
        cache[nome_quadra] = img
    return cache[nome_quadra]

def desenhar_quadra(cam_x=None, cam_y=None):
    if cam_x is None and cam_y is None:
        fundo = obter_fundo(QUADRAS_DISPONIVEIS[quadra_idx], completo=True)
        tela.blit(fundo, (0, 0))
    else:
        fundo = obter_fundo(QUADRAS_DISPONIVEIS[quadra_idx], completo=False)
        if cam_x is None:
            cam_x = CAMERA_X_MAX // 2
        if cam_y is None:
            cam_y = CAMERA_Y_MAX
        tela.blit(fundo, (-int(cam_x), -int(cam_y)))

def texto_centralizado(texto, fonte, cor, y):
    render = fonte.render(texto, True, cor)
    tela.blit(render, (LARGURA // 2 - render.get_width() // 2, y))

def texto_com_fundo(texto, fonte, y, cor_texto=BRANCO, padding_x=10, padding_y=5):
    """Texto centralizado com uma faixa escura semi-transparente atrás, pra ficar
    legível em qualquer cenário de fundo (claro ou escuro)."""
    render = fonte.render(texto, True, cor_texto)
    largura_fundo = render.get_width() + padding_x * 2
    altura_fundo = render.get_height() + padding_y * 2
    x_fundo = LARGURA // 2 - largura_fundo // 2

    fundo = pygame.Surface((largura_fundo, altura_fundo))
    fundo.set_alpha(140)
    fundo.fill((0, 0, 0))
    tela.blit(fundo, (x_fundo, y - padding_y))
    tela.blit(render, (LARGURA // 2 - render.get_width() // 2, y))

def atualizar_time_cpu(cpus, bola, largura_tela, altura_chao, numero_toque_estimado=None, todos_time=None):
    if len(cpus) == 0:
        return

    meio = largura_tela // 2
    lado = cpus[0].lado
    time_completo = todos_time if todos_time else cpus
    campo_min, campo_max = limites_campo_atual()
    dir_rede = 1 if lado == "esquerda" else -1

    ponteiro   = next((j for j in time_completo if j.papel == "ponteiro"), time_completo[0])
    central    = next((j for j in time_completo if j.papel == "central"), time_completo[min(1, len(time_completo) - 1)])
    levantador = next((j for j in time_completo if j.papel == "levantador"), time_completo[-1])

    # Suprime toque estimado se bola esta voando rapido para fora do lado apenas no toque 1
    bola_indo_embora = (
        numero_toque_estimado == 1 and (
            (lado == "esquerda" and bola.vel_x > 6) or
            (lado == "direita"  and bola.vel_x < -6)
        )
    )
    if bola_indo_embora:
        numero_toque_estimado = None

    bola_no_meu_lado = (lado == "esquerda" and bola.x < meio) or (lado == "direita" and bola.x > meio)

    # --- Escolhe quem e o ativo baseado no toque e no papel ---
    if numero_toque_estimado is None or numero_toque_estimado == 1:
        # 1o toque: Levantador nao recebe; entre Ponteiro e Central, vai quem esta mais perto do pouso
        if bola_no_meu_lado:
            pouso_x = _prever_pouso_x(bola, altura_chao)
            receptores = [j for j in (ponteiro, central) if j in time_completo]
            ativo = min(receptores, key=lambda j: abs((j.x + j.largura / 2) - pouso_x)) if receptores else ponteiro
        else:
            ativo = None  # bola no lado adversario: todos vao para suas posicoes atuais da rotacao
    elif numero_toque_estimado == 2:
        # 2o toque: Levantador faz o levantamento (a menos que ele proprio tenha dado o 1o toque)
        if jogador_primeiro_toque is levantador:
            outros = [j for j in (central, ponteiro) if j in time_completo]
            ativo = outros[0] if outros else levantador
        else:
            ativo = levantador
            # Planeja a jogada antecipadamente para o Central saber se deve pular antes do toque
            if levantador.teclas is None and levantador.jogada_planejada is None:
                r = random.random()
                if r < 0.15:
                    levantador.jogada_planejada = "segunda"
                elif r < 0.60:
                    levantador.jogada_planejada = "central"
                else:
                    levantador.jogada_planejada = "ponteiro"
    else:
        # 3o toque: ataque conforme levantamento (rapida na rede -> Central; alta -> Ponteiro)
        if levantador.ultimo_tipo_levantamento == "central":
            ativo = central
        elif levantador.ultimo_tipo_levantamento == "ponteiro":
            ativo = ponteiro
        else:
            pouso_x = _prever_pouso_x(bola, altura_chao)
            ativo = central if abs(meio - pouso_x) < 175 else ponteiro
        # Evita duplo toque se quem escolheu acabou de tocar a bola
        if id(ativo) == bola.ultimo_tocador_id:
            ativo = ponteiro if ativo is central else central

    # Atualiza cada CPU do time
    for j in cpus:
        if j is ativo:
            forcado = levantador.jogada_planejada if (j is levantador and numero_toque_estimado == 2) else None
            j.atualizar_ia(bola, largura_tela, altura_chao, e_o_ativo=True,
                           dificuldade=dificuldade_ia_atual, numero_toque_estimado=numero_toque_estimado,
                           tipo_levantamento_forcado=forcado)
        else:
            if numero_toque_estimado is None:
                x_cob = j.x_inicial + j.largura // 2
            elif j is levantador:
                # Levantador espera na zona de levantamento (~200px da rede)
                x_cob = meio - 200 * dir_rede
            elif j is central:
                # No 2o toque o central encosta perto da rede; se a jogada planejada for bola rapida
                # e o levantador estiver quase levantando, o Central ja salta antecipadamente!
                dist_c = 100 if numero_toque_estimado == 2 else 110
                x_cob = meio - dist_c * dir_rede
                if (numero_toque_estimado == 2 and bola_no_meu_lado and
                        levantador.jogada_planejada == "central" and j.no_chao):
                    centro_c = j.x + j.largura // 2
                    centro_l = levantador.hitbox_x + levantador.hitbox_largura // 2
                    perto_pos_rede = abs(centro_c - x_cob) < 55
                    lev_quase_tocando = (
                        abs(bola.x - centro_l) < 150 and
                        bola.y > altura_chao - 300 and
                        bola.vel_y > -4.0
                    )
                    if perto_pos_rede and lev_quase_tocando:
                        j.vel_y = j.forca_pulo
                        j.no_chao = False
                        j.atacando = True
                        j.bloqueando = False
                        j._ativar_toque("ataque", frames=50)
            else:
                # Ponteiro no 2o toque se prepara perto da linha dos 3 (~245px da rede)
                if numero_toque_estimado == 2:
                    x_cob = meio - 245 * dir_rede
                else:
                    x_cob = (campo_min + 95) if lado == "esquerda" else (campo_max - 95)
            j.atualizar_ia(bola, largura_tela, altura_chao, e_o_ativo=False, x_cobertura=x_cob)

novo_jogo()
estado = "titulo"
jogador_primeiro_toque = None
tempo_segurando_saque = 0
carga_toss_viagem = 0.0
tempo_segurando_viagem = 0
saque_viagem_manual = False
saque_viagem_tecla_liberada = False
saque_em_andamento = False   # True somente durante o frame do saque de viagem
menu_opcao = 0        # 0 = Partida Rapida, 1 = Torneio
menu_frame = 0        # contador de frames para animacoes de menu
# servidor_idx e lado_sacando_atual já foram inicializados dentro de novo_jogo()
ultimo_ponto_foi_duplo_toque = False
ultimo_ponto_foi_fora = False
timer_pausa_ponto = 0
ultimo_clique_menu_ms = 0
COOLDOWN_CLIQUE_MENU_MS = 180
COOLDOWN_TROCA_TELA_MS = 320
critico_impact_frames = 0
critico_slowmo_frames = 0
critico_texto_timer = 0
critico_texto_x = 0.0
critico_texto_y = 0.0

def desenhar_efeito_critico():
    global critico_texto_timer, critico_texto_y
    if critico_texto_timer > 0:
        critico_texto_timer -= 1
        critico_texto_y -= 0.7
        sx = int(critico_texto_x - camera_x)
        sy = int(critico_texto_y - camera_y)
        sombra = fonte_pequena.render("CRÍTICO!", True, (20, 10, 0))
        texto = fonte_pequena.render("CRÍTICO!", True, (255, 220, 50))
        tela.blit(sombra, (sx - texto.get_width() // 2 + 2, sy + 2))
        tela.blit(texto, (sx - texto.get_width() // 2, sy))
proximo_saque_lado = "esquerda"

BTN_VOLTAR_RECT  = pygame.Rect(22, 22, 125, 40)
BTN_AVANCAR_RECT = pygame.Rect(LARGURA - 195, ALTURA - 56, 175, 42)
BTN_PAUSA_CANTO_RECT = pygame.Rect(5, 6, 195, 30)
BTN_PAUSA_CONTINUAR_RECT = pygame.Rect(LARGURA // 2 - 140, 300, 280, 48)
BTN_PAUSA_MENU_RECT      = pygame.Rect(LARGURA // 2 - 140, 362, 280, 48)

def desenhar_botao_menu(rect, texto, hover=False, cor_base=(20, 35, 70, 195), cor_hover=(45, 115, 230, 225), cor_borda=(80, 180, 255)):
    """Desenha um botao clicavel com destaque de hover."""
    surf = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
    surf.fill(cor_hover if hover else cor_base)
    tela.blit(surf, rect.topleft)
    borda = (140, 215, 255) if hover else cor_borda
    pygame.draw.rect(tela, borda, rect, 2, border_radius=6)
    t = fonte_pequena.render(texto, True, (255, 255, 255))
    tela.blit(t, (rect.x + (rect.w - t.get_width()) // 2, rect.y + (rect.h - t.get_height()) // 2))

def menu_card_rect(i):
    return pygame.Rect(LARGURA // 2 - 230, 165 + i * 105, 460, 86)

def desenhar_lista_cards(opcoes, descricoes, selecionado_idx):
    for i, (label, desc) in enumerate(zip(opcoes, descricoes)):
        selecionado = (i == selecionado_idx)
        r = menu_card_rect(i)
        card = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
        card.fill((40, 100, 220, 180) if selecionado else (20, 30, 60, 150))
        tela.blit(card, r.topleft)
        borda_cor = (80, 180, 255) if selecionado else (60, 80, 120)
        pygame.draw.rect(tela, borda_cor, r, 2, border_radius=4)
        if selecionado:
            seta = fonte_media.render(">", True, (255, 220, 60))
            tela.blit(seta, (r.x + 18, r.y + 24))
        cor_label = (255, 255, 255) if selecionado else (160, 180, 210)
        label_surf = fonte_media.render(label, True, cor_label)
        tela.blit(label_surf, (LARGURA // 2 - label_surf.get_width() // 2, r.y + 14))
        cor_desc = (180, 210, 255) if selecionado else (100, 120, 160)
        desc_surf = fonte_pequena.render(desc, True, cor_desc)
        tela.blit(desc_surf, (LARGURA // 2 - desc_surf.get_width() // 2, r.y + 52))

def novo_treino():
    global time_esquerda, time_direita, placar_esquerda, placar_direita
    global sets_esquerda, sets_direita, lado_atual, toques_lado_atual
    global lado_sacando_atual, times_trocados_lado
    global posicoes_x_esquerda_base, posicoes_x_direita_base

    campo_min, campo_max = limites_campo_atual()
    posicoes_x_esquerda_base = [campo_min + 45, REDE_X - 285, REDE_X - 200]
    posicoes_x_direita_base  = [REDE_X + REDE_LARGURA + 104, REDE_X + REDE_LARGURA + 189, campo_max - 140]

    cor_esquerda = CORES_DISPONIVEIS[cor_time_esquerda_idx]
    Y_INICIAL = CHAO_Y - 96
    jogador = Jogador(REDE_X - 240, Y_INICIAL, cor_esquerda, teclas_j1, "esquerda", "P1", papel="ponteiro")
    jogador.velocidade = 8
    jogador.velocidade_deslize = 25
    jogador.forca_pulo = -10.0
    jogador.gravidade = 0.36
    jogador.x_inicial = jogador.x
    jogador.y_inicial = Y_INICIAL
    jogador.posicao_idx = 0

    time_esquerda = [jogador]
    time_direita = []
    placar_esquerda = 0
    placar_direita = 0
    sets_esquerda = 0
    sets_direita = 0
    lado_atual = None
    toques_lado_atual = 0
    lado_sacando_atual = None
    times_trocados_lado = False
    iniciar_rodada_treino(reposicionar_jogador=True)

def iniciar_rodada_treino(reposicionar_jogador=False):
    global bola, servidor, estado, treino_feedback, treino_defendeu
    global lado_atual, toques_lado_atual, ultimo_toque_lado, jogador_primeiro_toque
    j = time_esquerda[0]
    campo_min, _ = limites_campo_atual()
    j.vel_x = 0
    j.vel_y = 0
    j.no_chao = True
    j.atacando = False
    j.bloqueando = False
    j.mergulhando = False
    j.deslizando = False
    j.tempo_recuperacao = 0
    j.pode_tocar = False
    j.tipo_toque_ativo = None
    j.timer_corte = 0
    treino_feedback = ""
    treino_defendeu = False
    lado_atual = "esquerda"
    toques_lado_atual = 0
    ultimo_toque_lado = "esquerda"
    jogador_primeiro_toque = None

    if treino_tipo == "saque":
        j.x_inicial = campo_min + 45
        iniciar_saque("esquerda")
        return

    if treino_tipo == "ataque":
        if reposicionar_jogador:
            j.x = REDE_X - 240
            j.y = j.y_inicial
        bola = Bola(REDE_X - 105, CHAO_Y - 100)
        bola.vel_x = 0
        bola.vel_y = -15.0
    else:  # defesa
        if reposicionar_jogador:
            j.x = (campo_min + REDE_X) // 2 - j.largura // 2
            j.y = j.y_inicial
        alvos = [
            REDE_X - 135,                      # perto da rede
            (campo_min + REDE_X) // 2,         # meio da quadra
            campo_min + 75,                    # final da quadra
        ]
        alvo_x = random.choice(alvos)
        x0 = REDE_X + REDE_LARGURA + 280
        y0 = CHAO_Y - 175
        bola = Bola(x0, y0)
        bola.vel_y = -11.5
        bola.vel_x = (alvo_x - x0) / 50.3
        lado_atual = "direita"
        ultimo_toque_lado = "direita"

    bola.velocidade_maxima = 24
    bola.escala_vel = 1.12
    atualizar_camera(bola.x, bola.y, instantaneo=True)
    touch_controls.reset_keys()
    estado = "jogando"

def confirmar_menu_principal():
    global slot_selecionado, modo_torneio, modo_treino, dificuldade_ia_atual, torneio_rodada, treino_opcao, estado
    som_confirmar_menu.play()
    slot_selecionado = 0
    if menu_opcao == 0:    # Partida Rapida
        modo_torneio = False
        modo_treino = False
        dificuldade_ia_atual = DIFICULDADE_IA_PADRAO
        estado = "config_jogadores"
    elif menu_opcao == 1:  # Torneio
        modo_torneio = True
        modo_treino = False
        torneio_rodada = 0
        sortear_torneio()
        preparar_rodada_torneio()
        estado = "config_jogadores"
    else:                  # Treino
        modo_torneio = False
        modo_treino = True
        treino_opcao = 0
        estado = "menu_treino"

def confirmar_menu_treino():
    global treino_tipo, slot_selecionado, estado
    som_confirmar_menu.play()
    treino_tipo = TREINO_OPCOES[treino_opcao][0]
    slot_selecionado = 0
    estado = "config_cores"

ENTRADA_ESPERA_FRAMES = 120  # 2 segundos a 60 FPS
ENTRADA_VELOCIDADE    = 4.5
entrada_atores = []
entrada_timer_espera = 0

def iniciar_entrada():
    """Inicia a cena de entrada dos times andando de fora para dentro da quadra."""
    global estado, entrada_atores, entrada_timer_espera
    escala_x = LARGURA / MUNDO_LARGURA
    escala_y = ALTURA / MUNDO_ALTURA
    sprite_w = int(96 * escala_y)
    chao_ent = int(CHAO_Y * escala_y)
    y_ent = chao_ent - sprite_w

    entrada_atores = []
    # Entra primeiro quem vai mais longe na quadra, em fila organizada
    esq_ord = sorted(time_esquerda, key=lambda j: j.x_inicial, reverse=True)
    for idx, j in enumerate(esq_ord):
        alvo_x = (j.x_inicial + j.largura / 2) * escala_x - sprite_w / 2
        x_ini = -sprite_w - idx * 75
        entrada_atores.append({
            "jogador": j, "x": float(x_ini), "y": y_ent,
            "alvo_x": float(alvo_x), "tam": sprite_w, "dir": True,
        })

    dir_ord = sorted(time_direita, key=lambda j: j.x_inicial)
    for idx, j in enumerate(dir_ord):
        alvo_x = (j.x_inicial + j.largura / 2) * escala_x - sprite_w / 2
        x_ini = LARGURA + idx * 75
        entrada_atores.append({
            "jogador": j, "x": float(x_ini), "y": y_ent,
            "alvo_x": float(alvo_x), "tam": sprite_w, "dir": False,
        })

    entrada_timer_espera = ENTRADA_ESPERA_FRAMES
    estado = "entrada"

def confirmar_config_quadra():
    global estado
    som_confirmar_menu.play()
    if modo_treino:
        novo_treino()
    elif modo_torneio:
        estado = "torneio_apresentacao"
    else:
        novo_jogo()
        iniciar_entrada()

def avancar_fim_set():
    global placar_esquerda, placar_direita, sets_esquerda, sets_direita
    global time_esquerda, time_direita, lado_sacando_atual, times_trocados_lado
    som_confirmar_menu.play()

    # Quem perdeu o set anterior (antes da troca) saca primeiro no novo set
    perdedor_estava_esquerda = placar_esquerda < placar_direita

    # Troca os lados dos dois times na quadra e no placar de sets
    time_esquerda, time_direita = time_direita, time_esquerda
    sets_esquerda, sets_direita = sets_direita, sets_esquerda
    times_trocados_lado = not times_trocados_lado

    for j in time_esquerda:
        j.lado = "esquerda"
        j._virado_direita = True
        j.posicao_idx = 2 - j.posicao_idx
        j.x_inicial = posicoes_x_esquerda_base[j.posicao_idx]
    for j in time_direita:
        j.lado = "direita"
        j._virado_direita = False
        j.posicao_idx = 2 - j.posicao_idx
        j.x_inicial = posicoes_x_direita_base[j.posicao_idx]

    placar_esquerda = 0
    placar_direita = 0
    lado_sacando_atual = None
    lado_saque = "direita" if perdedor_estava_esquerda else "esquerda"
    iniciar_saque(lado_saque)

def avancar_fim_jogo():
    global torneio_rodada, estado
    som_confirmar_menu.play()
    if modo_torneio:
        sets_jogador = sets_direita if times_trocados_lado else sets_esquerda
        sets_adv     = sets_esquerda if times_trocados_lado else sets_direita
        if sets_jogador > sets_adv:
            torneio_rodada += 1
            if torneio_rodada >= len(roster_torneio_atual):
                estado = "torneio_campeao"
            else:
                preparar_rodada_torneio()
                estado = "torneio_apresentacao"
        else:
            estado = "torneio_eliminado"
    else:
        estado = "titulo"

rodando = True
def _humano_ativo():
    for _j in time_esquerda + time_direita:
        if _j.teclas is not None:
            return _j
    return None

while rodando:
    mouse_pos = _escalar_pos_mouse(pygame.mouse.get_pos())
    touch_controls.update()
    _hum = _humano_ativo()
    _em_partida_ativa = estado in ("jogando", "saque", "saque_normal_anim", "saque_viagem", "treino_espera")
    for evento in pygame.event.get():
        if evento.type == pygame.QUIT:
            rodando = False

        if evento.type == pygame.FINGERDOWN:
            fx, fy = _escalar_pos_dedo(evento)
            if _em_partida_ativa:
                if BTN_PAUSA_CANTO_RECT.collidepoint(fx, fy):
                    estado_antes_pausa = estado
                    estado = "pausado"
                    continue
                if _hum is not None:
                    touch_controls.handle_fingerdown(fx, fy, evento.finger_id)
                continue
            else:
                pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (int(fx * REAL_W / LARGURA), int(fy * REAL_H / ALTURA)), "button": 1}))
                continue

        if evento.type == pygame.FINGERMOTION:
            if _em_partida_ativa:
                fx, fy = _escalar_pos_dedo(evento)
                touch_controls.handle_fingermotion(fx, fy, evento.finger_id)
            continue

        if evento.type == pygame.FINGERUP:
            if _em_partida_ativa:
                touch_controls.handle_fingerup(evento.finger_id)
            continue

        if evento.type == pygame.MOUSEMOTION:
            mx, my = _escalar_pos_mouse(evento.pos)
            if estado == "menu_principal":
                for i in range(3):
                    if menu_card_rect(i).collidepoint(mx, my):
                        if menu_opcao != i:
                            menu_opcao = i
                            som_bipe_menu.play()
            elif estado == "menu_treino":
                for i in range(len(TREINO_OPCOES)):
                    if menu_card_rect(i).collidepoint(mx, my):
                        if treino_opcao != i:
                            treino_opcao = i
                            som_bipe_menu.play()
            elif estado == "config_jogadores":
                for pos in range(len(slots_navegaveis())):
                    if slot_card_rect(pos).collidepoint(mx, my):
                        if slot_selecionado != pos:
                            slot_selecionado = pos
                            som_bipe_menu.play()
            elif estado == "config_cores" and not modo_torneio and not modo_treino:
                if pygame.Rect(LARGURA // 2 - 310, 120, 240, 240).collidepoint(mx, my):
                    if slot_selecionado != 0:
                        slot_selecionado = 0
                        som_bipe_menu.play()
                elif pygame.Rect(LARGURA // 2 + 70, 120, 240, 240).collidepoint(mx, my):
                    if slot_selecionado != 1:
                        slot_selecionado = 1
                        som_bipe_menu.play()

        if evento.type == pygame.MOUSEBUTTONDOWN and evento.button == 1:
            agora_ms = pygame.time.get_ticks()
            if agora_ms - ultimo_clique_menu_ms < COOLDOWN_CLIQUE_MENU_MS:
                continue
            estado_antes_clique = estado
            ultimo_clique_menu_ms = agora_ms
            mx, my = _escalar_pos_mouse(evento.pos)
            if estado == "titulo":
                som_confirmar_menu.play()
                menu_opcao = 0
                estado = "menu_principal"

            elif estado == "menu_principal":
                if BTN_VOLTAR_RECT.collidepoint(mx, my):
                    estado = "titulo"
                else:
                    for i in range(3):
                        if menu_card_rect(i).collidepoint(mx, my):
                            menu_opcao = i
                            confirmar_menu_principal()
                            break

            elif estado == "menu_treino":
                if BTN_VOLTAR_RECT.collidepoint(mx, my):
                    modo_treino = False
                    estado = "menu_principal"
                else:
                    for i in range(len(TREINO_OPCOES)):
                        if menu_card_rect(i).collidepoint(mx, my):
                            treino_opcao = i
                            confirmar_menu_treino()
                            break

            elif estado == "config_jogadores":
                if BTN_VOLTAR_RECT.collidepoint(mx, my):
                    estado = "menu_principal"
                elif BTN_AVANCAR_RECT.collidepoint(mx, my):
                    som_confirmar_menu.play()
                    slot_selecionado = 0
                    estado = "config_cores"
                else:
                    navegaveis = slots_navegaveis()
                    for pos, indice_slot in enumerate(navegaveis):
                        r = slot_card_rect(pos)
                        if r.collidepoint(mx, my):
                            slot_selecionado = pos
                            direcao = -1 if mx < r.x + 80 else 1
                            ciclar_ocupante(indice_slot, direcao)
                            som_bipe_menu.play()
                            break

            elif estado == "config_cores":
                if BTN_VOLTAR_RECT.collidepoint(mx, my):
                    slot_selecionado = 0
                    estado = "menu_treino" if modo_treino else "config_jogadores"
                elif BTN_AVANCAR_RECT.collidepoint(mx, my):
                    som_confirmar_menu.play()
                    if modo_torneio:
                        corrigir_conflitos_torneio()
                    estado = "config_quadra"
                else:
                    if modo_treino:
                        areas = [(LARGURA // 2, "esquerda", False)]
                    else:
                        areas = [(LARGURA // 2 - 200, "esquerda", False)]
                        if not modo_torneio:
                            areas.append((LARGURA // 2 + 200, "direita", False))
                    for idx_area, (cx, lado_cor, _) in enumerate(areas):
                        r_area = pygame.Rect(cx - 120, 120, 240, 240)
                        if r_area.collidepoint(mx, my):
                            slot_selecionado = idx_area
                            direcao = -1 if mx < cx else 1
                            ciclar_cor(lado_cor, direcao)
                            som_bipe_menu.play()
                            break

            elif estado == "config_quadra":
                if BTN_VOLTAR_RECT.collidepoint(mx, my):
                    estado = "config_cores"
                elif BTN_AVANCAR_RECT.collidepoint(mx, my):
                    confirmar_config_quadra()
                elif my >= ALTURA - 78:
                    direcao = -1 if mx < LARGURA // 2 else 1
                    ciclar_quadra(direcao)
                    som_bipe_menu.play()

            elif estado == "torneio_apresentacao":
                som_confirmar_menu.play()
                novo_jogo()
                iniciar_entrada()

            elif estado == "entrada":
                iniciar_saque("esquerda")

            elif estado in ("jogando", "saque", "saque_viagem", "treino_espera"):
                if BTN_PAUSA_CANTO_RECT.collidepoint(mx, my):
                    estado_antes_pausa = estado
                    estado = "pausado"

            elif estado == "pausado":
                if BTN_PAUSA_CONTINUAR_RECT.collidepoint(mx, my):
                    estado = estado_antes_pausa
                elif BTN_PAUSA_MENU_RECT.collidepoint(mx, my):
                    modo_torneio = False
                    modo_treino = False
                    estado = "titulo"

            elif estado == "fim_set":
                avancar_fim_set()

            elif estado == "fim_jogo":
                avancar_fim_jogo()

            elif estado in ("torneio_campeao", "torneio_eliminado"):
                som_confirmar_menu.play()
                modo_torneio = False
                dificuldade_ia_atual = DIFICULDADE_IA_PADRAO
                estado = "titulo"

            if estado != estado_antes_clique:
                ultimo_clique_menu_ms = agora_ms + (COOLDOWN_TROCA_TELA_MS - COOLDOWN_CLIQUE_MENU_MS)

        if evento.type == pygame.KEYDOWN:
            if estado == "titulo":
                if evento.key in (pygame.K_SPACE, pygame.K_RETURN):
                    som_confirmar_menu.play()
                    menu_opcao = 0
                    estado = "menu_principal"

            elif estado == "menu_principal":
                if evento.key in (pygame.K_UP, pygame.K_w):
                    menu_opcao = (menu_opcao - 1) % 3
                    som_bipe_menu.play()
                elif evento.key in (pygame.K_DOWN, pygame.K_s):
                    menu_opcao = (menu_opcao + 1) % 3
                    som_bipe_menu.play()
                elif evento.key == pygame.K_ESCAPE:
                    estado = "titulo"
                elif evento.key in (pygame.K_SPACE, pygame.K_RETURN):
                    confirmar_menu_principal()

            elif estado == "menu_treino":
                if evento.key in (pygame.K_UP, pygame.K_w):
                    treino_opcao = (treino_opcao - 1) % len(TREINO_OPCOES)
                    som_bipe_menu.play()
                elif evento.key in (pygame.K_DOWN, pygame.K_s):
                    treino_opcao = (treino_opcao + 1) % len(TREINO_OPCOES)
                    som_bipe_menu.play()
                elif evento.key == pygame.K_ESCAPE:
                    modo_treino = False
                    estado = "menu_principal"
                elif evento.key in (pygame.K_SPACE, pygame.K_RETURN):
                    confirmar_menu_treino()

            elif estado == "config_jogadores":
                navegaveis = slots_navegaveis()
                if evento.key in (pygame.K_UP, pygame.K_w):
                    slot_selecionado = (slot_selecionado - 1) % len(navegaveis)
                    som_bipe_menu.play()
                elif evento.key in (pygame.K_DOWN, pygame.K_s):
                    slot_selecionado = (slot_selecionado + 1) % len(navegaveis)
                    som_bipe_menu.play()
                elif evento.key == pygame.K_LEFT:
                    ciclar_ocupante(navegaveis[slot_selecionado], -1)
                    som_bipe_menu.play()
                elif evento.key == pygame.K_RIGHT:
                    ciclar_ocupante(navegaveis[slot_selecionado], 1)
                    som_bipe_menu.play()
                elif evento.key == pygame.K_ESCAPE:
                    estado = "menu_principal"
                elif evento.key in (pygame.K_SPACE, pygame.K_RETURN):
                    som_confirmar_menu.play()
                    slot_selecionado = 0
                    estado = "config_cores"

            elif estado == "config_cores":
                if modo_torneio or modo_treino:
                    # No torneio e no treino só escolhe a cor do próprio time
                    if evento.key in (pygame.K_LEFT, pygame.K_a):
                        ciclar_cor("esquerda", -1)
                        som_bipe_menu.play()
                    elif evento.key in (pygame.K_RIGHT, pygame.K_d):
                        ciclar_cor("esquerda", 1)
                        som_bipe_menu.play()
                    elif evento.key == pygame.K_ESCAPE:
                        estado = "menu_treino" if modo_treino else "config_jogadores"
                    elif evento.key in (pygame.K_SPACE, pygame.K_RETURN):
                        som_confirmar_menu.play()
                        if modo_torneio:
                            corrigir_conflitos_torneio()
                        estado = "config_quadra"
                else:
                    if evento.key in (pygame.K_LEFT, pygame.K_a):
                        slot_selecionado = 0  # seleciona time esquerda
                        som_bipe_menu.play()
                    elif evento.key in (pygame.K_RIGHT, pygame.K_d):
                        slot_selecionado = 1  # seleciona time direita
                        som_bipe_menu.play()
                    elif evento.key in (pygame.K_UP, pygame.K_w):
                        ciclar_cor("esquerda" if slot_selecionado == 0 else "direita", -1)
                        som_bipe_menu.play()
                    elif evento.key in (pygame.K_DOWN, pygame.K_s):
                        ciclar_cor("esquerda" if slot_selecionado == 0 else "direita", 1)
                        som_bipe_menu.play()
                    elif evento.key == pygame.K_ESCAPE:
                        slot_selecionado = 0
                        estado = "config_jogadores"
                    elif evento.key in (pygame.K_SPACE, pygame.K_RETURN):
                        som_confirmar_menu.play()
                        estado = "config_quadra"

            elif estado == "config_quadra":
                if evento.key == pygame.K_LEFT:
                    ciclar_quadra(-1)
                    som_bipe_menu.play()
                elif evento.key == pygame.K_RIGHT:
                    ciclar_quadra(1)
                    som_bipe_menu.play()
                elif evento.key == pygame.K_ESCAPE:
                    estado = "config_cores"
                elif evento.key in (pygame.K_SPACE, pygame.K_RETURN):
                    confirmar_config_quadra()

            elif estado == "torneio_apresentacao":
                if evento.key in (pygame.K_SPACE, pygame.K_RETURN):
                    som_confirmar_menu.play()
                    novo_jogo()
                    iniciar_entrada()

            elif estado == "entrada":
                if evento.key in (pygame.K_SPACE, pygame.K_RETURN):
                    iniciar_saque("esquerda")

            elif estado in ("jogando", "saque", "saque_viagem", "treino_espera"):
                if evento.key in (pygame.K_ESCAPE, pygame.K_p):
                    estado_antes_pausa = estado
                    estado = "pausado"

            elif estado == "pausado":
                if evento.key in (pygame.K_ESCAPE, pygame.K_p):
                    estado = estado_antes_pausa
                elif evento.key == pygame.K_m:
                    modo_torneio = False
                    modo_treino = False
                    estado = "titulo"

            elif estado == "fim_set":
                if evento.key == pygame.K_SPACE:
                    avancar_fim_set()

            elif estado == "fim_jogo":
                if evento.key == pygame.K_SPACE:
                    avancar_fim_jogo()

            elif estado in ("torneio_campeao", "torneio_eliminado"):
                if evento.key == pygame.K_SPACE:
                    som_confirmar_menu.play()
                    modo_torneio = False
                    dificuldade_ia_atual = DIFICULDADE_IA_PADRAO
                    estado = "titulo"

    # ============ ESTADO: TÍTULO ============
    menu_frame += 1

    if estado == "titulo":
        desenhar_quadra()

        # Gradiente escuro sobre a quadra
        overlay = pygame.Surface((LARGURA, ALTURA))
        overlay.set_alpha(170)
        overlay.fill((0, 0, 20))
        tela.blit(overlay, (0, 0))

        # Sombra do titulo
        sombra = fonte_titulo.render("VOLLEYBOUND", True, (20, 80, 160))
        tela.blit(sombra, (LARGURA // 2 - sombra.get_width() // 2 + 4, ALTURA // 2 - 110 + 4))
        # Titulo principal
        titulo_surf = fonte_titulo.render("VOLLEYBOUND", True, (255, 255, 255))
        tela.blit(titulo_surf, (LARGURA // 2 - titulo_surf.get_width() // 2, ALTURA // 2 - 110))

        # Linha decorativa
        larg_linha = 320
        pygame.draw.line(tela, (80, 160, 255),
                         (LARGURA // 2 - larg_linha // 2, ALTURA // 2 - 20),
                         (LARGURA // 2 + larg_linha // 2, ALTURA // 2 - 20), 2)

        # Texto piscante "Pressione ESPACO ou Clique"
        if (menu_frame // 30) % 2 == 0:
            press_surf = fonte_media.render("Pressione ESPACO ou Clique", True, (200, 230, 255))
            tela.blit(press_surf, (LARGURA // 2 - press_surf.get_width() // 2, ALTURA // 2 + 20))

    # ============ ESTADO: MENU PRINCIPAL ============
    elif estado == "menu_principal":
        desenhar_quadra()

        overlay = pygame.Surface((LARGURA, ALTURA))
        overlay.set_alpha(165)
        overlay.fill((0, 0, 20))
        tela.blit(overlay, (0, 0))

        # Titulo menor no topo
        t = fonte_grande.render("VOLLEYBOUND", True, (255, 255, 255))
        tela.blit(t, (LARGURA // 2 - t.get_width() // 2, 60))
        pygame.draw.line(tela, (80, 160, 255),
                         (LARGURA // 2 - 200, 130), (LARGURA // 2 + 200, 130), 2)

        opcoes = ["  Partida Rapida  ", "     Torneio     ", "     Treino      "]
        descricoes = [
            "Jogo livre contra amigos ou bots",
            "Campeonato com multiplas rodadas",
            "Pratique saque, ataque e defesa",
        ]
        desenhar_lista_cards(opcoes, descricoes, menu_opcao)

        desenhar_botao_menu(BTN_VOLTAR_RECT, "< Voltar", BTN_VOLTAR_RECT.collidepoint(mouse_pos))
        texto_centralizado("Mouse ou Cima/Baixo: navegar   Clique/ESPACO: confirmar",
                           fonte_pequena, (100, 130, 170), ALTURA - 40)

    # ============ ESTADO: MENU TREINO ============
    elif estado == "menu_treino":
        desenhar_quadra()

        overlay = pygame.Surface((LARGURA, ALTURA))
        overlay.set_alpha(165)
        overlay.fill((0, 0, 20))
        tela.blit(overlay, (0, 0))

        t = fonte_grande.render("MODO TREINO", True, (255, 255, 255))
        tela.blit(t, (LARGURA // 2 - t.get_width() // 2, 60))
        pygame.draw.line(tela, (80, 160, 255),
                         (LARGURA // 2 - 200, 130), (LARGURA // 2 + 200, 130), 2)

        opcoes = [item[1] for item in TREINO_OPCOES]
        descricoes = [item[2] for item in TREINO_OPCOES]
        desenhar_lista_cards(opcoes, descricoes, treino_opcao)

        desenhar_botao_menu(BTN_VOLTAR_RECT, "< Voltar", BTN_VOLTAR_RECT.collidepoint(mouse_pos))
        texto_centralizado("Escolha o fundamento que quer treinar   ESC: voltar",
                           fonte_pequena, (100, 130, 170), ALTURA - 40)

    # ============ ESTADO: CONFIG JOGADORES ============
    elif estado == "config_jogadores":
        desenhar_quadra()

        overlay = pygame.Surface((LARGURA, ALTURA))
        overlay.set_alpha(165)
        overlay.fill((0, 0, 20))
        tela.blit(overlay, (0, 0))

        if modo_torneio:
            titulo_txt = f"TORNEIO  -  RODADA {torneio_rodada + 1} DE {len(roster_torneio_atual)}"
            t_title = fonte_grande.render(titulo_txt, True, (255, 255, 255))
            tela.blit(t_title, (LARGURA // 2 - t_title.get_width() // 2, 35))
            adv_surf = fonte_pequena.render(f"Proximo adversario:  {roster_torneio_atual[torneio_rodada]['nome']}", True, (255, 220, 80))
            tela.blit(adv_surf, (LARGURA // 2 - adv_surf.get_width() // 2, 108))
        else:
            t_title = fonte_grande.render("ESCOLHA OS JOGADORES", True, (255, 255, 255))
            tela.blit(t_title, (LARGURA // 2 - t_title.get_width() // 2, 35))
        pygame.draw.line(tela, (80, 160, 255),
                         (LARGURA // 2 - 280, 115), (LARGURA // 2 + 280, 115), 2)

        navegaveis = slots_navegaveis()
        for pos, indice_slot in enumerate(navegaveis):
            slot = config_slots[indice_slot]
            selecionado = (pos == slot_selecionado)
            r = slot_card_rect(pos)

            card = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
            card.fill((40, 100, 220, 180) if selecionado else (20, 30, 60, 150))
            tela.blit(card, r.topleft)
            borda_cor = (80, 180, 255) if selecionado else (60, 80, 120)
            pygame.draw.rect(tela, borda_cor, r, 2, border_radius=4)

            nome_time = "Esq" if slot["time"] == "esquerda" else "Dir"
            nome_papel = NOMES_PAPEIS[slot["papel"]]
            texto = f"Time {nome_time}  -  {nome_papel}:   {slot['ocupante']}"
            cor_t = (255, 255, 255) if selecionado else (160, 180, 210)
            t_surf = fonte_media.render(texto, True, cor_t)
            tela.blit(t_surf, (LARGURA // 2 - t_surf.get_width() // 2, r.y + 14))
            if selecionado:
                seta = fonte_media.render(">", True, (255, 220, 60))
                tela.blit(seta, (r.x + 15, r.y + 14))

        texto_centralizado("Levantadores sao controlados automaticamente pela CPU",
                           fonte_pequena, (150, 180, 220), ALTURA - 75)
        desenhar_botao_menu(BTN_VOLTAR_RECT, "< Voltar", BTN_VOLTAR_RECT.collidepoint(mouse_pos))
        desenhar_botao_menu(BTN_AVANCAR_RECT, "Continuar >", BTN_AVANCAR_RECT.collidepoint(mouse_pos),
                            cor_base=(30, 110, 60, 205), cor_hover=(45, 165, 90, 230), cor_borda=(80, 230, 130))
        texto_centralizado("Clique no slot ou use Setas para trocar   ESC: voltar",
                           fonte_pequena, (100, 130, 170), ALTURA - 30)

    # ============ ESTADO: CONFIG CORES ============
    elif estado == "config_cores":
        desenhar_quadra()

        overlay = pygame.Surface((LARGURA, ALTURA))
        overlay.set_alpha(165)
        overlay.fill((0, 0, 20))
        tela.blit(overlay, (0, 0))

        t_title = fonte_grande.render("ESCOLHA AS CORES", True, (255, 255, 255))
        tela.blit(t_title, (LARGURA // 2 - t_title.get_width() // 2, 35))
        pygame.draw.line(tela, (80, 160, 255),
                         (LARGURA // 2 - 240, 108), (LARGURA // 2 + 240, 108), 2)

        if modo_treino:
            preview_esq = obter_preview(CORES_DISPONIVEIS[cor_time_esquerda_idx])
            cx = LARGURA // 2
            s = fonte_pequena.render("Seu Time", True, (180, 210, 255))
            tela.blit(s, (cx - s.get_width() // 2, 122))
            tela.blit(preview_esq, (cx - preview_esq.get_width() // 2, 148))
            yc = 305
            card = pygame.Surface((240, 45), pygame.SRCALPHA)
            card.fill((40, 100, 220, 180))
            tela.blit(card, (cx - 120, yc))
            pygame.draw.rect(tela, (80, 180, 255), (cx - 120, yc, 240, 45), 2, border_radius=4)
            cor_nome = NOMES_CORES[CORES_DISPONIVEIS[cor_time_esquerda_idx]]
            ns = fonte_media.render(f"<  {cor_nome}  >", True, (255, 255, 255))
            tela.blit(ns, (cx - ns.get_width() // 2, yc + 10))
        else:
            preview_esq = obter_preview(CORES_DISPONIVEIS[cor_time_esquerda_idx])
            preview_dir = obter_preview(CORES_DISPONIVEIS[cor_time_direita_idx])
            centro_esq_x = LARGURA // 2 - 200
            centro_dir_x = LARGURA // 2 + 200

            for cx, label, locked in [
                (centro_esq_x, "Time Esquerda", False),
                (centro_dir_x, "Time Direita" + (" (adversario)" if modo_torneio else ""), modo_torneio)
            ]:
                cor_lbl = (140, 160, 190) if locked else (180, 210, 255)
                s = fonte_pequena.render(label, True, cor_lbl)
                tela.blit(s, (cx - s.get_width() // 2, 122))

            tela.blit(preview_esq, (centro_esq_x - preview_esq.get_width() // 2, 148))
            tela.blit(preview_dir, (centro_dir_x - preview_dir.get_width() // 2, 148))

            for i, (cx, cidx, sel) in enumerate([
                (centro_esq_x, cor_time_esquerda_idx, slot_selecionado == 0),
                (centro_dir_x, cor_time_direita_idx, slot_selecionado == 1)
            ]):
                locked = (modo_torneio and i == 1)
                yc = 305
                card = pygame.Surface((220, 45), pygame.SRCALPHA)
                card.fill((40, 100, 220, 180) if (sel and not locked) else (20, 30, 60, 150))
                tela.blit(card, (cx - 110, yc))
                borda = (80, 180, 255) if (sel and not locked) else (60, 80, 120)
                pygame.draw.rect(tela, borda, (cx - 110, yc, 220, 45), 2, border_radius=4)
                prefix = "> " if (sel and not locked) else "  "
                cor_nome = NOMES_CORES[CORES_DISPONIVEIS[cidx]]
                cor_t = (255, 255, 255) if (sel and not locked) else (130, 150, 180)
                ns = fonte_media.render(f"{prefix}{cor_nome}", True, cor_t)
                tela.blit(ns, (cx - ns.get_width() // 2, yc + 10))

        desenhar_botao_menu(BTN_VOLTAR_RECT, "< Voltar", BTN_VOLTAR_RECT.collidepoint(mouse_pos))
        desenhar_botao_menu(BTN_AVANCAR_RECT, "Continuar >", BTN_AVANCAR_RECT.collidepoint(mouse_pos),
                            cor_base=(30, 110, 60, 205), cor_hover=(45, 165, 90, 230), cor_borda=(80, 230, 130))
        if modo_torneio or modo_treino:
            texto_centralizado("Clique na cor/personagem ou use Esq/Dir",
                               fonte_pequena, (100, 130, 170), ALTURA - 50)
        else:
            texto_centralizado("Clique no time para trocar a cor ou use Setas",
                               fonte_pequena, (100, 130, 170), ALTURA - 50)
        texto_centralizado("ESC: voltar   ESPACO: continuar", fonte_pequena, (100, 130, 170), ALTURA - 28)

    # ============ ESTADO: CONFIG QUADRA ============
    elif estado == "config_quadra":
        desenhar_quadra()

        bar_topo = pygame.Surface((LARGURA, 88))
        bar_topo.set_alpha(185)
        bar_topo.fill((0, 0, 20))
        tela.blit(bar_topo, (0, 0))
        t_title = fonte_grande.render("ESCOLHA A QUADRA", True, (255, 255, 255))
        tela.blit(t_title, (LARGURA // 2 - t_title.get_width() // 2, 18))
        pygame.draw.line(tela, (80, 160, 255),
                         (LARGURA // 2 - 240, 80), (LARGURA // 2 + 240, 80), 2)

        bar_baixo = pygame.Surface((LARGURA, 78))
        bar_baixo.set_alpha(185)
        bar_baixo.fill((0, 0, 20))
        tela.blit(bar_baixo, (0, ALTURA - 78))
        nome_atual = NOMES_QUADRAS[QUADRAS_DISPONIVEIS[quadra_idx]]
        t_nome = fonte_media.render(f"<  {nome_atual}  >", True, (255, 255, 255))
        tela.blit(t_nome, (LARGURA // 2 - t_nome.get_width() // 2, ALTURA - 62))
        desenhar_botao_menu(BTN_VOLTAR_RECT, "< Voltar", BTN_VOLTAR_RECT.collidepoint(mouse_pos))
        label_avancar = "Treinar >" if modo_treino else ("Continuar >" if modo_torneio else "Jogar >")
        desenhar_botao_menu(BTN_AVANCAR_RECT, label_avancar, BTN_AVANCAR_RECT.collidepoint(mouse_pos),
                            cor_base=(30, 110, 60, 205), cor_hover=(45, 165, 90, 230), cor_borda=(80, 230, 130))
        hint = "Clique nas setas/lados ou Esq/Dir para trocar"
        h_surf = fonte_pequena.render(hint, True, (100, 130, 170))
        tela.blit(h_surf, (LARGURA // 2 - h_surf.get_width() // 2, ALTURA - 30))

    # ============ ESTADO: TORNEIO - APRESENTACAO DA RODADA ============
    elif estado == "torneio_apresentacao":
        desenhar_quadra()

        overlay = pygame.Surface((LARGURA, ALTURA))
        overlay.set_alpha(165)
        overlay.fill((0, 0, 20))
        tela.blit(overlay, (0, 0))

        adversario = roster_torneio_atual[torneio_rodada]

        t_title = fonte_grande.render("TORNEIO", True, (255, 255, 255))
        tela.blit(t_title, (LARGURA // 2 - t_title.get_width() // 2, 35))
        pygame.draw.line(tela, (80, 160, 255),
                         (LARGURA // 2 - 160, 108), (LARGURA // 2 + 160, 108), 2)
        rodada_surf = fonte_media.render(
            f"Rodada {torneio_rodada + 1} de {len(roster_torneio_atual)}", True, (255, 220, 80))
        tela.blit(rodada_surf, (LARGURA // 2 - rodada_surf.get_width() // 2, 120))

        card = pygame.Surface((360, 210), pygame.SRCALPHA)
        card.fill((20, 30, 60, 185))
        tela.blit(card, (LARGURA // 2 - 180, 175))
        pygame.draw.rect(tela, (80, 180, 255),
                         (LARGURA // 2 - 180, 175, 360, 210), 2, border_radius=4)

        adv_lbl = fonte_pequena.render("ADVERSARIO", True, (100, 130, 170))
        tela.blit(adv_lbl, (LARGURA // 2 - adv_lbl.get_width() // 2, 183))
        preview_adv = obter_preview(adversario["cor"])
        tela.blit(preview_adv, (LARGURA // 2 - preview_adv.get_width() // 2, 202))
        nome_surf = fonte_media.render(adversario['nome'], True, (255, 255, 255))
        tela.blit(nome_surf, (LARGURA // 2 - nome_surf.get_width() // 2, 358))

        if (menu_frame // 30) % 2 == 0:
            press = fonte_pequena.render("Pressione ESPACO para comecar", True, (200, 230, 255))
            tela.blit(press, (LARGURA // 2 - press.get_width() // 2, ALTURA - 48))

    # ============ ESTADO: TORNEIO - CAMPEAO ============
    elif estado == "torneio_campeao":
        desenhar_quadra()

        overlay = pygame.Surface((LARGURA, ALTURA))
        overlay.set_alpha(165)
        overlay.fill((0, 0, 20))
        tela.blit(overlay, (0, 0))

        sombra = fonte_grande.render("CAMPEAO DO TORNEIO!", True, (100, 70, 0))
        tela.blit(sombra, (LARGURA // 2 - sombra.get_width() // 2 + 3, ALTURA // 2 - 95 + 3))
        t_champ = fonte_grande.render("CAMPEAO DO TORNEIO!", True, (255, 215, 60))
        tela.blit(t_champ, (LARGURA // 2 - t_champ.get_width() // 2, ALTURA // 2 - 95))
        pygame.draw.line(tela, (220, 180, 0),
                         (LARGURA // 2 - 240, ALTURA // 2 - 22), (LARGURA // 2 + 240, ALTURA // 2 - 22), 2)
        txt = fonte_media.render("Voce venceu todos os adversarios!", True, (200, 220, 255))
        tela.blit(txt, (LARGURA // 2 - txt.get_width() // 2, ALTURA // 2 + 5))
        if (menu_frame // 30) % 2 == 0:
            press = fonte_pequena.render("Pressione ESPACO para voltar ao titulo", True, (180, 210, 255))
            tela.blit(press, (LARGURA // 2 - press.get_width() // 2, ALTURA // 2 + 65))

    # ============ ESTADO: TORNEIO - ELIMINADO ============
    elif estado == "torneio_eliminado":
        desenhar_quadra()

        overlay = pygame.Surface((LARGURA, ALTURA))
        overlay.set_alpha(165)
        overlay.fill((0, 0, 20))
        tela.blit(overlay, (0, 0))

        sombra = fonte_grande.render("ELIMINADO", True, (70, 15, 15))
        tela.blit(sombra, (LARGURA // 2 - sombra.get_width() // 2 + 3, ALTURA // 2 - 95 + 3))
        t_elim = fonte_grande.render("ELIMINADO", True, (220, 70, 70))
        tela.blit(t_elim, (LARGURA // 2 - t_elim.get_width() // 2, ALTURA // 2 - 95))
        pygame.draw.line(tela, (160, 50, 50),
                         (LARGURA // 2 - 160, ALTURA // 2 - 22), (LARGURA // 2 + 160, ALTURA // 2 - 22), 2)
        txt = fonte_media.render(f"Voce chegou ate a rodada {torneio_rodada + 1}", True, (200, 220, 255))
        tela.blit(txt, (LARGURA // 2 - txt.get_width() // 2, ALTURA // 2 + 5))
        if (menu_frame // 30) % 2 == 0:
            press = fonte_pequena.render("Pressione ESPACO para voltar ao titulo", True, (180, 210, 255))
            tela.blit(press, (LARGURA // 2 - press.get_width() // 2, ALTURA // 2 + 65))

    # ============ ESTADO: ENTRADA DOS TIMES EM QUADRA ============
    elif estado == "entrada":
        desenhar_quadra()  # visao completa sem zoom para ver todos os jogadores
        todos_chegaram = True
        for ator in entrada_atores:
            j = ator["jogador"]
            tam = ator["tam"]
            dx = ator["alvo_x"] - ator["x"]
            if abs(dx) > ENTRADA_VELOCIDADE:
                ator["x"] += ENTRADA_VELOCIDADE if dx > 0 else -ENTRADA_VELOCIDADE
                todos_chegaram = False
                j._avancar_run()
                frames = j._frames_run_dir if ator["dir"] else j._frames_run_esq
                sprite = frames[j._anim_run_frame]
            else:
                ator["x"] = ator["alvo_x"]
                j._avancar_idle()
                frames = j._frames_idle_dir if ator["dir"] else j._frames_idle_esq
                sprite = frames[j._anim_idle_frame]

            sprite_esc = pygame.transform.scale(sprite, (tam, tam))
            tela.blit(sprite_esc, (int(ator["x"]), ator["y"]))

            cor_rot = (255, 255, 255) if j.rotulo in ("PON", "CEN", "LEV") else (255, 255, 0)
            t_rot = fonte_pequena.render(j.rotulo, True, cor_rot)
            bg_rot = pygame.Surface((t_rot.get_width() + 6, t_rot.get_height() + 2))
            bg_rot.set_alpha(140)
            bg_rot.fill((0, 0, 0))
            rx = int(ator["x"]) + tam // 2 - t_rot.get_width() // 2
            ry = ator["y"] - 20
            tela.blit(bg_rot, (rx - 3, ry - 1))
            tela.blit(t_rot, (rx, ry))

        texto_com_fundo("Os times entram em quadra!", fonte_media, 24)
        texto_com_fundo("Espaco/Clique para pular", fonte_pequena, ALTURA - 38)

        if todos_chegaram:
            entrada_timer_espera -= 1
            if entrada_timer_espera <= 0:
                iniciar_saque("esquerda")

    # ============ ESTADO: SAQUE ============
    elif estado == "saque":
        if servidor.teclas is not None:
            teclas_pressionadas = CombinedKeys(pygame.key.get_pressed(), touch_controls.get_fake_keys())
            campo_min, campo_max = limites_campo_atual()

            mov = 0
            if teclas_pressionadas[servidor.teclas["esquerda"]]:
                mov -= 1
            if teclas_pressionadas[servidor.teclas["direita"]]:
                mov += 1

            servidor.vel_x = mov * servidor.velocidade
            servidor.x += servidor.vel_x
            if mov != 0:
                servidor._virado_direita = (mov > 0)
            else:
                servidor._virado_direita = (servidor.lado == "esquerda")

            # Mantém o sacador atrás da linha de fundo sem invadir a quadra
            if servidor.lado == "esquerda":
                servidor.x = max(0, min(servidor.x, campo_min - servidor.largura))
            else:
                servidor.x = max(campo_max, min(servidor.x, MUNDO_LARGURA - servidor.largura))

            # Sincroniza a bola com a mão do sacador
            bola.x, bola.y = posicao_mao_saque(servidor)
            bola.vel_x = 0
            bola.vel_y = 0

            if teclas_pressionadas[servidor.teclas["bloquear"]] and carga_saque == 0:
                tempo_segurando_viagem += 1
                if tempo_segurando_viagem >= 8:
                    carga_toss_viagem = min(1.0, carga_toss_viagem + 0.025)
            elif tempo_segurando_viagem > 0:
                if tempo_segurando_viagem < 8:
                    iniciar_saque_viagem(pular_ja_solta=True, carga_toss=0.0, manual=False)
                else:
                    iniciar_saque_viagem(pular_ja_solta=True, carga_toss=carga_toss_viagem, manual=True)
                tempo_segurando_viagem = 0
                carga_toss_viagem = 0.0
            elif teclas_pressionadas[servidor.teclas["pular"]]:
                carga_saque = min(1.0, carga_saque + CARGA_SAQUE_PASSO)
            else:
                if carga_saque > 0:
                    iniciar_saque_normal_anim()
                tempo_segurando_saque = 0
        else:
            # A bola segue a mão do sacador CPU
            bola.x, bola.y = posicao_mao_saque(servidor)
            bola.vel_x = 0
            bola.vel_y = 0

            timer_saque_cpu += 1
            if timer_saque_cpu >= SAQUE_CPU_DELAY:
                if random.random() < CHANCE_SAQUE_VIAGEM_CPU:
                    iniciar_saque_viagem()  # CPU escolheu o saque de viagem
                else:
                    angulo_saque = random.uniform(-0.3, 0.3)
                    carga_saque = random.uniform(0.5, 0.85)
                    iniciar_saque_normal_anim()

        atualizar_camera(bola.x, bola.y)
        desenhar_quadra(camera_x, camera_y)
        for jogador in time_esquerda + time_direita:
            jogador.desenhar(tela, camera_x, camera_y)
        bola.desenhar(tela, camera_x, camera_y)

        if estado == "saque":  # ainda não sacou neste frame
            # Indicador de força ou altura do toss, flutuando acima da cabeça do sacador
            largura_barra = 60
            x_barra = int(servidor.x - camera_x + servidor.largura / 2 - largura_barra / 2)
            y_barra = int(servidor.y - camera_y - 45)
            pygame.draw.rect(tela, BRANCO, (x_barra, y_barra, largura_barra, 10), 2)
            if carga_toss_viagem > 0:
                pygame.draw.rect(tela, (60, 180, 255), (x_barra + 2, y_barra + 2, int((largura_barra - 4) * carga_toss_viagem), 6))
            else:
                pygame.draw.rect(tela, (200, 50, 50), (x_barra + 2, y_barra + 2, int((largura_barra - 4) * carga_saque), 6))

            if servidor.teclas is not None:
                touch_controls.set_state("saque")
                touch_controls.draw(tela)

        if modo_treino:
            texto_com_fundo("TREINO DE SAQUE", fonte_media, 15)
            if _hum is not None:
                touch_controls.set_state("jogando", _hum.no_chao)
                touch_controls.draw(tela)
            pygame.draw.rect(tela, (20, 30, 60), BTN_PAUSA_CANTO_RECT, border_radius=8)
            pygame.draw.rect(tela, (80, 150, 255), BTN_PAUSA_CANTO_RECT, 2, border_radius=8)
            pygame.draw.rect(tela, BRANCO, (BTN_PAUSA_CANTO_RECT.x + 12, BTN_PAUSA_CANTO_RECT.y + 10, 7, 22))
            pygame.draw.rect(tela, BRANCO, (BTN_PAUSA_CANTO_RECT.x + 25, BTN_PAUSA_CANTO_RECT.y + 10, 7, 22))
        else:
            texto_com_fundo(f"{placar_esquerda}  -  {placar_direita}", fonte_placar, 15)
            texto_com_fundo(f"Sets: {sets_esquerda} - {sets_direita}", fonte_pequena, 155)

    # ============ ESTADO: SAQUE NORMAL (animacao 8 frames sem controle) ============
    elif estado == "saque_normal_anim":
        bola.atualizar(MUNDO_LARGURA, CHAO_Y)
        servidor._anim_serve_tick += 1
        if bola.vel_y < 0:
            # Subida leve: avanca ate frame 2 (frames 0..2)
            if servidor._anim_serve_frame < 2 and servidor._anim_serve_tick >= 4:
                servidor._anim_serve_tick = 0
                servidor._anim_serve_frame += 1
        else:
            # Queda da bola: continua o resto da animacao (frames 3..7) e saca
            if servidor._anim_serve_frame < 7 and servidor._anim_serve_tick >= 2:
                servidor._anim_serve_tick = 0
                servidor._anim_serve_frame += 1
            if bola.y >= servidor.hitbox_y - 6 or servidor._anim_serve_frame >= 7:
                executar_saque(carga_override=saque_normal_carga)
                servidor.sacando_anim = False

        atualizar_camera(bola.x, bola.y)
        desenhar_quadra(camera_x, camera_y)
        for jogador in time_esquerda + time_direita:
            jogador.desenhar(tela, camera_x, camera_y)
        bola.desenhar(tela, camera_x, camera_y)
        if modo_treino:
            texto_com_fundo("TREINO DE SAQUE", fonte_media, 15)
        else:
            texto_com_fundo(f"{placar_esquerda}  -  {placar_direita}", fonte_placar, 15)
            texto_com_fundo(f"Sets: {sets_esquerda} - {sets_direita}", fonte_pequena, 155)

    # ============ ESTADO: SAQUE DE VIAGEM (toss no ar, jogador espera pra pular) ============
    elif estado == "saque_viagem":
        teclas_pressionadas = CombinedKeys(pygame.key.get_pressed(), touch_controls.get_fake_keys())

        # Permite ao jogador se movimentar atras da linha para ajustar o pulo
        if servidor.teclas is not None:
            campo_min, campo_max = limites_campo_atual()
            mov = 0
            if teclas_pressionadas[servidor.teclas["esquerda"]]:
                mov -= 1
            if teclas_pressionadas[servidor.teclas["direita"]]:
                mov += 1
            if mov != 0:
                servidor.vel_x = mov * servidor.velocidade
                servidor.x += servidor.vel_x
                servidor._virado_direita = (mov > 0)
            elif not saque_viagem_manual:
                # No toque rapido, acompanha o arco do toss para nao perder a bola
                alvo_mao_x = bola.x - servidor.largura // 2 - (16 if servidor.lado == "esquerda" else -16)
                diff = alvo_mao_x - servidor.x
                if abs(diff) > 2:
                    passo = max(-5.5, min(5.5, diff))
                    servidor.x += passo
                    servidor.vel_x = passo
                else:
                    servidor.vel_x = 0
                servidor._virado_direita = (servidor.lado == "esquerda")
            else:
                servidor.vel_x = 0
                servidor._virado_direita = (servidor.lado == "esquerda")
            if servidor.lado == "esquerda":
                servidor.x = max(0, min(servidor.x, campo_min - servidor.largura))
            else:
                servidor.x = max(campo_max, min(servidor.x, MUNDO_LARGURA - servidor.largura))

        # Atualiza a física da bola normalmente durante o toss
        bola.atualizar(MUNDO_LARGURA, CHAO_Y)

        # Detecta quando a tecla de pulo é solta
        tecla_pulo_agora = servidor.teclas is not None and teclas_pressionadas[servidor.teclas["pular"]]
        if not tecla_pulo_agora:
            saque_viagem_tecla_liberada = True

        bola_no_apice = (not saque_viagem_manual) and (bola.vel_y >= 0)
        pular_manual = saque_viagem_tecla_liberada and tecla_pulo_agora

        if bola_no_apice or pular_manual:
            servidor.vel_y = servidor.forca_pulo
            servidor.no_chao = False
            servidor.atacando = True
            servidor.bloqueando = False
            servidor._pular_pressionado_antes = False  # permite que W seja detectado como novo press
            # Ativa o toque de ataque imediatamente para CPU e humano
            servidor._ativar_toque("ataque", frames=60)
            saque_em_andamento = True  # saque nao conta como 1o toque do rally
            estado = "jogando"
        elif bola.y + bola.raio >= CHAO_Y:
            saque_em_andamento = True
            estado = "jogando"

        # Desenha a cena durante o toss
        atualizar_camera(bola.x, bola.y)
        todos_jogadores = time_esquerda + time_direita
        desenhar_quadra(camera_x, camera_y)
        for jogador in todos_jogadores:
            jogador.desenhar(tela, camera_x, camera_y)
        bola.desenhar(tela, camera_x, camera_y)
        if modo_treino:
            texto_com_fundo("TREINO DE SAQUE", fonte_media, 15)
        else:
            texto_com_fundo(f"{placar_esquerda}  -  {placar_direita}", fonte_placar, 15)
            texto_com_fundo(f"Sets: {sets_esquerda} - {sets_direita}", fonte_pequena, 70)
        if servidor.teclas is not None:
            touch_controls.set_state("saque_viagem")
            touch_controls.draw(tela)

    # ============ ESTADO: JOGANDO ============
    elif estado == "jogando":
        if critico_impact_frames > 0:
            critico_impact_frames -= 1
            todos_jogadores = time_esquerda + time_direita
            desenhar_quadra(camera_x, camera_y)
            for jogador in todos_jogadores:
                jogador.desenhar(tela, camera_x, camera_y)
            bola.desenhar(tela, camera_x, camera_y)
            flash = pygame.Surface((LARGURA, ALTURA))
            flash.set_alpha(55)
            flash.fill((255, 245, 200))
            tela.blit(flash, (0, 0))
            desenhar_efeito_critico()
            if modo_treino:
                texto_com_fundo(f"TREINO DE {treino_tipo.upper()}", fonte_media, 15)
            else:
                texto_com_fundo(f"{placar_esquerda}  -  {placar_direita}", fonte_placar, 15)
                texto_com_fundo(f"Sets: {sets_esquerda} - {sets_direita}", fonte_pequena, 70)
            if (REAL_W, REAL_H) == (LARGURA, ALTURA):
                display_surf.blit(tela, (0, 0))
            else:
                pygame.transform.scale(tela, (REAL_W, REAL_H), display_surf)
            pygame.display.flip()
            relogio.tick(FPS)
            continue

        teclas_pressionadas = CombinedKeys(pygame.key.get_pressed(), touch_controls.get_fake_keys())

        for time in (time_esquerda, time_direita):
            humanos = [j for j in time if j.teclas is not None]
            cpus = [j for j in time if j.teclas is None]
            for jogador in humanos:
                jogador.atualizar(teclas_pressionadas, MUNDO_LARGURA, CHAO_Y, bola=bola)
            lado_do_time = time[0].lado if time else None
            numero_toque_estimado = (toques_lado_atual + 1) if lado_do_time == lado_atual else None
            atualizar_time_cpu(cpus, bola, MUNDO_LARGURA, CHAO_Y, numero_toque_estimado, todos_time=time)

        bola.atualizar(MUNDO_LARGURA, CHAO_Y)

        lado_da_bola = "esquerda" if bola.x < MUNDO_LARGURA // 2 else "direita"
        if lado_da_bola != lado_atual:
            lado_atual = lado_da_bola
            toques_lado_atual = 0
            jogador_primeiro_toque = None
            for _j in (time_esquerda if lado_da_bola == "esquerda" else time_direita):
                _j.ultimo_tipo_levantamento = None
                _j.jogada_planejada = None

        todos_jogadores = time_esquerda + time_direita
        ultimo_duplo_toque_lado = None  # lado do jogador que cometeu duplo toque neste frame
        for jogador in todos_jogadores:
            estava_bloqueando = jogador.bloqueando
            numero_toque = toques_lado_atual + 1 if jogador.lado == lado_atual else None
            toque = bola.colidir_com_jogador(jogador, numero_toque=numero_toque, largura_mundo=MUNDO_LARGURA)
            if toque == "toque_duplo":
                # Falta: mesmo jogador tocou a bola duas vezes seguidas → ponto pro adversário
                ultimo_duplo_toque_lado = jogador.lado
            elif toque:
                if jogador.atacando:
                    jogador.iniciar_corte()   # attack apenas para cortadas
                    if bola.ultimo_ataque_critico:
                        critico_impact_frames = 2
                        critico_slowmo_frames = 10
                        critico_texto_timer = 35
                        critico_texto_x = bola.x
                        critico_texto_y = bola.y - 18
                else:
                    jogador.iniciar_toque()   # apenas para toques normais (não ataques)
                ultimo_toque_lado = jogador.lado
                if modo_treino and treino_tipo == "defesa":
                    treino_defendeu = True
                # Toque de bloqueio não conta como um dos 3 toques do time (regra real do vôlei)
                if jogador.lado == lado_atual and not estava_bloqueando:
                    if saque_em_andamento:
                        # Saque de viagem nao conta como 1o toque do rally
                        saque_em_andamento = False
                    else:
                        if numero_toque == 1:
                            jogador_primeiro_toque = jogador
                        toques_lado_atual += 1

        bola.colidir_com_rede(REDE_X, REDE_Y, REDE_LARGURA, REDE_ALTURA)

        if modo_treino:
            if bola.y + bola.raio >= CHAO_Y:
                campo_min, campo_max = limites_campo_atual()
                if treino_tipo == "saque":
                    if bola.x > REDE_X + REDE_LARGURA and bola.x <= campo_max:
                        treino_feedback = "BOLA DENTRO!"
                    elif bola.x <= REDE_X + REDE_LARGURA:
                        treino_feedback = "NAO PASSOU A REDE"
                    else:
                        treino_feedback = "BOLA FORA!"
                elif treino_tipo == "ataque":
                    if bola.x > REDE_X + REDE_LARGURA and bola.x <= campo_max:
                        treino_feedback = "OTIMO ATAQUE!"
                    elif bola.x > campo_max:
                        treino_feedback = "BOLA FORA!"
                    else:
                        treino_feedback = "TENTE DE NOVO!"
                else:  # defesa
                    treino_feedback = "BOA DEFESA!" if treino_defendeu else "BOLA CAIU!"
                treino_timer_espera = 120  # 2 segundos a 60 FPS
                estado = "treino_espera"
        else:
            ponto_para = None
            ultimo_ponto_foi_fora = False      # reseta a cada frame dentro do estado jogando
            ultimo_ponto_foi_duplo_toque = False  # idem
            if ultimo_duplo_toque_lado is not None:
                # Falta por duplo toque: ponto para o time adversário
                ponto_para = "direita" if ultimo_duplo_toque_lado == "esquerda" else "esquerda"
                ultimo_ponto_foi_duplo_toque = True
            elif toques_lado_atual > 3:
                ponto_para = "direita" if lado_atual == "esquerda" else "esquerda"
            elif bola.y + bola.raio >= CHAO_Y:
                campo_min, campo_max = limites_campo_atual()
                dentro_da_quadra = campo_min <= bola.x <= campo_max
                if dentro_da_quadra:
                    ponto_para = "direita" if bola.x < MUNDO_LARGURA // 2 else "esquerda"
                else:
                    # Bola caiu fora da linha: falta de quem bateu por último, ponto pro outro time
                    ponto_para = "direita" if ultimo_toque_lado == "esquerda" else "esquerda"
                    ultimo_ponto_foi_fora = True

            if ponto_para in ("esquerda", "direita"):
                if ponto_para == "esquerda":
                    placar_esquerda += 1
                else:
                    placar_direita += 1
                som_ponto.play()
                juiz_pose = "aponta_esquerda" if ponto_para == "esquerda" else "aponta_direita"

                diferenca = abs(placar_esquerda - placar_direita)
                if (placar_esquerda >= PONTOS_POR_SET or placar_direita >= PONTOS_POR_SET) and diferenca >= 2:
                    if placar_esquerda > placar_direita:
                        sets_esquerda += 1
                    else:
                        sets_direita += 1
                    estado = "fim_set"
                else:
                    proximo_saque_lado = ponto_para
                    timer_pausa_ponto = PAUSA_PONTO_FRAMES
                    estado = "ponto_marcado"

        atualizar_camera(bola.x, bola.y)

        if estado == "jogando":
            desenhar_quadra(camera_x, camera_y)
            for jogador in todos_jogadores:
                jogador.desenhar(tela, camera_x, camera_y)
            bola.desenhar(tela, camera_x, camera_y)
            desenhar_efeito_critico()

            if modo_treino:
                texto_com_fundo(f"TREINO DE {treino_tipo.upper()}", fonte_media, 15)
            else:
                texto_com_fundo(f"{placar_esquerda}  -  {placar_direita}", fonte_placar, 15)
                texto_com_fundo(f"Sets: {sets_esquerda} - {sets_direita}", fonte_pequena, 70)
            if _hum is not None:
                touch_controls.set_state("jogando", _hum.no_chao)
                touch_controls.draw(tela)
            pygame.draw.rect(tela, (20, 30, 60), BTN_PAUSA_CANTO_RECT, border_radius=8)
            pygame.draw.rect(tela, (80, 150, 255), BTN_PAUSA_CANTO_RECT, 2, border_radius=8)
            pygame.draw.rect(tela, BRANCO, (BTN_PAUSA_CANTO_RECT.x + 12, BTN_PAUSA_CANTO_RECT.y + 10, 7, 22))
            pygame.draw.rect(tela, BRANCO, (BTN_PAUSA_CANTO_RECT.x + 25, BTN_PAUSA_CANTO_RECT.y + 10, 7, 22))
        elif estado == "treino_espera":
            desenhar_quadra(camera_x, camera_y)
            for jogador in todos_jogadores:
                jogador.desenhar(tela, camera_x, camera_y)
            bola.desenhar(tela, camera_x, camera_y)
            desenhar_efeito_critico()
            texto_com_fundo(f"TREINO DE {treino_tipo.upper()}", fonte_media, 15)
            if treino_feedback:
                texto_com_fundo(treino_feedback, fonte_grande, 140)
        elif estado == "fim_set":
            desenhar_quadra(camera_x, camera_y)
            texto_com_fundo("FIM DO SET!", fonte_grande, 150)
            texto_com_fundo(f"Sets: {sets_esquerda} - {sets_direita}", fonte_media, 255)
            if not (sets_esquerda >= SETS_PARA_VENCER or sets_direita >= SETS_PARA_VENCER):
                texto_com_fundo("Pressione ESPAÇO/Clique para o próximo set (troca de lados)", fonte_pequena, 315)
        elif estado == "ponto_marcado":
            desenhar_quadra(camera_x, camera_y)
            for jogador in todos_jogadores:
                jogador.desenhar(tela, camera_x, camera_y)
            bola.desenhar(tela, camera_x, camera_y)
            desenhar_efeito_critico()
            texto_com_fundo(f"{placar_esquerda}  -  {placar_direita}", fonte_placar, 15)
            texto_com_fundo(f"Sets: {sets_esquerda} - {sets_direita}", fonte_pequena, 70)
            _msg_ponto = ("PONTO! (DUPLO TOQUE)" if ultimo_ponto_foi_duplo_toque
                          else "PONTO! (BOLA FORA)" if ultimo_ponto_foi_fora
                          else "PONTO!")
            texto_com_fundo(_msg_ponto, fonte_grande, 140)

    # ============ ESTADO: ESPERA DO TREINO (2 segundos apos bola tocar o chao) ============
    elif estado == "treino_espera":
        teclas_pressionadas = CombinedKeys(pygame.key.get_pressed(), touch_controls.get_fake_keys())
        for jogador in time_esquerda:
            jogador.atualizar(teclas_pressionadas, MUNDO_LARGURA, CHAO_Y, bola=bola)
        bola.atualizar(MUNDO_LARGURA, CHAO_Y)
        bola.colidir_com_rede(REDE_X, REDE_Y, REDE_LARGURA, REDE_ALTURA)
        atualizar_camera(bola.x, bola.y)

        desenhar_quadra(camera_x, camera_y)
        for jogador in time_esquerda:
            jogador.desenhar(tela, camera_x, camera_y)
        bola.desenhar(tela, camera_x, camera_y)
        texto_com_fundo(f"TREINO DE {treino_tipo.upper()}", fonte_media, 15)
        if treino_feedback:
            texto_com_fundo(treino_feedback, fonte_grande, 140)
        texto_pausa = fonte_pequena.render("ESC/P para pausar", True, BRANCO)
        fundo_pausa = pygame.Surface((texto_pausa.get_width() + 12, texto_pausa.get_height() + 8))
        fundo_pausa.set_alpha(140)
        fundo_pausa.fill((0, 0, 0))
        tela.blit(fundo_pausa, (5, 6))
        tela.blit(texto_pausa, (11, 10))

        treino_timer_espera -= 1
        if treino_timer_espera <= 0:
            iniciar_rodada_treino(reposicionar_jogador=False)

    # ============ ESTADO: PONTO MARCADO (pausa curta antes do próximo saque) ============
    elif estado == "ponto_marcado":
        timer_pausa_ponto -= 1
        desenhar_quadra(camera_x, camera_y)
        for jogador in time_esquerda + time_direita:
            jogador.desenhar(tela, camera_x, camera_y)
        bola.desenhar(tela, camera_x, camera_y)
        if modo_treino:
            texto_com_fundo("TREINO DE SAQUE", fonte_media, 15)
        else:
            texto_com_fundo(f"{placar_esquerda}  -  {placar_direita}", fonte_placar, 15)
            texto_com_fundo(f"Sets: {sets_esquerda} - {sets_direita}", fonte_pequena, 70)
        _msg_ponto = ("PONTO! (DUPLO TOQUE)" if ultimo_ponto_foi_duplo_toque
                      else "PONTO! (BOLA FORA)" if ultimo_ponto_foi_fora
                      else "PONTO!")
        texto_com_fundo(_msg_ponto, fonte_grande, 140)

        if timer_pausa_ponto <= 0:
            iniciar_saque(proximo_saque_lado)

    # ============ ESTADO: PAUSADO ============
    elif estado == "pausado":
        desenhar_quadra(camera_x, camera_y)
        for jogador in time_esquerda + time_direita:
            jogador.desenhar(tela, camera_x, camera_y)
        bola.desenhar(tela, camera_x, camera_y)

        overlay = pygame.Surface((LARGURA, ALTURA))
        overlay.set_alpha(150)
        overlay.fill((0, 0, 0))
        tela.blit(overlay, (0, 0))

        if not modo_treino:
            texto_centralizado(f"{placar_esquerda}  -  {placar_direita}", fonte_placar, BRANCO, 20)
        else:
            texto_centralizado(f"TREINO DE {treino_tipo.upper()}", fonte_media, (180, 220, 255), 30)
        texto_centralizado("PAUSADO", fonte_grande, BRANCO, 210)
        desenhar_botao_menu(BTN_PAUSA_CONTINUAR_RECT, "Continuar (ESC/P)",
                            BTN_PAUSA_CONTINUAR_RECT.collidepoint(mouse_pos),
                            cor_base=(30, 120, 60, 210), cor_hover=(45, 170, 90, 235), cor_borda=(90, 230, 130))
        desenhar_botao_menu(BTN_PAUSA_MENU_RECT, "Voltar ao Menu (M)",
                            BTN_PAUSA_MENU_RECT.collidepoint(mouse_pos),
                            cor_base=(130, 35, 35, 210), cor_hover=(190, 50, 50, 235), cor_borda=(240, 100, 100))

    # ============ ESTADO: FIM DE SET (chegou aqui direto, fora do estado "jogando") ============
    elif estado == "fim_set":
        desenhar_quadra(camera_x, camera_y)
        texto_com_fundo("FIM DO SET!", fonte_grande, 150)
        texto_com_fundo(f"Sets: {sets_esquerda} - {sets_direita}", fonte_media, 255)

        if sets_esquerda >= SETS_PARA_VENCER or sets_direita >= SETS_PARA_VENCER:
            estado = "fim_jogo"
        else:
            texto_com_fundo("Pressione ESPAÇO/Clique para o próximo set (troca de lados)", fonte_pequena, 315)

    # ============ ESTADO: FIM DE JOGO ============
    elif estado == "fim_jogo":
        desenhar_quadra(camera_x, camera_y)
        time_venc = time_esquerda if sets_esquerda > sets_direita else time_direita
        tom_venc = time_venc[0].tom if time_venc else "vermelho"
        vencedor = f"TIME {NOMES_CORES.get(tom_venc, tom_venc).upper()}"
        texto_com_fundo("FIM DE JOGO!", fonte_grande, 150)
        texto_com_fundo(f"Vencedor: {vencedor}", fonte_media, 255)
        texto_com_fundo(f"Sets: {sets_esquerda} - {sets_direita}", fonte_media, 305)
        if modo_torneio:
            texto_com_fundo("Pressione ESPAÇO para continuar", fonte_pequena, 365)
        else:
            texto_com_fundo("Pressione ESPAÇO para voltar ao menu", fonte_pequena, 365)

    if (REAL_W, REAL_H) == (LARGURA, ALTURA):
        display_surf.blit(tela, (0, 0))
    else:
        pygame.transform.scale(tela, (REAL_W, REAL_H), display_surf)
    pygame.display.flip()
    if critico_slowmo_frames > 0 and estado in ("jogando", "treino_espera", "ponto_marcado"):
        critico_slowmo_frames -= 1
        relogio.tick(22)
    else:
        relogio.tick(FPS)

pygame.quit()