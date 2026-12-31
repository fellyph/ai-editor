"""Revisão local de uma fonte, montagem ou entrega. Nunca edita o registro aprovado."""
import json
import re
import secrets
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .approved_transitions import intervalo_ms
from .beats import carregar_beats, efeitos_revisao
from .framing import zooms_montagem
from .delivery import dados_entrega
from .media import assinatura, codificar, ff, ler, salvar, sondar
from .paths import technical_dir
from .plan import revisao, validar


def _gravar(path, valor):
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        arquivo = Path(tmp)/path.name
        salvar(arquivo, valor)
        arquivo.replace(path)


def _previa(meta, tecnico):
    fonte = Path(meta["fonte"])
    if assinatura(fonte) != meta["sha256"]:
        raise ValueError("A fonte mudou desde a análise.")
    streams = sondar(fonte)["streams"]
    video, audio = meta["video"], meta["audio"]
    h264 = streams[video]["codec_name"] == "h264"
    if (h264 and fonte.suffix.lower() == ".mp4" and streams[audio]["codec_name"] == "aac"
            and sum(s["codec_type"] == "audio" for s in streams) == 1):
        return fonte
    destino = tecnico/f"review-{revisao(meta)}.mp4"
    if not destino.exists():
        with tempfile.TemporaryDirectory(dir=tecnico) as tmp:
            out = Path(tmp)/"preview.mp4"
            args = ["-i", fonte, "-map", f"0:{video}", "-map", f"0:{audio}", "-c:a", "aac"]
            if h264:
                ff(*args, "-c:v", "copy", out)
            else:
                codificar(out, "auto", *args)
            out.rename(destino)
    return destino


def janelas_revisao(itens, mantidos, contexto_ms=2000):
    """Projeta também cortes de duração zero no relógio da montagem."""
    if type(contexto_ms) is not int or contexto_ms <= 0:
        raise ValueError("O contexto deve ser positivo em milissegundos.")

    def projetar(ms):
        return sum(max(0, min(b, ms)-a) for a, b in mantidos)

    duracao = sum(b-a for a, b in mantidos)
    tempos = [projetar(x["inicio_ms"]) for x in itens]
    intervalos = sorted((max(0, tempos[i]-contexto_ms),
                         min(duracao, projetar(x["fim_ms"])+contexto_ms), i)
                        for i, x in enumerate(itens))
    janelas = []
    for a, b, i in intervalos:
        if janelas and a <= janelas[-1]["fim_ms"]:
            janela = janelas[-1]
            janela["fim_ms"] = max(b, janela["fim_ms"])
            janela["ids"].append(i)
        else:
            janelas.append(dict(inicio_ms=a, fim_ms=b, ids=[i]))
    return dict(tempos=tempos, janelas=janelas, contexto_ms=contexto_ms,
                individual_ms=sum(b-a for a, b, _ in intervalos),
                agrupado_ms=sum(j["fim_ms"]-j["inicio_ms"] for j in janelas))


class Revisao:
    def __init__(self, path, contexto_ms=2000, *, listar=False):
        pasta = path if path.is_dir() else path.parent
        self.notas = pasta/"review-notes.json"
        if (pasta/"final.mp4").exists() and pasta.parent.name in ("deliveries", "entregas"):
            montagem = pasta.parent.parent
            self.video = pasta/"final.mp4"
        else:
            montagem = pasta
            self.video = pasta/"montagem.mp4"
        if not path.is_dir() and path != self.video:
            raise ValueError("Escolha a pasta de trabalho, montagem.mp4 ou final.mp4.")
        montada = (montagem/"registro.json").is_file()
        work = montagem.parent.parent if montada else pasta
        self.decisoes = work/"decisoes.json"
        self.tecnico = technical_dir(work)
        efeitos = []
        recuperacao = []
        if montada:
            reg = ler(montagem/"registro.json")
            if not listar and pasta == montagem and assinatura(self.video) != reg["sha256_montagem"]:
                raise ValueError("Montagem alterada.")
            self.itens = reg["decisoes"]
            mantidos = reg["mantidos"]
            cues = [] if listar else dados_entrega(self.video, reg)[0]
            self.duracao = sum(b-a for a, b in mantidos)
            if not listar:
                spec = (carregar_beats(montagem, reg) if pasta == montagem else
                        efeitos_revisao(montagem, reg, self.video))
                efeitos = [[round(x["start"]*1000), x["type"]] for x in (spec or {}).get("overlays", [])]
                for i, curva in enumerate(zooms_montagem(reg.get("composicao"), mantidos, spec), 1):
                    efeitos.append([curva[0][0], f"Zoom de tela {i}"])
                for clipe in reg.get("transicoes", []):
                    inicio, _ = intervalo_ms(clipe, reg.get("composicao"))
                    efeitos.append([inicio, "Transição · " + clipe.get("effect", "canal").capitalize()])
                efeitos.sort(key=lambda x: x[0])
        else:
            meta = ler(self.tecnico/"fonte.json")
            if not listar:
                self.video = _previa(meta, self.tecnico)
                if (self.tecnico/"recovery.json").is_file():
                    recuperacao = ler(self.tecnico/"recovery.json")
            self.itens = ler(self.decisoes)
            self.duracao = meta["duracao_ms"]
            mantidos = [(0, self.duracao)]
            cues = [[p["inicio_ms"], p["fim_ms"], p["texto"]] for p in ler(self.tecnico/"transcricao.json")]

        self.editavel = self.decisoes.is_file() and ler(self.decisoes) == self.itens
        self.dados = dict(cues=cues, efeitos=efeitos, montada=montada, editavel=self.editavel,
                          recuperacao=recuperacao, **janelas_revisao(self.itens, mantidos, contexto_ms))
        self.lock = threading.Lock()

    def estado(self):
        return dict(self.dados, itens=self.itens, versao=revisao(self.itens),
                    notas=ler(self.notas) if self.notas.exists() else [])

    def gravar(self, dados):
        if not isinstance(dados, dict):
            raise ValueError("Pedido inválido.")
        if "nota" in dados:
            ms, texto = dados["ms"], dados["nota"]
            if (type(ms) is not int or not 0 <= ms <= self.duracao+100 or
                    not isinstance(texto, str) or not 0 < len(texto.strip()) <= 2000):
                raise ValueError("Nota ou tempo inválido.")
            notas = self.estado()["notas"]
            notas.append(dict(ms=ms, texto=texto.strip()))
            _gravar(self.notas, notas)
            return
        if not self.editavel or dados["versao"] != revisao(self.itens) or ler(self.decisoes) != self.itens:
            raise ValueError("As decisões mudaram. Reabra a revisão na pasta de trabalho.")
        itens = [dict(x) for x in self.itens]
        for mudanca in dados["mudancas"]:
            i, decisao, motivo = mudanca["id"], mudanca["decisao"], mudanca["justificativa"]
            if (type(i) is not int or not 0 <= i < len(itens) or decisao not in ("cortar", "preservar")
                    or not isinstance(motivo, str) or not motivo.strip()):
                raise ValueError("Revise as decisões e justificativas.")
            itens[i].update(decisao=decisao, justificativa=motivo.strip())
        validar(ler(self.tecnico/"fonte.json"), ler(self.tecnico/"transcricao.json"), itens)
        _gravar(self.decisoes, itens)
        self.itens = itens


