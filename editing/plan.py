"""Decisões editoriais e conversão entre a linha do tempo original e a montada."""
import hashlib
import json
import re
import textwrap

from .captions import LARGURA, legendas, validar_termos
from .framing import mapear_intervalo, transicoes_em_quadros, zooms_montagem

PERFIS = {"Educational": (600, 200), "Dynamic": (400, 150), "Reels": (250, 120)}


def tempo(ms, separador="."):
    horas, resto = divmod(ms, 3600000)
    minutos, resto = divmod(resto, 60000)
    segundos, milesimos = divmod(resto, 1000)
    return f"{horas:02}:{minutos:02}:{segundos:02}{separador}{milesimos:03}"


def item(tipo, a, b, motivo, impacto):
    return dict(tipo=tipo, inicio_ms=a, fim_ms=b, decisao="pendente", motivo=motivo,
                confianca="baixa" if tipo != "pausa" else "média",
                impacto=impacto, justificativa="")


def candidatos(pausas, palavras, respiro, duracao):
    itens = []
    for inicio, fim in pausas:
        fim = min(duracao, fim)
        a, b = inicio + respiro//2, fim - respiro//2
        if a < b:
            risco = "Ouvir a emenda e conferir se há uma ação na tela."
            if any(p["inicio_ms"] < b and p["fim_ms"] > a for p in palavras):
                risco = "Há fala transcrita dentro do silêncio detectado. Conferir os tempos e a ação na tela."
            itens.append(item("pausa", a, b, "Silêncio detectado na faixa selecionada.", risco))
    termos = [p["texto"].casefold().strip().strip(".,;:!?…“”\"") for p in palavras]
    vistos = {}
    for i, termo in enumerate(termos):
        a, b = palavras[i]["inicio_ms"], palavras[i]["fim_ms"]
        if re.fullmatch(r"né|h+m+|é{2,}|ã{2,}", termo) and a < b:
            itens.append(item("hesitação", a, b, "Possível hesitação.",
                              "Conferir se a expressão tem valor semântico."))
        chave = tuple(termos[i:i+3])
        anterior = vistos.get(chave)
        if len(chave) == 3 and anterior is not None and i-anterior >= 3:
            inicio = palavras[anterior]["inicio_ms"]
            mesma_sequencia = anterior and termos[anterior-1] == termos[i-1]
            if a-inicio <= 20000 and not mesma_sequencia:
                itens.append(item("repetição", inicio, a, "Duas tentativas começam com as mesmas três palavras.",
                                  "Conferir se a última está completa e se a primeira contém informação exclusiva."))
        vistos[chave] = i
    return sorted(itens, key=lambda x: x["inicio_ms"])


def intervalo(registro, duracao, vazio=False):
    a, b = registro["inicio_ms"], registro["fim_ms"]
    if (type(a) is not int or type(b) is not int or a < 0 or b > duracao or
            (a > b if vazio else a >= b)):
        raise ValueError(f"Intervalo inválido (ms): {a}–{b}. Duração: {duracao}.")
    return a, b


