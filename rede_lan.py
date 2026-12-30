import json
import socket
import threading
import time

PORTA_TCP = 5555
PORTA_UDP_DESCOBERTA = 5556
ASSINATURA_LAN = "VOLLEYBOUND_LAN_V1"


def obter_ip_local():
    """Retorna o IP local da maquina na rede Wi-Fi/LAN."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"
    finally:
        s.close()


class FakeKeysLAN:
    """Combina o teclado local do Host (teclas_j1) com os comandos remotos do Cliente (teclas_j2)."""

    def __init__(self, base_pressed, mapa_remoto, acoes_remotas):
        self._base = base_pressed
        self._mapa = mapa_remoto
        self._acoes = set(acoes_remotas)

    def __getitem__(self, key):
        for nome_acao, tecla in self._mapa.items():
            if tecla == key:
                return nome_acao in self._acoes
        return self._base[key]


class HostLAN:
    """Servidor TCP autoritativo para partida LAN + anuncio UDP na rede local."""

    def __init__(self, nome_sala="Quadra 1", senha="", porta=PORTA_TCP):
        self.nome_sala = nome_sala.strip() or "Quadra 1"
        self.senha = senha
        self.porta = porta
        self.ip_local = obter_ip_local()
        self.conectado = False
        self.rodando = True
        self.erro = None
        self._lock = threading.Lock()
        self._ultimo_input = {"acoes": [], "mira": None}
        self._srv = None
        self._conn = None

        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.settimeout(0.5)
        self._srv.bind(("", self.porta))
        self._srv.listen(1)

        threading.Thread(target=self._loop_aceitar, daemon=True).start()
        threading.Thread(target=self._loop_anuncio_udp, daemon=True).start()

    def _loop_anuncio_udp(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            msg = json.dumps({
                "app": ASSINATURA_LAN,
                "nome": self.nome_sala,
                "tem_senha": bool(self.senha),
                "ip": self.ip_local,
                "porta": self.porta,
            }).encode("utf-8")
            while self.rodando and not self.conectado:
                try:
                    sock.sendto(msg, ("255.255.255.255", PORTA_UDP_DESCOBERTA))
                except Exception:
                    pass
                time.sleep(0.6)
        finally:
            sock.close()

    def _loop_aceitar(self):
        while self.rodando and not self.conectado:
            try:
                conn, _ = self._srv.accept()
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                conn.settimeout(2.0)
                # Verifica autenticacao por senha antes de aceitar o jogador
                try:
                    raw = conn.recv(1024).decode("utf-8", errors="ignore")
                    linha_auth = raw.split("\n", 1)[0]
                    pkt_auth = json.loads(linha_auth) if linha_auth.strip() else {}
                    if self.senha and pkt_auth.get("auth", "") != self.senha:
                        conn.sendall((json.dumps({"ok": False, "erro": "Senha incorreta"}) + "\n").encode("utf-8"))
                        conn.close()
                        continue
                    conn.sendall((json.dumps({"ok": True}) + "\n").encode("utf-8"))
                except Exception:
                    conn.close()
                    continue
                conn.settimeout(0.5)
                self._conn = conn
                self.conectado = True
                self._loop_receber(conn)
            except socket.timeout:
                continue
            except Exception as e:
                if self.rodando:
                    self.erro = str(e)
                break

    def _loop_receber(self, conn):
        buf = ""
        while self.rodando and self.conectado:
            try:
                dados = conn.recv(4096)
                if not dados:
                    self.conectado = False
                    break
                buf += dados.decode("utf-8", errors="ignore")
                while "\n" in buf:
                    linha, buf = buf.split("\n", 1)
                    if linha.strip():
                        try:
                            pkt = json.loads(linha)
                            with self._lock:
                                self._ultimo_input = pkt
                        except Exception:
                            pass
            except socket.timeout:
                continue
            except Exception:
                self.conectado = False
                break

    def obter_input_cliente(self):
        with self._lock:
            return dict(self._ultimo_input)

    def enviar_estado(self, estado_dict):
        if not self.conectado or self._conn is None:
            return
        try:
            payload = (json.dumps(estado_dict, separators=(",", ":")) + "\n").encode("utf-8")
            self._conn.sendall(payload)
        except Exception:
            self.conectado = False

    def fechar(self):
        self.rodando = False
        self.conectado = False
        for s in (self._conn, self._srv):
            if s is not None:
                try:
                    s.close()
                except Exception:
                    pass


class ClienteLAN:
    """Cliente TCP para partida LAN: envia inputs e recebe snapshots do Host."""

    def __init__(self, ip, porta=PORTA_TCP, senha="", timeout=4.0):
        self.ip = ip
        self.porta = porta
        self.conectado = False
        self.rodando = True
        self.erro = None
        self._lock = threading.Lock()
        self._ultimo_estado = None
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.settimeout(timeout)
        try:
            self._sock.connect((ip, porta))
            self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self._sock.sendall((json.dumps({"auth": senha}) + "\n").encode("utf-8"))
            resp_raw = self._sock.recv(1024).decode("utf-8", errors="ignore")
            resp = json.loads(resp_raw.split("\n", 1)[0]) if resp_raw.strip() else {}
            if not resp.get("ok"):
                self.erro = resp.get("erro", "Conexao recusada")
                self.fechar()
                return
            self._sock.settimeout(0.5)
            self.conectado = True
            threading.Thread(target=self._loop_receber, daemon=True).start()
        except Exception as e:
            self.erro = str(e)
            self.fechar()

    def _loop_receber(self):
        buf = ""
        while self.rodando and self.conectado:
            try:
                dados = self._sock.recv(16384)
                if not dados:
                    self.conectado = False
                    break
                buf += dados.decode("utf-8", errors="ignore")
                while "\n" in buf:
                    linha, buf = buf.split("\n", 1)
                    if linha.strip():
                        try:
                            pkt = json.loads(linha)
                            with self._lock:
                                self._ultimo_estado = pkt
                        except Exception:
                            pass
            except socket.timeout:
                continue
            except Exception:
                self.conectado = False
                break

    def enviar_input(self, acoes, mira=None):
        if not self.conectado:
            return
        try:
            payload = (json.dumps({"acoes": acoes, "mira": mira}, separators=(",", ":")) + "\n").encode("utf-8")
            self._sock.sendall(payload)
        except Exception:
            self.conectado = False

    def obter_estado(self):
        with self._lock:
            return self._ultimo_estado

    def fechar(self):
        self.rodando = False
        self.conectado = False
        try:
            self._sock.close()
        except Exception:
            pass


class DescobridorLAN:
    """Escuta anuncios UDP na rede local para listar salas de VolleyBound abertas."""

    def __init__(self, porta=PORTA_UDP_DESCOBERTA):
        self.rodando = True
        self._lock = threading.Lock()
        self._salas = {}  # ip -> (porta, timestamp)
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._sock.bind(("", porta))
            self._sock.settimeout(0.5)
            threading.Thread(target=self._loop, daemon=True).start()
        except Exception:
            self.rodando = False

    def _loop(self):
        while self.rodando:
            try:
                dados, addr = self._sock.recvfrom(1024)
                pkt = json.loads(dados.decode("utf-8", errors="ignore"))
                if pkt.get("app") == ASSINATURA_LAN:
                    ip = pkt.get("ip") or addr[0]
                    porta = int(pkt.get("porta", PORTA_TCP))
                    nome = str(pkt.get("nome") or ip)
                    tem_senha = bool(pkt.get("tem_senha", False))
                    with self._lock:
                        self._salas[ip] = (nome, porta, tem_senha, time.time())
            except socket.timeout:
                continue
            except Exception:
                continue

    def listar_salas(self):
        agora = time.time()
        with self._lock:
            validas = {ip: v for ip, v in self._salas.items() if agora - v[3] < 3.0}
            self._salas = validas
            return sorted((v[0], ip, v[1], v[2]) for ip, v in validas.items())

    def fechar(self):
        self.rodando = False
        try:
            self._sock.close()
        except Exception:
            pass
