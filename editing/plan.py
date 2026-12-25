"""Decisões editoriais e conversão entre a linha do tempo original e a montada."""
import hashlib
import json
import re
import textwrap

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


def relatorio(meta, itens, cortes, revisao):
    duracao = meta["duracao_ms"]
    removido = sum(b-a for a,b in cortes)
    linhas = ["# Plano de edição", "", f"Perfil {meta['perfil']} · revisão `{revisao}`",
              "", f"Original **{tempo(duracao)}** · após os cortes selecionados "
              f"**{tempo(duracao-removido)}** · redução **{100*removido/duracao:.2f}%**.",
              ""]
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
    return "\n".join(linhas) + "\n"


def legendas(palavras, mantidos):
    cues = []
    idx = 0
    deslocado = 0
    for a,b in mantidos:
        grupo = None
        while idx < len(palavras) and palavras[idx]["inicio_ms"] < b:
            p = palavras[idx]
            idx += 1
            if p["inicio_ms"] < a:
                continue
            ini, fim = deslocado+p["inicio_ms"]-a, deslocado+p["fim_ms"]-a
            texto = p["texto"].strip()
            if (grupo is None or ini-grupo[1] > 600 or fim-grupo[0] > 4500 or
                    len(grupo[2])+len(texto) >= 70):
                grupo = [ini, fim, texto]
                cues.append(grupo)
            else:
                grupo[1] = fim
                grupo[2] += ("" if re.match(r"^[.,;:!?]", texto) else " ") + texto
            if re.search(r"[.!?…]$", texto):
                grupo = None
        deslocado += b-a
    return cues


def exportar_legendas(pasta, cues):
    srt, vtt = [], ["WEBVTT\n"]
    for i,(a,b,txt) in enumerate(cues,1):
        texto = textwrap.fill(txt, width=38, break_long_words=False, break_on_hyphens=False)
        srt.append(f"{i}\n{tempo(a, ',')} --> {tempo(b, ',')}\n{texto}\n")
        vtt.append(f"{tempo(a)} --> {tempo(b)}\n{texto}\n")
    (pasta / "legendas.srt").write_text("\n".join(srt), encoding="utf-8")
    (pasta / "legendas.vtt").write_text("\n".join(vtt), encoding="utf-8")


def revisao(dados):
    return hashlib.sha256(json.dumps(dados, sort_keys=True).encode()).hexdigest()[:16]


def revisao_projeto(meta, palavras, itens, comp=None):
    dados = (meta, palavras, itens, comp) if comp is not None else (meta, palavras, itens)
    return revisao(dados)
