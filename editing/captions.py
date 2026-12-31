"""Reagrupa a fala na linha do tempo montada sem trocar as palavras aprovadas."""

LARGURA = 38
CPS = 20
PAUSA_MS = 750
CONECTIVOS = frozenset("a as ao aos o os um uma de do da dos das em no na nos nas "
                       "pelo pela para pra pro por com e ou que se não".split())


def validar_termos(termos):
    if not isinstance(termos, (list, tuple)) or any(
            not isinstance(t, str) or not t.strip() or not t.isprintable() for t in termos):
        raise ValueError("termos_legenda deve conter apenas termos não vazios em uma linha.")


def _mapear(palavras, mantidos):
    tokens, emendas = [], set()
    idx = pos = 0
    for a, b in mantidos:
        emendas.add(len(tokens))
        while idx < len(palavras) and palavras[idx]["inicio_ms"] < b:
            p = palavras[idx]
            idx += 1
            if p["inicio_ms"] < a:
                continue
            ini, fim = pos+p["inicio_ms"]-a, pos+min(b, p["fim_ms"])-a
            texto = p["texto"].strip()
            if tokens and texto[0] in ".,;:!?" and ini-tokens[-1][1] <= PAUSA_MS:
                inicio, _, anterior = tokens.pop()
                tokens.append((inicio, fim, anterior+texto))
                continue
            # Uma correção pode conter várias palavras no mesmo intervalo.
            partes = texto.split()
            n = len(partes)
            if n > fim-ini:
                # Sem um milissegundo por palavra, mantenha o intervalo indivisível.
                tokens.append((ini, fim, " ".join(partes)))
                continue
            for k, parte in enumerate(partes):
                tokens.append((ini+(fim-ini)*k//n, ini+(fim-ini)*(k+1)//n, parte))
        pos += b-a
    return tokens, emendas, pos


def _quebras(tokens, termos, emendas):
    """Custo de separar antes da palavra i. Prefere orações completas."""
    def chave(palavra):
        return palavra.casefold().strip('.,;:!?…“”"')

    nomes = {tuple(map(chave, t.split())) for t in termos if len(t.split()) > 1}
    palavras = [chave(p) for _, _, p in tokens]
    protegidas = set()
    for i, palavra in enumerate(palavras):
        for nome in nomes:
            if palavra == nome[0] and tuple(palavras[i:i+len(nome)]) == nome:
                protegidas.update(range(i+1, i+len(nome)))
    custos = [0]
    for i in range(1, len(tokens)):
        _, fim, ant = tokens[i-1]
        ini, _, seg = tokens[i]
        if i in protegidas:
            custo = 100
        elif i in emendas or ant.endswith((".", "!", "?", "…")):
            custo = 0
        elif ant.endswith((",", ";", ":")) or ini-fim > 350:
            custo = 1
        elif palavras[i-1] in CONECTIVOS or ant[0].isupper() and seg[0].isupper():
            custo = 8
        else:
            custo = 3
        custos.append(custo)
    return custos+[0]


def _linhas(tokens, i, j, custos):
    texto = " ".join(p for _, _, p in tokens[i:j])
    # Não quebre uma palavra longa. O QC aponta a exceção ao editor.
    if len(texto) <= LARGURA or j == i+1:
        return 0, texto
    cortes = []
    pos = -1
    for k in range(i+1, j):
        pos += len(tokens[k-1][2])+1
        direita = len(texto)-pos-1
        if max(pos, direita) <= LARGURA:
            cortes.append((custos[k]/2+abs(pos-direita)/16, pos))
    if cortes:
        custo, pos = min(cortes)
        return custo, texto[:pos]+"\n"+texto[pos+1:]


def _ajustar(cues, duracao):
    """Usa a folga das vizinhas, limitando o deslocamento de cada emenda."""
    alvos = [max(1100, len(txt)*1000//(CPS-1)) for _, _, txt in cues]
    originais = [c[:2] for c in cues]
    for i, (a, b, _) in enumerate(cues):
        if b-a < alvos[i]:
            inicio = cues[i-1][1] if i else 0
            fim = cues[i+1][0] if i+1 < len(cues) else duracao
            cues[i][1] = min(fim, b+200, a+alvos[i])
            cues[i][0] = max(inicio, a-200, cues[i][1]-alvos[i])

    # Entre vizinhas contíguas mantenha os dois alvos de leitura se possível.
    # Caso contrário, divida o tempo proporcionalmente. Limite a propagação a
    # cinco passagens, sempre dentro de 200 ms das fronteiras originais.
    for _ in range(5):
        for i in range(1, len(cues)):
            esq, direita = cues[i-1], cues[i]
            if esq[1] != direita[0]:
                continue
            a, b = esq[0], direita[1]
            total = alvos[i-1]+alvos[i]
            if b-a >= total:
                ponto = max(a+alvos[i-1], min(esq[1], b-alvos[i]))
            else:
                ponto = a+round((b-a)*alvos[i-1]/total)
            minimo = max(a+1, originais[i][0]-200)
            maximo = min(b-1, originais[i-1][1]+200)
            esq[1] = direita[0] = max(minimo, min(ponto, maximo))


def legendas(palavras, mantidos, *, termos=()):
    """Escolhe a sequência de menor custo entre as que cabem em duas linhas."""
    validar_termos(termos)
    tokens, emendas, duracao = _mapear(palavras, mantidos)
    custos = _quebras(tokens, termos, emendas)
    n = len(tokens)
    # Programação dinâmica. Para cada início, compara as quebras possíveis
    # somando o custo da melhor continuação já calculada.
    melhor = [float("inf")]*n+[0]
    escolhas = [None]*n
    for i in reversed(range(n)):
        a = tokens[i][0]
        internas = 0
        for j in range(i+1, n+1):
            ini, fim, _ = tokens[j-1]
            if j > i+1:
                if fim-a > 5000 or ini-tokens[j-2][1] > PAUSA_MS:
                    break
                if custos[j-1] == 0:
                    internas += 5
            linhas = _linhas(tokens, i, j, custos)
            if not linhas:
                break
            quebra, texto = linhas
            limite = tokens[j][0] if j < n else duracao
            # Tente reservar 1,2 s ou 55 ms por caractere antes de descontar
            # leituras rápidas. Nunca invada a próxima fala nesta etapa.
            alvo = max(1200, len(texto)*55)
            b = min(limite, fim+400, max(fim, a+alvo))
            d = b-a
            leitura = max(0, 1200-d)/50 + 2*max(0, len(texto)-CPS*d/1000)
            custo = 3 + leitura + quebra + custos[j] + internas + melhor[j]
            if custo < melhor[i]:
                melhor[i] = custo
                escolhas[i] = j, [a, b, texto]
    cues = []
    i = 0
    while i < n:
        i, cue = escolhas[i]
        cues.append(cue)
    _ajustar(cues, duracao)
    return cues
