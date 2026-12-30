import sys
import os
import json
import math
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
from jogador import Jogador, _carregar_com_cor, _prever_pouso_x, FRAMES_SERVE
from rede_lan import HostLAN, ClienteLAN, DescobridorLAN, FakeKeysLAN, obter_ip_local, PORTA_TCP

_script_dir = os.path.dirname(os.path.abspath(__file__))
if getattr(sys, 'frozen', False):
    _ASSET_BASE = sys._MEIPASS
    os.chdir(sys._MEIPASS)
else:
    _ASSET_BASE = _script_dir if os.path.isdir(os.path.join(_script_dir, "assets")) else os.path.abspath(os.path.join(_script_dir, ".."))

def _asset(rel_path):
    return os.path.join(_ASSET_BASE, rel_path)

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
if not ANDROID:
    try:
        pygame.display.set_icon(pygame.image.load(_asset("assets/icon.ico")))
    except Exception:
        pass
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
fonte_hud_peq = pygame.font.Font(None, 20)

class _SomSeguro:
    def __init__(self, caminho):
        self._snd = None
        try:
            if pygame.mixer.get_init():
                self._snd = pygame.mixer.Sound(_asset(caminho))
        except Exception as _e:
            _dbg(f"Erro som {caminho}: {_e}")
    def play(self):
        if config_sons and self._snd is not None:
            try:
                self._snd.play()
            except Exception:
                pass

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
        self._drag_set_fid = None
        self._drag_set_origin = (0.0, 0.0)
        self.set_action_req = None  # "alta", "rapida", ("drag", dx, dy)
        self.set_segurando = False
    def reset_keys(self):
        self._finger_btn.clear()
        self._drag_set_fid = None
        self.set_action_req = None
        self.set_segurando = False
        for b in self.buttons:
            b.pressed = False
        self.joystick.finger_id = None
        self.joystick.thumb_x = float(self.joystick.cx)
        for k in self.teclas.values():
            self.fake_keys.set(k, False)
    def set_state(self, estado_jogo, no_chao=True, modo_lev=None):
        modo = (estado_jogo, no_chao if estado_jogo in ("jogando", "treino_espera") else True, modo_lev)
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
        elif estado_jogo == "saque_ar":
            self.btn_left.visible = False
            self.btn_center.label = "VIAGEM";    self.btn_center.key = Kp; self.btn_center.color = (230, 60, 60);  self.btn_center.visible = True
            self.btn_right.label  = "FLUTUANTE"; self.btn_right.key  = Kr; self.btn_right.color  = (60, 180, 255); self.btn_right.visible  = True
        elif modo_lev == "basico":
            self.btn_left.label   = "ALTA";   self.btn_left.key   = Ks; self.btn_left.color   = (75, 195, 255); self.btn_left.visible   = True
            self.btn_center.label = "RAPIDA"; self.btn_center.key = Ks; self.btn_center.color = (255, 185, 50); self.btn_center.visible = True
            self.btn_right.label  = "PULAR";  self.btn_right.key  = Kp; self.btn_right.color  = (230, 80, 60);  self.btn_right.visible  = True
        elif modo_lev == "avancado":
            self.btn_left.label   = "PEIXINHO"; self.btn_left.key   = Kpx; self.btn_left.color   = (0, 190, 230);  self.btn_left.visible   = True
            self.btn_center.label = "PULAR";    self.btn_center.key = Kp;  self.btn_center.color = (255, 160, 0);  self.btn_center.visible = True
            self.btn_right.label  = "SET";      self.btn_right.key  = Ks;  self.btn_right.color  = (80, 120, 255); self.btn_right.visible  = True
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
            return self.joystick.handle_fingerdown(px, py, fid)
        for btn in self.buttons:
            if btn.hit(px, py):
                btn.pressed = True
                self._finger_btn[fid] = btn
                self.fake_keys.set(btn.key, True)
                if btn.label == "ALTA":
                    self.set_action_req = "alta"
                    self.set_segurando = True
                elif btn.label == "RAPIDA":
                    self.set_action_req = "rapida"
                    self.set_segurando = True
                elif btn.label == "SET":
                    self._drag_set_fid = fid
                    self._drag_set_origin = (float(px), float(py))
                    self.set_action_req = ("drag", 0.0, 0.0)
                    self.set_segurando = True
                return True
        return False
    def handle_fingermotion(self, px, py, fid):
        self.joystick.handle_fingermotion(px, py, fid)
        if fid == self._drag_set_fid:
            dx = float(px) - self._drag_set_origin[0]
            dy = float(py) - self._drag_set_origin[1]
            self.set_action_req = ("drag", dx, dy)
    def handle_fingerup(self, fid):
        self.joystick.handle_fingerup(fid)
        if fid == self._drag_set_fid:
            self._drag_set_fid = None
        btn = self._finger_btn.pop(fid, None)
        if btn:
            btn.pressed = False
            if btn.label in ("ALTA", "RAPIDA", "SET"):
                self.set_segurando = False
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

modo_touch = ANDROID  # True no celular; no PC só ativa se nao houver teclado/mouse
_teclado_ou_mouse_detectado = not ANDROID
_ultimo_toque_ms = -9999

config_sons = True
config_preparo_ataque = True
config_assist_recepcao = True
OPCOES_PONTOS_SET = [5, 10, 15, 25]
OPCOES_SETS_VENCER = [1, 2, 3]
OPCOES_FPS = [60, 30]
OPCOES_LEV_MOBILE = ["basico", "avancado"]
PONTOS_POR_SET = 15
SETS_PARA_VENCER = 2
CONFIG_FPS = 60
config_lev_mobile = "basico"
config_opcao = 0
estado_retorno_config = "menu_principal"
if ANDROID:
    _CONFIG_DIR = os.environ.get("ANDROID_PRIVATE", _ASSET_BASE)
elif getattr(sys, "frozen", False):
    _CONFIG_DIR = os.path.dirname(sys.executable)
elif os.path.isdir(os.path.join(_ASSET_BASE, "pc")):
    _CONFIG_DIR = os.path.join(_ASSET_BASE, "pc")
else:
    _CONFIG_DIR = _ASSET_BASE
_CONFIG_PATH = os.path.join(_CONFIG_DIR, "config.json")

PRECOS_ACESSORIOS = {
    "joelheira": 30,
    "manguito":  30,
    "oculos":    50,
    "bone":      60,
}
MOEDAS_VITORIA_RODADA_TORNEIO = 25
MOEDAS_CAMPEAO_TORNEIO = 100

OPCOES_ACESSORIOS = [
    ("joelheira", "Joelheira", [None, "preto", "branco"]),
    ("manguito",  "Manguito",  [None, "preto", "branco"]),
    ("oculos",    "Oculos",    [None, "preto", "amarelo", "azul", "laranja", "rosa", "roxo", "verde", "vermelho"]),
    ("bone",      "Bone",      [None, "amarelo", "azul", "branco", "laranja", "preto", "rosa", "roxo", "verde", "vermelho"]),
]
acessorios_jogador = {}    # equipados pelo jogador
acessorios_preview = {}    # visualizados na loja/config_cores
acessorios_comprados = set()  # chaves "item:cor" ja compradas
moedas_jogador = 0
ultimo_premio_torneio = 0

def carregar_config():
    global config_sons, config_preparo_ataque, config_assist_recepcao
    global PONTOS_POR_SET, SETS_PARA_VENCER, CONFIG_FPS, config_lev_mobile, acessorios_jogador, acessorios_preview, acessorios_comprados, moedas_jogador
    try:
        if os.path.exists(_CONFIG_PATH):
            with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
                dados = json.load(f)
            config_sons = bool(dados.get("sons", True))
            config_preparo_ataque = bool(dados.get("preparo_ataque", True))
            config_assist_recepcao = bool(dados.get("assist_recepcao", True))
            if dados.get("pontos_set") in OPCOES_PONTOS_SET:
                PONTOS_POR_SET = dados["pontos_set"]
            if dados.get("sets_vencer") in OPCOES_SETS_VENCER:
                SETS_PARA_VENCER = dados["sets_vencer"]
            if dados.get("fps") in OPCOES_FPS:
                CONFIG_FPS = dados["fps"]
            if dados.get("lev_mobile") in OPCOES_LEV_MOBILE:
                config_lev_mobile = dados["lev_mobile"]
            moedas_jogador = max(0, int(dados.get("moedas", 0)))
            comp_salvo = dados.get("acessorios_comprados")
            if isinstance(comp_salvo, list):
                acessorios_comprados = {str(x) for x in comp_salvo}
            ac_salvo = dados.get("acessorios_jogador")
            if isinstance(ac_salvo, dict):
                ac_limpo = {}
                for chave, _, opcoes in OPCOES_ACESSORIOS:
                    val = ac_salvo.get(chave)
                    if val is not None and val in opcoes and f"{chave}:{val}" in acessorios_comprados:
                        ac_limpo[chave] = val
                acessorios_jogador = ac_limpo
                acessorios_preview = dict(acessorios_jogador)
    except Exception:
        pass
    Bola.sons_habilitados = config_sons

def salvar_config():
    try:
        with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump({
                "sons": config_sons,
                "preparo_ataque": config_preparo_ataque,
                "assist_recepcao": config_assist_recepcao,
                "pontos_set": PONTOS_POR_SET,
                "sets_vencer": SETS_PARA_VENCER,
                "fps": CONFIG_FPS,
                "lev_mobile": config_lev_mobile,
                "moedas": moedas_jogador,
                "acessorios_comprados": sorted(acessorios_comprados),
                "acessorios_jogador": acessorios_jogador,
            }, f, indent=2)
    except Exception:
        pass

carregar_config()

som_ponto = _SomSeguro("assets/ponto.wav")
som_bipe_menu = _SomSeguro("assets/bipe_menu.wav")
som_confirmar_menu = _SomSeguro("assets/confirmar_menu.wav")

def alternar_config(idx, direcao=1):
    global config_sons, config_preparo_ataque, config_assist_recepcao, PONTOS_POR_SET, SETS_PARA_VENCER, CONFIG_FPS, config_lev_mobile
    if idx == 0:
        config_sons = not config_sons
        Bola.sons_habilitados = config_sons
    elif idx == 1:
        config_preparo_ataque = not config_preparo_ataque
    elif idx == 2:
        config_assist_recepcao = not config_assist_recepcao
    elif idx == 3:
        i_p = OPCOES_PONTOS_SET.index(PONTOS_POR_SET) if PONTOS_POR_SET in OPCOES_PONTOS_SET else 2
        PONTOS_POR_SET = OPCOES_PONTOS_SET[(i_p + direcao) % len(OPCOES_PONTOS_SET)]
    elif idx == 4:
        i_s = OPCOES_SETS_VENCER.index(SETS_PARA_VENCER) if SETS_PARA_VENCER in OPCOES_SETS_VENCER else 1
        SETS_PARA_VENCER = OPCOES_SETS_VENCER[(i_s + direcao) % len(OPCOES_SETS_VENCER)]
    elif idx == 5:
        i_f = OPCOES_FPS.index(CONFIG_FPS) if CONFIG_FPS in OPCOES_FPS else 0
        CONFIG_FPS = OPCOES_FPS[(i_f + direcao) % len(OPCOES_FPS)]
    elif idx == 6:
        i_l = OPCOES_LEV_MOBILE.index(config_lev_mobile) if config_lev_mobile in OPCOES_LEV_MOBILE else 0
        config_lev_mobile = OPCOES_LEV_MOBILE[(i_l + direcao) % len(OPCOES_LEV_MOBILE)]
    salvar_config()
    som_bipe_menu.play()

CARGA_SAQUE_PASSO = 0.025
ANGULO_SAQUE_PASSO = 0.02
ANGULO_SAQUE_MAX = 0.6
SAQUE_CPU_DELAY = 50  # frames de espera antes do CPU sacar
CHANCE_SAQUE_VIAGEM_CPU = 0.25  # 25% de chance do CPU optar pelo saque de viagem
CHANCE_SAQUE_FLUTUANTE_CPU = 0.20  # 20% de chance do CPU optar pelo saque flutuante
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

# Configuracao exata medida por mapa em 2300x690: (campo_min, campo_max, rede_mid_x, rede_y, chao_y)
MAPA_CONFIG = {
    "ginasio_dia":     (488, 1816, 1148, 446, 540),
    "ginasio_noite":   (485, 1810, 1144, 456, 540),
    "aeroporto_dia":   (467, 1832, 1144, 448, 544),
    "aeroporto_noite": (460, 1855, 1159, 454, 548),
    "praca_dia":       (588, 1718, 1154, 452, 554),
    "praca_noite":     (594, 1708, 1148, 464, 550),
    "praia_dia":       (495, 1819, 1157, 456, 544),
    "praia_noite":     (493, 1805, 1149, 454, 540),
    "halloween_noite": (620, 1690, 1154, 455, 575),
    "halloween_tarde": (620, 1690, 1157, 452, 575),
    "natal_noite":     (610, 1695, 1154, 452, 575),
    "natal_dia":       (610, 1690, 1158, 456, 575),
}

quadra_evento = None  # nome da quadra quando em evento

def nome_mapa_atual():
    if quadra_evento is not None:
        return quadra_evento
    return QUADRAS_DISPONIVEIS[quadra_idx]

def aplicar_config_mapa():
    """Alinha rede, chao e limites laterais conforme o mapa selecionado."""
    global REDE_X, REDE_Y, REDE_ALTURA, CHAO_Y, CAMPO_X_MIN, CAMPO_X_MAX
    nome = nome_mapa_atual()
    cmin, cmax, rmid, ry, cy = MAPA_CONFIG.get(nome, (495, 1815, 1154, 452, 542))
    CAMPO_X_MIN = cmin
    CAMPO_X_MAX = cmax
    REDE_X = rmid - REDE_LARGURA // 2
    REDE_Y = ry
    CHAO_Y = cy
    REDE_ALTURA = CHAO_Y - REDE_Y

def limites_campo_atual():
    nome = nome_mapa_atual()
    cfg = MAPA_CONFIG.get(nome)
    if cfg:
        return (cfg[0], cfg[1])
    return (CAMPO_X_MIN, CAMPO_X_MAX)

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
OPCOES_OCUPANTE = ["CPU", "Player 1", "Player 2"]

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
SKINS_HALLOWEEN = ["bruxa", "vampiro", "esqueleto", "zumbi"]
SKINS_NATAL     = ["papai_noel", "duende", "boneco_neve", "biscoito"]
EVENTO_OPCOES = [
    ("natal",     "Evento de Natal",     "4 personagens natalinos na neve"),
    ("halloween", "Evento de Halloween", "4 personagens sombrios na mansao"),
    ("praia_2x2", "Desafio Volei Areia", "Partida classica 2x2 na praia"),
]
modo_evento = None   # None, "natal", "halloween", "praia_2x2"
evento_opcao = 0

PERFIL_TIME = {
    "vermelho": ("Ataque Forte",          0.00, 0.00),
    "azul":     ("Time Alto",             0.08, 0.00),
    "verde":    ("Baixo / Pulo Alto",     0.04, 0.00),
    "amarelo":  ("Time Rapido",           0.00, 0.15),
    "laranja":  ("Peixinho Longo",        0.00, 0.05),
    "roxo":     ("Ataque Rapido",         0.04, 0.28),
    "ciano":    ("Peixinho Rapido",       0.02, 0.12),
    "rosa":     ("Time Agressivo",        0.12, 0.12),
    "branco":   ("Lev. Agressivo/Defesa", 0.06, 0.10),
    "preto":    ("Defesa Pura",           0.16, 0.05),
}

ATRIBUTOS_TIME = {
    "vermelho": {"ataque_mult": 1.18, "acessorios": {"manguito": "preto", "joelheira": "preto"}},
    "azul":     {"largura": 104, "altura": 108, "acessorios": {"joelheira": "branco", "oculos": "azul"}},
    "verde":    {"largura": 88, "altura": 88, "forca_pulo": -11.4, "acessorios": {"bone": "verde"}},
    "amarelo":  {"velocidade": 9.5, "velocidade_deslize": 28, "acessorios": {"oculos": "amarelo", "manguito": "branco"}},
    "laranja":  {"alcance_mergulho": 210, "acessorios": {"joelheira": "preto", "oculos": "laranja"}},
    "roxo":     {"ataque_mult": 1.08, "acessorios": {"manguito": "preto", "oculos": "roxo"}},
    "ciano":    {"velocidade_deslize": 34, "recuperacao_mult": 0.55, "acessorios": {"bone": "azul", "oculos": "preto"}},
    "rosa":     {"ataque_mult": 1.10, "chance_segunda": 0.26, "acessorios": {"oculos": "rosa", "bone": "rosa"}},
    "branco":   {"chance_segunda": 0.35, "stamina_res_mult": 0.72, "erro_cpu_mult": 0.65, "acessorios": {"manguito": "branco", "joelheira": "branco"}},
    "preto":    {"ataque_mult": 0.78, "stamina_res_mult": 0.45, "alcance_mergulho": 180, "erro_cpu_mult": 0.35, "acessorios": {"joelheira": "preto", "manguito": "preto", "oculos": "preto"}},
}

def _sortear_acessorios_cpu():
    """Gera uma combinacao aleatoria de acessorios para robos (CPUs)."""
    sorteados = {}
    for chave, _, opcoes in OPCOES_ACESSORIOS:
        vars_validas = [v for v in opcoes if v is not None]
        if vars_validas and random.random() < 0.45:
            sorteados[chave] = random.choice(vars_validas)
    return sorteados

def _criar_jogador_time(x, cor, teclas, lado, rotulo, papel, p_idx, skin=None):
    """Cria um Jogador aplicando dimensoes, atributos e acessorios da cor do time."""
    cfg = ATRIBUTOS_TIME.get(cor, {})
    larg = cfg.get("largura", 96)
    alt  = cfg.get("altura", 96)
    y_ini = CHAO_Y - alt
    ac_uso = acessorios_jogador if teclas is not None else _sortear_acessorios_cpu()
    jog = Jogador(x, y_ini, cor, teclas, lado, rotulo, papel=papel,
                  acessorios=ac_uso,
                  largura=larg, altura=alt, skin=skin)
    jog.velocidade       = cfg.get("velocidade", 8.0)
    jog.velocidade_deslize = cfg.get("velocidade_deslize", 25)
    jog.forca_pulo       = cfg.get("forca_pulo", -10.0)
    jog.gravidade        = 0.36
    jog.alcance_mergulho = cfg.get("alcance_mergulho", 150)
    jog.recuperacao_mult = cfg.get("recuperacao_mult", 1.0)
    jog.ataque_mult      = cfg.get("ataque_mult", 1.0)
    jog.stamina_res_mult = cfg.get("stamina_res_mult", 1.0)
    jog.erro_cpu_mult    = cfg.get("erro_cpu_mult", 1.0)
    jog.x_inicial        = x
    jog.y_inicial        = y_ini
    jog.posicao_idx      = p_idx
    return jog
DIFICULDADES_RODADA = [0.55, 0.8, 1.0]  # fácil -> difícil, uma por rodada

roster_torneio_atual = []  # preenchido por sortear_torneio() a cada novo torneio

# Indices de rotacao de posicao por time (atualizados a cada side-out)
rotacao_formacao_esquerda = 0
rotacao_formacao_direita  = 0
times_trocados_lado = False

modo_torneio = False
torneio_rodada = 0
chave_quartas = []   # 8 dicts: {"nome", "cor", "jogador": bool}
chave_semis   = [None, None, None, None]
chave_final   = [None, None]
torneio_resets_restantes = 2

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