def validar(meta, palavras, itens, aprovar=False):
    duracao = meta["duracao_ms"]
    validar_termos(meta.get("termos_legenda", ()))
    if "duracao_alvo_ms" in meta and (type(meta["duracao_alvo_ms"]) is not int or meta["duracao_alvo_ms"] <= 0):
        raise ValueError("duracao_alvo_ms deve ser um inteiro positivo.")
    for campo in ("reduzir_eco", "rastreamento_facial", "privacidade"):
        if campo in meta and not isinstance(meta[campo], bool):
            raise ValueError(f"{campo} deve ser um booleano.")
    anterior = 0
    for p in palavras:
        a, b = intervalo(p, duracao)
        if a < anterior or not p["texto"].strip():
            raise ValueError(f"Revisar texto e alinhamento da transcrição em {tempo(a)}.")
        anterior = b
    cortes = []
    for x in itens:
        a, b = intervalo(x, duracao)
        d = x["decisao"]
        opcoes = ("atenuar", "preservar", "pendente") if x["tipo"] == "atenuação" else ("cortar", "preservar", "pendente")
        if d not in opcoes:
            raise ValueError(f"Decisão inválida em {tempo(a)}.")
        if d == "atenuar" and not (type(x.get("ganho_db")) in (float, int) and -90 <= x["ganho_db"] < 0):
            raise ValueError("A atenuação precisa de ganho_db entre -90 e 0 dB (excluindo zero).")
        if not all(x[k].strip() for k in ("motivo", "confianca", "impacto")):
            raise ValueError(f"Completar motivo, confiança e impacto em {tempo(a)}.")
        if aprovar and (d == "pendente" or not x["justificativa"].strip()):
            raise ValueError(f"Revisar a decisão e registrar a justificativa em {tempo(a)}.")
        if d == "cortar":
            for p in palavras:
                ini, fim = p["inicio_ms"], p["fim_ms"]
                if ini < a < fim or ini < b < fim:
                    raise ValueError(f"O corte em {tempo(a)} atravessa a palavra «{p['texto']}».")
                if x["tipo"] == "pausa" and a < fim and b > ini:
                    raise ValueError(f"A pausa em {tempo(a)} inclui fala transcrita. Revisar o alinhamento.")
            cortes.append((a,b))
    cortes.sort()
    mantidos = []
    pos = 0
    for a,b in cortes:
        if a < pos:
            raise ValueError("Há cortes sobrepostos. Consolidar as decisões antes de montar.")
        if pos < a:
            mantidos.append((pos,a))
        pos = b
    if pos < duracao:
        mantidos.append((pos,duracao))
    if not mantidos:
        raise ValueError("A montagem precisa preservar um trecho.")
    return cortes, mantidos


def opcoes_edicao(meta):
    """Registra o escopo solicitado sem afirmar que a revisão já ocorreu."""
    opcoes = []
    if "rastreamento_facial" in meta:
        modo = "rastreamento facial solicitado" if meta["rastreamento_facial"] else "enquadramento fixo"
        opcoes.append(f"Retrato lateral · {modo}.")
    if "privacidade" in meta:
        modo = "solicitada" if meta["privacidade"] else "dispensada pelo usuário"
        opcoes.append(f"Revisão dedicada de privacidade · {modo}.")
    return opcoes


def tabela_transicoes(transicoes):
    if not transicoes:
        return []
    linhas = ["", "## Transições do canal", "",
              "| Entrada na fonte | Emenda na montagem | Duração | Arquivo |", "|---|---|---|---|"]
    for t in transicoes:
        origem = tempo(t["source_ms"]) if "source_ms" in t else "—"
        linhas.append(f"| {origem} | {tempo(t['cut_ms'])} | "
                      f"{t['duration_ms']} ms | `{t['path']}` |")
    return linhas


def _conferencias_visuais(comp, mantidos, transicoes):
    for i, curva in enumerate(zooms_montagem(comp, mantidos), 1):
        a, b = curva[0][0], curva[-1][0]
        yield f"- {tempo(a)} – {tempo(b)} · zoom de tela {i} até {max(p[1] for p in curva):g}×."
    for chave, nome in (("segments", "enquadramento"), ("blurs", "proteção")):
        for i, trecho in enumerate(comp.get(chave, []), 1):
            layout = " · " + trecho["layout"] if "layout" in trecho else ""
            for a, b in mapear_intervalo(trecho["start_ms"], trecho["end_ms"], mantidos):
                yield f"- {tempo(a)} – {tempo(b)} · {nome} {i}{layout}."
    for quadro, _ in transicoes_em_quadros(comp, mantidos, transicoes):
        ms = round(quadro * 1000 / comp["output"]["fps"])
        yield f"- {tempo(ms)} · transição de tela."


