import random
import os
import pygame

# ---------------------------------------------------------------------------
# Base directory para carregar assets.  No Android o SDL2 pode nao respeitar
# o CWD do Python, entao resolvemos o caminho absoluto aqui.
# No PC, dirname(__file__) ja aponta para a raiz do projeto.
# No Android (p4a), __file__ aponta para /data/.../files/app/jogador.pyc,
# logo dirname(__file__) = /data/.../files/app/ — correto.
# ---------------------------------------------------------------------------
_ASSET_BASE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------------------
# Configuração das animações
# ---------------------------------------------------------------------------
# Quantos frames cada animação tem (apenas as que têm múltiplos arquivos)
FRAMES_IDLE    = 12
FRAMES_RUN     = 16
FRAMES_PATTACK = 7
FRAMES_ATTACK  = 15
FRAMES_SET     = 13
FRAMES_BLOCK   = 11
FRAMES_DIVE    = 9
FRAMES_SERVE   = 15
FRAMES_JUMP    = 7
FRAMES_RECEPCAO = 9

# Tamanho de cada frame das novas animações
FRAME_LARGURA = 96
FRAME_ALTURA  = 96

# Hitbox de colisão com a bola — o sprite tem espaço transparente ao redor do personagem;
# usar o frame inteiro faz a bola "bater no ar". Esses fatores definem a área visível real.
HITBOX_FATOR_W = 0.50   # ~50 % da largura do frame
HITBOX_FATOR_H = 0.72   # ~72 % da altura do frame (ancorado na base)

# Velocidade de troca de frame (em ticks de jogo)
# Menor = animação mais rápida
ANIM_IDLE_TICKS = 6   # ~10 fps  (60/6)
ANIM_RUN_TICKS  = 2   # ~30 fps  (60/2, corrida suavizada de 16 frames)

# ---------------------------------------------------------------------------

def _prever_pouso_x(bola, altura_chao, max_frames=200):
    """Simula a física da bola pra frente (sem colisões) e retorna o x aproximado
    de onde ela vai tocar o chão. Dá pra IA se antecipar em vez de só perseguir
    a posição atual (que já está sempre um pouco 'atrasada' numa bola rápida)."""
    x, y = bola.x, bola.y
    vx, vy = bola.vel_x, bola.vel_y
    for _ in range(max_frames):
        vy += bola.gravidade
        x += vx
        y += vy
        vx *= 0.995
        if y + bola.raio >= altura_chao:
            return x
    return x

def _carregar_e_escalar(caminho, largura, altura):
    """Carrega uma imagem, converte com alpha e escala para as dimensões dadas."""
    caminho_abs = os.path.join(_ASSET_BASE, caminho)
    return pygame.transform.scale(
        pygame.image.load(caminho_abs).convert_alpha(),
        (largura, altura)
    )

def _flip(surface):
    """Retorna uma copia espelhada horizontalmente da surface."""
    return pygame.transform.flip(surface, True, False)


# ---------------------------------------------------------------------------
# Palette swap (troca de cor da camisa em runtime)
# ---------------------------------------------------------------------------

# Cor marcadora nos sprites base (roxo escuro da nova base + fallback magenta antigo)
COR_MASCARA = (86, 0, 172)
COR_MASCARA_ANTIGA = (255, 0, 255)

# Mapeamento: nome da cor do time -> RGB da camisa
CORES_RGB = {
    "vermelho": (220,  40,  40),
    "azul":     ( 37,  70, 107),  
    "amarelo":  (220, 200,  20),
    "verde":    ( 30, 160,  50),
    "branco":   (230, 230, 230),
    "preto":    ( 40,  40,  40),
    "laranja":  (200, 100,  20),
    "roxo":     (120,  30, 180),
    "rosa":     (220,  80, 150),
    "ciano":    ( 30, 190, 190),
}


def _aplicar_cor_camisa(surface, cor_nova):
    """Substitui a cor marcadora da camisa pela cor do time.
    Usa pygame.PixelArray para operar diretamente na surface sem copiar.
    A surface deve estar no formato RGBA (convert_alpha)."""
    pa = pygame.PixelArray(surface)
    pa.replace(COR_MASCARA, cor_nova, distance=10/255)
    pa.replace(COR_MASCARA_ANTIGA, cor_nova, distance=10/255)
    del pa  # libera o lock obrigatorio do PixelArray
    return surface


ORDEM_ACESSORIOS = ["joelheira", "manguito", "oculos", "bone"]
_cache_acessorios = {}

def _carregar_acessorio_64(pasta, anim, indice):
    chave = (pasta, anim, indice)
    if chave not in _cache_acessorios:
        arq = os.path.join(_ASSET_BASE, "assets", "acessorios", pasta, f"base_{anim}_{indice}.png")
        if os.path.exists(arq):
            _cache_acessorios[chave] = pygame.image.load(arq).convert_alpha()
        else:
            _cache_acessorios[chave] = None
    return _cache_acessorios[chave]


def _carregar_com_cor(caminho, largura, altura, cor_time, acessorios=None, anim=None, indice=None):
    """Carrega o quadro 64x64, troca cor, monta acessorios e so depois escala."""
    caminho_abs = os.path.join(_ASSET_BASE, caminho)
    surf = pygame.image.load(caminho_abs).convert_alpha()
    cor_rgb = CORES_RGB.get(cor_time)
    if cor_rgb is not None:
        _aplicar_cor_camisa(surf, cor_rgb)
    if acessorios and anim is not None and indice is not None:
        for item in ORDEM_ACESSORIOS:
            var = acessorios.get(item)
            if var:
                ac = _carregar_acessorio_64(f"{item}_{var}", anim, indice)
                if ac is not None:
                    surf.blit(ac, (0, 0))
    if surf.get_size() != (largura, altura):
        surf = pygame.transform.scale(surf, (largura, altura))
    return surf