def sortear_torneio(reset_contagem=True):
    """Monta uma chave de 8 times (Quartas -> Semis -> Final) com o jogador e 7 adversarios."""
    global roster_torneio_atual, chave_quartas, chave_semis, chave_final, torneio_resets_restantes
    if reset_contagem:
        torneio_resets_restantes = 2
    cor_jogador = CORES_DISPONIVEIS[cor_time_esquerda_idx]
    candidatas = [c for c in CORES_DISPONIVEIS if c != cor_jogador]
    escolhidas = random.sample(candidatas, 7)

    time_jog = {"nome": NOMES_TIMES[cor_jogador], "cor": cor_jogador, "jogador": True}
    advs = [{"nome": NOMES_TIMES[c], "cor": c, "jogador": False} for c in escolhidas]
    chave_quartas = [time_jog] + advs
    chave_semis = [None, None, None, None]
    chave_final = [None, None]
    roster_torneio_atual = [
        {"nome": chave_quartas[1]["nome"], "cor": chave_quartas[1]["cor"], "dificuldade": DIFICULDADES_RODADA[0]},
        {"nome": chave_quartas[2]["nome"], "cor": chave_quartas[2]["cor"], "dificuldade": DIFICULDADES_RODADA[1]},
        {"nome": chave_quartas[4]["nome"], "cor": chave_quartas[4]["cor"], "dificuldade": DIFICULDADES_RODADA[2]},
    ]

def avancar_chave_torneio():
    """Avanca o jogador e sorteia rapidamente os vencedores dos outros confrontos da fase."""
    global roster_torneio_atual
    if torneio_rodada == 1:
        # Jogador venceu Q0 (0 vs 1); sorteia Q1 (2v3), Q2 (4v5), Q3 (6v7)
        chave_semis[0] = chave_quartas[0]
        chave_semis[1] = random.choice([chave_quartas[2], chave_quartas[3]])
        chave_semis[2] = random.choice([chave_quartas[4], chave_quartas[5]])
        chave_semis[3] = random.choice([chave_quartas[6], chave_quartas[7]])
        roster_torneio_atual[1] = {
            "nome": chave_semis[1]["nome"], "cor": chave_semis[1]["cor"], "dificuldade": DIFICULDADES_RODADA[1]
        }
    elif torneio_rodada == 2:
        # Jogador venceu S0 (0 vs 1); sorteia S1 (2v3)
        chave_final[0] = chave_semis[0]
        chave_final[1] = random.choice([chave_semis[2], chave_semis[3]])
        roster_torneio_atual[2] = {
            "nome": chave_final[1]["nome"], "cor": chave_final[1]["cor"], "dificuldade": DIFICULDADES_RODADA[2]
        }

def corrigir_conflitos_torneio():
    """Atualiza a cor do jogador na chave e evita colisao com os 7 adversarios."""
    cor_jogador = CORES_DISPONIVEIS[cor_time_esquerda_idx]
    if not chave_quartas:
        sortear_torneio()
        return
    chave_quartas[0]["cor"] = cor_jogador
    chave_quartas[0]["nome"] = NOMES_TIMES[cor_jogador]
    usadas = {cor_jogador}
    for i in range(1, len(chave_quartas)):
        if chave_quartas[i]["cor"] in usadas:
            em_uso = {e["cor"] for e in chave_quartas}
            disponiveis = [c for c in CORES_DISPONIVEIS if c not in usadas and c not in em_uso]
            if disponiveis:
                nc = random.choice(disponiveis)
                chave_quartas[i]["cor"] = nc
                chave_quartas[i]["nome"] = NOMES_TIMES[nc]
        usadas.add(chave_quartas[i]["cor"])
    roster_torneio_atual[0] = {
        "nome": chave_quartas[1]["nome"], "cor": chave_quartas[1]["cor"], "dificuldade": DIFICULDADES_RODADA[0]
    }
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

# Ordem visual esquerda -> direita na quadra: [Esq: PON, LEV, CEN] | [Dir: CEN, LEV, PON]
_ORDEM_QUADRA_ESQ = [0, 2, 1]
_ORDEM_QUADRA_DIR = [4, 5, 3]
_POS_X_TOKENS_QUADRA = [195, 315, 435, 665, 785, 905]
_TOKEN_Y_QUADRA = 300
_TOKEN_RAIO = 34

def slot_card_rect(pos):
    cx = _POS_X_TOKENS_QUADRA[pos]
    cy = _TOKEN_Y_QUADRA
    return pygame.Rect(cx - 48, cy - 48, 96, 112)

def slots_navegaveis():
    """Indices de config_slots em ordem visual esquerda -> direita na quadra."""
    if modo_evento == "praia_2x2":
        return [0, 1]  # 2v2 evento: apenas time do jogador (sem Central)
    if modo_torneio or modo_evento is not None:
        return _ORDEM_QUADRA_ESQ[:]
    return _ORDEM_QUADRA_ESQ + _ORDEM_QUADRA_DIR

_cache_previews = {}

def obter_preview(cor, acessorios=None):
    if acessorios is None:
        acessorios = ATRIBUTOS_TIME.get(cor, {}).get("acessorios") or {}
    chave = (cor, tuple(sorted((k, v) for k, v in acessorios.items() if v)))
    if chave not in _cache_previews:
        img = _carregar_com_cor("assets/jogador_base_idle_1.png", 160, 160, cor,
                                acessorios=acessorios, anim="idle", indice=1)
        _cache_previews[chave] = img
    return _cache_previews[chave]

def acessorio_liberados_opcoes(chave):
    """Retorna [None] + cores ja compradas para esse acessorio."""
    for ch, _, opcoes in OPCOES_ACESSORIOS:
        if ch == chave:
            return [None] + [v for v in opcoes if v is not None and acessorio_esta_comprado(ch, v)]
    return [None]

def ciclar_acessorio_liberado(chave, direcao=1):
    """Alterna apenas entre os acessorios ja comprados (ou Nenhum) na tela de times."""
    opcoes = acessorio_liberados_opcoes(chave)
    atual = acessorios_jogador.get(chave, None)
    i_atual = opcoes.index(atual) if atual in opcoes else 0
    novo = opcoes[(i_atual + direcao) % len(opcoes)]
    if novo is None:
        acessorios_jogador.pop(chave, None)
        acessorios_preview.pop(chave, None)
    else:
        acessorios_jogador[chave] = novo
        acessorios_preview[chave] = novo
    salvar_config()

# Ordem vertical no boneco: Bone (topo), Oculos (olhos), Manguito (bracos), Joelheira (joelhos)
SETAS_ALTURAS_PREVIEW = [
    ("bone",      "Bone",      164),
    ("oculos",    "Oculos",    198),
    ("manguito",  "Manguito",  234),
    ("joelheira", "Joelheira", 270),
]

def seta_acessorio_rects(cx_preview, idx):
    """Retorna (rect_esq, rect_dir, chave, titulo, cy) para as setas na altura do acessorio."""
    chave, titulo, cy = SETAS_ALTURAS_PREVIEW[idx]
    r_esq = pygame.Rect(cx_preview - 98, cy - 12, 26, 24)
    r_dir = pygame.Rect(cx_preview + 72, cy - 12, 26, 24)
    return r_esq, r_dir, chave, titulo, cy

