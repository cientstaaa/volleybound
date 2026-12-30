import random
import math
import os
import pygame
from constantes import LARGURA

REDE_X_REF = LARGURA // 2 - 5
REDE_LARGURA_REF = 8

CHANCE_ERRO_CPU = 0.12
ATTACK_VX_MULT = 1.6
ATTACK_VY_MULT = 0.55

# Base absoluta para assets (SDL2 no Android pode nao respeitar os.chdir)
_ASSET_BASE = os.path.dirname(os.path.abspath(__file__))

_cache_frames = None
_cache_sons = None

def _carregar_frames():
    global _cache_frames
    if _cache_frames is None:
        _cache_frames = [
            pygame.transform.scale(
                pygame.image.load(os.path.join(_ASSET_BASE, f"assets/bola_frame{i}.png")).convert_alpha(),
                (30, 30)
            )
            for i in range(4)
        ]
    return _cache_frames

def _carregar_sons():
    global _cache_sons
    if _cache_sons is None:
        # Retorna None para cada som se o mixer nao estiver inicializado (ex: Android sem audio)
        if not pygame.mixer.get_init():
            _cache_sons = {
                "toque_jogador": None,
                "toque_rede": None,
                "quique_chao": None,
            }
        else:
            try:
                _cache_sons = {
                    "toque_jogador": pygame.mixer.Sound(os.path.join(_ASSET_BASE, "assets/toque_bola.wav")),
                    "toque_rede": pygame.mixer.Sound(os.path.join(_ASSET_BASE, "assets/toque_rede.wav")),
                    "quique_chao": pygame.mixer.Sound(os.path.join(_ASSET_BASE, "assets/quique_chao.wav")),
                }
            except Exception:
                _cache_sons = {
                    "toque_jogador": None,
                    "toque_rede": None,
                    "quique_chao": None,
                }
    return _cache_sons