def servidor(rev, porta=0):
    chave = "/"+secrets.token_urlsafe(24)+"/"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def rota(self):
            if self.headers.get("Host") == host and self.path.startswith(chave):
                return self.path[len(chave):]
            return None

        def responder(self, dados, tipo="application/json", status=200):
            if isinstance(dados, dict):
                dados = json.dumps(dados).encode()
            self.send_response(status)
            self.send_header("Content-Type", tipo+"; charset=utf-8")
            self.send_header("Content-Length", str(len(dados)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(dados)

        def do_GET(self):
            rota = self.rota()
            if rota in ("", "review.js"):
                path = Path(__file__).parent/"templates"/(rota or "review.html")
                self.responder(path.read_bytes(), "text/javascript" if rota else "text/html")
            elif rota == "state":
                with rev.lock:
                    self.responder(rev.estado())
            elif rota == "video":
                try:
                    self.stream()
                except (ConnectionResetError, BrokenPipeError):
                    pass
            else:
                self.send_error(404)

        def stream(self):
            tamanho = rev.video.stat().st_size
            inicio, fim = 0, tamanho-1
            pedido = self.headers.get("Range")
            if pedido:
                m = re.fullmatch(r"bytes=(\d{0,18})-(\d{0,18})", pedido)
                if not m or not any(m.groups()):
                    return self.send_error(416)
                if m[1]:
                    inicio, fim = int(m[1]), min(fim, int(m[2] or fim))
                else:
                    inicio = max(0, tamanho-int(m[2]))
                if inicio > fim:
                    return self.send_error(416)
            self.send_response(206 if pedido else 200)
            if pedido:
                self.send_header("Content-Range", f"bytes {inicio}-{fim}/{tamanho}")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Cache-Control", "no-store")
            restante = fim-inicio+1
            self.send_header("Content-Length", str(restante))
            self.end_headers()
            with rev.video.open("rb") as f:
                f.seek(inicio)
                while restante and (parte := f.read(min(restante, 256*1024))):
                    self.wfile.write(parte)
                    restante -= len(parte)

        def do_POST(self):
            if (self.rota() != "state" or self.headers.get("Origin") != "http://"+host
                    or self.headers.get_content_type() != "application/json"):
                return self.send_error(403)
            try:
                tamanho = int(self.headers["Content-Length"])
                if not 0 < tamanho <= 1024*1024:
                    return self.send_error(413)
                dados = json.loads(self.rfile.read(tamanho))
                with rev.lock:
                    rev.gravar(dados)
                    self.responder(rev.estado())
            except (ValueError, KeyError, TypeError, OSError) as exc:
                self.responder({"erro": str(exc)}, status=400)

    http = ThreadingHTTPServer(("127.0.0.1", porta), Handler)
    host = f"127.0.0.1:{http.server_port}"
    return http, "http://"+host+chave


def revisar(args):
    rev = Revisao(args.pasta, args.contexto_ms, listar=args.listar_janelas)
    if args.listar_janelas:
        campos = ("janelas", "contexto_ms", "individual_ms", "agrupado_ms", "montada")
        print(json.dumps({k: rev.dados[k] for k in campos}))
        return
    http, url = servidor(rev, args.porta)
    with http:
        print(f"{url}\nCtrl+C para encerrar.", flush=True)
        if not args.sem_navegador:
            webbrowser.open(url)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