def loja_card_rect(idx):
    return pygame.Rect(LARGURA // 2 - 40, 165 + idx * 62, 420, 48)

BTN_COMPRAR_ACESSORIO_RECT = pygame.Rect(LARGURA // 2 + 50, 430, 240, 42)

def acessorio_esta_comprado(chave, val):
    return (val is None) or (f"{chave}:{val}" in acessorios_comprados)

def acessorios_pendentes_compra():
    """Retorna lista de (chave, titulo, val, preco) de todos os acessorios selecionados nao comprados."""
    pendentes = []
    for chave, titulo, _ in OPCOES_ACESSORIOS:
        val = acessorios_preview.get(chave)
        if val is not None and not acessorio_esta_comprado(chave, val):
            pendentes.append((chave, titulo, val, PRECOS_ACESSORIOS.get(chave, 40)))
    return pendentes

def acessorio_pendente_compra():
    pends = acessorios_pendentes_compra()
    return pends[0] if pends else None

def ciclar_acessorio_jogador(idx, direcao=1):
    chave, _, opcoes = OPCOES_ACESSORIOS[idx]
    atual = acessorios_preview.get(chave, None)
    i_atual = opcoes.index(atual) if atual in opcoes else 0
    novo = opcoes[(i_atual + direcao) % len(opcoes)]
    if novo is None:
        acessorios_preview.pop(chave, None)
        acessorios_jogador.pop(chave, None)
        salvar_config()
    else:
        acessorios_preview[chave] = novo
        if acessorio_esta_comprado(chave, novo):
            acessorios_jogador[chave] = novo
            salvar_config()

def comprar_acessorio_pendente():
    global moedas_jogador
    pends = acessorios_pendentes_compra()
    if not pends:
        return False
    preco_total = sum(p[3] for p in pends)
    if moedas_jogador < preco_total:
        return False
    moedas_jogador -= preco_total
    for chave, _, val, _ in pends:
        acessorios_comprados.add(f"{chave}:{val}")
        acessorios_jogador[chave] = val
    salvar_config()
    return True

def desenhar_hud_moedas(x=LARGURA - 235, y=27):
    pil = pygame.Surface((155, 34), pygame.SRCALPHA)
    pil.fill((20, 26, 48, 200))
    tela.blit(pil, (x, y))
    pygame.draw.rect(tela, (240, 195, 65), (x, y, 155, 34), 2, border_radius=8)
    pygame.draw.circle(tela, (255, 210, 60), (x + 20, y + 17), 8)
    pygame.draw.circle(tela, (185, 130, 20), (x + 20, y + 17), 8, 2)
    t = fonte_pequena.render(f"{moedas_jogador}", True, (255, 225, 110))
    tela.blit(t, (x + 36, y + 17 - t.get_height() // 2))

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

    aplicar_config_mapa()
    campo_min, campo_max = limites_campo_atual()
    larg_esq = REDE_X - campo_min
    larg_dir = campo_max - (REDE_X + REDE_LARGURA)
    eh_2x2 = (modo_evento == "praia_2x2")
    if eh_2x2:
        posicoes_x_esquerda = [
            int(campo_min + larg_esq * 0.22 - 48),
            int(REDE_X - larg_esq * 0.26 - 48),
        ]
        posicoes_x_direita = [
            int(REDE_X + REDE_LARGURA + larg_dir * 0.26 - 48),
            int(campo_max - larg_dir * 0.22 - 48),
        ]
    else:
        posicoes_x_esquerda = [
            int(campo_min + larg_esq * 0.14 - 48),
            int(REDE_X - larg_esq * 0.43 - 48),
            int(REDE_X - larg_esq * 0.24 - 48),
        ]
        posicoes_x_direita  = [
            int(REDE_X + REDE_LARGURA + larg_dir * 0.24 - 48),
            int(REDE_X + REDE_LARGURA + larg_dir * 0.43 - 48),
            int(campo_max - larg_dir * 0.14 - 48),
        ]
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
    _pos_ini_esq = {0: 0, 2: 1} if eh_2x2 else {0: 0, 1: 2, 2: 1}
    _pos_ini_dir = {0: 1, 2: 0} if eh_2x2 else {0: 2, 1: 0, 2: 1}

    skins_esq = [None, None, None]
    skins_dir = [None, None, None]
    if modo_evento == "halloween":
        skins_dir = random.sample(SKINS_HALLOWEEN, 3)
    elif modo_evento == "natal":
        skins_dir = random.sample(SKINS_NATAL, 3)

    for slot in config_slots:
        if eh_2x2 and slot["papel"] == "central":
            continue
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
            skin_j = skins_esq[len(time_esquerda) % 3]
            jogador = _criar_jogador_time(x, cor_esquerda, teclas, "esquerda", rotulo, papel, p_idx, skin=skin_j)
            time_esquerda.append(jogador)
        else:
            p_idx = _pos_ini_dir[slot["posicao"]]
            x = posicoes_x_direita[p_idx]
            skin_j = skins_dir[len(time_direita) % 3]
            jogador = _criar_jogador_time(x, cor_direita, teclas, "direita", rotulo, papel, p_idx, skin=skin_j)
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
        jogador.alvo_levantamento = None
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
    saque_flutuante_ativo = False
    angulo_saque = 0.0
    timer_saque_cpu = 0
    tempo_segurando_saque = 0
    global critico_impact_frames, critico_slowmo_frames, critico_texto_timer
    global stamina_esquerda, stamina_direita, shake_frames, popup_kmh_timer, hud_ataque_timer
    critico_impact_frames = 0
    critico_slowmo_frames = 0
    critico_texto_timer = 0
    shake_frames = 0
    popup_kmh_timer = 0
    hud_ataque_timer = 0
    # Regra de stamina estilo The Spike: quem vai receber enche 100%, quem sacou recupera +30%
    if lado_do_saque == "esquerda":
        stamina_direita = 100.0
        stamina_esquerda = min(100.0, stamina_esquerda + 30.0)
    else:
        stamina_esquerda = 100.0
        stamina_direita = min(100.0, stamina_direita + 30.0)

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

def executar_saque(carga_override=None, flutuante=False):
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
    if flutuante:
        magnitude_x = 18.8 + min(3.5, dist_extra * 0.009)
        bola.vel_x = direcao_base * magnitude_x
        bola.vel_y = -(13.2 + min(4.2, dist_extra * 0.011))
        bola.flutuando = True
        bola._float_fase = 0.0
    else:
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

def iniciar_saque_normal_anim(flutuante=False):
    """Inicia a animacao de saque (8 frames):
    - Inicia no frame 0 e lanca a bola de leve pra cima.
    - Bloqueia controle do jogador ate a batida na queda da bola."""
    global bola, estado, saque_normal_carga, saque_flutuante_ativo
    saque_normal_carga = carga_saque
    saque_flutuante_ativo = flutuante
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
    nome_q = nome_mapa_atual()
    if cam_x is None and cam_y is None:
        fundo = obter_fundo(nome_q, completo=True)
        tela.blit(fundo, (0, 0))
    else:
        fundo = obter_fundo(nome_q, completo=False)
        if cam_x is None:
            cam_x = CAMERA_X_MAX // 2
        if cam_y is None:
            cam_y = CAMERA_Y_MAX
        tela.blit(fundo, (-int(cam_x), -int(cam_y)))

_cache_overlays = {}

def desenhar_overlay(alpha=165, cor=(0, 0, 20)):
    chave = (alpha, cor)
    surf = _cache_overlays.get(chave)
    if surf is None:
        surf = pygame.Surface((LARGURA, ALTURA))
        surf.set_alpha(alpha)
        surf.fill(cor)
        _cache_overlays[chave] = surf
    tela.blit(surf, (0, 0))

def desenhar_dica_pausa():
    texto_pausa = fonte_pequena.render("ESC/P para pausar", True, BRANCO)
    fundo_pausa = pygame.Surface((texto_pausa.get_width() + 12, texto_pausa.get_height() + 8))
    fundo_pausa.set_alpha(140)
    fundo_pausa.fill((0, 0, 0))
    tela.blit(fundo_pausa, (5, 6))
    tela.blit(texto_pausa, (11, 10))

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

    eh_2x2 = (len(time_completo) == 2)
    ponteiro   = next((j for j in time_completo if j.papel == "ponteiro"), time_completo[0])
    central    = None if eh_2x2 else next((j for j in time_completo if j.papel == "central"), time_completo[min(1, len(time_completo) - 1)])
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

    cor_time = time_completo[0].tom if time_completo else "branco"
    _, bonus_bloq, bonus_rapida = PERFIL_TIME.get(cor_time, ("Equilibrado", 0.0, 0.0))

    def _eh_pos_rede(jog):
        if eh_2x2:
            return (jog.lado == "esquerda" and getattr(jog, "posicao_idx", 0) == 1) or (
                jog.lado == "direita" and getattr(jog, "posicao_idx", 1) == 0
            )
        return (jog.lado == "esquerda" and getattr(jog, "posicao_idx", 0) == 2) or (
            jog.lado == "direita" and getattr(jog, "posicao_idx", 2) == 0
        )

    def _eh_pos_fundo(jog):
        if eh_2x2:
            return not _eh_pos_rede(jog)
        return (jog.lado == "esquerda" and getattr(jog, "posicao_idx", 0) == 0) or (
            jog.lado == "direita" and getattr(jog, "posicao_idx", 2) == 2
        )

    # --- Escolhe quem e o ativo baseado no toque e no papel ---
    if numero_toque_estimado is None or numero_toque_estimado == 1:
        # 1o toque: quem nao esta na rede pode receber; se o levantador estiver fora da rede,
        # prioriza quem esta no fundo (ou outro jogador) antes do levantador
        if bola_no_meu_lado:
            pouso_x = _prever_pouso_x(bola, altura_chao)
            if eh_2x2:
                receptores = list(time_completo)
            else:
                receptores = [j for j in time_completo if not _eh_pos_rede(j)]
            if not receptores:
                receptores = list(time_completo)
            def _custo_recepcao(jog):
                dist = abs((jog.x + jog.largura / 2) - pouso_x)
                if jog is levantador:
                    dist += 160.0
                elif _eh_pos_fundo(jog):
                    dist -= 60.0
                return dist
            ativo = min(receptores, key=_custo_recepcao) if receptores else ponteiro
        else:
            ativo = None  # bola no lado adversario: todos vao para suas posicoes atuais da rotacao
    elif numero_toque_estimado == 2:
        # 2o toque: Levantador faz o levantamento (a menos que ele proprio tenha dado o 1o toque)
        if jogador_primeiro_toque is levantador or id(levantador) == bola.ultimo_tocador_id:
            outros = [j for j in time_completo if j is not levantador and id(j) != bola.ultimo_tocador_id]
            ativo = outros[0] if outros else ponteiro
        else:
            ativo = levantador
            # Planeja a jogada antecipadamente para o Central saber se deve pular antes do toque
            if levantador.teclas is None and levantador.jogada_planejada is None:
                chance_seg = ATRIBUTOS_TIME.get(cor_time, {}).get("chance_segunda", 0.15)
                r = random.random()
                if r < chance_seg:
                    levantador.jogada_planejada = "segunda"
                elif (not eh_2x2) and r < (chance_seg + 0.45 + bonus_rapida):
                    levantador.jogada_planejada = "central"
                else:
                    levantador.jogada_planejada = "ponteiro"
            elif levantador.teclas is not None and levantador.alvo_levantamento is not None:
                dist_rede_alvo = abs(levantador.alvo_levantamento[0] - meio)
                levantador.jogada_planejada = "central" if (not eh_2x2 and dist_rede_alvo < 165) else "ponteiro"
    else:
        # 3o toque: ataque conforme levantamento (rapida na rede -> Central; alta -> Ponteiro)
        if eh_2x2:
            outros3 = [j for j in time_completo if id(j) != bola.ultimo_tocador_id]
            ativo = outros3[0] if outros3 else ponteiro
        elif levantador.ultimo_tipo_levantamento == "central" and central is not None:
            ativo = central
        elif levantador.ultimo_tipo_levantamento == "ponteiro":
            ativo = ponteiro
        else:
            pouso_x = _prever_pouso_x(bola, altura_chao)
            ativo = central if (central is not None and abs(meio - pouso_x) < 175) else ponteiro
        # Evita duplo toque se quem escolheu acabou de tocar a bola
        if id(ativo) == bola.ultimo_tocador_id:
            candidatos3 = [j for j in time_completo if id(j) != bola.ultimo_tocador_id]
            if candidatos3:
                ativo = candidatos3[0]

    # Atualiza cada CPU do time (no torneio, aliados do jogador ficam sempre na dificuldade padrao)
    tem_humano_no_time = any(p.teclas is not None for p in time_completo)
    dif_cpu = DIFICULDADE_IA_PADRAO if (modo_torneio and tem_humano_no_time) else dificuldade_ia_atual

    # Detecta se um atacante adversario esta no ar perto da rede para o Central CPU bloquear
    time_adv = time_direita if lado == "esquerda" else time_esquerda
    adv_atacando_rede = any(
        (not adv.no_chao) and abs((adv.x + adv.largura / 2) - meio) < 230
        for adv in time_adv
    )
    bola_perto_rede_adv = (not bola_no_meu_lado) and abs(bola.x - meio) < 210 and bola.y < altura_chao - 125

    for j in cpus:
        if j is ativo:
            forcado = levantador.jogada_planejada if (j is levantador and numero_toque_estimado == 2) else None
            j.atualizar_ia(bola, largura_tela, altura_chao, e_o_ativo=True,
                           dificuldade=dif_cpu, numero_toque_estimado=numero_toque_estimado,
                           tipo_levantamento_forcado=forcado)
        else:
            if numero_toque_estimado is None:
                if _eh_pos_rede(j) and (adv_atacando_rede or bola_perto_rede_adv):
                    x_cob = meio - 78 * dir_rede
                    j.atualizar_ia(bola, largura_tela, altura_chao, e_o_ativo=False,
                                   dificuldade=dif_cpu, x_cobertura=x_cob)
                    perto_bloq = abs((j.x + j.largura / 2) - x_cob) < 42
                    if j.no_chao and perto_bloq and adv_atacando_rede and random.random() < (0.04 + 0.14 * dif_cpu + bonus_bloq):
                        j.vel_y = j.forca_pulo
                        j.no_chao = False
                        j.atacando = False
                        j.bloqueando = True
                        j._anim_block_frame = 0
                        j._anim_block_tick = 0
                        j._ativar_toque("bloqueio", frames=32)
                    continue
                x_cob = j.x_inicial + j.largura // 2
            elif j is levantador:
                # Levantador espera na zona de levantamento (~200px da rede)
                x_cob = meio - 200 * dir_rede
            elif j is central:
                # No 2o toque o central encosta perto da rede (ou na mira do levantador humano);
                # se a jogada planejada for bola rapida e o levantador estiver quase levantando,
                # o Central ja salta antecipadamente!
                if numero_toque_estimado == 2 and levantador.jogada_planejada == "central" and levantador.alvo_levantamento is not None:
                    x_cob = levantador.alvo_levantamento[0]
                else:
                    dist_c = 100 if numero_toque_estimado == 2 else 110
                    x_cob = meio - dist_c * dir_rede
                if (numero_toque_estimado == 2 and bola_no_meu_lado and
                        levantador.jogada_planejada == "central" and j.no_chao):
                    centro_c = j.x + j.largura // 2
                    centro_l = levantador.hitbox_x + levantador.hitbox_largura // 2
                    perto_pos_rede = abs(centro_c - x_cob) < 55
                    lev_quase_tocando = (
                        abs(bola.x - centro_l) < 165 and
                        bola.y > altura_chao - 310 and
                        bola.vel_y > -4.0
                    )
                    if perto_pos_rede and lev_quase_tocando:
                        j.vel_y = j.forca_pulo
                        j.no_chao = False
                        j.atacando = True
                        j.bloqueando = False
                        j._ativar_toque("ataque", frames=50)
            else:
                # Ponteiro no 2o toque se prepara perto da mira (ou linha dos 3) e espera para atacar no 3o toque
                if numero_toque_estimado == 2:
                    if levantador.jogada_planejada == "ponteiro" and levantador.alvo_levantamento is not None:
                        x_cob = levantador.alvo_levantamento[0] - 18 * dir_rede
                    else:
                        x_cob = meio - 245 * dir_rede
                else:
                    x_cob = (campo_min + 95) if lado == "esquerda" else (campo_max - 95)
            j.atualizar_ia(bola, largura_tela, altura_chao, e_o_ativo=False, x_cobertura=x_cob)

def obter_levantador_humano():
    """Retorna o levantador controlado por humano em quadra, se houver."""
    for j in time_esquerda + time_direita:
        if j.papel == "levantador" and j.teclas is not None:
            return j
    return None

def calcular_alvo_mira_mundo(mx, my, levantador):
    """Converte posicao do mouse na tela para alvo valido de pico do levantamento."""
    campo_min, campo_max = limites_campo_atual()
    meio_rede = REDE_X + REDE_LARGURA // 2
    mundo_x = mx + camera_x
    mundo_y = my + camera_y
    if levantador.lado == "esquerda":
        alvo_x = max(float(campo_min + 25), min(float(REDE_X - 55), mundo_x))
    else:
        alvo_x = max(float(REDE_X + REDE_LARGURA + 55), min(float(campo_max - 25), mundo_x))
    alvo_y = max(95.0, min(float(CHAO_Y - 125), mundo_y))
    tipo = "central" if abs(alvo_x - meio_rede) < 165 else "ponteiro"
    return alvo_x, alvo_y, tipo

def desenhar_mira_levantamento(cam_x, cam_y):
    """Desenha a mira do mouse (previa) e o alvo fixado do levantador humano."""
    lev = obter_levantador_humano()
    if lev is None:
        return
    # Previa sutil seguindo o cursor enquanto o jogador move o mouse na quadra
    mx, my = pygame.mouse.get_pos()
    px, py, ptipo = calcular_alvo_mira_mundo(mx, my, lev)
    psx, psy = int(px - cam_x), int(py - cam_y)
    cor_prev = (255, 195, 70) if ptipo == "central" else (90, 200, 255)
    s_prev = pygame.Surface((36, 36), pygame.SRCALPHA)
    pygame.draw.circle(s_prev, (*cor_prev, 130), (18, 18), 14, 2)
    pygame.draw.line(s_prev, (*cor_prev, 130), (18, 2), (18, 10), 2)
    pygame.draw.line(s_prev, (*cor_prev, 130), (18, 26), (18, 34), 2)
    pygame.draw.line(s_prev, (*cor_prev, 130), (2, 18), (10, 18), 2)
    pygame.draw.line(s_prev, (*cor_prev, 130), (26, 18), (34, 18), 2)
    tela.blit(s_prev, (psx - 18, psy - 18))

    # Marcador fixado onde o jogador clicou
    if lev.alvo_levantamento is not None:
        ax, ay = lev.alvo_levantamento
        sx, sy = int(ax - cam_x), int(ay - cam_y)
        eh_cen = (lev.jogada_planejada == "central")
        cor = (255, 185, 50) if eh_cen else (75, 195, 255)
        tag = "CEN" if eh_cen else "PON"
        s_alvo = pygame.Surface((48, 48), pygame.SRCALPHA)
        pygame.draw.circle(s_alvo, (*cor, 55), (24, 24), 20)
        pygame.draw.circle(s_alvo, (*cor, 235), (24, 24), 16, 2)
        pygame.draw.circle(s_alvo, (*cor, 255), (24, 24), 4)
        tela.blit(s_alvo, (sx - 24, sy - 24))
        lbl = fonte_hud_peq.render(tag, True, cor)
        tela.blit(lbl, (sx - lbl.get_width() // 2, sy - 32))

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
COOLDOWN_CLIQUE_MENU_MS = 100
COOLDOWN_TROCA_TELA_MS = 140
critico_impact_frames = 0
critico_slowmo_frames = 0
critico_texto_timer = 0
critico_texto_x = 0.0
critico_texto_y = 0.0

def desenhar_marcador_queda():
    """Mostra no chao o ponto previsto da bola (estilo The Spike) para ajudar no timing do ataque."""
    if bola.y + bola.raio >= CHAO_Y - 25:
        return
    tem_humano = any(j.teclas is not None and j.lado == lado_atual for j in time_esquerda + time_direita)
    if not tem_humano:
        return
    if not (toques_lado_atual >= 1 or (modo_treino and treino_tipo == "ataque")):
        return
    pouso_x = _prever_pouso_x(bola, CHAO_Y - 95)
    if (lado_atual == "esquerda" and pouso_x >= REDE_X) or (lado_atual == "direita" and pouso_x <= REDE_X + REDE_LARGURA):
        return
    sx = int(pouso_x - camera_x)
    sy = int(CHAO_Y - camera_y - 4)
    if -40 <= sx <= LARGURA + 40:
        alvo = pygame.Surface((46, 16), pygame.SRCALPHA)
        pygame.draw.ellipse(alvo, (255, 110, 30, 110), (0, 0, 46, 16))
        pygame.draw.ellipse(alvo, (255, 220, 90, 220), (0, 0, 46, 16), 2)
        tela.blit(alvo, (sx - 23, sy - 8))

stamina_esquerda = 100.0
stamina_direita  = 100.0
shake_frames     = 0
popup_kmh_timer  = 0
popup_kmh_txt    = ""
popup_kmh_x      = 0.0
popup_kmh_y      = 0.0
popup_kmh_cor    = (255, 255, 255)
hud_ataque_timer = 0
hud_ataque_kmh   = 0
hud_ataque_alt_m = 0.0
hud_ataque_cor   = (255, 255, 255)

def desenhar_hud_ultimo_ataque(y_top=88):
    """Mostra velocidade (km/h) e altura de contato (m) do ultimo ataque abaixo do placar."""
    global hud_ataque_timer
    if hud_ataque_timer <= 0:
        return
    hud_ataque_timer -= 1
    txt = f"{hud_ataque_kmh} km/h  |  {hud_ataque_alt_m:.2f} m"
    surf = fonte_pequena.render(txt, True, hud_ataque_cor)
    bw = surf.get_width() + 24
    bh = surf.get_height() + 8
    bx = LARGURA // 2 - bw // 2
    bg = pygame.Surface((bw, bh), pygame.SRCALPHA)
    bg.fill((12, 18, 32, 190))
    tela.blit(bg, (bx, y_top))
    pygame.draw.rect(tela, hud_ataque_cor, (bx, y_top, bw, bh), 1, border_radius=6)
    tela.blit(surf, (bx + 12, y_top + 4))

def desenhar_hud_placar():
    """HUD superior unificado: nomes das equipes, placar, meta do set e barras de stamina."""
    painel_w, painel_h = 660, 76
    px = LARGURA // 2 - painel_w // 2
    py = 8
    painel = pygame.Surface((painel_w, painel_h), pygame.SRCALPHA)
    painel.fill((12, 18, 32, 190))
    tela.blit(painel, (px, py))
    pygame.draw.rect(tela, (90, 150, 220), (px, py, painel_w, painel_h), 1, border_radius=10)

    # Placar central
    placar_surf = fonte_placar.render(f"{placar_esquerda}  -  {placar_direita}", True, BRANCO)
    tela.blit(placar_surf, (LARGURA // 2 - placar_surf.get_width() // 2, py + 6))

    # Sets e quantidade de pontos para vencer o set (pequeno, abaixo do placar)
    meta_txt = f"Sets: {sets_esquerda} - {sets_direita}  |  Set: {PONTOS_POR_SET} pts"
    meta_surf = fonte_hud_peq.render(meta_txt, True, (190, 215, 255))
    tela.blit(meta_surf, (LARGURA // 2 - meta_surf.get_width() // 2, py + 53))

    # Nome e stamina de cada equipe
    nome_esq = NOMES_TIMES.get(time_esquerda[0].tom, time_esquerda[0].tom) if time_esquerda else "Esquerda"
    nome_dir = NOMES_TIMES.get(time_direita[0].tom, time_direita[0].tom) if time_direita else "Direita"
    larg_barra, alt_barra = 185, 11

    # Equipe esquerda (alinhada a direita, voltada para o placar)
    bx_esq = LARGURA // 2 - 95 - larg_barra
    by = py + 42
    ne_surf = fonte_pequena.render(nome_esq, True, (255, 255, 255))
    tela.blit(ne_surf, (bx_esq + larg_barra - ne_surf.get_width(), py + 15))
    cor_esq = (60, 210, 100) if stamina_esquerda >= 50 else (245, 200, 50) if stamina_esquerda >= 25 else (235, 65, 65)
    pygame.draw.rect(tela, (20, 28, 45), (bx_esq, by, larg_barra, alt_barra), border_radius=4)
    w_esq = int((larg_barra - 2) * max(0.0, min(1.0, stamina_esquerda / 100.0)))
    if w_esq > 0:
        pygame.draw.rect(tela, cor_esq, (bx_esq + 1, by + 1, w_esq, alt_barra - 2), border_radius=3)
    pygame.draw.rect(tela, (210, 225, 255), (bx_esq, by, larg_barra, alt_barra), 1, border_radius=4)
    se_lbl = fonte_hud_peq.render(f"Stamina {int(round(stamina_esquerda))}%", True, (200, 215, 240))
    tela.blit(se_lbl, (bx_esq + larg_barra - se_lbl.get_width(), by + alt_barra + 3))

    # Equipe direita (alinhada a esquerda, voltada para o placar)
    bx_dir = LARGURA // 2 + 95
    nd_surf = fonte_pequena.render(nome_dir, True, (255, 255, 255))
    tela.blit(nd_surf, (bx_dir, py + 15))
    cor_dir = (60, 210, 100) if stamina_direita >= 50 else (245, 200, 50) if stamina_direita >= 25 else (235, 65, 65)
    pygame.draw.rect(tela, (20, 28, 45), (bx_dir, by, larg_barra, alt_barra), border_radius=4)
    w_dir = int((larg_barra - 2) * max(0.0, min(1.0, stamina_direita / 100.0)))
    if w_dir > 0:
        pygame.draw.rect(tela, cor_dir, (bx_dir + 1, by + 1, w_dir, alt_barra - 2), border_radius=3)
    pygame.draw.rect(tela, (210, 225, 255), (bx_dir, by, larg_barra, alt_barra), 1, border_radius=4)
    sd_lbl = fonte_hud_peq.render(f"Stamina {int(round(stamina_direita))}%", True, (200, 215, 240))
    tela.blit(sd_lbl, (bx_dir, by + alt_barra + 3))
    desenhar_hud_ultimo_ataque(py + painel_h + 4)

rastro_bola = []
particulas_poeira = []

def emitir_poeira(x, y, qtd=4):
    for _ in range(qtd):
        particulas_poeira.append([
            float(x + random.uniform(-10, 10)),
            float(y - random.uniform(2, 8)),
            random.uniform(-1.6, 1.6),
            random.uniform(-1.8, -0.4),
            random.randint(12, 20),
        ])

def atualizar_e_desenhar_efeitos_campo(cam_x, cam_y):
    vel_b = (bola.vel_x ** 2 + bola.vel_y ** 2) ** 0.5
    if vel_b >= 15.0 or bola.ultimo_ataque_critico or bola.flutuando:
        rastro_bola.append((bola.x, bola.y, bola.ultimo_ataque_critico, bola.flutuando))
        if len(rastro_bola) > 8:
            rastro_bola.pop(0)
    elif rastro_bola:
        rastro_bola.pop(0)

    n = len(rastro_bola)
    for i, (rx, ry, crit, flut) in enumerate(rastro_bola):
        alpha = int(140 * (i + 1) / max(1, n))
        rad = max(4, int(bola.raio * (0.45 + 0.45 * (i + 1) / max(1, n))))
        cor = (255, 220, 60, alpha) if crit else ((130, 230, 255, alpha) if flut else (255, 255, 255, alpha))
        s = pygame.Surface((rad * 2, rad * 2), pygame.SRCALPHA)
        pygame.draw.circle(s, cor, (rad, rad), rad)
        tela.blit(s, (int(rx - cam_x - rad), int(ry - cam_y - rad)))

    restantes = []
    for p in particulas_poeira:
        p[0] += p[2]
        p[1] += p[3]
        p[3] += 0.08
        p[4] -= 1
        if p[4] > 0:
            restantes.append(p)
            alpha = min(200, p[4] * 12)
            s = pygame.Surface((8, 8), pygame.SRCALPHA)
            pygame.draw.circle(s, (235, 225, 200, alpha), (4, 4), 3)
            tela.blit(s, (int(p[0] - cam_x - 4), int(p[1] - cam_y - 4)))
    particulas_poeira[:] = restantes

def config_card_rect(i):
    return pygame.Rect(LARGURA // 2 - 270, 128 + i * 56, 540, 48)

def desenhar_efeito_critico():
    global critico_texto_timer, critico_texto_y, popup_kmh_timer, popup_kmh_y
    if critico_texto_timer > 0:
        critico_texto_timer -= 1
        critico_texto_y -= 0.7
        sx = int(critico_texto_x - camera_x)
        sy = int(critico_texto_y - camera_y)
        sombra = fonte_pequena.render("CRÍTICO!", True, (20, 10, 0))
        texto = fonte_pequena.render("CRÍTICO!", True, (255, 220, 50))
        tela.blit(sombra, (sx - texto.get_width() // 2 + 2, sy + 2))
        tela.blit(texto, (sx - texto.get_width() // 2, sy))
    if popup_kmh_timer > 0:
        popup_kmh_timer -= 1
        popup_kmh_y -= 0.6
        sx = int(popup_kmh_x - camera_x)
        sy = int(popup_kmh_y - camera_y)
        sombra = fonte_pequena.render(popup_kmh_txt, True, (15, 15, 15))
        texto = fonte_pequena.render(popup_kmh_txt, True, popup_kmh_cor)
        tela.blit(sombra, (sx - texto.get_width() // 2 + 2, sy + 2))
        tela.blit(texto, (sx - texto.get_width() // 2, sy))
proximo_saque_lado = "esquerda"

BTN_VOLTAR_RECT  = pygame.Rect(22, 22, 125, 40)
BTN_CONFIG_RECT  = pygame.Rect(LARGURA - 66, 22, 44, 44)
BTN_AVANCAR_RECT = pygame.Rect(LARGURA - 195, ALTURA - 56, 175, 42)
BTN_TORNEIO_RESET_RECT = pygame.Rect(LARGURA - 320, ALTURA - 96, 86, 72)
BTN_QUADRA_ESQ_RECT = pygame.Rect(24, ALTURA // 2 - 34, 54, 68)
BTN_QUADRA_DIR_RECT = pygame.Rect(LARGURA - 78, ALTURA // 2 - 34, 54, 68)
BTN_TORNEIO_JOGAR_RECT = pygame.Rect(LARGURA - 220, ALTURA - 96, 192, 72)
BTN_PAUSA_CANTO_RECT = pygame.Rect(5, 6, 195, 30)
BTN_PAUSA_CONTINUAR_RECT = pygame.Rect(LARGURA // 2 - 140, 300, 280, 48)
BTN_PAUSA_MENU_RECT      = pygame.Rect(LARGURA // 2 - 140, 362, 280, 48)

def desenhar_botao_engrenagem(rect, hover=False):
    """Desenha o botao com icone de engrenagem para abrir as Configuracoes."""
    surf = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
    surf.fill((45, 115, 230, 225) if hover else (20, 35, 70, 195))
    tela.blit(surf, rect.topleft)
    borda = (140, 215, 255) if hover else (80, 180, 255)
    pygame.draw.rect(tela, borda, rect, 2, border_radius=8)
    cx, cy = rect.centerx, rect.centery
    cor_ico = (255, 255, 255) if hover else (200, 225, 255)
    for k in range(8):
        ang = k * (math.pi / 4.0)
        dx = math.cos(ang) * 12
        dy = math.sin(ang) * 12
        pygame.draw.line(tela, cor_ico, (cx, cy), (int(cx + dx), int(cy + dy)), 4)
    pygame.draw.circle(tela, cor_ico, (cx, cy), 9)
    pygame.draw.circle(tela, (25, 45, 85), (cx, cy), 4)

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

    aplicar_config_mapa()
    campo_min, campo_max = limites_campo_atual()
    larg_esq = REDE_X - campo_min
    larg_dir = campo_max - (REDE_X + REDE_LARGURA)
    posicoes_x_esquerda_base = [
        int(campo_min + larg_esq * 0.14 - 48),
        int(REDE_X - larg_esq * 0.43 - 48),
        int(REDE_X - larg_esq * 0.24 - 48),
    ]
    posicoes_x_direita_base  = [
        int(REDE_X + REDE_LARGURA + larg_dir * 0.24 - 48),
        int(REDE_X + REDE_LARGURA + larg_dir * 0.43 - 48),
        int(campo_max - larg_dir * 0.14 - 48),
    ]

    cor_esquerda = CORES_DISPONIVEIS[cor_time_esquerda_idx]
    jogador = _criar_jogador_time(REDE_X - 240, cor_esquerda, teclas_j1, "esquerda", "P1", "ponteiro", 0)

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
    estado = "jogando"

partida_opcao = 0    # 0 = Partida Rapida, 1 = Torneio, 2 = Eventos
rapida_opcao = 0     # 0 = Partida Local, 1 = Partida LAN
lan_host = None
lan_cliente = None
lan_descobridor = None
lan_nome_sala = "Quadra 1"
lan_senha_sala = ""
lan_entrar_nome = ""
lan_entrar_senha = ""
lan_campo_ativo = "nome"
lan_erro_msg = ""
_lan_cache_jogs = {}
_lan_bola_espelho = None

LAN_RECT_HOST_NOME  = pygame.Rect(LARGURA // 2 - 260, 152, 230, 40)
LAN_RECT_HOST_SENHA = pygame.Rect(LARGURA // 2 - 15,  152, 145, 40)
LAN_RECT_CRIAR      = pygame.Rect(LARGURA // 2 + 140, 152, 120, 40)
LAN_RECT_CLI_NOME   = pygame.Rect(LARGURA // 2 - 260, 265, 230, 40)
LAN_RECT_CLI_SENHA  = pygame.Rect(LARGURA // 2 - 15,  265, 145, 40)
LAN_RECT_ENTRAR     = pygame.Rect(LARGURA // 2 + 140, 265, 120, 40)

def encerrar_rede_lan():
    global lan_host, lan_cliente, lan_descobridor, lan_erro_msg
    if lan_host is not None:
        lan_host.fechar()
        lan_host = None
    if lan_cliente is not None:
        lan_cliente.fechar()
        lan_cliente = None
    if lan_descobridor is not None:
        lan_descobridor.fechar()
        lan_descobridor = None
    lan_erro_msg = ""

def abrir_menu_lan():
    global lan_descobridor, lan_erro_msg, lan_campo_ativo, estado
    encerrar_rede_lan()
    lan_descobridor = DescobridorLAN()
    lan_campo_ativo = "nome"
    lan_erro_msg = ""
    estado = "menu_lan"

def iniciar_host_lan():
    global lan_host, lan_descobridor, lan_erro_msg, estado
    nome = lan_nome_sala.strip() or "Quadra 1"
    if lan_descobridor is not None:
        lan_descobridor.fechar()
        lan_descobridor = None
    try:
        lan_host = HostLAN(nome_sala=nome, senha=lan_senha_sala, porta=PORTA_TCP)
        lan_erro_msg = ""
        estado = "lan_lobby_host"
    except Exception as e:
        lan_erro_msg = f"Erro ao abrir sala: {e}"

def conectar_cliente_lan(nome_ou_ip=None, senha=None):
    global lan_cliente, lan_descobridor, lan_erro_msg, estado
    alvo = (nome_ou_ip if nome_ou_ip is not None else lan_entrar_nome).strip()
    pw = senha if senha is not None else lan_entrar_senha
    salas = lan_descobridor.listar_salas() if lan_descobridor is not None else []
    ip_alvo = None
    porta_alvo = PORTA_TCP
    for nome_s, ip_s, p_s, _ in salas:
        if alvo.lower() == nome_s.lower():
            ip_alvo, porta_alvo = ip_s, p_s
            break
    if ip_alvo is None:
        if alvo.replace(".", "").isdigit() and alvo.count(".") == 3:
            ip_alvo = alvo
        else:
            lan_erro_msg = f"Sala '{alvo}' nao encontrada no Wi-Fi." if alvo else "Escolha ou digite o nome da sala."
            return
    cli = ClienteLAN(ip_alvo, porta_alvo, senha=pw)
    if cli.conectado:
        if lan_descobridor is not None:
            lan_descobridor.fechar()
            lan_descobridor = None
        lan_cliente = cli
        lan_erro_msg = ""
        estado = "lan_cliente_jogando"
    else:
        lan_erro_msg = cli.erro or f"Nao foi possivel entrar em '{alvo}'."

def obter_teclas_jogo_unificado():
    """Combina teclado fisico + touch controls + comandos remotos do Cliente LAN."""
    base = CombinedKeys(pygame.key.get_pressed(), touch_controls.get_fake_keys())
    if lan_host is not None and lan_host.conectado:
        inp = lan_host.obter_input_cliente()
        mira = inp.get("mira")
        if mira is not None:
            for j in time_esquerda + time_direita:
                if j.teclas is teclas_j2 and j.papel == "levantador":
                    ax, ay, tipo_jog = calcular_alvo_mira_mundo(mira[0], mira[1], j)
                    j.alvo_levantamento = (ax, ay)
                    j.jogada_planejada = tipo_jog
                    j.ultimo_tipo_levantamento = tipo_jog
                    j._ativar_toque("toque_rapido" if tipo_jog == "central" else "toque_alto", frames=60)
        return FakeKeysLAN(base, teclas_j2, inp.get("acoes", []))
    return base

def montar_snapshot_lan():
    jogs = []
    for j in time_esquerda + time_direita:
        anim, frm, vd = getattr(j, "_ultimo_quadro", ("idle", 0, j._virado_direita))
        jogs.append({
            "x": round(j.x, 1), "y": round(j.y, 1),
            "tom": j.tom, "lado": j.lado, "rot": j.rotulo,
            "ac": j.acessorios, "w": j.largura, "h": j.altura,
            "an": anim, "fr": frm, "vd": vd,
        })
    return {
        "st": estado,
        "q": nome_mapa_atual(),
        "cx": round(camera_x, 1), "cy": round(camera_y, 1),
        "pe": placar_esquerda, "pd": placar_direita,
        "se": sets_esquerda, "sd": sets_direita,
        "b": [round(bola.x, 1), round(bola.y, 1), bola.frame_index] if "bola" in globals() and bola is not None else None,
        "j": jogs,
        "fora": ultimo_ponto_foi_fora,
        "duplo": ultimo_ponto_foi_duplo_toque,
    }

def desenhar_snapshot_lan(snap):
    global _lan_bola_espelho
    quadra_snap = snap.get("q", "ginasio_dia")
    cam_x = snap.get("cx", CAMERA_X_MAX / 2)
    cam_y = snap.get("cy", CAMERA_Y_MAX)
    fundo = obter_fundo(quadra_snap, completo=False)
    tela.blit(fundo, (-int(cam_x), -int(cam_y)))
    for idx_j, jd in enumerate(snap.get("j", [])):
        chave = (idx_j, jd["tom"], tuple(sorted((jd.get("ac") or {}).items())), jd["w"], jd["h"])
        jog = _lan_cache_jogs.get(chave)
        if jog is None:
            jog = Jogador(jd["x"], jd["y"], jd["tom"], None, jd["lado"], jd["rot"],
                          acessorios=jd.get("ac"), largura=jd["w"], altura=jd["h"])
            _lan_cache_jogs[chave] = jog
        jog.x = jd["x"]; jog.y = jd["y"]; jog.lado = jd["lado"]; jog.rotulo = jd["rot"]
        spr = jog.obter_sprite_remoto(jd["an"], jd["fr"], jd["vd"])
        tela.blit(spr, (jog.x - cam_x, jog.y - cam_y))
        if jog.rotulo:
            lbl = fonte_hud_peq.render(jog.rotulo, True, (255, 255, 255))
            tela.blit(lbl, (int(jog.x - cam_x + jog.largura // 2 - lbl.get_width() // 2), int(jog.y - cam_y - 18)))
    b = snap.get("b")
    if b is not None:
        if _lan_bola_espelho is None:
            _lan_bola_espelho = Bola(b[0], b[1])
        _lan_bola_espelho.x = b[0]; _lan_bola_espelho.y = b[1]; _lan_bola_espelho.frame_index = b[2]
        _lan_bola_espelho.desenhar(tela, cam_x, cam_y)
    pe, pd = snap.get("pe", 0), snap.get("pd", 0)
    se, sd = snap.get("se", 0), snap.get("sd", 0)
    texto_com_fundo(f"Sets {se} - {sd}   |   {pe} x {pd}", fonte_media, 14)
    st_snap = snap.get("st", "jogando")
    if st_snap == "ponto_marcado":
        msg = "PONTO! (BOLA FORA)" if snap.get("fora") else ("PONTO! (DUPLO TOQUE)" if snap.get("duplo") else "PONTO!")
        texto_com_fundo(msg, fonte_grande, 140)
    elif st_snap == "fim_set":
        texto_com_fundo("FIM DO SET!", fonte_grande, 150)
    elif st_snap == "fim_jogo":
        texto_com_fundo("FIM DE JOGO!", fonte_grande, 150)
    texto_com_fundo("LAN (Wi-Fi)  -  ESC: sair", fonte_hud_peq, ALTURA - 30)


def confirmar_menu_principal():
    global partida_opcao, modo_torneio, modo_treino, modo_evento, quadra_evento, treino_opcao, estado
    som_confirmar_menu.play()
    modo_evento = None
    quadra_evento = None
    if menu_opcao == 0:    # Partida
        partida_opcao = 0
        estado = "menu_partida"
    elif menu_opcao == 1:  # Treino
        modo_torneio = False
        modo_treino = True
        treino_opcao = 0
        estado = "menu_treino"
    else:                  # Loja
        acessorios_preview.clear()
        acessorios_preview.update(acessorios_jogador)
        estado = "loja"

def confirmar_menu_partida():
    global slot_selecionado, modo_torneio, modo_treino, modo_evento, quadra_evento
    global dificuldade_ia_atual, torneio_rodada, evento_opcao, estado
    som_confirmar_menu.play()
    slot_selecionado = 0
    if partida_opcao == 0:    # Partida Rapida -> Local ou LAN
        rapida_opcao = 0
        estado = "menu_rapida"
    elif partida_opcao == 1:  # Torneio
        modo_torneio = True
        modo_treino = False
        modo_evento = None
        quadra_evento = None
        torneio_rodada = 0
        sortear_torneio()
        preparar_rodada_torneio()
        estado = "config_jogadores"
    else:                     # Eventos
        evento_opcao = 0
        estado = "menu_eventos"

def confirmar_menu_rapida():
    global slot_selecionado, modo_torneio, modo_treino, modo_evento, quadra_evento
    global dificuldade_ia_atual, estado
    som_confirmar_menu.play()
    slot_selecionado = 0
    modo_torneio = False
    modo_treino = False
    modo_evento = None
    quadra_evento = None
    dificuldade_ia_atual = DIFICULDADE_IA_PADRAO
    if rapida_opcao == 0:
        estado = "config_jogadores"
    else:
        abrir_menu_lan()

def confirmar_menu_eventos():
    global slot_selecionado, modo_torneio, modo_treino, modo_evento, quadra_evento
    global dificuldade_ia_atual, estado
    som_confirmar_menu.play()
    slot_selecionado = 0
    modo_torneio = False
    modo_treino = False
    dificuldade_ia_atual = DIFICULDADE_IA_PADRAO
    modo_evento = EVENTO_OPCOES[evento_opcao][0]
    if modo_evento == "natal":
        quadra_evento = random.choice(["natal_dia", "natal_noite"])
    elif modo_evento == "halloween":
        quadra_evento = random.choice(["halloween_noite", "halloween_tarde"])
    else:
        quadra_evento = random.choice(["praia_dia", "praia_noite"])
    for slot in config_slots:
        if slot["time"] == "direita":
            slot["ocupante"] = "CPU"
    estado = "config_jogadores"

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

    touch_controls.reset_keys()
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
    global stamina_esquerda, stamina_direita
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
        j.posicao_idx = (len(time_esquerda) - 1) - j.posicao_idx
        j.x_inicial = posicoes_x_esquerda_base[j.posicao_idx]
    for j in time_direita:
        j.lado = "direita"
        j._virado_direita = False
        j.posicao_idx = (len(time_direita) - 1) - j.posicao_idx
        j.x_inicial = posicoes_x_direita_base[j.posicao_idx]

    placar_esquerda = 0
    placar_direita = 0
    stamina_esquerda = 100.0
    stamina_direita = 100.0
    lado_sacando_atual = None
    lado_saque = "direita" if perdedor_estava_esquerda else "esquerda"
    iniciar_saque(lado_saque)

def avancar_fim_jogo():
    global torneio_rodada, estado, moedas_jogador, ultimo_premio_torneio
    som_confirmar_menu.play()
    if modo_torneio:
        sets_jogador = sets_direita if times_trocados_lado else sets_esquerda
        sets_adv     = sets_esquerda if times_trocados_lado else sets_direita
        if sets_jogador > sets_adv:
            ganho = MOEDAS_VITORIA_RODADA_TORNEIO
            torneio_rodada += 1
            if torneio_rodada >= len(roster_torneio_atual):
                ganho += MOEDAS_CAMPEAO_TORNEIO
                moedas_jogador += ganho
                ultimo_premio_torneio = ganho
                salvar_config()
                estado = "torneio_campeao"
            else:
                moedas_jogador += ganho
                ultimo_premio_torneio = ganho
                salvar_config()
                avancar_chave_torneio()
                preparar_rodada_torneio()
                estado = "torneio_apresentacao"
        else:
            estado = "torneio_eliminado"
    else:
        estado = "titulo"

def _humano_ativo():
    for j in time_esquerda + time_direita:
        if j.teclas is teclas_j1:
            return j
    return None

rodando = True
while rodando:
    mouse_pos = _escalar_pos_mouse(pygame.mouse.get_pos())
    touch_controls.update()
    _hum = _humano_ativo()
    _em_partida_ativa = estado in ("jogando", "saque", "saque_normal_anim", "saque_viagem", "treino_espera")
    for evento in pygame.event.get():
        if evento.type == pygame.FINGERDOWN:
            if ANDROID or not _teclado_ou_mouse_detectado:
                modo_touch = True
            _ultimo_toque_ms = pygame.time.get_ticks()
            fx, fy = _escalar_pos_dedo(evento)
            if _em_partida_ativa and modo_touch:
                if BTN_PAUSA_CANTO_RECT.collidepoint(fx, fy):
                    estado_antes_pausa = estado
                    estado = "pausado"
                    continue
                if _hum is not None and touch_controls.handle_fingerdown(fx, fy, evento.finger_id):
                    continue
                if estado == "jogando":
                    lev_h = obter_levantador_humano()
                    if lev_h is not None:
                        ax, ay, tipo_jog = calcular_alvo_mira_mundo(fx, fy, lev_h)
                        lev_h.alvo_levantamento = (ax, ay)
                        lev_h.jogada_planejada = tipo_jog
                        lev_h.ultimo_tipo_levantamento = tipo_jog
                        lev_h._ativar_toque("toque_rapido" if tipo_jog == "central" else "toque_alto", frames=60)
                continue
            else:
                pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (int(fx * REAL_W / LARGURA), int(fy * REAL_H / ALTURA)), "button": 1}))
                continue

        if evento.type == pygame.FINGERMOTION:
            if ANDROID:
                modo_touch = True
            _ultimo_toque_ms = pygame.time.get_ticks()
            if _em_partida_ativa and modo_touch:
                fx, fy = _escalar_pos_dedo(evento)
                touch_controls.handle_fingermotion(fx, fy, evento.finger_id)
            continue

        if evento.type == pygame.FINGERUP:
            if _em_partida_ativa and modo_touch:
                touch_controls.handle_fingerup(evento.finger_id)
            continue
        if evento.type == pygame.QUIT:
            rodando = False

        if evento.type == pygame.MOUSEMOTION:
            if pygame.time.get_ticks() - _ultimo_toque_ms > 250:
                _teclado_ou_mouse_detectado = True
                if modo_touch:
                    modo_touch = False
                    touch_controls.reset_keys()
            mx, my = _escalar_pos_mouse(evento.pos)
            if estado == "menu_principal":
                for i in range(3):
                    if menu_card_rect(i).collidepoint(mx, my):
                        if menu_opcao != i:
                            menu_opcao = i
                            som_bipe_menu.play()
            elif estado == "menu_rapida":
                for i in range(2):
                    if menu_card_rect(i).collidepoint(mx, my):
                        if rapida_opcao != i:
                            rapida_opcao = i
                            som_bipe_menu.play()
            elif estado == "menu_partida":
                for i in range(3):
                    if menu_card_rect(i).collidepoint(mx, my):
                        if partida_opcao != i:
                            partida_opcao = i
                            som_bipe_menu.play()
            elif estado == "menu_eventos":
                for i in range(len(EVENTO_OPCOES)):
                    if menu_card_rect(i).collidepoint(mx, my):
                        if evento_opcao != i:
                            evento_opcao = i
                            som_bipe_menu.play()
            elif estado == "menu_treino":
                for i in range(len(TREINO_OPCOES)):
                    if menu_card_rect(i).collidepoint(mx, my):
                        if treino_opcao != i:
                            treino_opcao = i
                            som_bipe_menu.play()
            elif estado == "configuracoes":
                qtd_cfg = 7 if modo_touch else 6
                for i in range(qtd_cfg):
                    if config_card_rect(i).collidepoint(mx, my):
                        if config_opcao != i:
                            config_opcao = i
                            som_bipe_menu.play()
            elif estado == "config_jogadores":
                navegaveis = slots_navegaveis()
                todos_visiveis = _ORDEM_QUADRA_ESQ + _ORDEM_QUADRA_DIR
                for pos_n, indice_slot in enumerate(navegaveis):
                    pos_vis = todos_visiveis.index(indice_slot)
                    if slot_card_rect(pos_vis).collidepoint(mx, my):
                        if slot_selecionado != pos_n:
                            slot_selecionado = pos_n
                            som_bipe_menu.play()
                        break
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
            if agora_ms - _ultimo_toque_ms > 250:
                _teclado_ou_mouse_detectado = True
                if modo_touch:
                    modo_touch = False
                    touch_controls.reset_keys()
            mx, my = _escalar_pos_mouse(evento.pos)
            if estado == "jogando" and not BTN_PAUSA_CANTO_RECT.collidepoint(mx, my):
                lev_h = obter_levantador_humano()
                if lev_h is not None:
                    ax, ay, tipo_jog = calcular_alvo_mira_mundo(mx, my, lev_h)
                    lev_h.alvo_levantamento = (ax, ay)
                    lev_h.jogada_planejada = tipo_jog
                    lev_h.ultimo_tipo_levantamento = tipo_jog
                    lev_h._ativar_toque("toque_rapido" if tipo_jog == "central" else "toque_alto", frames=60)
                continue
            if agora_ms - ultimo_clique_menu_ms < COOLDOWN_CLIQUE_MENU_MS:
                continue
            estado_antes_clique = estado
            ultimo_clique_menu_ms = agora_ms
            if estado == "titulo":
                som_confirmar_menu.play()
                menu_opcao = 0
                estado = "menu_principal"

            elif estado == "menu_principal":
                if BTN_VOLTAR_RECT.collidepoint(mx, my):
                    estado = "titulo"
                elif BTN_CONFIG_RECT.collidepoint(mx, my):
                    som_confirmar_menu.play()
                    estado_retorno_config = "menu_principal"
                    config_opcao = 0
                    estado = "configuracoes"
                else:
                    for i in range(3):
                        if menu_card_rect(i).collidepoint(mx, my):
                            menu_opcao = i
                            confirmar_menu_principal()
                            break

            elif estado == "menu_partida":
                if BTN_VOLTAR_RECT.collidepoint(mx, my):
                    estado = "menu_principal"
                else:
                    for i in range(3):
                        if menu_card_rect(i).collidepoint(mx, my):
                            partida_opcao = i
                            confirmar_menu_partida()
                            break

            elif estado == "menu_rapida":
                if BTN_VOLTAR_RECT.collidepoint(mx, my):
                    estado = "menu_partida"
                else:
                    for i in range(2):
                        if menu_card_rect(i).collidepoint(mx, my):
                            rapida_opcao = i
                            confirmar_menu_rapida()
                            break

            elif estado == "menu_lan":
                if BTN_VOLTAR_RECT.collidepoint(mx, my):
                    encerrar_rede_lan()
                    estado = "menu_rapida"
                elif LAN_RECT_HOST_NOME.collidepoint(mx, my):
                    lan_campo_ativo = "nome"
                elif LAN_RECT_HOST_SENHA.collidepoint(mx, my):
                    lan_campo_ativo = "senha"
                elif LAN_RECT_CRIAR.collidepoint(mx, my):
                    som_confirmar_menu.play()
                    iniciar_host_lan()
                elif LAN_RECT_CLI_NOME.collidepoint(mx, my):
                    lan_campo_ativo = "entrar_nome"
                elif LAN_RECT_CLI_SENHA.collidepoint(mx, my):
                    lan_campo_ativo = "entrar_senha"
                elif LAN_RECT_ENTRAR.collidepoint(mx, my):
                    som_confirmar_menu.play()
                    conectar_cliente_lan()
                elif lan_descobridor is not None:
                    for idx_s, (nome_s, _, _, tem_pw) in enumerate(lan_descobridor.listar_salas()[:3]):
                        r_s = pygame.Rect(LARGURA // 2 - 260, 362 + idx_s * 44, 520, 38)
                        if r_s.collidepoint(mx, my):
                            lan_entrar_nome = nome_s
                            if tem_pw:
                                lan_campo_ativo = "entrar_senha"
                                lan_erro_msg = "Digite a senha da sala e clique em Entrar."
                            else:
                                conectar_cliente_lan(nome_s, "")
                            break

            elif estado == "lan_lobby_host":
                if BTN_VOLTAR_RECT.collidepoint(mx, my):
                    encerrar_rede_lan()
                    abrir_menu_lan()

            elif estado == "menu_eventos":
                if BTN_VOLTAR_RECT.collidepoint(mx, my):
                    modo_evento = None
                    quadra_evento = None
                    estado = "menu_partida"
                else:
                    for i in range(len(EVENTO_OPCOES)):
                        if menu_card_rect(i).collidepoint(mx, my):
                            evento_opcao = i
                            confirmar_menu_eventos()
                            break

            elif estado == "loja":
                if BTN_VOLTAR_RECT.collidepoint(mx, my):
                    acessorios_preview.clear()
                    acessorios_preview.update(acessorios_jogador)
                    estado = "menu_principal"
                elif acessorios_pendentes_compra() and BTN_COMPRAR_ACESSORIO_RECT.collidepoint(mx, my):
                    if comprar_acessorio_pendente():
                        som_confirmar_menu.play()
                    else:
                        som_bipe_menu.play()
                else:
                    for idx_ac in range(len(OPCOES_ACESSORIOS)):
                        r_ac = loja_card_rect(idx_ac)
                        if r_ac.collidepoint(mx, my):
                            direcao = -1 if mx < r_ac.centerx else 1
                            ciclar_acessorio_jogador(idx_ac, direcao)
                            som_bipe_menu.play()
                            break

            elif estado == "configuracoes":
                if BTN_VOLTAR_RECT.collidepoint(mx, my):
                    som_bipe_menu.play()
                    estado = estado_retorno_config
                else:
                    qtd_cfg = 7 if modo_touch else 6
                    for i in range(qtd_cfg):
                        if config_card_rect(i).collidepoint(mx, my):
                            config_opcao = i
                            alternar_config(i, 1)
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
                    if lan_host is not None:
                        encerrar_rede_lan()
                        estado = "menu_rapida"
                    elif modo_evento is not None:
                        estado = "menu_eventos"
                    else:
                        estado = "menu_rapida" if (not modo_torneio and not modo_treino) else "menu_partida"
                elif BTN_AVANCAR_RECT.collidepoint(mx, my):
                    som_confirmar_menu.play()
                    slot_selecionado = 0
                    estado = "config_cores"
                else:
                    navegaveis = slots_navegaveis()
                    todos_visiveis = _ORDEM_QUADRA_ESQ + _ORDEM_QUADRA_DIR
                    for pos_n, indice_slot in enumerate(navegaveis):
                        pos_vis = todos_visiveis.index(indice_slot)
                        r = slot_card_rect(pos_vis)
                        if r.collidepoint(mx, my):
                            slot_selecionado = pos_n
                            ciclar_ocupante(indice_slot, 1)
                            som_bipe_menu.play()
                            break

            elif estado == "config_cores":
                if BTN_VOLTAR_RECT.collidepoint(mx, my):
                    slot_selecionado = 0
                    estado = "menu_treino" if modo_treino else "config_jogadores"
                elif BTN_AVANCAR_RECT.collidepoint(mx, my):
                    som_confirmar_menu.play()
                    if modo_torneio:
                        quadra_idx = 0  # Ginasio de Escola (Dia)
                        corrigir_conflitos_torneio()
                        estado = "torneio_apresentacao"
                    elif modo_evento is not None:
                        novo_jogo()
                        iniciar_entrada()
                    else:
                        estado = "config_quadra"
                else:
                    cx_jogador = (LARGURA // 2) if (modo_treino or modo_torneio or modo_evento is not None) else (LARGURA // 2 - 200)
                    clicou_seta = False
                    for idx_s in range(len(SETAS_ALTURAS_PREVIEW)):
                        r_esq, r_dir, chave_s, _, _ = seta_acessorio_rects(cx_jogador, idx_s)
                        if r_esq.collidepoint(mx, my):
                            ciclar_acessorio_liberado(chave_s, -1)
                            som_bipe_menu.play()
                            clicou_seta = True
                            break
                        elif r_dir.collidepoint(mx, my):
                            ciclar_acessorio_liberado(chave_s, 1)
                            som_bipe_menu.play()
                            clicou_seta = True
                            break
                    if not clicou_seta:
                        if modo_treino or modo_torneio or modo_evento is not None:
                            areas = [(LARGURA // 2, "esquerda", False)]
                        else:
                            areas = [(LARGURA // 2 - 200, "esquerda", False), (LARGURA // 2 + 200, "direita", False)]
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
                elif BTN_QUADRA_ESQ_RECT.collidepoint(mx, my):
                    ciclar_quadra(-1)
                    som_bipe_menu.play()
                elif BTN_QUADRA_DIR_RECT.collidepoint(mx, my):
                    ciclar_quadra(1)
                    som_bipe_menu.play()
                elif my >= ALTURA - 78:
                    direcao = -1 if mx < LARGURA // 2 else 1
                    ciclar_quadra(direcao)
                    som_bipe_menu.play()

            elif estado == "torneio_apresentacao":
                if BTN_TORNEIO_RESET_RECT.collidepoint(mx, my):
                    if torneio_resets_restantes > 0:
                        torneio_resets_restantes -= 1
                        torneio_rodada = 0
                        sortear_torneio(reset_contagem=False)
                        preparar_rodada_torneio()
                        som_bipe_menu.play()
                elif BTN_TORNEIO_JOGAR_RECT.collidepoint(mx, my):
                    som_confirmar_menu.play()
                    novo_jogo()
                    iniciar_entrada()
                elif BTN_VOLTAR_RECT.collidepoint(mx, my):
                    modo_torneio = False
                    estado = "menu_principal"

            elif estado == "entrada":
                iniciar_saque("esquerda")

            elif estado in ("jogando", "saque", "saque_viagem", "treino_espera"):
                if BTN_PAUSA_CANTO_RECT.collidepoint(mx, my):
                    estado_antes_pausa = estado
                    estado = "pausado"

            elif estado == "pausado":
                if BTN_CONFIG_RECT.collidepoint(mx, my):
                    som_confirmar_menu.play()
                    estado_retorno_config = "pausado"
                    config_opcao = 0
                    estado = "configuracoes"
                elif BTN_PAUSA_CONTINUAR_RECT.collidepoint(mx, my):
                    estado = estado_antes_pausa
                elif BTN_PAUSA_MENU_RECT.collidepoint(mx, my):
                    encerrar_rede_lan()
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
            _teclado_ou_mouse_detectado = True
            if modo_touch:
                modo_touch = False
                touch_controls.reset_keys()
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

            elif estado == "menu_partida":
                if evento.key in (pygame.K_UP, pygame.K_w):
                    partida_opcao = (partida_opcao - 1) % 3
                    som_bipe_menu.play()
                elif evento.key in (pygame.K_DOWN, pygame.K_s):
                    partida_opcao = (partida_opcao + 1) % 3
                    som_bipe_menu.play()
                elif evento.key == pygame.K_ESCAPE:
                    estado = "menu_principal"
                elif evento.key in (pygame.K_SPACE, pygame.K_RETURN):
                    confirmar_menu_partida()

            elif estado == "menu_rapida":
                if evento.key in (pygame.K_UP, pygame.K_w):
                    rapida_opcao = (rapida_opcao - 1) % 2
                    som_bipe_menu.play()
                elif evento.key in (pygame.K_DOWN, pygame.K_s):
                    rapida_opcao = (rapida_opcao + 1) % 2
                    som_bipe_menu.play()
                elif evento.key == pygame.K_ESCAPE:
                    estado = "menu_partida"
                elif evento.key in (pygame.K_SPACE, pygame.K_RETURN):
                    confirmar_menu_rapida()

            elif estado == "menu_lan":
                if evento.key == pygame.K_ESCAPE:
                    encerrar_rede_lan()
                    estado = "menu_rapida"
                elif evento.key == pygame.K_TAB:
                    ordem_c = ["nome", "senha", "entrar_nome", "entrar_senha"]
                    lan_campo_ativo = ordem_c[(ordem_c.index(lan_campo_ativo) + 1) % len(ordem_c)]
                elif evento.key == pygame.K_BACKSPACE:
                    if lan_campo_ativo == "nome":
                        lan_nome_sala = lan_nome_sala[:-1]
                    elif lan_campo_ativo == "senha":
                        lan_senha_sala = lan_senha_sala[:-1]
                    elif lan_campo_ativo == "entrar_nome":
                        lan_entrar_nome = lan_entrar_nome[:-1]
                    else:
                        lan_entrar_senha = lan_entrar_senha[:-1]
                elif evento.key == pygame.K_RETURN:
                    if lan_campo_ativo in ("nome", "senha"):
                        iniciar_host_lan()
                    else:
                        conectar_cliente_lan()
                elif evento.unicode and evento.unicode.isprintable():
                    if lan_campo_ativo == "nome" and len(lan_nome_sala) < 18:
                        lan_nome_sala += evento.unicode
                    elif lan_campo_ativo == "senha" and len(lan_senha_sala) < 12:
                        lan_senha_sala += evento.unicode
                    elif lan_campo_ativo == "entrar_nome" and len(lan_entrar_nome) < 18:
                        lan_entrar_nome += evento.unicode
                    elif lan_campo_ativo == "entrar_senha" and len(lan_entrar_senha) < 12:
                        lan_entrar_senha += evento.unicode

            elif estado == "lan_lobby_host":
                if evento.key == pygame.K_ESCAPE:
                    encerrar_rede_lan()
                    abrir_menu_lan()

            elif estado == "lan_cliente_jogando":
                if evento.key == pygame.K_ESCAPE:
                    encerrar_rede_lan()
                    estado = "menu_rapida"

            elif estado == "menu_eventos":
                if evento.key in (pygame.K_UP, pygame.K_w):
                    evento_opcao = (evento_opcao - 1) % len(EVENTO_OPCOES)
                    som_bipe_menu.play()
                elif evento.key in (pygame.K_DOWN, pygame.K_s):
                    evento_opcao = (evento_opcao + 1) % len(EVENTO_OPCOES)
                    som_bipe_menu.play()
                elif evento.key == pygame.K_ESCAPE:
                    modo_evento = None
                    quadra_evento = None
                    estado = "menu_partida"
                elif evento.key in (pygame.K_SPACE, pygame.K_RETURN):
                    confirmar_menu_eventos()

            elif estado == "loja":
                if evento.key == pygame.K_ESCAPE:
                    acessorios_preview.clear()
                    acessorios_preview.update(acessorios_jogador)
                    estado = "menu_principal"

            elif estado == "configuracoes":
                qtd_cfg = 7 if modo_touch else 6
                if evento.key in (pygame.K_UP, pygame.K_w):
                    config_opcao = (config_opcao - 1) % qtd_cfg
                    som_bipe_menu.play()
                elif evento.key in (pygame.K_DOWN, pygame.K_s):
                    config_opcao = (config_opcao + 1) % qtd_cfg
                    som_bipe_menu.play()
                elif evento.key in (pygame.K_LEFT, pygame.K_a):
                    alternar_config(config_opcao, -1)
                elif evento.key in (pygame.K_RIGHT, pygame.K_d, pygame.K_SPACE, pygame.K_RETURN):
                    alternar_config(config_opcao, 1)
                elif evento.key == pygame.K_ESCAPE:
                    estado = estado_retorno_config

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
                if evento.key in (pygame.K_LEFT, pygame.K_a):
                    slot_selecionado = (slot_selecionado - 1) % len(navegaveis)
                    som_bipe_menu.play()
                elif evento.key in (pygame.K_RIGHT, pygame.K_d):
                    slot_selecionado = (slot_selecionado + 1) % len(navegaveis)
                    som_bipe_menu.play()
                elif evento.key in (pygame.K_UP, pygame.K_w):
                    ciclar_ocupante(navegaveis[slot_selecionado], -1)
                    som_bipe_menu.play()
                elif evento.key in (pygame.K_DOWN, pygame.K_s):
                    ciclar_ocupante(navegaveis[slot_selecionado], 1)
                    som_bipe_menu.play()
                elif evento.key == pygame.K_ESCAPE:
                    estado = "menu_eventos" if modo_evento is not None else "menu_partida"
                elif evento.key in (pygame.K_SPACE, pygame.K_RETURN):
                    som_confirmar_menu.play()
                    slot_selecionado = 0
                    estado = "config_cores"

            elif estado == "config_cores":
                if modo_torneio or modo_treino or modo_evento is not None:
                    # No torneio, treino e eventos só escolhe a cor do próprio time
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
                            quadra_idx = 0  # Ginasio de Escola (Dia)
                            corrigir_conflitos_torneio()
                            estado = "torneio_apresentacao"
                        elif modo_evento is not None:
                            novo_jogo()
                            iniciar_entrada()
                        else:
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
        desenhar_overlay(170, (0, 0, 20))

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

        # Texto piscante "Pressione para comecar"
        if (menu_frame // 30) % 2 == 0:
            press_surf = fonte_media.render("Pressione para comecar", True, (200, 230, 255))
            tela.blit(press_surf, (LARGURA // 2 - press_surf.get_width() // 2, ALTURA // 2 + 20))

    # ============ ESTADO: MENU PRINCIPAL ============
    elif estado == "menu_principal":
        desenhar_quadra()

        desenhar_overlay(165, (0, 0, 20))

        # Titulo menor no topo
        t = fonte_grande.render("VOLLEYBOUND", True, (255, 255, 255))
        tela.blit(t, (LARGURA // 2 - t.get_width() // 2, 60))
        pygame.draw.line(tela, (80, 160, 255),
                         (LARGURA // 2 - 200, 130), (LARGURA // 2 + 200, 130), 2)

        opcoes = ["     Partida     ", "     Treino      ", "      Loja       "]
        descricoes = [
            "Partida Rapida ou Torneio",
            "Pratique saque, ataque e defesa",
            "Compre acessorios com suas moedas",
        ]
        desenhar_lista_cards(opcoes, descricoes, menu_opcao)
        desenhar_hud_moedas()

        desenhar_botao_menu(BTN_VOLTAR_RECT, "< Voltar", BTN_VOLTAR_RECT.collidepoint(mouse_pos))
        desenhar_botao_engrenagem(BTN_CONFIG_RECT, BTN_CONFIG_RECT.collidepoint(mouse_pos))

    # ============ ESTADO: MENU PARTIDA ============
    elif estado == "menu_partida":
        desenhar_quadra()

        desenhar_overlay(165, (0, 0, 20))

        t = fonte_grande.render("MODO DE PARTIDA", True, (255, 255, 255))
        tela.blit(t, (LARGURA // 2 - t.get_width() // 2, 60))
        pygame.draw.line(tela, (80, 160, 255),
                         (LARGURA // 2 - 220, 130), (LARGURA // 2 + 220, 130), 2)

        opcoes_p = ["  Partida Rapida  ", "     Torneio     ", "     Eventos     "]
        descricoes_p = [
            "Jogo livre contra amigos ou bots",
            "Campeonato com multiplas rodadas",
            "Natal, Halloween e Desafio Praia 2x2",
        ]
        desenhar_lista_cards(opcoes_p, descricoes_p, partida_opcao)
        desenhar_hud_moedas(x=LARGURA - 180, y=27)
        desenhar_botao_menu(BTN_VOLTAR_RECT, "< Voltar", BTN_VOLTAR_RECT.collidepoint(mouse_pos))

    # ============ ESTADO: MENU PARTIDA RAPIDA (Local / LAN) ============
    elif estado == "menu_rapida":
        desenhar_quadra()
        desenhar_overlay(165, (0, 0, 20))
        t = fonte_grande.render("PARTIDA RAPIDA", True, (255, 255, 255))
        tela.blit(t, (LARGURA // 2 - t.get_width() // 2, 60))
        pygame.draw.line(tela, (80, 160, 255),
                         (LARGURA // 2 - 220, 130), (LARGURA // 2 + 220, 130), 2)
        opcoes_r = ["  Partida Local  ", "   Partida LAN   "]
        descricoes_r = [
            "Jogue no mesmo dispositivo (vs CPU ou 2 jogadores)",
            "Online PC x PC na mesma rede Wi-Fi",
        ]
        desenhar_lista_cards(opcoes_r, descricoes_r, rapida_opcao)
        desenhar_botao_menu(BTN_VOLTAR_RECT, "< Voltar", BTN_VOLTAR_RECT.collidepoint(mouse_pos))

    # ============ ESTADO: MENU LAN ============
    elif estado == "menu_lan":
        desenhar_quadra()
        desenhar_overlay(175, (0, 0, 20))
        t = fonte_grande.render("PARTIDA LAN (WI-FI)", True, (255, 255, 255))
        tela.blit(t, (LARGURA // 2 - t.get_width() // 2, 38))
        pygame.draw.line(tela, (80, 160, 255),
                         (LARGURA // 2 - 240, 108), (LARGURA // 2 + 240, 108), 2)

        def _desenhar_campo_lan(rect, texto, placeholder, ativo, ocultar=False):
            pygame.draw.rect(tela, (20, 32, 60), rect, border_radius=6)
            pygame.draw.rect(tela, (110, 205, 255) if ativo else (65, 95, 145), rect, 2, border_radius=6)
            shown = ("*" * len(texto)) if (ocultar and texto) else texto
            cor_txt = (255, 255, 255) if shown else (120, 140, 175)
            surf = fonte_pequena.render(shown or placeholder, True, cor_txt)
            tela.blit(surf, (rect.x + 10, rect.centery - surf.get_height() // 2))

        lbl_c = fonte_pequena.render("Criar Sala (Nome e Senha opcional):", True, (185, 220, 255))
        tela.blit(lbl_c, (LAN_RECT_HOST_NOME.x, 124))
        _desenhar_campo_lan(LAN_RECT_HOST_NOME, lan_nome_sala, "Nome da sala", lan_campo_ativo == "nome")
        _desenhar_campo_lan(LAN_RECT_HOST_SENHA, lan_senha_sala, "Senha (opcional)", lan_campo_ativo == "senha", ocultar=True)
        hov_cr = LAN_RECT_CRIAR.collidepoint(mouse_pos)
        pygame.draw.rect(tela, (50, 125, 235) if hov_cr else (35, 90, 185), LAN_RECT_CRIAR, border_radius=6)
        pygame.draw.rect(tela, (100, 195, 255), LAN_RECT_CRIAR, 2, border_radius=6)
        t_cr = fonte_pequena.render("Criar Sala", True, (255, 255, 255))
        tela.blit(t_cr, (LAN_RECT_CRIAR.centerx - t_cr.get_width() // 2, LAN_RECT_CRIAR.centery - t_cr.get_height() // 2))

        lbl_e = fonte_pequena.render("Entrar na Sala (Nome e Senha):", True, (185, 220, 255))
        tela.blit(lbl_e, (LAN_RECT_CLI_NOME.x, 236))
        _desenhar_campo_lan(LAN_RECT_CLI_NOME, lan_entrar_nome, "Nome da sala", lan_campo_ativo == "entrar_nome")
        _desenhar_campo_lan(LAN_RECT_CLI_SENHA, lan_entrar_senha, "Senha", lan_campo_ativo == "entrar_senha", ocultar=True)
        hov_en = LAN_RECT_ENTRAR.collidepoint(mouse_pos)
        pygame.draw.rect(tela, (45, 165, 85) if hov_en else (32, 125, 65), LAN_RECT_ENTRAR, border_radius=6)
        pygame.draw.rect(tela, (100, 235, 140), LAN_RECT_ENTRAR, 2, border_radius=6)
        t_en = fonte_pequena.render("Entrar", True, (255, 255, 255))
        tela.blit(t_en, (LAN_RECT_ENTRAR.centerx - t_en.get_width() // 2, LAN_RECT_ENTRAR.centery - t_en.get_height() // 2))

        salas = lan_descobridor.listar_salas() if lan_descobridor is not None else []
        lbl_s = "Salas no Wi-Fi (clique para selecionar):" if salas else "Procurando salas na rede Wi-Fi..."
        texto_centralizado(lbl_s, fonte_hud_peq, (160, 200, 240), 332)
        for idx_s, (nome_s, _, _, tem_pw) in enumerate(salas[:3]):
            r_s = pygame.Rect(LARGURA // 2 - 260, 362 + idx_s * 44, 520, 38)
            hov_s = r_s.collidepoint(mouse_pos)
            pygame.draw.rect(tela, (45, 95, 185) if hov_s else (25, 42, 78), r_s, border_radius=6)
            pygame.draw.rect(tela, (90, 180, 255), r_s, 1, border_radius=6)
            tag_pw = "  [Com senha]" if tem_pw else "  [Aberta]"
            ts = fonte_pequena.render(f"{nome_s}{tag_pw}", True, (255, 255, 255))
            tela.blit(ts, (r_s.centerx - ts.get_width() // 2, r_s.centery - ts.get_height() // 2))

        if lan_erro_msg:
            texto_centralizado(lan_erro_msg, fonte_pequena, (255, 110, 110), ALTURA - 78)
        desenhar_botao_menu(BTN_VOLTAR_RECT, "< Voltar", BTN_VOLTAR_RECT.collidepoint(mouse_pos))

    # ============ ESTADO: LOBBY HOST LAN ============
    elif estado == "lan_lobby_host":
        desenhar_quadra()
        desenhar_overlay(175, (0, 0, 20))
        t = fonte_grande.render("SALA LAN ABERTA", True, (255, 255, 255))
        tela.blit(t, (LARGURA // 2 - t.get_width() // 2, 120))
        if lan_host is not None:
            texto_centralizado(f"Sala: {lan_host.nome_sala}", fonte_media, (255, 225, 100), 220)
            info_pw = f"Senha: {lan_host.senha}" if lan_host.senha else "Sala aberta (sem senha)"
            texto_centralizado(info_pw, fonte_pequena, (190, 225, 255), 268)
            texto_centralizado("Aguardando o segundo PC conectar...", fonte_media, (180, 215, 255), 320)
            if lan_host.conectado:
                for i_sl, sl in enumerate(config_slots):
                    sl["ocupante"] = "Player 1" if i_sl == 0 else ("Player 2" if i_sl == 3 else "CPU")
                slot_selecionado = 0
                som_confirmar_menu.play()
                estado = "config_jogadores"
        desenhar_botao_menu(BTN_VOLTAR_RECT, "< Cancelar", BTN_VOLTAR_RECT.collidepoint(mouse_pos))

    # ============ ESTADO: CLIENTE LAN JOGANDO ============
    elif estado == "lan_cliente_jogando":
        if lan_cliente is None or not lan_cliente.conectado:
            encerrar_rede_lan()
            lan_erro_msg = "Conexao com o Host encerrada."
            estado = "menu_lan"
        else:
            teclas_cli = pygame.key.get_pressed()
            acoes_cli = [nome for nome, k in teclas_j1.items() if teclas_cli[k]]
            mira_cli = None
            if pygame.mouse.get_pressed()[0]:
                mira_cli = list(_escalar_pos_mouse(pygame.mouse.get_pos()))
            lan_cliente.enviar_input(acoes_cli, mira_cli)
            snap = lan_cliente.obter_estado()
            if snap is not None:
                desenhar_snapshot_lan(snap)
            else:
                desenhar_quadra()
                desenhar_overlay(165, (0, 0, 20))
                texto_centralizado("Conectado ao Host!", fonte_grande, (120, 240, 160), 210)
                texto_centralizado("Aguardando o Host iniciar a partida...", fonte_media, (200, 225, 255), 300)
                texto_centralizado("ESC: sair", fonte_pequena, (150, 180, 220), ALTURA - 50)

    # ============ ESTADO: MENU EVENTOS ============ 
    elif estado == "menu_eventos":
        desenhar_quadra()

        desenhar_overlay(165, (0, 0, 20))

        t = fonte_grande.render("EVENTOS", True, (255, 255, 255))
        tela.blit(t, (LARGURA // 2 - t.get_width() // 2, 60))
        pygame.draw.line(tela, (255, 195, 70),
                         (LARGURA // 2 - 180, 130), (LARGURA // 2 + 180, 130), 2)

        opcoes_ev = [item[1] for item in EVENTO_OPCOES]
        descricoes_ev = [item[2] for item in EVENTO_OPCOES]
        desenhar_lista_cards(opcoes_ev, descricoes_ev, evento_opcao)
        desenhar_hud_moedas(x=LARGURA - 180, y=27)
        desenhar_botao_menu(BTN_VOLTAR_RECT, "< Voltar", BTN_VOLTAR_RECT.collidepoint(mouse_pos))

    # ============ ESTADO: CONFIGURACOES ============
    elif estado == "configuracoes":
        desenhar_quadra()

        desenhar_overlay(175, (0, 0, 20))

        t = fonte_grande.render("CONFIGURACOES", True, (255, 255, 255))
        tela.blit(t, (LARGURA // 2 - t.get_width() // 2, 60))
        pygame.draw.line(tela, (80, 160, 255),
                         (LARGURA // 2 - 210, 130), (LARGURA // 2 + 210, 130), 2)

        itens_cfg = [
            ("Sons do Jogo", "Musica e efeitos sonoros", "LIGADO" if config_sons else "DESLIGADO", (40, 170, 80) if config_sons else (175, 50, 50)),
            ("Preparo para Ataque", "Passada em 3 toques antes de pular", "LIGADO" if config_preparo_ataque else "DESLIGADO", (40, 170, 80) if config_preparo_ataque else (175, 50, 50)),
            ("Assistencia na Recepcao", "Segurar Recepcao anda ate a bola no seu lado", "LIGADO" if config_assist_recepcao else "DESLIGADO", (40, 170, 80) if config_assist_recepcao else (175, 50, 50)),
            ("Pontos por Set", "Pontuacao necessaria para fechar o set", f"{PONTOS_POR_SET} PTS", (45, 115, 210)),
            ("Sets para Vencer", "Quantidade de sets da partida", "1 SET" if SETS_PARA_VENCER == 1 else f"MELHOR DE {SETS_PARA_VENCER * 2 - 1}", (45, 115, 210)),
            ("Taxa de Quadros", "60 FPS fluido ou 30 FPS economico", f"{CONFIG_FPS} FPS", (40, 160, 120) if CONFIG_FPS == 30 else (45, 115, 210)),
        ]
        if modo_touch:
            itens_cfg.append(
                ("Levantador (Celular)", "Basico: botoes fixos | Avancado: arrastar mira", config_lev_mobile.upper(), (180, 110, 40) if config_lev_mobile == "avancado" else (45, 115, 210))
            )
        if config_opcao >= len(itens_cfg):
            config_opcao = 0
        for i, (titulo_c, desc_c, estado_txt, cor_pill) in enumerate(itens_cfg):
            selecionado = (i == config_opcao)
            r = config_card_rect(i)
            card = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
            card.fill((40, 100, 220, 180) if selecionado else (20, 30, 60, 150))
            tela.blit(card, r.topleft)
            borda_cor = (80, 180, 255) if selecionado else (60, 80, 120)
            pygame.draw.rect(tela, borda_cor, r, 2, border_radius=4)

            lbl_s = fonte_pequena.render(titulo_c, True, (255, 255, 255) if selecionado else (180, 200, 230))
            tela.blit(lbl_s, (r.x + 20, r.y + 10))
            dsc_s = fonte_hud_peq.render(desc_c, True, (180, 210, 255) if selecionado else (115, 135, 170))
            tela.blit(dsc_s, (r.x + 20, r.y + 36))

            pill_r = pygame.Rect(r.right - 155, r.y + 14, 138, 34)
            pygame.draw.rect(tela, cor_pill, pill_r, border_radius=6)
            pygame.draw.rect(tela, (255, 255, 255), pill_r, 1, border_radius=6)
            st_s = fonte_hud_peq.render(estado_txt, True, (255, 255, 255))
            tela.blit(st_s, (pill_r.centerx - st_s.get_width() // 2, pill_r.centery - st_s.get_height() // 2))

        desenhar_botao_menu(BTN_VOLTAR_RECT, "< Voltar", BTN_VOLTAR_RECT.collidepoint(mouse_pos))

    # ============ ESTADO: MENU TREINO ============
    elif estado == "menu_treino":
        desenhar_quadra()

        desenhar_overlay(165, (0, 0, 20))

        t = fonte_grande.render("MODO TREINO", True, (255, 255, 255))
        tela.blit(t, (LARGURA // 2 - t.get_width() // 2, 60))
        pygame.draw.line(tela, (80, 160, 255),
                         (LARGURA // 2 - 200, 130), (LARGURA // 2 + 200, 130), 2)

        opcoes = [item[1] for item in TREINO_OPCOES]
        descricoes = [item[2] for item in TREINO_OPCOES]
        desenhar_lista_cards(opcoes, descricoes, treino_opcao)

        desenhar_botao_menu(BTN_VOLTAR_RECT, "< Voltar", BTN_VOLTAR_RECT.collidepoint(mouse_pos))

    # ============ ESTADO: CONFIG JOGADORES (Quadra estilo The Spike) ============
    elif estado == "config_jogadores":
        desenhar_quadra()

        desenhar_overlay(180, (8, 12, 24))

        t_title = fonte_grande.render("ESCOLHA OS JOGADORES", True, (255, 255, 255))
        tela.blit(t_title, (LARGURA // 2 - t_title.get_width() // 2, 35))
        pygame.draw.line(tela, (80, 160, 255),
                         (LARGURA // 2 - 280, 110), (LARGURA // 2 + 280, 110), 2)

        # Quadra em perspectiva no centro da tela
        quadra_pts = [(115, 285), (LARGURA - 115, 285), (LARGURA - 55, 415), (55, 415)]
        pygame.draw.polygon(tela, (235, 115, 92), quadra_pts)
        pygame.draw.polygon(tela, (255, 255, 255), quadra_pts, 4)
        # Linha central (rede) e linhas dos 3 metros
        pygame.draw.line(tela, (255, 255, 255), (LARGURA // 2, 285), (LARGURA // 2, 415), 3)
        pygame.draw.line(tela, (255, 235, 225), (395, 285), (375, 415), 2)
        pygame.draw.line(tela, (255, 235, 225), (LARGURA - 395, 285), (LARGURA - 375, 415), 2)
        # Poste / fita sutil da rede no centro
        pygame.draw.line(tela, (210, 220, 240), (LARGURA // 2, 252), (LARGURA // 2, 415), 3)

        CORES_PAPEL = {
            "ponteiro":   ((235, 145, 35), (140, 75, 10)),
            "levantador": ((45, 135, 240), (15, 65, 140)),
            "central":    ((240, 200, 40), (145, 110, 10)),
        }
        navegaveis = slots_navegaveis()
        todos_visiveis = _ORDEM_QUADRA_ESQ + _ORDEM_QUADRA_DIR
        for pos, indice_slot in enumerate(todos_visiveis):
            slot = config_slots[indice_slot]
            if modo_evento == "praia_2x2" and slot["papel"] == "central":
                continue
            editavel = indice_slot in navegaveis
            selecionado = editavel and (navegaveis[slot_selecionado] == indice_slot)
            cx = _POS_X_TOKENS_QUADRA[pos]
            cy = _TOKEN_Y_QUADRA
            cor_circ, cor_ico = CORES_PAPEL[slot["papel"]]
            if not editavel:
                cor_circ = (90, 100, 120)
                cor_ico = (55, 65, 80)

            # Sombra no chao da quadra
            pygame.draw.ellipse(tela, (150, 65, 50), (cx - 24, cy + 30, 48, 12))
            if selecionado:
                pygame.draw.circle(tela, (255, 255, 255), (cx, cy), _TOKEN_RAIO + 5, 3)

            # Token circular da posicao
            pygame.draw.circle(tela, cor_circ, (cx, cy), _TOKEN_RAIO)
            pygame.draw.circle(tela, (255, 255, 255), (cx, cy), _TOKEN_RAIO, 2)

            # Icone simples do papel (PON / LEV / CEN)
            sigla = ROTULOS_PAPEL[slot["papel"]]
            s_surf = fonte_pequena.render(sigla, True, (255, 255, 255) if editavel else (180, 190, 205))
            tela.blit(s_surf, (cx - s_surf.get_width() // 2, cy - s_surf.get_height() // 2))

            # Badge no canto superior direito quando e Player 1 ou Player 2
            ocup = slot["ocupante"]
            if ocup in ("Player 1", "Player 2"):
                tag = "P1" if ocup == "Player 1" else "P2"
                cor_tag = (45, 130, 245) if ocup == "Player 1" else (225, 55, 55)
                bx, by = cx + 22, cy - 24
                pygame.draw.circle(tela, (255, 255, 255), (bx, by), 15)
                pygame.draw.circle(tela, cor_tag, (bx, by), 13)
                t_tag = fonte_hud_peq.render(tag, True, (255, 255, 255))
                tela.blit(t_tag, (bx - t_tag.get_width() // 2, by - t_tag.get_height() // 2))

            # Pilula com nome do ocupante embaixo do token
            lbl_ocup = "P1" if ocup == "Player 1" else ("P2" if ocup == "Player 2" else "CPU")
            cor_pill = (45, 130, 245) if ocup == "Player 1" else ((225, 55, 55) if ocup == "Player 2" else (245, 245, 250))
            cor_txt_p = (255, 255, 255) if ocup != "CPU" else (25, 30, 45)
            pill = pygame.Rect(cx - 38, cy + 40, 76, 24)
            pygame.draw.rect(tela, cor_pill if editavel else (70, 80, 95), pill, border_radius=12)
            pygame.draw.rect(tela, (255, 255, 255) if selecionado else (160, 175, 200), pill, 2 if selecionado else 1, border_radius=12)
            o_surf = fonte_hud_peq.render(lbl_ocup, True, cor_txt_p if editavel else (170, 180, 195))
            tela.blit(o_surf, (pill.centerx - o_surf.get_width() // 2, pill.centery - o_surf.get_height() // 2))

        slot_atual = config_slots[navegaveis[slot_selecionado]]
        info_txt = f"Selecionado: {NOMES_PAPEIS[slot_atual['papel']]} ({'Time Esquerda' if slot_atual['time'] == 'esquerda' else 'Time Direita'})  -  {slot_atual['ocupante']}"
        texto_centralizado(info_txt, fonte_media, (255, 230, 120), ALTURA - 115)
        desenhar_botao_menu(BTN_VOLTAR_RECT, "< Voltar", BTN_VOLTAR_RECT.collidepoint(mouse_pos))
        desenhar_botao_menu(BTN_AVANCAR_RECT, "Continuar >", BTN_AVANCAR_RECT.collidepoint(mouse_pos),
                            cor_base=(30, 110, 60, 205), cor_hover=(45, 165, 90, 230), cor_borda=(80, 230, 130))

    # ============ ESTADO: CONFIG CORES ============
    elif estado == "config_cores":
        desenhar_quadra()

        desenhar_overlay(165, (0, 0, 20))

        t_title = fonte_grande.render("ESCOLHA AS CORES", True, (255, 255, 255))
        tela.blit(t_title, (LARGURA // 2 - t_title.get_width() // 2, 35))
        pygame.draw.line(tela, (80, 160, 255),
                         (LARGURA // 2 - 240, 108), (LARGURA // 2 + 240, 108), 2)

        if modo_treino or modo_torneio or modo_evento is not None:
            preview_esq = obter_preview(CORES_DISPONIVEIS[cor_time_esquerda_idx], acessorios_jogador)
            cx = LARGURA // 2
            s = fonte_pequena.render("Seu Time", True, (180, 210, 255))
            tela.blit(s, (cx - s.get_width() // 2, 122))
            tela.blit(preview_esq, (cx - preview_esq.get_width() // 2, 148))
            yc = 305
            card = pygame.Surface((240, 45), pygame.SRCALPHA)
            card.fill((40, 100, 220, 180))
            tela.blit(card, (cx - 120, yc))
            pygame.draw.rect(tela, (80, 180, 255), (cx - 120, yc, 240, 45), 2, border_radius=4)
            cor_chave = CORES_DISPONIVEIS[cor_time_esquerda_idx]
            cor_nome = NOMES_CORES[cor_chave]
            ns = fonte_media.render(f"<  {cor_nome}  >", True, (255, 255, 255))
            tela.blit(ns, (cx - ns.get_width() // 2, yc + 10))
            est_nome = PERFIL_TIME.get(cor_chave, ("Equilibrado",))[0]
            es = fonte_pequena.render(est_nome, True, (255, 220, 120))
            tela.blit(es, (cx - es.get_width() // 2, yc + 56))
        else:
            preview_esq = obter_preview(CORES_DISPONIVEIS[cor_time_esquerda_idx], acessorios_jogador)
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
                cor_chave = CORES_DISPONIVEIS[cidx]
                cor_nome = NOMES_CORES[cor_chave]
                cor_t = (255, 255, 255) if (sel and not locked) else (130, 150, 180)
                ns = fonte_media.render(f"{prefix}{cor_nome}", True, cor_t)
                tela.blit(ns, (cx - ns.get_width() // 2, yc + 10))
                est_nome = PERFIL_TIME.get(cor_chave, ("Equilibrado",))[0]
                es = fonte_pequena.render(est_nome, True, (255, 220, 120) if not locked else (130, 150, 180))
                tela.blit(es, (cx - es.get_width() // 2, yc + 56))

        # Setas na altura de cada acessorio no boneco (equipa apenas os liberados)
        cx_jogador = (LARGURA // 2) if (modo_treino or modo_torneio or modo_evento is not None) else (LARGURA // 2 - 200)
        for idx_s in range(len(SETAS_ALTURAS_PREVIEW)):
            r_esq, r_dir, chave_s, titulo_s, cy_s = seta_acessorio_rects(cx_jogador, idx_s)
            liberados = acessorio_liberados_opcoes(chave_s)
            tem_item = len(liberados) > 1
            for r_btn, txt_btn in [(r_esq, "<"), (r_dir, ">")]:
                hov = r_btn.collidepoint(mouse_pos)
                cor_f = (45, 110, 220) if (hov and tem_item) else ((28, 45, 85) if tem_item else (22, 28, 45))
                cor_b = (110, 200, 255) if (hov and tem_item) else ((75, 115, 175) if tem_item else (50, 60, 80))
                pygame.draw.rect(tela, cor_f, r_btn, border_radius=4)
                pygame.draw.rect(tela, cor_b, r_btn, 1, border_radius=4)
                ts = fonte_pequena.render(txt_btn, True, (255, 255, 255) if tem_item else (95, 105, 125))
                tela.blit(ts, (r_btn.centerx - ts.get_width() // 2, r_btn.centery - ts.get_height() // 2))
            val_eq = acessorios_jogador.get(chave_s)
            lbl_s = f"{titulo_s}: {val_eq.capitalize()}" if val_eq else (titulo_s if tem_item else f"{titulo_s} (Loja)")
            t_lbl = fonte_hud_peq.render(lbl_s, True, (200, 225, 255) if tem_item else (110, 125, 150))
            tela.blit(t_lbl, (r_esq.x - t_lbl.get_width() - 8, cy_s - t_lbl.get_height() // 2))

        desenhar_botao_menu(BTN_VOLTAR_RECT, "< Voltar", BTN_VOLTAR_RECT.collidepoint(mouse_pos))
        desenhar_botao_menu(BTN_AVANCAR_RECT, "Continuar >", BTN_AVANCAR_RECT.collidepoint(mouse_pos),
                            cor_base=(30, 110, 60, 205), cor_hover=(45, 165, 90, 230), cor_borda=(80, 230, 130))

    # ============ ESTADO: LOJA DE ACESSORIOS ============
    elif estado == "loja":
        desenhar_quadra()

        desenhar_overlay(175, (0, 0, 20))

        t_loja = fonte_grande.render("LOJA DE ACESSORIOS", True, (255, 255, 255))
        tela.blit(t_loja, (LARGURA // 2 - t_loja.get_width() // 2, 35))
        pygame.draw.line(tela, (240, 195, 65),
                         (LARGURA // 2 - 260, 108), (LARGURA // 2 + 260, 108), 2)
        desenhar_hud_moedas()

        # Preview do jogador a esquerda
        cor_prev = CORES_DISPONIVEIS[cor_time_esquerda_idx]
        preview_loja = obter_preview(cor_prev, acessorios_preview)
        cx_prev = 250
        s_prev = fonte_media.render("Seu Visual", True, (180, 210, 255))
        tela.blit(s_prev, (cx_prev - s_prev.get_width() // 2, 145))
        tela.blit(preview_loja, (cx_prev - preview_loja.get_width() // 2, 195))

        # Lista de acessorios para comprar/visualizar a direita
        for idx_ac, (chave_ac, titulo_ac, _) in enumerate(OPCOES_ACESSORIOS):
            r_ac = loja_card_rect(idx_ac)
            hover_ac = r_ac.collidepoint(mouse_pos)
            val_ac = acessorios_preview.get(chave_ac)
            comprado = acessorio_esta_comprado(chave_ac, val_ac)
            card_ac = pygame.Surface((r_ac.width, r_ac.height), pygame.SRCALPHA)
            if not comprado:
                card_ac.fill((75, 58, 25, 210) if hover_ac else (48, 38, 18, 190))
            else:
                card_ac.fill((40, 95, 195, 205) if hover_ac else (22, 36, 72, 185))
            tela.blit(card_ac, r_ac.topleft)
            borda_ac = (245, 200, 70) if not comprado else ((100, 190, 255) if hover_ac else (70, 105, 160))
            pygame.draw.rect(tela, borda_ac, r_ac, 2, border_radius=6)
            nome_val = val_ac.capitalize() if val_ac else "Nenhum"
            if val_ac is None:
                sufixo = ""
            elif comprado:
                sufixo = "  [Liberado]"
            else:
                sufixo = f"  ({PRECOS_ACESSORIOS[chave_ac]}$)"
            txt_ac = fonte_media.render(f"{titulo_ac}: < {nome_val} >{sufixo}", True, (255, 255, 255) if comprado else (255, 225, 110))
            tela.blit(txt_ac, (r_ac.centerx - txt_ac.get_width() // 2, r_ac.centery - txt_ac.get_height() // 2))

        pendentes = acessorios_pendentes_compra()
        if pendentes:
            preco_total = sum(p[3] for p in pendentes)
            pode_comprar = moedas_jogador >= preco_total
            hover_c = BTN_COMPRAR_ACESSORIO_RECT.collidepoint(mouse_pos)
            cor_btn_c = (45, 160, 75) if pode_comprar else (110, 50, 50)
            if hover_c and pode_comprar:
                cor_btn_c = (65, 195, 95)
            pygame.draw.rect(tela, cor_btn_c, BTN_COMPRAR_ACESSORIO_RECT, border_radius=6)
            pygame.draw.rect(tela, (255, 225, 110) if pode_comprar else (180, 100, 100), BTN_COMPRAR_ACESSORIO_RECT, 2, border_radius=6)
            if len(pendentes) == 1:
                lbl_btn = f"Comprar {pendentes[0][1]} ({preco_total}$)" if pode_comprar else f"Faltam {preco_total - moedas_jogador}$"
            else:
                lbl_btn = f"Comprar {len(pendentes)} itens ({preco_total}$)" if pode_comprar else f"Faltam {preco_total - moedas_jogador}$ ({len(pendentes)} itens)"
            t_btn = fonte_pequena.render(lbl_btn, True, (255, 255, 255))
            tela.blit(t_btn, (BTN_COMPRAR_ACESSORIO_RECT.centerx - t_btn.get_width() // 2,
                              BTN_COMPRAR_ACESSORIO_RECT.centery - t_btn.get_height() // 2))

        desenhar_botao_menu(BTN_VOLTAR_RECT, "< Voltar", BTN_VOLTAR_RECT.collidepoint(mouse_pos))
        texto_centralizado("Ganhe moedas no Torneio para desbloquear novos acessorios",
                           fonte_pequena, (150, 180, 220), ALTURA - 38)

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

        desenhar_botao_menu(BTN_QUADRA_ESQ_RECT, "<", BTN_QUADRA_ESQ_RECT.collidepoint(mouse_pos))
        desenhar_botao_menu(BTN_QUADRA_DIR_RECT, ">", BTN_QUADRA_DIR_RECT.collidepoint(mouse_pos))

        bar_baixo = pygame.Surface((LARGURA, 78))
        bar_baixo.set_alpha(185)
        bar_baixo.fill((0, 0, 20))
        tela.blit(bar_baixo, (0, ALTURA - 78))
        nome_atual = NOMES_QUADRAS[QUADRAS_DISPONIVEIS[quadra_idx]]
        t_nome = fonte_media.render(nome_atual, True, (255, 255, 255))
        tela.blit(t_nome, (LARGURA // 2 - t_nome.get_width() // 2, ALTURA - 52))
        desenhar_botao_menu(BTN_VOLTAR_RECT, "< Voltar", BTN_VOLTAR_RECT.collidepoint(mouse_pos))
        label_avancar = "Treinar >" if modo_treino else ("Continuar >" if modo_torneio else "Comecar >")
        desenhar_botao_menu(BTN_AVANCAR_RECT, label_avancar, BTN_AVANCAR_RECT.collidepoint(mouse_pos),
                            cor_base=(30, 110, 60, 205), cor_hover=(45, 165, 90, 230), cor_borda=(80, 230, 130))

    # ============ ESTADO: TORNEIO - APRESENTACAO DA RODADA (Chaveamento estilo The Spike) ============
    elif estado == "torneio_apresentacao":
        desenhar_quadra()

        desenhar_overlay(190, (10, 14, 24))

        fases = ["QUARTAS DE FINAL", "SEMIFINAL", "FINAL"]
        fase_atual = fases[min(torneio_rodada, len(fases) - 1)]

        # Cabecalho discreto e tag da fase no canto superior direito
        t_title = fonte_media.render("TORNEIO", True, (255, 255, 255))
        tela.blit(t_title, (LARGURA // 2 - t_title.get_width() // 2, 18))
        tier_rect = pygame.Rect(LARGURA - 235, 18, 208, 40)
        pygame.draw.rect(tela, (20, 26, 40), tier_rect, border_radius=6)
        pygame.draw.rect(tela, (90, 110, 145), tier_rect, 1, border_radius=6)
        tier_s = fonte_pequena.render(fase_atual, True, (250, 205, 70))
        tela.blit(tier_s, (tier_rect.centerx - tier_s.get_width() // 2, tier_rect.centery - tier_s.get_height() // 2))

        # Badge do adversario atual e estilo no topo direito
        adv_atual = roster_torneio_atual[torneio_rodada] if torneio_rodada < len(roster_torneio_atual) else None
        if adv_atual:
            estilo_adv = PERFIL_TIME.get(adv_atual["cor"], ("Equilibrado",))[0]
            est_s = fonte_hud_peq.render(f"Adversario: {adv_atual['nome']} ({estilo_adv})", True, (185, 215, 255))
            tela.blit(est_s, (LARGURA - est_s.get_width() - 28, 64))
        cor_ouro = (235, 175, 55)
        cor_cinza = (105, 115, 135)
        w_slot = 185

        # Coordenadas Y dos 8 slots das Quartas
        q_ys = [98, 140, 206, 248, 344, 386, 452, 494]
        x_q = 42
        for idx, qy in enumerate(q_ys):
            time_q = chave_quartas[idx] if idx < len(chave_quartas) else None
            ativo_q = (torneio_rodada == 0 and idx in (0, 1))
            cor_linha = cor_ouro if (ativo_q or (time_q and time_q.get("jogador"))) else (180, 145, 70)
            pygame.draw.line(tela, cor_linha, (x_q, qy), (x_q + w_slot, qy), 2)
            if time_q:
                if time_q.get("jogador"):
                    pygame.draw.circle(tela, (250, 210, 60), (x_q - 11, qy - 12), 4)
                    cor_nm = (255, 245, 200)
                else:
                    cor_nm = (225, 230, 240) if torneio_rodada == 0 else (150, 160, 180)
                nm_s = fonte_hud_peq.render(time_q["nome"], True, cor_nm)
                tela.blit(nm_s, (x_q + 2, qy - 20))

        # Conectores Quartas -> Semis
        x_s = 285
        w_semi = 175
        s_ys = [120, 226, 366, 472]
        mid_s_ys = [173, 419]
        for p in range(4):
            y_a, y_b = q_ys[p * 2], q_ys[p * 2 + 1]
            ym = (y_a + y_b) // 2
            pygame.draw.line(tela, cor_cinza, (x_q + w_slot, y_a), (x_q + w_slot + 22, y_a), 1)
            pygame.draw.line(tela, cor_cinza, (x_q + w_slot, y_b), (x_q + w_slot + 22, y_b), 1)
            pygame.draw.line(tela, cor_cinza, (x_q + w_slot + 22, y_a), (x_q + w_slot + 22, y_b), 1)
            pygame.draw.line(tela, cor_cinza, (x_q + w_slot + 22, ym), (x_s, s_ys[p]), 1)

        for idx, sy in enumerate(s_ys):
            time_s = chave_semis[idx] if idx < len(chave_semis) else None
            cor_linha = cor_ouro if (time_s is not None or torneio_rodada >= 1) else (150, 120, 60)
            pygame.draw.line(tela, cor_linha, (x_s, sy), (x_s + w_semi, sy), 2)
            if time_s:
                if time_s.get("jogador"):
                    pygame.draw.circle(tela, (250, 210, 60), (x_s - 10, sy - 12), 4)
                    cor_nm = (255, 245, 200)
                else:
                    cor_nm = (225, 230, 240)
                nm_s = fonte_hud_peq.render(time_s["nome"], True, cor_nm)
                tela.blit(nm_s, (x_s + 2, sy - 20))

        # Conectores Semis -> Final
        x_f = 520
        w_fin = 175
        f_ys = [245, 345]
        for p in range(2):
            y_a, y_b = s_ys[p * 2], s_ys[p * 2 + 1]
            ym = (y_a + y_b) // 2
            pygame.draw.line(tela, cor_cinza, (x_s + w_semi, y_a), (x_s + w_semi + 22, y_a), 1)
            pygame.draw.line(tela, cor_cinza, (x_s + w_semi, y_b), (x_s + w_semi + 22, y_b), 1)
            pygame.draw.line(tela, cor_cinza, (x_s + w_semi + 22, y_a), (x_s + w_semi + 22, y_b), 1)
            pygame.draw.line(tela, cor_cinza, (x_s + w_semi + 22, ym), (x_f, f_ys[p]), 1)

        for idx, fy in enumerate(f_ys):
            time_f = chave_final[idx] if idx < len(chave_final) else None
            cor_linha = cor_ouro if (time_f is not None or torneio_rodada >= 2) else (150, 120, 60)
            pygame.draw.line(tela, cor_linha, (x_f, fy), (x_f + w_fin, fy), 2)
            if time_f:
                if time_f.get("jogador"):
                    pygame.draw.circle(tela, (250, 210, 60), (x_f - 10, fy - 12), 4)
                    cor_nm = (255, 245, 200)
                else:
                    cor_nm = (225, 230, 240)
                nm_s = fonte_hud_peq.render(time_f["nome"], True, cor_nm)
                tela.blit(nm_s, (x_f + 2, fy - 20))

        # Conector Final -> Trofeu
        pygame.draw.line(tela, cor_cinza, (x_f + w_fin, f_ys[0]), (x_f + w_fin + 22, f_ys[0]), 1)
        pygame.draw.line(tela, cor_cinza, (x_f + w_fin, f_ys[1]), (x_f + w_fin + 22, f_ys[1]), 1)
        pygame.draw.line(tela, cor_cinza, (x_f + w_fin + 22, f_ys[0]), (x_f + w_fin + 22, f_ys[1]), 1)

        # --- Trofeu desenhado na direita ---
        tcx, tcy = 890, 280
        # Ramos de louro estilizados
        for ang_deg in range(-55, 56, 22):
            ang = math.radians(ang_deg)
            lx = int(tcx - 62 - math.cos(ang) * 26)
            rx = int(tcx + 62 + math.cos(ang) * 26)
            ly = int(tcy + math.sin(ang) * 72)
            pygame.draw.ellipse(tela, (240, 242, 248), (lx - 10, ly - 5, 20, 10))
            pygame.draw.ellipse(tela, (240, 242, 248), (rx - 10, ly - 5, 20, 10))
        # Taca
        pygame.draw.ellipse(tela, (255, 255, 255), (tcx - 58, tcy - 52, 24, 44), 4)
        pygame.draw.ellipse(tela, (255, 255, 255), (tcx + 34, tcy - 52, 24, 44), 4)
        pygame.draw.polygon(tela, (255, 255, 255), [(tcx - 42, tcy - 58), (tcx + 42, tcy - 58), (tcx + 26, tcy + 6), (tcx - 26, tcy + 6)])
        pygame.draw.rect(tela, (255, 255, 255), (tcx - 8, tcy + 6, 16, 24))
        pygame.draw.rect(tela, (255, 255, 255), (tcx - 32, tcy + 30, 64, 14), border_radius=3)

        # --- Botoes inferiores direitos: Resetar Chave + Iniciar Partida ---
        rst_lbl = fonte_hud_peq.render(f"Resetar Chave {torneio_resets_restantes}/2", True, (220, 225, 235))
        tela.blit(rst_lbl, (BTN_TORNEIO_RESET_RECT.centerx - rst_lbl.get_width() // 2, BTN_TORNEIO_RESET_RECT.y - 20))
        hover_rst = BTN_TORNEIO_RESET_RECT.collidepoint(mouse_pos) and torneio_resets_restantes > 0
        surf_rst = pygame.Surface((BTN_TORNEIO_RESET_RECT.w, BTN_TORNEIO_RESET_RECT.h), pygame.SRCALPHA)
        surf_rst.fill((45, 70, 115, 220) if hover_rst else (20, 26, 40, 200))
        tela.blit(surf_rst, BTN_TORNEIO_RESET_RECT.topleft)
        pygame.draw.rect(tela, (150, 175, 215) if torneio_resets_restantes > 0 else (70, 80, 95),
                         BTN_TORNEIO_RESET_RECT, 2, border_radius=6)
        rcx, rcy = BTN_TORNEIO_RESET_RECT.center
        pygame.draw.arc(tela, (255, 255, 255) if torneio_resets_restantes > 0 else (120, 125, 135),
                        (rcx - 14, rcy - 14, 28, 28), 0.5, 5.4, 3)

        hover_jgr = BTN_TORNEIO_JOGAR_RECT.collidepoint(mouse_pos)
        surf_jgr = pygame.Surface((BTN_TORNEIO_JOGAR_RECT.w, BTN_TORNEIO_JOGAR_RECT.h), pygame.SRCALPHA)
        surf_jgr.fill((40, 90, 55, 230) if hover_jgr else (20, 26, 40, 210))
        tela.blit(surf_jgr, BTN_TORNEIO_JOGAR_RECT.topleft)
        pygame.draw.rect(tela, (250, 205, 70) if hover_jgr else (180, 155, 80), BTN_TORNEIO_JOGAR_RECT, 2, border_radius=6)
        jcx, jcy = BTN_TORNEIO_JOGAR_RECT.centerx, BTN_TORNEIO_JOGAR_RECT.y + 24
        pygame.draw.line(tela, (255, 255, 255), (jcx - 12, jcy - 10), (jcx + 12, jcy + 10), 4)
        pygame.draw.line(tela, (255, 255, 255), (jcx - 12, jcy + 10), (jcx + 12, jcy - 10), 4)
        j_txt = fonte_pequena.render("Iniciar Partida", True, (250, 205, 70))
        tela.blit(j_txt, (BTN_TORNEIO_JOGAR_RECT.centerx - j_txt.get_width() // 2, BTN_TORNEIO_JOGAR_RECT.bottom - 26))

        desenhar_botao_menu(BTN_VOLTAR_RECT, "< Voltar", BTN_VOLTAR_RECT.collidepoint(mouse_pos))

    # ============ ESTADO: TORNEIO - CAMPEAO ============
    elif estado == "torneio_campeao":
        desenhar_quadra()

        desenhar_overlay(165, (0, 0, 20))

        sombra = fonte_grande.render("CAMPEAO DO TORNEIO!", True, (100, 70, 0))
        tela.blit(sombra, (LARGURA // 2 - sombra.get_width() // 2 + 3, ALTURA // 2 - 95 + 3))
        t_champ = fonte_grande.render("CAMPEAO DO TORNEIO!", True, (255, 215, 60))
        tela.blit(t_champ, (LARGURA // 2 - t_champ.get_width() // 2, ALTURA // 2 - 95))
        pygame.draw.line(tela, (220, 180, 0),
                         (LARGURA // 2 - 240, ALTURA // 2 - 22), (LARGURA // 2 + 240, ALTURA // 2 - 22), 2)
        txt = fonte_media.render("Voce venceu todos os adversarios!", True, (200, 220, 255))
        tela.blit(txt, (LARGURA // 2 - txt.get_width() // 2, ALTURA // 2 + 5))
        txt_m = fonte_media.render(f"+{ultimo_premio_torneio} moedas! Saldo: {moedas_jogador}", True, (255, 225, 100))
        tela.blit(txt_m, (LARGURA // 2 - txt_m.get_width() // 2, ALTURA // 2 + 45))
        if (menu_frame // 30) % 2 == 0:
            press = fonte_pequena.render("Pressione ESPACO para voltar ao titulo", True, (180, 210, 255))
            tela.blit(press, (LARGURA // 2 - press.get_width() // 2, ALTURA // 2 + 95))

    # ============ ESTADO: TORNEIO - ELIMINADO ============
    elif estado == "torneio_eliminado":
        desenhar_quadra()

        desenhar_overlay(165, (0, 0, 20))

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

    _substeps = 2 if (CONFIG_FPS == 30 and estado in ("entrada", "saque", "saque_normal_anim", "saque_viagem", "jogando", "treino_espera", "ponto_marcado")) else 1
    for _sub in range(_substeps):
        # ============ ESTADO: ENTRADA DOS TIMES EM QUADRA ============
        if estado == "entrada":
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

                if j.teclas is not None:
                    cor_seta = (235, 60, 60) if j.rotulo.startswith("P2") else (60, 150, 255)
                    cx = int(ator["x"]) + tam // 2
                    cy = int(ator["y"]) - 10
                    pts = [(cx - 6, cy - 5), (cx, cy + 2), (cx + 6, cy - 5)]
                    pygame.draw.lines(tela, (10, 10, 10), False, [(px, py + 1) for px, py in pts], 5)
                    pygame.draw.lines(tela, cor_seta, False, pts, 3)

            texto_com_fundo("Os times entram em quadra!", fonte_media, 24)
            texto_com_fundo("Espaco/Clique para pular", fonte_pequena, ALTURA - 38)

            if todos_chegaram:
                entrada_timer_espera -= 1
                if entrada_timer_espera <= 0:
                    iniciar_saque("esquerda")

        # ============ ESTADO: SAQUE ============
        elif estado == "saque":
            if servidor.teclas is not None:
                teclas_pressionadas = obter_teclas_jogo_unificado()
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
                        iniciar_saque_normal_anim(flutuante=False)
                    tempo_segurando_saque = 0
            else:
                # A bola segue a mão do sacador CPU
                bola.x, bola.y = posicao_mao_saque(servidor)
                bola.vel_x = 0
                bola.vel_y = 0

                timer_saque_cpu += 1
                if timer_saque_cpu >= SAQUE_CPU_DELAY:
                    r_saque = random.random()
                    if r_saque < CHANCE_SAQUE_VIAGEM_CPU:
                        iniciar_saque_viagem()  # CPU escolheu o saque de viagem
                    elif r_saque < CHANCE_SAQUE_VIAGEM_CPU + CHANCE_SAQUE_FLUTUANTE_CPU:
                        iniciar_saque_normal_anim(flutuante=True)
                    else:
                        angulo_saque = random.uniform(-0.3, 0.3)
                        carga_saque = random.uniform(0.5, 0.85)
                        iniciar_saque_normal_anim(flutuante=False)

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
                    texto_com_fundo("Esq/Dir: mover   Pular: saque normal   Espaco: jogar pro saque viagem/flutuante", fonte_pequena, ALTURA - 45)

            if modo_treino:
                texto_com_fundo("TREINO DE SAQUE", fonte_media, 15)
                desenhar_dica_pausa()
            else:
                desenhar_hud_placar()
            if modo_touch and _hum is not None:
                touch_controls.set_state("saque")
                touch_controls.draw(tela)

        # ============ ESTADO: SAQUE NORMAL (animacao suave sem controle) ============
        elif estado == "saque_normal_anim":
            bola.atualizar(MUNDO_LARGURA, CHAO_Y)
            servidor._anim_serve_tick += 1
            if bola.vel_y < 0:
                # Subida leve: avanca ate o inicio da preparacao (frames 0..4)
                if servidor._anim_serve_frame < 4 and servidor._anim_serve_tick >= 2:
                    servidor._anim_serve_tick = 0
                    servidor._anim_serve_frame += 1
            else:
                # Queda da bola: continua o resto da animacao e saca
                if servidor._anim_serve_frame < FRAMES_SERVE - 1 and servidor._anim_serve_tick >= 1:
                    servidor._anim_serve_tick = 0
                    servidor._anim_serve_frame += 1
                if bola.y >= servidor.hitbox_y - 6 or servidor._anim_serve_frame >= FRAMES_SERVE - 1:
                    executar_saque(carga_override=saque_normal_carga, flutuante=saque_flutuante_ativo)
                    servidor.sacando_anim = False

            atualizar_camera(bola.x, bola.y)
            desenhar_quadra(camera_x, camera_y)
            for jogador in time_esquerda + time_direita:
                jogador.desenhar(tela, camera_x, camera_y)
            bola.desenhar(tela, camera_x, camera_y)
            if modo_treino:
                texto_com_fundo("TREINO DE SAQUE", fonte_media, 15)
            else:
                desenhar_hud_placar()

        # ============ ESTADO: SAQUE DE VIAGEM (toss no ar, jogador espera pra pular) ============
        elif estado == "saque_viagem":
            teclas_pressionadas = obter_teclas_jogo_unificado()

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
                servidor.bloqueando = False
                if servidor.teclas is not None:
                    # No ar: W/Cima -> Saque Viagem (ataque) | S/Baixo -> Saque Flutuante
                    servidor.atacando = False
                    servidor._pular_pressionado_antes = teclas_pressionadas[servidor.teclas["pular"]]
                else:
                    servidor.atacando = True
                    servidor._pular_pressionado_antes = False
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
                desenhar_hud_placar()
            if servidor.teclas is not None:
                _txt_sv = "Toque PULAR para saltar e escolher Viagem ou Flutuante" if modo_touch else "No ar: W/Cima = Saque Viagem  |  S/Baixo = Saque Flutuante"
                texto_com_fundo(_txt_sv, fonte_pequena, ALTURA - 120 if modo_touch else ALTURA - 45)
            if modo_touch and _hum is not None:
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
                    desenhar_hud_ultimo_ataque(52)
                else:
                    desenhar_hud_placar()
                pygame.display.flip()
                relogio.tick(CONFIG_FPS)
                continue

            # Processa comandos de levantamento do celular (Modo Basico / Avancado) e assistencia
            lev_mob = obter_levantador_humano()
            if lev_mob is not None and touch_controls.set_action_req is not None:
                req = touch_controls.set_action_req
                campo_min, campo_max = limites_campo_atual()
                meio_rede = REDE_X + REDE_LARGURA // 2
                dir_rede_l = 1 if lev_mob.lado == "esquerda" else -1
                if req == "alta":
                    ax = float(REDE_X - 225) if lev_mob.lado == "esquerda" else float(REDE_X + REDE_LARGURA + 225)
                    ay = float(CHAO_Y - 330)
                    lev_mob.alvo_levantamento = (ax, ay)
                    lev_mob.jogada_planejada = "ponteiro"
                    lev_mob.ultimo_tipo_levantamento = "ponteiro"
                    lev_mob._ativar_toque("toque_alto", frames=50)
                    touch_controls.set_action_req = None
                elif req == "rapida":
                    ax = float(REDE_X - 95) if lev_mob.lado == "esquerda" else float(REDE_X + REDE_LARGURA + 95)
                    ay = float(CHAO_Y - 235)
                    lev_mob.alvo_levantamento = (ax, ay)
                    lev_mob.jogada_planejada = "central"
                    lev_mob.ultimo_tipo_levantamento = "central"
                    lev_mob._ativar_toque("toque_rapido", frames=50)
                    touch_controls.set_action_req = None
                elif isinstance(req, tuple) and req[0] == "drag":
                    _, dx_d, dy_d = req
                    # Arrastar para a frente (direcao da rede) aproxima da rede (CEN); para tras afasta (PON)
                    base_dist = 185.0 - max(-110.0, min(110.0, dx_d * dir_rede_l * 1.4))
                    ax = (REDE_X - base_dist) if lev_mob.lado == "esquerda" else (REDE_X + REDE_LARGURA + base_dist)
                    ax = max(float(campo_min + 25), min(float(campo_max - 25), ax))
                    ay = max(110.0, min(float(CHAO_Y - 135), float(CHAO_Y - 285) + dy_d * 1.3))
                    tipo_d = "central" if abs(ax - meio_rede) < 165 else "ponteiro"
                    lev_mob.alvo_levantamento = (ax, ay)
                    lev_mob.jogada_planejada = tipo_d
                    lev_mob.ultimo_tipo_levantamento = tipo_d
                    lev_mob._ativar_toque("toque_rapido" if tipo_d == "central" else "toque_alto", frames=50)

            # Assistencia de posicionamento para o levantador humano no celular durante o 2o toque
            if (lev_mob is not None and config_assist_recepcao and touch_controls.set_segurando and
                    lado_atual == lev_mob.lado and toques_lado_atual == 1 and
                    not teclas_pressionadas[lev_mob.teclas["esquerda"]] and
                    not teclas_pressionadas[lev_mob.teclas["direita"]]):
                pouso_lev = _prever_pouso_x(bola, CHAO_Y - 30)
                diff_lev = pouso_lev - (lev_mob.x + lev_mob.largura / 2)
                if abs(diff_lev) > 10:
                    dir_l = 1 if diff_lev > 0 else -1
                    lev_mob.x += dir_l * min(lev_mob.velocidade, abs(diff_lev))
                    lev_mob.vel_x = dir_l * lev_mob.velocidade

            teclas_pressionadas = obter_teclas_jogo_unificado()

            for time in (time_esquerda, time_direita):
                humanos = [j for j in time if j.teclas is not None]
                cpus = [j for j in time if j.teclas is None]
                for jogador in humanos:
                    estava_prep = jogador.preparando_pulo
                    estava_merg = jogador.mergulhando
                    jogador.atualizar(teclas_pressionadas, MUNDO_LARGURA, CHAO_Y, bola=bola,
                                      preparo_ataque=config_preparo_ataque, assist_recepcao=config_assist_recepcao)
                    if (not estava_prep and jogador.preparando_pulo) or (not estava_merg and jogador.mergulhando):
                        emitir_poeira(jogador.x + jogador.largura / 2, CHAO_Y)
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
                    _j.alvo_levantamento = None

            todos_jogadores = time_esquerda + time_direita
            ultimo_duplo_toque_lado = None  # lado do jogador que cometeu duplo toque neste frame
            for jogador in todos_jogadores:
                estava_bloqueando = jogador.bloqueando
                estava_mergulhando = jogador.mergulhando
                vel_entrada_bola = (bola.vel_x ** 2 + bola.vel_y ** 2) ** 0.5
                numero_toque = toques_lado_atual + 1 if jogador.lado == lado_atual else None
                # Levantador humano com mira clicada (ou no 2o toque do time) levanta ao encostar na bola
                if (jogador.papel == "levantador" and jogador.teclas is not None and
                        not jogador.pode_tocar and not jogador.atacando and not jogador.bloqueando and
                        (jogador.alvo_levantamento is not None or numero_toque == 2)):
                    escolha_lev = jogador.jogada_planejada if jogador.jogada_planejada in ("central", "ponteiro") else "ponteiro"
                    jogador.ultimo_tipo_levantamento = escolha_lev
                    jogador._ativar_toque("toque_rapido" if escolha_lev == "central" else "toque_alto", frames=20)
                toque = bola.colidir_com_jogador(jogador, numero_toque=numero_toque, largura_mundo=MUNDO_LARGURA)
                if toque == "duplo_toque":
                    # Falta: mesmo jogador tocou a bola duas vezes seguidas → ponto pro adversário
                    ultimo_duplo_toque_lado = jogador.lado
                elif toque:
                    if jogador.atacando:
                        jogador.iniciar_corte()   # attack apenas para cortadas
                        if bola.ultimo_ataque_kmh > 0:
                            popup_kmh_txt = f"{bola.ultimo_ataque_kmh} km/h"
                            popup_kmh_x = bola.x
                            popup_kmh_y = bola.y - 36
                            popup_kmh_timer = 38
                            hud_ataque_kmh = bola.ultimo_ataque_kmh
                            hud_ataque_alt_m = bola.ultimo_ataque_altura_m
                            hud_ataque_timer = 180
                            if bola.ultimo_ataque_critico:
                                popup_kmh_cor = (255, 220, 50)
                                hud_ataque_cor = (255, 220, 50)
                                shake_frames = 5
                            elif bola.ultimo_ataque_pico:
                                popup_kmh_cor = (100, 235, 255)
                                hud_ataque_cor = (100, 235, 255)
                                shake_frames = 3
                            else:
                                popup_kmh_cor = (255, 255, 255)
                                hud_ataque_cor = (255, 255, 255)
                        if bola.ultimo_ataque_critico:
                            critico_impact_frames = 2
                            critico_slowmo_frames = 10
                            critico_texto_timer = 35
                            critico_texto_x = bola.x
                            critico_texto_y = bola.y - 18
                    else:
                        jogador.iniciar_toque()   # apenas para toques normais (não ataques)
                        if bola.ultimo_toque_foi_wipe:
                            popup_kmh_txt = "EXPLOROU!"
                            popup_kmh_cor = (255, 165, 45)
                            popup_kmh_x = bola.x
                            popup_kmh_y = bola.y - 30
                            popup_kmh_timer = 40
                            shake_frames = 3
                        # Stamina estilo The Spike: recepcao em pe gasta stamina; peixinho custa 0
                        if (not estava_bloqueando and not estava_mergulhando and not modo_treino and
                                numero_toque == 1 and vel_entrada_bola > 9.0):
                            dano = max(6.0, min(38.0, (vel_entrada_bola - 6.0) * 2.2)) * getattr(jogador, "stamina_res_mult", 1.0)
                            if jogador.lado == "esquerda":
                                stamina_esquerda = max(0.0, stamina_esquerda - dano)
                                quebrou = (stamina_esquerda <= 0.0)
                            else:
                                stamina_direita = max(0.0, stamina_direita - dano)
                                quebrou = (stamina_direita <= 0.0)
                            if quebrou:
                                bola.vel_x = -3.8 if jogador.lado == "esquerda" else 3.8
                                bola.vel_y = -9.0
                                popup_kmh_txt = "QUEBROU!"
                                popup_kmh_cor = (255, 70, 70)
                                popup_kmh_x = bola.x
                                popup_kmh_y = bola.y - 30
                                popup_kmh_timer = 45
                                shake_frames = 6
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
                    margem_linha = bola.raio
                    dentro_da_quadra = (campo_min - margem_linha) <= bola.x <= (campo_max + margem_linha)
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
                cam_draw_x, cam_draw_y = camera_x, camera_y
                if shake_frames > 0:
                    shake_frames -= 1
                    cam_draw_x += random.randint(-5, 5)
                    cam_draw_y += random.randint(-4, 4)
                desenhar_quadra(cam_draw_x, cam_draw_y)
                desenhar_marcador_queda()
                desenhar_mira_levantamento(cam_draw_x, cam_draw_y)
                atualizar_e_desenhar_efeitos_campo(cam_draw_x, cam_draw_y)
                for jogador in todos_jogadores:
                    jogador.desenhar(tela, cam_draw_x, cam_draw_y)
                bola.desenhar(tela, cam_draw_x, cam_draw_y)
                desenhar_efeito_critico()

                if modo_treino:
                    texto_com_fundo(f"TREINO DE {treino_tipo.upper()}", fonte_media, 15)
                    desenhar_hud_ultimo_ataque(52)
                else:
                    desenhar_hud_placar()
                desenhar_dica_pausa()
                if modo_touch and _hum is not None:
                    if saque_em_andamento and (_hum is servidor) and not _hum.no_chao:
                        touch_controls.set_state("saque_ar")
                    else:
                        _modo_lev_ui = None
                        if _hum.papel == "levantador" and lado_atual == _hum.lado and toques_lado_atual == 1:
                            _modo_lev_ui = config_lev_mobile
                        touch_controls.set_state("jogando", _hum.no_chao, _modo_lev_ui)
                    touch_controls.draw(tela)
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
                desenhar_hud_placar()
                _msg_ponto = ("PONTO! (DUPLO TOQUE)" if ultimo_ponto_foi_duplo_toque
                              else "PONTO! (BOLA FORA)" if ultimo_ponto_foi_fora
                              else "PONTO!")
                texto_com_fundo(_msg_ponto, fonte_grande, 140)

        # ============ ESTADO: ESPERA DO TREINO (2 segundos apos bola tocar o chao) ============
        elif estado == "treino_espera":
            teclas_pressionadas = obter_teclas_jogo_unificado()
            for jogador in time_esquerda:
                jogador.atualizar(teclas_pressionadas, MUNDO_LARGURA, CHAO_Y, bola=bola,
                                  preparo_ataque=config_preparo_ataque, assist_recepcao=config_assist_recepcao)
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
            desenhar_dica_pausa()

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
                desenhar_hud_placar()
            _msg_ponto = ("PONTO! (DUPLO TOQUE)" if ultimo_ponto_foi_duplo_toque
                          else "PONTO! (BOLA FORA)" if ultimo_ponto_foi_fora
                          else "PONTO!")
            texto_com_fundo(_msg_ponto, fonte_grande, 140)

            if timer_pausa_ponto <= 0:
                iniciar_saque(proximo_saque_lado)


    # ============ ESTADO: PAUSADO ============
    if estado == "pausado":
        desenhar_quadra(camera_x, camera_y)
        for jogador in time_esquerda + time_direita:
            jogador.desenhar(tela, camera_x, camera_y)
        bola.desenhar(tela, camera_x, camera_y)

        desenhar_overlay(150, (0, 0, 0))

        if not modo_treino:
            desenhar_hud_placar()
        else:
            texto_centralizado(f"TREINO DE {treino_tipo.upper()}", fonte_media, (180, 220, 255), 30)
        texto_centralizado("PAUSADO", fonte_grande, BRANCO, 210)
        desenhar_botao_menu(BTN_PAUSA_CONTINUAR_RECT, "Continuar",
                            BTN_PAUSA_CONTINUAR_RECT.collidepoint(mouse_pos),
                            cor_base=(30, 120, 60, 210), cor_hover=(45, 170, 90, 235), cor_borda=(90, 230, 130))
        desenhar_botao_menu(BTN_PAUSA_MENU_RECT, "Voltar ao Menu",
                            BTN_PAUSA_MENU_RECT.collidepoint(mouse_pos),
                            cor_base=(130, 35, 35, 210), cor_hover=(190, 50, 50, 235), cor_borda=(240, 100, 100))
        desenhar_botao_engrenagem(BTN_CONFIG_RECT, BTN_CONFIG_RECT.collidepoint(mouse_pos))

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

    if lan_host is not None and lan_host.conectado and estado in ("entrada", "saque", "saque_normal_anim", "saque_viagem", "jogando", "ponto_marcado", "fim_set", "fim_jogo"):
        lan_host.enviar_estado(montar_snapshot_lan())

    if (REAL_W, REAL_H) == (LARGURA, ALTURA):
        display_surf.blit(tela, (0, 0))
    else:
        pygame.transform.scale(tela, (REAL_W, REAL_H), display_surf)
    pygame.display.flip()
    if critico_slowmo_frames > 0 and estado in ("jogando", "treino_espera", "ponto_marcado"):
        critico_slowmo_frames -= 1
        relogio.tick(11 if CONFIG_FPS == 30 else 22)
    else:
        relogio.tick(CONFIG_FPS)

pygame.quit()