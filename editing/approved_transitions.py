"""Reproduz exclusivamente os MOVs registrados na montagem aprovada."""
import re

from .media import assinatura

FPS_MOV = 60


def janela(clipe, fps):
    """Intervalo semiaberto centrado no primeiro quadro da imagem de entrada."""
    if not isinstance(clipe, dict) or any(
            type(clipe.get(k)) is not int or clipe[k] <= 0 for k in ("cut_ms", "duration_ms")):
        raise ValueError("Tempos inválidos na transição aprovada.")
    centro = (clipe["cut_ms"] * fps + 999) // 1000
    tamanho = max(1, (clipe["duration_ms"] * fps + 500) // 1000)
    inicio = centro - tamanho // 2
    return inicio, inicio + tamanho


def intervalo_ms(clipe, comp):
    fps = comp["output"]["fps"] if comp else FPS_MOV
    inicio, fim = janela(clipe, fps)
    return round(inicio*1000/fps), round(fim*1000/fps)


def conferir_transicoes(clipes, raiz, fps, mantidos):
    """Verifica cada arquivo uma vez, inclusive antes de consultar o cache."""
    arquivos = {}
    anterior = 0
    total = (sum(b-a for a, b in mantidos)*fps + 999)//1000
    for clipe in clipes:
        inicio, fim = janela(clipe, fps)
        if inicio < anterior or fim > total:
            raise ValueError("Transições aprovadas sobrepostas ou fora da montagem.")
        anterior = fim
        nome = clipe.get("path")
        if not isinstance(nome, str) or not re.fullmatch(
                r"assets/transitions/(16x9|9x16)/[\w-]+\.mov", nome):
            raise ValueError("Caminho inválido na transição aprovada.")
        if nome not in arquivos:
            path = raiz.resolve()/nome
            if not path.is_file() or path.resolve() != path:
                raise ValueError(f"Arquivo de transição ausente ou vinculado: {nome}.")
            arquivos[nome] = assinatura(path), clipe["duration_ms"]
        if arquivos[nome] != (clipe.get("sha256"), clipe["duration_ms"]):
            raise ValueError(f"A transição mudou desde a prévia aprovada: {nome}.")


def sobrepor(entradas, filtros, base, clipes, raiz, dimensoes, fps=None):
    """Reutiliza um decodificador por MOV sem alterar o relógio da montagem."""
    grupos = {}
    for clipe in clipes:
        grupos.setdefault(clipe["path"], []).append(clipe)
    largura, altura = dimensoes
    # Sem composição, preserve os timestamps variáveis da fonte.
    taxa = fps or FPS_MOV
    for i, (caminho, grupo) in enumerate(grupos.items()):
        idx = entradas.count("-i")
        entradas.extend(["-stream_loop", len(grupo)-1, "-threads", 2, "-i", raiz/caminho])
        duracao = grupo[0]["duration_ms"]
        intervalos = [janela(c, taxa) for c in grupo]
        tamanho = intervalos[0][1] - intervalos[0][0]
        pts = "N"
        anterior = 0
        ativos = []
        for j, (a, b) in enumerate(intervalos):
            pts += f"+{a-anterior}*gte(N,{j*tamanho})"
            anterior = b
            ativos.append(f"between(n,{a},{b-1})" if fps else f"gte(t,{a}/{taxa})*lt(t,{b}/{taxa})")
        filtros.append(
            f"[{idx}:v:0]setpts=PTS-STARTPTS,fps={tamanho*1000}/{duracao},"
            f"trim=end_frame={len(grupo)*tamanho},scale={largura}:{altura}:flags=lanczos,"
            f"setsar=1,format=yuva420p,settb=1/{taxa},setpts='{pts}'[arte_{i}]"
        )
        filtros.append(
            f"[{base}][arte_{i}]overlay=enable='{'+'.join(ativos)}':"
            f"eof_action=pass:repeatlast=0[transicao_{i}]"
        )
        base = f"transicao_{i}"
    return base