class Jogador:
    def __init__(self, x, y, tom, teclas, lado, rotulo="CPU", papel=None, acessorios=None,
                 largura=FRAME_LARGURA, altura=FRAME_ALTURA, skin=None):
        self.x = x
        self.y = y
        self.largura = largura
        self.altura  = altura

        # Hitbox de colisão com a bola (menor que o frame, acompanha o corpo visível)
        self.hitbox_largura  = int(self.largura * HITBOX_FATOR_W)
        self.hitbox_altura   = int(self.altura  * HITBOX_FATOR_H)
        # Centralizado horizontalmente; ancorado na base do frame verticalmente
        self.hitbox_offset_x = (self.largura - self.hitbox_largura) // 2
        self.hitbox_offset_y = self.altura  - self.hitbox_altura
        self.tom = tom
        self.skin = skin
        self.teclas = teclas
        self.lado = lado
        self.rotulo = rotulo
        self.papel = papel  # "ponteiro", "central", "levantador" ou None (2v2)
        self.acessorios = dict(acessorios) if acessorios else {}
        self.ultimo_tipo_levantamento = None
        self.alvo_levantamento = None  # (x, y) no mundo quando levantador humano mira com o mouse
        self.jogada_planejada = None  # decidida antes do 2o toque para sincronizar pulo do Central

        # O personagem olha para a rede: time esquerda → olha direita; time direita → olha esquerda
        self._virado_direita = (lado == "esquerda")

        self.velocidade = 7
        self.alcance_mergulho = 150
        self.recuperacao_mult = 1.0
        self.ataque_mult = 1.0
        self.stamina_res_mult = 1.0
        self.erro_cpu_mult = 1.0
        self.vel_x = 0
        self.vel_y = 0
        self.gravidade = 0.6
        self.forca_pulo = -12
        self.no_chao = True

        self.timer_corte = 0
        self.timer_toque = 0   # mostra animacao de recepcao num toque normal
        self.atacando    = False  # True enquanto estiver num "pulo de ataque" (cortada)
        self.bloqueando  = False  # True enquanto estiver num "pulo de bloqueio"
        self.mergulhando = False  # True logo apos um peixinho
        self.tempo_recuperacao = 0
        self.deslizando  = False
        self.mergulho_direcao  = 0
        self.mergulho_restante = 0
        self.velocidade_deslize = 22
        self._pular_pressionado_antes    = False
        self._peixinho_pressionado_antes = False

        # --- Sistema de toque voluntario ---
        # A bola so colide se pode_tocar == True.
        # tipo_toque_ativo indica qual acao foi ativada:
        #   "recepcao"  : SPACE no chao  -> bola fica no proprio campo
        #   "toque_ar"  : SPACE no ar    -> bola sobe (levantamento)
        #   "ataque"    : W no ar (2x)   -> cortada
        #   "bloqueio"  : W perto da rede -> bloqueia e devolve
        self.pode_tocar       = False
        self.tipo_toque_ativo = None
        self.timer_pode_tocar = 0   # janela de frames em que o toque esta ativo
        # Distancia da rede a partir da qual o pulo vira bloqueio
        self.LIMIAR_REDE = 55

        # Contadores de frame para animações cíclicas e de ação
        self._anim_idle_frame    = 0
        self._anim_idle_tick     = 0
        self._anim_run_frame     = 0
        self._anim_run_tick      = 0
        self._anim_pattack_frame = 0
        self._anim_pattack_tick  = 0
        self._anim_attack_frame  = 0
        self._anim_attack_tick   = 0
        self._anim_block_frame   = 0
        self._anim_block_tick    = 0
        self._anim_set_frame     = 0
        self._anim_set_tick      = 0
        self._anim_jump_frame    = 0
        self._anim_jump_tick     = 0
        self._anim_receive_frame = 0
        self._anim_receive_tick  = 0
        self._anim_dive_frame    = 0
        self._ultimo_quadro      = ("idle", 0, self._virado_direita)
        self._anim_dive_tick     = 0
        self._anim_serve_frame   = 0
        self._anim_serve_tick    = 0
        self.preparando_pulo     = False
        self.sacando_anim        = False
        self.carga_passada       = 0.0
        self.bonus_passada       = 0.0
        self.impulso_pulo_x      = 0.0

        # Direção visual do peixinho (pode ir para qualquer lado independente do time)
        self.direcao_peixinho = "direita" if self._virado_direita else "esquerda"

        self._carregar_sprites()

    # -----------------------------------------------------------------------
    # Carregamento de sprites
    # -----------------------------------------------------------------------

    @property
    def hitbox_x(self):
        """X da hitbox de colisão (centralizada no frame horizontalmente)."""
        return self.x + self.hitbox_offset_x

    @property
    def hitbox_y(self):
        """Y da hitbox de colisão (ancorada na base do frame)."""
        return self.y + self.hitbox_offset_y

    def _carregar_sprites(self):
        tom = self.tom
        W, H = self.largura, self.altura
        ac = self.acessorios

        def _carregar_seq(anim_base, anim_skin, qtd):
            if self.skin:
                lista = []
                i = 1
                while True:
                    rel = f"assets/personagens/{self.skin}/{self.skin}_{anim_skin}_{i}.png"
                    if not os.path.exists(os.path.join(_ASSET_BASE, rel)):
                        break
                    lista.append(_carregar_e_escalar(rel, W, H))
                    i += 1
                if lista:
                    return lista
            return [_carregar_com_cor(f"assets/jogador_base_{anim_base}_{i}.png", W, H, tom, ac, anim_skin, i)
                    for i in range(1, qtd + 1)]

        self._frames_idle_dir = _carregar_seq("idle", "idle", FRAMES_IDLE)
        self._frames_idle_esq = [_flip(f) for f in self._frames_idle_dir]

        self._frames_run_dir = _carregar_seq("run", "run", FRAMES_RUN)
        self._frames_run_esq = [_flip(f) for f in self._frames_run_dir]

        self._frames_pattack_dir = _carregar_seq("pattack", "Pattack", FRAMES_PATTACK)
        self._frames_pattack_esq = [_flip(f) for f in self._frames_pattack_dir]

        self._frames_attack_dir = _carregar_seq("attack", "attack", FRAMES_ATTACK)
        self._frames_attack_esq = [_flip(f) for f in self._frames_attack_dir]

        self._frames_block_dir = _carregar_seq("block", "block", FRAMES_BLOCK)
        self._frames_block_esq = [_flip(f) for f in self._frames_block_dir]

        self._frames_set_dir = _carregar_seq("set", "set", FRAMES_SET)
        self._frames_set_esq = [_flip(f) for f in self._frames_set_dir]

        self._frames_dive_dir = _carregar_seq("dive", "dive", FRAMES_DIVE)
        self._frames_dive_esq = [_flip(f) for f in self._frames_dive_dir]

        self._frames_serve_dir = _carregar_seq("serve", "serve", FRAMES_SERVE)
        self._frames_serve_esq = [_flip(f) for f in self._frames_serve_dir]

        # --- Animacoes de pulo (7 frames) e recepcao (9 frames) ---
        self._frames_jump_dir = _carregar_seq("jump", "jump", FRAMES_JUMP)
        self._frames_jump_esq = [_flip(f) for f in self._frames_jump_dir]

        self._frames_recepcao_dir = _carregar_seq("recepcao", "receive", FRAMES_RECEPCAO)
        self._frames_recepcao_esq = [_flip(f) for f in self._frames_recepcao_dir]

    # -----------------------------------------------------------------------
    # Avanço dos contadores de animação
    # -----------------------------------------------------------------------
    def _avancar_idle(self):
        self._anim_idle_tick += 1
        if self._anim_idle_tick >= ANIM_IDLE_TICKS:
            self._anim_idle_tick = 0
            self._anim_idle_frame = (self._anim_idle_frame + 1) % len(self._frames_idle_dir)

    def _avancar_run(self):
        self._anim_run_tick += 1
        if self._anim_run_tick >= ANIM_RUN_TICKS:
            self._anim_run_tick = 0
            self._anim_run_frame = (self._anim_run_frame + 1) % len(self._frames_run_dir)

    def _avancar_trava_ultimo(self, attr_frame, attr_tick, total_frames, ticks_por_frame):
        frame = getattr(self, attr_frame)
        if frame < total_frames - 1:
            tick = getattr(self, attr_tick) + 1
            if tick >= ticks_por_frame:
                tick = 0
                frame += 1
                setattr(self, attr_frame, frame)
            setattr(self, attr_tick, tick)
        return frame

    # -----------------------------------------------------------------------
    def iniciar_corte(self):
        self.timer_corte = 16
        self._anim_attack_frame = 0
        self._anim_attack_tick = 0

    def iniciar_toque(self):
        """Chamado num toque normal: exibe a animacao de recepcao."""
        if not self.atacando:
            self.timer_toque = 18
            self._anim_receive_frame = 0
            self._anim_receive_tick  = 0

    def _perto_da_rede(self, largura_tela):
        """Retorna True se o jogador esta perto o suficiente da rede para bloquear."""
        meio = largura_tela // 2
        if self.lado == "esquerda":
            return (self.x + self.largura) >= meio - self.LIMIAR_REDE
        else:
            return self.x <= meio + self.LIMIAR_REDE

    def _ativar_toque(self, tipo, frames=12):
        """Ativa a janela de toque voluntario por 'frames' quadros."""
        if tipo in ("toque_ar", "toque_alto", "toque_rapido") and self.tipo_toque_ativo != tipo:
            self._anim_set_frame = 0
            self._anim_set_tick  = 0
        elif tipo == "recepcao" and self.tipo_toque_ativo != "recepcao":
            self._anim_receive_frame = 0
            self._anim_receive_tick  = 0
        self.pode_tocar       = True
        self.tipo_toque_ativo = tipo
        self.timer_pode_tocar = frames

    def _tick_toque(self):
        """Decrementa o timer de toque; desativa quando expira."""
        if self.pode_tocar:
            self.timer_pode_tocar -= 1
            if self.timer_pode_tocar <= 0:
                self.pode_tocar       = False
                self.tipo_toque_ativo = None

    def obter_sprite_remoto(self, anim, idx, virado_dir):
        """Retorna um frame especifico para renderizacao espelhada no Cliente LAN."""
        mapa = {
            "serve":   (self._frames_serve_dir, self._frames_serve_esq),
            "pattack": (self._frames_pattack_dir, self._frames_pattack_esq),
            "dive":    (self._frames_dive_dir, self._frames_dive_esq),
            "block":   (self._frames_block_dir, self._frames_block_esq),
            "attack":  (self._frames_attack_dir, self._frames_attack_esq),
            "set":     (self._frames_set_dir, self._frames_set_esq),
            "receive": (self._frames_recepcao_dir, self._frames_recepcao_esq),
            "jump":    (self._frames_jump_dir, self._frames_jump_esq),
            "run":     (self._frames_run_dir, self._frames_run_esq),
            "idle":    (self._frames_idle_dir, self._frames_idle_esq),
        }
        frames_d, frames_e = mapa.get(anim, (self._frames_idle_dir, self._frames_idle_esq))
        frames = frames_d if virado_dir else frames_e
        return frames[max(0, min(idx, len(frames) - 1))]

    def _sprite_atual(self):
        """Retorna o sprite correto para o estado e direcao atuais do personagem."""
        d = self._virado_direita

        # Animacao de saque normal
        if self.sacando_anim:
            idx = min(self._anim_serve_frame, FRAMES_SERVE - 1)
            self._ultimo_quadro = ("serve", idx, d)
            frames = self._frames_serve_dir if d else self._frames_serve_esq
            return frames[idx]

        # Preparacao para o pulo/ataque (trava no ultimo)
        if self.preparando_pulo and self.no_chao:
            idx = min(self._anim_pattack_frame, FRAMES_PATTACK - 1)
            self._ultimo_quadro = ("pattack", idx, d)
            frames = self._frames_pattack_dir if d else self._frames_pattack_esq
            return frames[idx]

        # Peixinho / deslize
        if self.deslizando or self.tempo_recuperacao > 0:
            idx = self._avancar_trava_ultimo("_anim_dive_frame", "_anim_dive_tick", FRAMES_DIVE, 2)
            vd = (self.direcao_peixinho == "direita")
            self._ultimo_quadro = ("dive", idx, vd)
            frames = self._frames_dive_dir if vd else self._frames_dive_esq
            return frames[idx]

        # Bloqueio no ar
        if self.bloqueando:
            idx = self._avancar_trava_ultimo("_anim_block_frame", "_anim_block_tick", FRAMES_BLOCK, 2)
            self._ultimo_quadro = ("block", idx, d)
            frames = self._frames_block_dir if d else self._frames_block_esq
            return frames[idx]

        # Cortada real
        if self.atacando or self.timer_corte > 0:
            idx = self._avancar_trava_ultimo("_anim_attack_frame", "_anim_attack_tick", FRAMES_ATTACK, 1)
            self._ultimo_quadro = ("attack", idx, d)
            frames = self._frames_attack_dir if d else self._frames_attack_esq
            return frames[idx]

        # Levantamento
        if self.tipo_toque_ativo in ("toque_ar", "toque_alto", "toque_rapido"):
            idx = self._avancar_trava_ultimo("_anim_set_frame", "_anim_set_tick", FRAMES_SET, 2)
            self._ultimo_quadro = ("set", idx, d)
            frames = self._frames_set_dir if d else self._frames_set_esq
            return frames[idx]

        # Recepcao no chao ou toque com timer visivel
        if self.timer_toque > 0:
            self.timer_toque -= 1
            idx = self._avancar_trava_ultimo("_anim_receive_frame", "_anim_receive_tick", FRAMES_RECEPCAO, 2)
            self._ultimo_quadro = ("receive", idx, d)
            frames = self._frames_recepcao_dir if d else self._frames_recepcao_esq
            return frames[idx]

        # Pulo normal (trava no ultimo quadro enquanto estiver no ar)
        if not self.no_chao:
            idx = self._avancar_trava_ultimo("_anim_jump_frame", "_anim_jump_tick", FRAMES_JUMP, 3)
            self._ultimo_quadro = ("jump", idx, d)
            frames = self._frames_jump_dir if d else self._frames_jump_esq
            return frames[idx]

        # Correndo
        if abs(self.vel_x) > 1:
            self._avancar_run()
            self._ultimo_quadro = ("run", self._anim_run_frame, d)
            frames = self._frames_run_dir if d else self._frames_run_esq
            return frames[self._anim_run_frame]

        # Parado (idle)
        self._avancar_idle()
        self._ultimo_quadro = ("idle", self._anim_idle_frame, d)
        frames = self._frames_idle_dir if d else self._frames_idle_esq
        return frames[self._anim_idle_frame]

    # -----------------------------------------------------------------------
    # Atualização do jogador humano
    # -----------------------------------------------------------------------
    def atualizar(self, teclas_pressionadas, largura_tela, altura_chao, bola=None, preparo_ataque=True, assist_recepcao=True):
        meio = largura_tela // 2

        # --- Decrementa janela de toque voluntario ---
        self._tick_toque()

        # Enquanto esta deslizando pro peixinho, so se move na direcao do mergulho
        if self.deslizando:
            passo = min(self.velocidade_deslize, self.mergulho_restante)
            self.x += self.mergulho_direcao * passo
            self.mergulho_restante -= passo
            if self.mergulho_restante <= 0:
                self.deslizando = False
                self.tempo_recuperacao = max(12, int(round(45 * self.recuperacao_mult)))
            if self.lado == "esquerda":
                self.x = max(0, min(self.x, meio - self.largura - 5))
            else:
                self.x = max(meio + 5, min(self.x, largura_tela - self.largura))
            if self.timer_corte > 0:
                self.timer_corte -= 1
            return

        # Enquanto esta "caido" (recuperacao do peixinho), nao pode fazer mais nada
        if self.tempo_recuperacao > 0:
            self.tempo_recuperacao -= 1
            if self.tempo_recuperacao <= 0:
                self.mergulhando = False
            self.vel_x = 0
            if self.lado == "esquerda":
                self.x = max(0, min(self.x, meio - self.largura - 5))
            else:
                self.x = max(meio + 5, min(self.x, largura_tela - self.largura))
            if self.timer_corte > 0:
                self.timer_corte -= 1
            return

        # --- Movimento horizontal ---
        self.vel_x = 0
        if teclas_pressionadas[self.teclas["esquerda"]]:
            self.x -= self.velocidade
            self.vel_x = -self.velocidade
        if teclas_pressionadas[self.teclas["direita"]]:
            self.x += self.velocidade
            self.vel_x = self.velocidade
        if not self.no_chao and abs(self.impulso_pulo_x) > 0.1:
            self.x += self.impulso_pulo_x
            self.impulso_pulo_x *= 0.92

        tecla_pular    = self.teclas["pular"]
        tecla_bloquear = self.teclas.get("bloquear")  # Space/RShift: toque_ar no ar
        tecla_recepcao = self.teclas.get("recepcao")  # S/Baixo: recepcao dedicada + peixinho
        tecla_peixinho = self.teclas.get("peixinho")  # Q: peixinho forçado (mobile)

        pular_pressionado_agora      = teclas_pressionadas[tecla_pular]
        pular_apertado_este_frame    = pular_pressionado_agora and not self._pular_pressionado_antes

        # tecla recepcao (S/Baixo): rastreada em _peixinho_pressionado_antes
        recepcao_pressionada_agora   = tecla_recepcao is not None and teclas_pressionadas[tecla_recepcao]
        recepcao_apertada_este_frame = recepcao_pressionada_agora and not self._peixinho_pressionado_antes

        # tecla peixinho dedicada (Q no mobile)
        peixinho_pressionado_agora   = tecla_peixinho is not None and teclas_pressionadas[tecla_peixinho]
        peixinho_apertado_este_frame = peixinho_pressionado_agora and not (
            self._peixinho_dedicado_antes if hasattr(self, '_peixinho_dedicado_antes') else False
        )

        # tecla bloquear (Space/RShift): rastreada em _recepcao_pressionada_antes
        bloquear_pressionado_agora   = tecla_bloquear is not None and teclas_pressionadas[tecla_bloquear]
        bloquear_apertado_este_frame = bloquear_pressionado_agora and not (
            self._recepcao_pressionada_antes if hasattr(self, '_recepcao_pressionada_antes') else False
        )

        perto_rede = self._perto_da_rede(largura_tela)

        if self.no_chao:
            # --- ACOES NO CHAO ---

            # Tecla peixinho dedicada (mobile: botao separado)
            # Sempre faz peixinho independente de direcao
            if peixinho_apertado_este_frame:
                ALCANCE_MERGULHO = self.alcance_mergulho
                segura_esquerda = teclas_pressionadas[self.teclas["esquerda"]]
                segura_direita  = teclas_pressionadas[self.teclas["direita"]]
                if segura_esquerda and not segura_direita:
                    self.mergulho_direcao  = -1
                    self.mergulho_restante = ALCANCE_MERGULHO
                elif segura_direita and not segura_esquerda:
                    self.mergulho_direcao  = 1
                    self.mergulho_restante = ALCANCE_MERGULHO
                elif bola is not None:
                    self.mergulho_direcao  = 1 if bola.x > self.x else -1
                    self.mergulho_restante = min(ALCANCE_MERGULHO,
                                                 abs(bola.x - (self.x + self.largura / 2)))
                else:
                    self.mergulho_direcao  = 1 if self.lado == "esquerda" else -1
                    self.mergulho_restante = ALCANCE_MERGULHO

                self.deslizando  = True
                self.mergulhando = True
                self._anim_dive_frame = 0
                self._anim_dive_tick  = 0
                self.preparando_pulo  = False
                self.direcao_peixinho = "direita" if self.mergulho_direcao == 1 else "esquerda"
                self.atacando   = False
                self.bloqueando = False
                self._ativar_toque("recepcao", frames=20)

                self._pular_pressionado_antes    = pular_pressionado_agora
                self._peixinho_pressionado_antes = recepcao_pressionada_agora
                self._peixinho_dedicado_antes    = peixinho_pressionado_agora
                self._recepcao_pressionada_antes = bloquear_pressionado_agora
                return

            # S/Baixo -> recepcao dedicada:
            # Se existe tecla "peixinho" separada (mobile), K_s sempre faz recepcao.
            # No PC (sem tecla peixinho), K_s com direcao faz peixinho.
            _tem_peixinho_dedicado = tecla_peixinho is not None
            if recepcao_apertada_este_frame:
                segura_esquerda = teclas_pressionadas[self.teclas["esquerda"]]
                segura_direita  = teclas_pressionadas[self.teclas["direita"]]

                if (segura_esquerda or segura_direita) and not _tem_peixinho_dedicado:
                    # --- PEIXINHO ---
                    ALCANCE_MERGULHO = self.alcance_mergulho
                    if segura_esquerda and not segura_direita:
                        self.mergulho_direcao  = -1
                        self.mergulho_restante = ALCANCE_MERGULHO
                    elif segura_direita and not segura_esquerda:
                        self.mergulho_direcao  = 1
                        self.mergulho_restante = ALCANCE_MERGULHO
                    elif bola is not None:
                        self.mergulho_direcao  = 1 if bola.x > self.x else -1
                        self.mergulho_restante = min(ALCANCE_MERGULHO,
                                                     abs(bola.x - (self.x + self.largura / 2)))
                    else:
                        self.mergulho_direcao  = 1 if self.lado == "esquerda" else -1
                        self.mergulho_restante = ALCANCE_MERGULHO

                    self.deslizando  = True
                    self.mergulhando = True
                    self._anim_dive_frame = 0
                    self._anim_dive_tick  = 0
                    self.preparando_pulo  = False
                    self.direcao_peixinho = "direita" if self.mergulho_direcao == 1 else "esquerda"
                    self.atacando   = False
                    self.bloqueando = False
                    self._ativar_toque("recepcao", frames=20)

                    self._pular_pressionado_antes    = pular_pressionado_agora
                    self._peixinho_pressionado_antes = recepcao_pressionada_agora
                    self._recepcao_pressionada_antes = bloquear_pressionado_agora
                    return
                else:
                    # --- RECEPCAO EM PE ---
                    self._ativar_toque("recepcao", frames=40)
                    self.timer_toque = 14

            # Assistencia na recepcao: segurando o botao de recepcao, anda ate onde a bola vai cair no proprio lado
            if assist_recepcao and recepcao_pressionada_agora and bola is not None and not self.preparando_pulo:
                bola_meu_lado = (self.lado == "esquerda" and bola.x < meio) or (self.lado == "direita" and bola.x >= meio)
                if bola_meu_lado:
                    alvo_x = _prever_pouso_x(bola, altura_chao - 24)
                    if self.lado == "esquerda":
                        alvo_x = max(self.largura // 2, min(alvo_x, meio - self.largura // 2 - 5))
                    else:
                        alvo_x = max(meio + self.largura // 2 + 5, min(alvo_x, largura_tela - self.largura // 2))
                    diff = alvo_x - (self.x + self.largura / 2)
                    if abs(diff) > 8:
                        dir_a = 1 if diff > 0 else -1
                        self.x += dir_a * self.velocidade
                        self.vel_x = dir_a * self.velocidade
                    if not self.pode_tocar:
                        self._ativar_toque("recepcao", frames=15)

            # Space/RShift (apertar ou segurar) no chao para Levantador -> levantamento direcionado
            if bloquear_pressionado_agora and self.papel == "levantador" and not self.preparando_pulo:
                if bloquear_apertado_este_frame:
                    self._anim_block_frame = 0
                    self._anim_block_tick  = 0
                if self.alvo_levantamento is not None and self.jogada_planejada in ("central", "ponteiro"):
                    escolha = self.jogada_planejada
                else:
                    para_rede = (
                        (self.lado == "esquerda" and teclas_pressionadas[self.teclas["direita"]]) or
                        (self.lado == "direita"  and teclas_pressionadas[self.teclas["esquerda"]])
                    )
                    escolha = "central" if para_rede else "ponteiro"
                self.ultimo_tipo_levantamento = escolha
                tipo_set = "toque_rapido" if escolha == "central" else "toque_alto"
                self._ativar_toque(tipo_set, frames=40)

            # W/Cima -> 1o aperto: passada/preparacao (Pattack); 2o aperto: pulo; perto da rede: bloqueio
            if pular_apertado_este_frame:
                if perto_rede and not self.preparando_pulo:
                    self.vel_y = self.forca_pulo
                    self.no_chao = False
                    self.atacando   = False
                    self.bloqueando = True
                    self.preparando_pulo = False
                    self.carga_passada = 0.0
                    self.bonus_passada = 0.0
                    self.impulso_pulo_x = 0.0
                    self._anim_block_frame = 0
                    self._anim_block_tick  = 0
                    self._ativar_toque("bloqueio", frames=30)
                elif not preparo_ataque:
                    self.preparando_pulo = False
                    self.carga_passada = 0.0
                    self.bonus_passada = 0.0
                    self.impulso_pulo_x = 0.0
                    self.vel_y = self.forca_pulo
                    self.no_chao = False
                    self.atacando = False
                    self.bloqueando = False
                elif self.preparando_pulo:
                    self.preparando_pulo = False
                    self.bonus_passada = self.carga_passada
                    self.vel_y = self.forca_pulo * (1.0 + 0.16 * self.bonus_passada)
                    if abs(self.vel_x) > 1:
                        dir_imp = 1 if self.vel_x > 0 else -1
                        self.impulso_pulo_x = dir_imp * (2.2 + 1.8 * self.bonus_passada)
                    else:
                        self.impulso_pulo_x = 0.0
                    self.carga_passada = 0.0
                    self.no_chao = False
                    self.atacando = False
                    self.bloqueando = False
                else:
                    self.preparando_pulo = True
                    self.carga_passada = 0.0
                    self._anim_pattack_frame = 0
                    self._anim_pattack_tick  = 0
                    self._prep_pulo_timer    = 0

            if self.preparando_pulo:
                self._avancar_trava_ultimo("_anim_pattack_frame", "_anim_pattack_tick", FRAMES_PATTACK, 3)
                passo_carga = 0.045 if abs(self.vel_x) > 1 else 0.032
                self.carga_passada = min(1.0, self.carga_passada + passo_carga)
                self._prep_pulo_timer = getattr(self, "_prep_pulo_timer", 0) + 1
                if self._prep_pulo_timer > 120:
                    self.preparando_pulo = False
                    self.carga_passada = 0.0

        else:
            # --- ACOES NO AR ---

            # W/Cima no ar (segunda vez) -> cortada/ataque
            if pular_apertado_este_frame and not self.atacando and not self.bloqueando:
                self.atacando   = True
                self.bloqueando = False
                self._anim_attack_frame = 0
                self._anim_attack_tick  = 0
                self._ativar_toque("ataque", frames=40)

            # Space/RShift no ar -> toque no ar (levantamento); Levantador pode segurar tambem
            if (bloquear_apertado_este_frame or (bloquear_pressionado_agora and self.papel == "levantador")) and not self.atacando and not self.bloqueando:
                if bloquear_apertado_este_frame:
                    self._anim_block_frame = 0
                    self._anim_block_tick  = 0
                if self.papel is not None:
                    if self.alvo_levantamento is not None and self.jogada_planejada in ("central", "ponteiro"):
                        escolha = self.jogada_planejada
                    else:
                        para_rede = (
                            (self.lado == "esquerda" and teclas_pressionadas[self.teclas["direita"]]) or
                            (self.lado == "direita"  and teclas_pressionadas[self.teclas["esquerda"]])
                        )
                        escolha = "central" if para_rede else "ponteiro"
                    tipo_set = "toque_rapido" if escolha == "central" else "toque_alto"
                    self.ultimo_tipo_levantamento = escolha
                    self._ativar_toque(tipo_set, frames=40)
                else:
                    self._ativar_toque("toque_ar", frames=40)

            # S/Baixo no ar -> largadinha (feint curto por cima do bloqueio)
            if recepcao_apertada_este_frame and not self.atacando and not self.bloqueando:
                self.timer_toque = 12
                self._ativar_toque("largadinha", frames=40)

        self._pular_pressionado_antes    = pular_pressionado_agora
        self._peixinho_pressionado_antes = recepcao_pressionada_agora
        self._peixinho_dedicado_antes    = peixinho_pressionado_agora
        self._recepcao_pressionada_antes = bloquear_pressionado_agora

        self.vel_y += self.gravidade
        self.y += self.vel_y

        if self.y + self.altura >= altura_chao:
            estava_no_ar = not self.no_chao  # True se estava pulando
            self.y = altura_chao - self.altura
            self.vel_y = 0
            self.no_chao = True
            self.atacando   = False
            self.bloqueando = False
            # Reseta toque so na aterrissagem (ar -> chao).
            # Se ja estava no chao, mantem pode_tocar ativo para a recepcao funcionar.
            if estava_no_ar:
                self.pode_tocar       = False
                self.tipo_toque_ativo = None
                self.preparando_pulo  = False
                self.carga_passada    = 0.0
                self.bonus_passada    = 0.0
                self.impulso_pulo_x   = 0.0
                self._anim_attack_frame = 0
                self._anim_block_frame  = 0
                self._anim_dive_frame   = 0
                self._anim_jump_frame   = 0
                self._anim_jump_tick    = 0

        if self.lado == "esquerda":
            self.x = max(0, min(self.x, meio - self.largura - 5))
        else:
            self.x = max(meio + 5, min(self.x, largura_tela - self.largura))

        if self.timer_corte > 0:
            self.timer_corte -= 1

        if self.vel_x > 1:
            self._virado_direita = True
        elif self.vel_x < -1:
            self._virado_direita = False
        else:
            self._virado_direita = (self.lado == "esquerda")

    # -----------------------------------------------------------------------
    # Atualização da IA (CPU)
    # -----------------------------------------------------------------------
    def atualizar_ia(self, bola, largura_tela, altura_chao, e_o_ativo=True, x_cobertura=None,
                      dificuldade=0.7, numero_toque_estimado=None, tipo_levantamento_forcado=None):
        self.vel_x = 0
        meio = largura_tela // 2

        # Decrementa janela de toque voluntario da IA
        self._tick_toque()

        if e_o_ativo:
            centro_jogador = self.hitbox_x + self.hitbox_largura // 2

            # Determina lado da bola primeiro para poder redirecionar o alvo
            bola_no_meu_lado = (
                (self.lado == "esquerda" and bola.x < meio) or
                (self.lado == "direita"  and bola.x > meio)
            )

            if not bola_no_meu_lado:
                # Bola no lado adversario: posicao de espera na propria posicao base
                if self.papel is not None:
                    alvo_x = self.x_inicial + self.largura // 2
                elif self.lado == "esquerda":
                    alvo_x = meio // 2
                else:
                    alvo_x = meio + (largura_tela - meio) // 2
            else:
                alvo_x = _prever_pouso_x(bola, altura_chao)
                if self.papel is None:
                    # Legado 2v2: Levantador (frente, posicao_idx==0) limita ao setor frontal
                    if getattr(self, 'posicao_idx', 1) == 0:
                        if self.lado == "esquerda":
                            alvo_x = max(min(alvo_x, meio - 55), meio - 290)
                        else:
                            alvo_x = min(max(alvo_x, meio + 55), meio + 290)
                else:
                    # 3v3 com papeis definidos:
                    # No ataque (3o toque) ou bola de segunda (2o), posiciona levemente atras da bola
                    if numero_toque_estimado == 3:
                        dir_rede = 1 if self.lado == "esquerda" else -1
                        alvo_x -= 16 * dir_rede
                    elif numero_toque_estimado == 2 and self.papel == "levantador":
                        dir_rede = 1 if self.lado == "esquerda" else -1
                        alvo_x -= 10 * dir_rede
                    if self.papel == "central" and numero_toque_estimado == 3:
                        # Central ataca bem colado com a rede
                        dist_max_c = 135 if not self.no_chao else 175
                        if self.lado == "esquerda":
                            alvo_x = max(min(alvo_x, meio - 70), meio - dist_max_c)
                        else:
                            alvo_x = min(max(alvo_x, meio + 70), meio + dist_max_c)

            distancia = alvo_x - centro_jogador

            if abs(distancia) > 10:
                direcao   = 1 if distancia > 0 else -1
                # No chao: velocidade total. No ar: deriva (60%) para
                # acompanhar a bola — suficiente para saque_viagem e ataque
                fator_mov = 1.0 if self.no_chao else 0.6
                movimento = self.velocidade * dificuldade * direcao * fator_mov
                self.x   += movimento
                self.vel_x = movimento

            perto_o_suficiente = abs(distancia) < self.hitbox_largura // 2 + 45
            bola_na_altura_de_pulo = bola.y > self.hitbox_y - 30

            saque_viagem_incoming = (
                abs(bola.vel_x) > 8 and abs(bola.vel_y) < 6 and
                bola_no_meu_lado
            )
            if saque_viagem_incoming:
                dist_atual = bola.x - centro_jogador
                if abs(dist_atual) < self.hitbox_largura // 2 + 50:
                    perto_o_suficiente = True
                    distancia = dist_atual

            perto_rede = self._perto_da_rede(largura_tela)
            pode_atacar = numero_toque_estimado is not None and numero_toque_estimado >= 2

            # Central pula no tempo mais rapido para pegar a bola veloz na rede
            limiar_descida = -4.0 if (self.papel == "central" and numero_toque_estimado == 3) else 1.0
            bola_descendo  = bola.vel_y > limiar_descida

            def _escolher_toque_levantamento():
                if self.papel == "levantador":
                    jogada = tipo_levantamento_forcado or self.jogada_planejada
                    if jogada == "segunda" or (jogada is None and random.random() < 0.15):
                        self.atacando = True
                        self.ultimo_tipo_levantamento = None
                        self._ativar_toque("ataque", frames=35)
                        return
                    if jogada in ("ponteiro", "central"):
                        escolha = jogada
                    else:
                        escolha = "central" if random.random() < 0.45 else "ponteiro"
                    self.ultimo_tipo_levantamento = escolha
                    tipo_set = "toque_rapido" if escolha == "central" else "toque_alto"
                    self._ativar_toque(tipo_set, frames=50)
                elif self.papel is not None:
                    self.ultimo_tipo_levantamento = "ponteiro"
                    self._ativar_toque("toque_alto", frames=50)
                else:
                    self._ativar_toque("toque_ar", frames=30)

            if perto_o_suficiente and bola_no_meu_lado:
                if self.no_chao:
                    if pode_atacar:
                        bola_muito_baixa = bola.y > altura_chao * 0.80
                        if bola_descendo and not bola_muito_baixa:
                            self.vel_y = self.forca_pulo
                            self.no_chao = False
                            self.atacando   = False
                            self.bloqueando = False
                            if numero_toque_estimado == 3:
                                self.atacando = True
                                self._ativar_toque("ataque", frames=35)
                            else:
                                _escolher_toque_levantamento()
                        elif bola_muito_baixa:
                            if self.papel == "levantador" and numero_toque_estimado == 2:
                                _escolher_toque_levantamento()
                            else:
                                self._ativar_toque("recepcao", frames=20)
                                self.timer_toque = 8
                        elif self.papel == "levantador" and numero_toque_estimado == 2 and bola.y > self.hitbox_y - 25:
                            _escolher_toque_levantamento()
                    else:
                        # 1o toque: recepcao no chao
                        self._ativar_toque("recepcao", frames=45)
                        self.timer_toque = 14
                else:
                    # No ar: ativa toque se ainda nao ativou
                    if not self.pode_tocar:
                        if numero_toque_estimado == 3:
                            self.atacando = True
                            self.bloqueando = False
                            self._ativar_toque("ataque", frames=35)
                        elif not self.atacando and not self.bloqueando:
                            _escolher_toque_levantamento()
        else:
            # Em cobertura: nao toca a bola.
            # Reseta pode_tocar enquanto no chao para limpar residuos de ativacoes anteriores.
            if self.no_chao:
                self.pode_tocar       = False
                self.tipo_toque_ativo = None
            if x_cobertura is not None:
                centro_jogador = self.x + self.largura // 2
                distancia = x_cobertura - centro_jogador
                if abs(distancia) > 15:
                    direcao   = 1 if distancia > 0 else -1
                    movimento = self.velocidade * 0.5 * direcao
                    self.x   += movimento
                    self.vel_x = movimento

        self.vel_y += self.gravidade
        self.y += self.vel_y

        if self.y + self.altura >= altura_chao:
            estava_no_ar = not self.no_chao
            self.y = altura_chao - self.altura
            self.vel_y = 0
            self.no_chao  = True
            self.atacando = False
            self.bloqueando = False
            # Reseta toque so na aterrissagem (ar -> chao).
            # Se ja estava no chao, mantem pode_tocar para recepcao funcionar.
            if estava_no_ar:
                self.pode_tocar = False
                self.tipo_toque_ativo = None

        if self.lado == "esquerda":
            self.x = max(0, min(self.x, meio - self.largura - 5))
        else:
            self.x = max(meio + 5, min(self.x, largura_tela - self.largura))

        if self.timer_corte > 0:
            self.timer_corte -= 1

        if self.vel_x > 1:
            self._virado_direita = True
        elif self.vel_x < -1:
            self._virado_direita = False
        else:
            self._virado_direita = (self.lado == "esquerda")

    # -----------------------------------------------------------------------
    # Desenho
    # -----------------------------------------------------------------------
    def desenhar(self, tela, camera_x=0, camera_y=0):
        sprite = self._sprite_atual()
        tela.blit(sprite, (self.x - camera_x, self.y - camera_y))

        if self.teclas is not None:
            cor_seta = (235, 60, 60) if self.rotulo.startswith("P2") else (60, 150, 255)
            cx = int(self.x - camera_x + self.largura // 2)
            cy = int(self.y - camera_y - 12)
            pts = [(cx - 7, cy - 6), (cx, cy + 2), (cx + 7, cy - 6)]
            pygame.draw.lines(tela, (10, 10, 10), False, [(px, py + 1) for px, py in pts], 5)
            pygame.draw.lines(tela, cor_seta, False, pts, 3)

        if self.preparando_pulo and self.no_chao:
            bx = int(self.x - camera_x + self.largura // 2 - 22)
            by = int(self.y - camera_y - 26)
            pygame.draw.rect(tela, (255, 255, 255), (bx, by, 44, 6), 1)
            pygame.draw.rect(tela, (255, 175, 40), (bx + 1, by + 1, int(42 * self.carga_passada), 4))