def relatorio(meta, itens, cortes, revisao, comp=None, mantidos=(), transicoes=()):
    duracao = meta["duracao_ms"]
    removido = sum(b-a for a,b in cortes)
    linhas = ["# Plano de edição", "", f"Perfil {meta['perfil']} · revisão `{revisao}`",
              "", f"Original **{tempo(duracao)}** · após os cortes selecionados "
              f"**{tempo(duracao-removido)}** · redução **{100*removido/duracao:.2f}%**.",
              ""]
    if alvo := meta.get("duracao_alvo_ms"):
        delta = duracao-removido-alvo
        linhas.extend([f"Meta do clipe · {tempo(alvo)} · diferença de {delta:+d} ms.", ""])
    for opcao in opcoes_edicao(meta):
        linhas.extend([opcao, ""])
    if meta.get("reduzir_eco") is True:
        linhas.extend(["Áudio da fonte com redução leve da reverberação entre frases.", ""])
    linhas.extend(["| Início | Fim | Candidato | Remoção selecionada | Decisão | Motivo | Confiança | Continuidade | Justificativa |",
                   "|---|---|---:|---:|---|---|---|---|---|"])
    for x in itens:
        a,b = x["inicio_ms"], x["fim_ms"]
        decisao = x["decisao"]
        if decisao == "atenuar":
            decisao += f" ({x['ganho_db']} dB)"
        celulas = [tempo(a), tempo(b), tempo(b-a), tempo(b-a if x["decisao"]=="cortar" else 0),
                   decisao, x["motivo"], x["confianca"], x["impacto"], x["justificativa"]]
        linhas.append("| " + " | ".join(s.replace("|", "／").replace("\n", " ") for s in celulas) + " |")
    if not itens:
        linhas.append("\nNenhum candidato identificado.")
    if comp and (pontos := sorted(_conferencias_visuais(comp, mantidos, transicoes))):
        linhas.extend(["", "## Conferência visual após os cortes", "",
                       "Conferir a legibilidade da interface, os limites das máscaras e a posição "
                       "do rosto em movimento antes de aprovar a montagem.", "", *pontos])
    linhas.extend(tabela_transicoes(transicoes))
    return "\n".join(linhas) + "\n"


def ler_srt_revisado(arquivo, original, duracao_ms):
    """Permite reagrupar a fala sem substituir ou omitir o texto aprovado."""
    def instante(valor):
        tempo = re.fullmatch(r"(\d{2,}):([0-5]\d):([0-5]\d),(\d{3})", valor)
        if not tempo:
            raise ValueError(f"Tempo SRT inválido em {arquivo.name}.")
        h, m, s, ms = map(int, tempo.groups())
        return ((h*60 + m)*60 + s)*1000 + ms

    cues = []
    for bloco in arquivo.read_text(encoding="utf-8-sig").strip().split("\n\n"):
        linhas = bloco.splitlines()
        if len(linhas) < 3 or not linhas[0].isdigit() or linhas[1].count(" --> ") != 1:
            raise ValueError(f"Bloco SRT inválido em {arquivo.name}.")
        a, b = map(instante, linhas[1].split(" --> "))
        texto = "\n".join(linhas[2:])
        if not texto.strip() or not (0 <= a < b <= duracao_ms) or (cues and a < cues[-1][1]):
            raise ValueError(f"Intervalo ou texto inválido na legenda {linhas[0]}.")
        cues.append([a, b, texto])
    if " ".join(c[2] for c in cues).split() != " ".join(c[2] for c in original).split():
        raise ValueError("O texto da legenda revisada difere da montagem aprovada.")
    return cues


def exportar_legendas(pasta, cues, *, preservar_linhas=False):
    srt, vtt = [], ["WEBVTT\n"]
    for i,(a,b,txt) in enumerate(cues,1):
        texto = txt if preservar_linhas or "\n" in txt else textwrap.fill(
            txt, width=LARGURA, break_long_words=False, break_on_hyphens=False)
        srt.append(f"{i}\n{tempo(a, ',')} --> {tempo(b, ',')}\n{texto}\n")
        vtt.append(f"{tempo(a)} --> {tempo(b)}\n{texto}\n")
    (pasta / "legendas.srt").write_text("\n".join(srt), encoding="utf-8")
    (pasta / "legendas.vtt").write_text("\n".join(vtt), encoding="utf-8")


def revisao(dados):
    return hashlib.sha256(json.dumps(dados, sort_keys=True).encode()).hexdigest()[:16]


def revisao_projeto(meta, palavras, itens, comp=None, transicoes=()):
    if transicoes:
        return revisao((meta, palavras, itens, comp, transicoes))
    dados = (meta, palavras, itens, comp) if comp is not None else (meta, palavras, itens)
    return revisao(dados)
