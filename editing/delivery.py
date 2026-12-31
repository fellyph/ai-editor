"""Leitura compartilhada das legendas e da geometria de uma entrega."""
from .media import assinatura, ler
from .plan import ler_srt_revisado


def dados_entrega(video, reg):
    """Use o registro da montagem apenas quando não houver uma revisão de legendas."""
    cues, comp = reg["legendas"], reg.get("composicao")
    if video.name == "montagem.mp4":
        return cues, comp
    recibos = [video.with_name(n) for n in ("exportacao-4k.json", "delivery.json")
               if video.with_name(n).exists() or video.with_name(n).is_symlink()]
    if not recibos:
        return cues, comp
    if len(recibos) > 1 or recibos[0].is_symlink():
        raise ValueError("Recibo de entrega inválido ou ambíguo.")
    recibo = recibos[0]
    dados = ler(recibo)
    uhd = recibo.name == "exportacao-4k.json"
    legado = uhd and "sha256_montagem" not in dados
    if (dados.get("revisao") != reg.get("revisao", video.parent.parent.parent.name)
            or (not legado and dados.get("sha256_montagem") != reg["sha256_montagem"])
            or dados.get("sha256_video") != assinatura(video)):
        raise ValueError("A entrega não corresponde ao vídeo ou à montagem registrada.")
    if uhd:
        comp = dict(comp or {}, output=dados["output"])
        comp.pop("preview_height", None)
    hashes = dados.get("legendas") or {}
    # Mesmo as entregas anteriores ao reagrupamento podiam ter quebras
    # de linha revistas. Prefira o SRT autenticado quando houver texto.
    if dados.get("srt_revisado") or (cues and hashes):
        for nome in ("legendas.srt", "legendas.vtt"):
            arquivo = recibo.with_name(nome)
            if arquivo.is_symlink() or not arquivo.is_file() or assinatura(arquivo) != hashes.get(nome):
                raise ValueError(f"Legenda da entrega ausente ou alterada: {nome}.")
        duracao = sum(b-a for a, b in reg["mantidos"])
        lidas = ler_srt_revisado(recibo.with_name("legendas.srt"), cues, duracao)
        if not dados.get("srt_revisado") and [x[:2] for x in lidas] != [x[:2] for x in cues]:
            raise ValueError("Tempos da legenda diferentes da montagem sem revisão registrada.")
        cues = lidas
    return cues, comp