class Bola:
    sons_habilitados = True

    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.raio = 15
        self.vel_x = 3
        self.vel_y = 0
        self.gravidade = 0.5
        self.amortecimento = 0.75
        self.velocidade_maxima = 20
        self.escala_vel = 1.0  # fator de escala para telas maiores (mobile)
        self.contatos = {}
        self.ultimo_tocador_id = None
        self.ultimo_ataque_critico = False
        self.ultimo_ataque_kmh = 0
        self.ultimo_ataque_altura_m = 0.0
        self.ultimo_ataque_pico = False
        self.vindo_de_ataque = False
        self.ultimo_toque_foi_wipe = False
        self.flutuando = False
        self._float_fase = 0.0
        self._limite_extra = 1.0
        self._imunidade_toque = {}

        self.frames = _carregar_frames()
        self.sons = _carregar_sons()
        self.frame_index = 0
        self.contador_anim = 0

    def limitar_velocidade(self):
        limite = self.velocidade_maxima * self._limite_extra
        self.vel_x = max(-limite, min(limite, self.vel_x))
        self.vel_y = max(-limite, min(limite, self.vel_y))

    def _animar(self):
        velocidade_total = abs(self.vel_x) + abs(self.vel_y)
        self.contador_anim += max(1, velocidade_total)
        if self.contador_anim >= 15:
            self.contador_anim = 0
            self.frame_index = (self.frame_index + 1) % len(self.frames)

    def atualizar(self, largura, altura_chao):
        if self.flutuando:
            self._float_fase += 0.35
            self.vel_y += self.gravidade + math.sin(self._float_fase) * 0.42
            self.x += self.vel_x + math.cos(self._float_fase * 0.7) * 0.35
            self.y += self.vel_y
        else:
            self.vel_y += self.gravidade
            self.x += self.vel_x
            self.y += self.vel_y

        self.vel_x *= 0.995
        self.limitar_velocidade()
        self._animar()

        for k in list(self._imunidade_toque):
            self._imunidade_toque[k] -= 1
            if self._imunidade_toque[k] <= 0:
                del self._imunidade_toque[k]

        if self.y + self.raio >= altura_chao:
            self.y = altura_chao - self.raio
            self.vel_y = -self.vel_y * self.amortecimento
            self.flutuando = False
            self.vindo_de_ataque = False
            if Bola.sons_habilitados and self.sons["quique_chao"]: self.sons["quique_chao"].play()

        if self.x - self.raio <= 0:
            self.x = self.raio
            self.vel_x = -self.vel_x
        elif self.x + self.raio >= largura:
            self.x = largura - self.raio
            self.vel_x = -self.vel_x

    def colidir_com_jogador(self, jogador, numero_toque=None, largura_mundo=None):
        rede_x = (largura_mundo // 2 - 5) if largura_mundo is not None else REDE_X_REF
        largura_ref = largura_mundo if largura_mundo is not None else LARGURA
        hx = jogador.hitbox_x
        hy = jogador.hitbox_y
        hw = jogador.hitbox_largura
        hh = jogador.hitbox_altura
        eh_ataque = jogador.pode_tocar and (jogador.tipo_toque_ativo == "ataque" or jogador.atacando) and not jogador.bloqueando
        EXTENSAO_ATAQUE = 32  # coiote de ataque: alcanca uma distancia moderada a frente do personagem

        hx_col = hx
        hw_col = hw
        if eh_ataque:
            if jogador.lado == "esquerda":
                hw_col = hw + EXTENSAO_ATAQUE
            else:
                hx_col = hx - EXTENSAO_ATAQUE
                hw_col = hw + EXTENSAO_ATAQUE

        mais_perto_x = max(hx_col, min(self.x, hx_col + hw_col))
        mais_perto_y = max(hy, min(self.y, hy + hh))

        dist_x = self.x - mais_perto_x
        dist_y = self.y - mais_perto_y
        distancia = (dist_x ** 2 + dist_y ** 2) ** 0.5

        tocando_agora = distancia < self.raio
        tocando_antes = self.contatos.get(id(jogador), False)
        em_imunidade  = id(jogador) in self._imunidade_toque
        toque_novo = tocando_agora and not tocando_antes and not em_imunidade

        if toque_novo:
            self.ultimo_ataque_critico = False
            self.ultimo_ataque_kmh = 0
            self.ultimo_ataque_altura_m = 0.0
            self.ultimo_ataque_pico = False
            self.ultimo_toque_foi_wipe = False
            self.flutuando = False
            self._limite_extra = 1.0
            # --- Toque voluntario: sem botao pressionado, bola passa pelo jogador ---
            # IMPORTANTE: nao atualiza contatos aqui — assim quando pode_tocar virar
            # True na proxima frame a deteccao ainda funcionara (tocando_antes=False).
            if not jogador.pode_tocar:
                return False

            tipo = jogador.tipo_toque_ativo
            centro_hitbox_x = jogador.hitbox_x + jogador.hitbox_largura / 2
            metade_alcance  = jogador.hitbox_largura / 2 + self.raio
            alcance_frente  = metade_alcance + EXTENSAO_ATAQUE
            centro_corpo_y  = hy + hh * 0.5
            direcao_time    = 1 if jogador.lado == "esquerda" else -1
            avanco          = (self.x - centro_hitbox_x) * direcao_time

            if distancia == 0:
                distancia = 0.1
            nx = dist_x / distancia
            ny = dist_y / distancia

            self.x += nx * (self.raio - distancia)
            self.y += ny * (self.raio - distancia)

            # Duplo toque
            duplo_toque = (self.ultimo_tocador_id is not None and
                           id(jogador) == self.ultimo_tocador_id)

            if duplo_toque:
                self.contatos[id(jogador)] = tocando_agora
                self._imunidade_toque[id(jogador)] = 8
                jogador.pode_tocar = False
                jogador.tipo_toque_ativo = None
                return "duplo_toque"
            else:
                offset = (self.x - centro_hitbox_x) / metade_alcance
                offset = max(-1, min(1, offset))

                # ============================================================
                # BLOQUEIO: devolve rapido ou sofre exploracao (wipe/block-out)
                # ============================================================
                if tipo == "bloqueio" or jogador.bloqueando:
                    veio_forte = self.vindo_de_ataque
                    self.vindo_de_ataque = False
                    if veio_forte and (abs(offset) > 0.42 or self.y < hy + 15):
                        # Explorou o bloqueio (wipe): desvia alto para fora do lado bloqueador
                        self.ultimo_toque_foi_wipe = True
                        vel_x = -direcao_time * random.uniform(11.5, 15.5)
                        vel_y = random.uniform(-11.5, -8.5)
                    else:
                        vel_x = direcao_time * 14 + offset * 2
                        vel_y = 3  # levemente para baixo, quica rapido no chao adversario

                # ============================================================
                # LARGADINHA (perto da rede) ou SAQUE FLUTUANTE (no ar do fundo)
                # ============================================================
                elif tipo == "largadinha":
                    self.vindo_de_ataque = False
                    if jogador.lado == "esquerda":
                        dist_rede = max(0, rede_x - (jogador.x + jogador.largura))
                    else:
                        dist_rede = max(0, jogador.x - (rede_x + REDE_LARGURA_REF))
                    if dist_rede > 300:
                        # Saque Flutuante no ar
                        self.flutuando = True
                        self._float_fase = 0.0
                        vel_x = direcao_time * min(21.5, 17.5 + dist_rede * 0.006) / self.escala_vel
                        vel_y = -(9.0 + min(4.5, (dist_rede - 300) * 0.011)) / self.escala_vel
                    else:
                        if jogador.lado == "esquerda":
                            alvo_x = rede_x + REDE_LARGURA_REF + 115
                        else:
                            alvo_x = rede_x - 115
                        vel_y_eff = -8.5
                        vel_y = vel_y_eff / self.escala_vel
                        t_voo = 28.0
                        vel_x = (alvo_x - self.x) / (t_voo * self.escala_vel)
                        vel_x = max(-9.0, min(9.0, vel_x))

                # ============================================================
                # ATAQUE / CORTADA: angulo dinamico por avanco + altura no corpo
                #   - Mais a frente (ate pouco depois do sprite) e mais baixo
                #     (ate a metade do corpo) -> angulo mais fechado / curto
                #   - Mais atras e mais alto -> angulo mais aberto / longo
                # ============================================================
                elif tipo == "ataque" or jogador.atacando:
                    self.vindo_de_ataque = True
                    if jogador.lado == "esquerda":
                        dist_rede = max(0, rede_x - (jogador.x + jogador.largura))
                    else:
                        dist_rede = max(0, jogador.x - (rede_x + REDE_LARGURA_REF))
                    frente_norm = max(0.0, min(1.0, avanco / alcance_frente))
                    zona_coiote = max(0.0, min(1.0, (avanco - metade_alcance) / max(1.0, EXTENSAO_ATAQUE)))
                    topo_ataque_y = hy - 6
                    altura_norm = max(0.0, min(1.0, (self.y - topo_ataque_y) / max(1.0, centro_corpo_y - topo_ataque_y)))
                    fator_fechado = 0.55 * frente_norm + 0.45 * altura_norm
                    if dist_rede <= 380 and zona_coiote > 0.0:
                        fator_fechado = max(fator_fechado, 0.70 + 0.30 * zona_coiote)
                    fator_perto_rede = max(0.0, min(1.0, 1.0 - dist_rede / 240.0))

                    vx_longo = min(23.0, 20.5 + dist_rede * 0.006)
                    vx_curto = 10.5 + (1.0 - fator_perto_rede) * 7.5
                    vy_longo = -2.2 - (1.0 - fator_perto_rede) * 3.8
                    vy_curto = 8.0 * fator_perto_rede - 2.6 * (1.0 - fator_perto_rede)
                    if dist_rede > 380:  # saque viagem do fundo precisa limpar a rede
                        lift_fundo = min(6.5, (dist_rede - 380) * 0.015)
                        vy_longo -= lift_fundo
                        vy_curto -= lift_fundo
                        fator_fechado *= 0.45

                    vel_x_base = vx_longo + (vx_curto - vx_longo) * fator_fechado
                    if dist_rede <= 380 and zona_coiote > 0.0:
                        vel_x_base *= (1.0 - 0.28 * zona_coiote)
                    bonus_passada = getattr(jogador, "bonus_passada", 0.0)
                    ataque_mult = getattr(jogador, "ataque_mult", 1.0)
                    vel_x_base *= (1.0 + 0.16 * bonus_passada) * ataque_mult
                    vel_y = vy_longo + (vy_curto - vy_longo) * fator_fechado
                    if dist_rede <= 380 and zona_coiote > 0.0:
                        vel_y += 2.2 * zona_coiote * fator_perto_rede
                    if vel_y > 0 and bonus_passada > 0:
                        vel_y *= (1.0 + 0.10 * bonus_passada)
                    if vel_y > 0 and ataque_mult != 1.0:
                        vel_y *= ataque_mult

                    # Sweet spot no pico do pulo (estilo The Spike)
                    if not jogador.no_chao and abs(jogador.vel_y) <= 2.8:
                        self.ultimo_ataque_pico = True
                        vel_x_base *= 1.12
                        if vel_y > 0:
                            vel_y *= 1.15
                        self._limite_extra = max(self._limite_extra, 1.18)
                    elif not jogador.no_chao and abs(jogador.vel_y) > 6.8:
                        vel_x_base *= 0.90

                    vel_x = direcao_time * vel_x_base + jogador.vel_x * 0.2
                    if bonus_passada > 0 or ataque_mult > 1.0:
                        self._limite_extra = max(self._limite_extra, (1.0 + 0.16 * bonus_passada) * max(1.0, ataque_mult))
                    if ataque_mult >= 0.90 and fator_fechado >= 0.65 and dist_rede <= 230 and vel_y > 1.0:
                        self.ultimo_ataque_critico = True
                        self._limite_extra = max(self._limite_extra, 1.35)
                        vel_x *= 1.35
                        vel_y = vel_y * 1.7 + 4.0

                    vel_mag = ((vel_x * self.escala_vel) ** 2 + (vel_y * self.escala_vel) ** 2) ** 0.5
                    self.ultimo_ataque_kmh = int(round(vel_mag * 4.8))
                    chao_est = getattr(jogador, "y_inicial", 446) + jogador.altura
                    altura_px = max(0.0, chao_est - self.y)
                    self.ultimo_ataque_altura_m = round(1.50 + altura_px * 0.008, 2)

                # ============================================================
                # LEVANTAMENTO COM MIRA DO MOUSE (pico exato no ponto clicado)
                # ============================================================
                elif tipo in ("toque_alto", "toque_rapido", "toque_ar") and getattr(jogador, "alvo_levantamento", None) is not None:
                    self.vindo_de_ataque = False
                    alvo_x, alvo_y = jogador.alvo_levantamento
                    g = max(0.01, self.gravidade)
                    dy = max(24.0, self.y - alvo_y)
                    vel_y_real = max(-22.0, min(-5.0, -math.sqrt(2.0 * g * dy)))
                    t_pico_real = max(8.0, abs(vel_y_real) / g)
                    fator_arrasto = max(1.0, (1.0 - (0.995 ** t_pico_real)) / 0.005)
                    vel_x_real = (alvo_x - self.x) / fator_arrasto
                    vel_y = vel_y_real / self.escala_vel
                    vel_x = max(-11.0, min(11.0, vel_x_real / self.escala_vel))
                    t_ar = t_pico_real * 2.0
                    fator_ar_total = max(1.0, (1.0 - (0.995 ** t_ar)) / 0.005)
                    if jogador.lado == "esquerda":
                        vel_x_max_seguro = ((rede_x - 45 - self.x) / fator_ar_total) / self.escala_vel
                        vel_x = min(vel_x, max(-11.0, vel_x_max_seguro))
                    else:
                        vel_x_min_seguro = ((rede_x + REDE_LARGURA_REF + 45 - self.x) / fator_ar_total) / self.escala_vel
                        vel_x = max(vel_x, min(11.0, vel_x_min_seguro))

                # ============================================================
                # LEVANTAMENTO ALTO (para o Ponteiro): perto da linha dos 3 (~220px da rede)
                # ============================================================
                elif tipo == "toque_alto":
                    self.vindo_de_ataque = False
                    vel_y_eff = -15.5
                    vel_y = vel_y_eff / self.escala_vel
                    t_alvo = 44.0  # tempo ate ficar na altura ideal de cortada
                    if jogador.lado == "esquerda":
                        alvo_x = rede_x - 220
                    else:
                        alvo_x = rede_x + REDE_LARGURA_REF + 220
                    vel_x_ideal = (alvo_x - self.x) / (t_alvo * self.escala_vel)
                    vel_x = max(-5.5, min(5.5, vel_x_ideal))
                    t_ar = abs(vel_y_eff) / self.gravidade * 2
                    if jogador.lado == "esquerda":
                        vel_x_max_seguro = (rede_x - 70 - self.x) / (t_ar * self.escala_vel)
                        vel_x = min(vel_x, max(-5.5, vel_x_max_seguro))
                    else:
                        vel_x_min_seguro = (rede_x + REDE_LARGURA_REF + 70 - self.x) / (t_ar * self.escala_vel)
                        vel_x = max(vel_x, min(5.5, vel_x_min_seguro))

                # ============================================================
                # LEVANTAMENTO RAPIDO NA REDE (para o Central): bola baixa e veloz
                # Chega na altura do pulo do Central perto da rede em ~13 frames
                # ============================================================
                elif tipo == "toque_rapido":
                    self.vindo_de_ataque = False
                    t_rapido = 13.0
                    g_eff = self.gravidade * self.escala_vel
                    altura_pulo = (jogador.forca_pulo ** 2) / (2.0 * max(0.01, jogador.gravidade))
                    chao_est = getattr(jogador, 'y_inicial', 446) + jogador.altura
                    alvo_y = chao_est - altura_pulo - jogador.altura + jogador.hitbox_offset_y + jogador.hitbox_altura * 0.45
                    dy = alvo_y - self.y
                    vel_y = (dy - 0.5 * g_eff * (t_rapido ** 2)) / (t_rapido * self.escala_vel)
                    vel_y = max(-12.5, min(-2.0, vel_y))

                    if jogador.lado == "esquerda":
                        alvo_x = rede_x - 90
                    else:
                        alvo_x = rede_x + REDE_LARGURA_REF + 90
                    vel_x = (alvo_x - self.x) / (t_rapido * self.escala_vel)
                    vel_x = max(-10.5, min(10.5, vel_x))

                # ============================================================
                # TOQUE NO AR (padrao / Android 2v2)
                # ============================================================
                elif tipo == "toque_ar":
                    # Calcula vel_x para a bola picar na ZONA DE ATAQUE (proprio lado)
                    # alvo_peak 220px da rede -> espaco para o atacante cortar
                    vel_y = -16   # reduzido de -20: pico em ~256px, mais alcancavel
                    t_pico = 16.0 / self.gravidade  # 32 frames ate o pico
                    if jogador.lado == "esquerda":
                        alvo_peak_x = rede_x - 220   # zona de ataque esq
                    else:
                        alvo_peak_x = rede_x + REDE_LARGURA_REF + 220  # zona de ataque dir
                    vel_x_ideal = (alvo_peak_x - self.x) / t_pico
                    # Bola sobe quase verticalmente para nao cruzar rede
                    vel_x = max(-3, min(3, vel_x_ideal))
                    # Cap de seguranca: garante que o levantamento nao passe da rede
                    t_ar = abs(vel_y) / self.gravidade * 2  # ~64 frames no ar
                    if jogador.lado == "esquerda":
                        vel_x_max_seguro = (rede_x - 60 - self.x) / t_ar
                        vel_x = min(vel_x, max(-3, vel_x_max_seguro))
                    else:
                        vel_x_min_seguro = (rede_x + REDE_LARGURA_REF + 60 - self.x) / t_ar
                        vel_x = max(vel_x, min(3, vel_x_min_seguro))

                # ============================================================
                # RECEPCAO (1o toque) ou PEIXINHO:
                # medio-alta, vai a zona do levantador (propria quadra)
                # ============================================================
                elif tipo == "recepcao" or jogador.mergulhando:
                    self.vindo_de_ataque = False
                    # Aponta para a zona do levantador (200px da rede)
                    if jogador.lado == "esquerda":
                        alvo_x = rede_x - 200
                    else:
                        alvo_x = rede_x + REDE_LARGURA_REF + 200
                    deriva = max(-5.5, min(5.5, (alvo_x - self.x) * 0.07))
                    vel_y = -16   # medio-alta: sobe ~256px
                    vel_x = deriva + offset * 0.6 + jogador.vel_x * 0.1
                    # Garante que a bola nao cruze a rede:
                    # calcula o vel_x maximo seguro para o tempo total no ar
                    t_ar = abs(vel_y) / self.gravidade * 2  # ~64 frames
                    if jogador.lado == "esquerda":
                        vel_x_max_seguro = (rede_x - 25 - self.x) / t_ar
                        vel_x = min(vel_x, max(-5.5, vel_x_max_seguro))
                    else:
                        vel_x_min_seguro = (rede_x + REDE_LARGURA_REF + 25 - self.x) / t_ar
                        vel_x = max(vel_x, min(5.5, vel_x_min_seguro))
                    # Peixinho: menos preciso
                    if jogador.mergulhando:
                        vel_x = vel_x * 0.65 + random.uniform(-2, 2)
                        vel_y *= 0.85

                # ============================================================
                # FALLBACK
                # ============================================================
                else:
                    if jogador.lado == "esquerda":
                        alvo_x = rede_x / 2
                    else:
                        alvo_x = (rede_x + REDE_LARGURA_REF + largura_ref) / 2
                    deriva = max(-3, min(3, (alvo_x - self.x) * 0.05))
                    vel_y = -13
                    vel_x = deriva + offset * 1 + jogador.vel_x * 0.15

                # CPUs erram de vez em quando (exceto levantamentos do levantador)
                eh_levantamento = tipo in ("toque_alto", "toque_rapido", "toque_ar")
                erro_mult = getattr(jogador, "erro_cpu_mult", 1.0)
                if jogador.teclas is None and not eh_levantamento and random.random() < (CHANCE_ERRO_CPU * erro_mult):
                    if random.random() < 0.5:
                        vel_x *= random.uniform(0.3, 0.6)
                    else:
                        vel_y *= random.uniform(1.2, 1.6)

                self.vel_x = vel_x * self.escala_vel
                self.vel_y = vel_y * self.escala_vel
                self.ultimo_tocador_id = id(jogador)
                self._imunidade_toque[id(jogador)] = 8

                # Reseta o toque voluntario apos uso
                jogador.pode_tocar = False
                jogador.tipo_toque_ativo = None

            self.limitar_velocidade()
            if Bola.sons_habilitados and self.sons["toque_jogador"]: self.sons["toque_jogador"].play()

        self.contatos[id(jogador)] = tocando_agora
        return toque_novo


    def colidir_com_rede(self, x_rede, y_rede, largura_rede, altura_rede):
        mais_perto_x = max(x_rede, min(self.x, x_rede + largura_rede))
        mais_perto_y = max(y_rede, min(self.y, y_rede + altura_rede))

        dist_x = self.x - mais_perto_x
        dist_y = self.y - mais_perto_y
        distancia = (dist_x ** 2 + dist_y ** 2) ** 0.5

        if distancia < self.raio:
            self.flutuando = False
            if distancia == 0:
                distancia = 0.1
            nx = dist_x / distancia
            ny = dist_y / distancia

            self.x += nx * (self.raio - distancia)
            self.y += ny * (self.raio - distancia)

            if abs(nx) > abs(ny):
                self.vel_x = -self.vel_x * 0.6
            else:
                self.vel_y = -abs(self.vel_y) * 0.6

            self.limitar_velocidade()
            if Bola.sons_habilitados and self.sons["toque_rede"]: self.sons["toque_rede"].play()

    def desenhar(self, tela, camera_x=0, camera_y=0):
        sprite = self.frames[self.frame_index]
        tela.blit(sprite, (int(self.x - self.raio - camera_x), int(self.y - self.raio - camera_y)))