"""Medições da exportação e roteiro de inspeção audiovisual."""
import math
import re
from fractions import Fraction

from .framing import mapear_intervalo
from .media import detectar_pausas, ff, medir, sondar
from .plan import PERFIS, tempo


def dimensoes(video):
    largura, altura = video["width"], video["height"]
    angulo = next((s["rotation"] for s in video.get("side_data_list", []) if "rotation" in s), 0)
    return (altura, largura) if abs(angulo) % 180 == 90 else (largura, altura)


def relatorio_qc(arquivo, meta, itens, mantidos, cues, composicao=None):
    streams = sondar(arquivo)["streams"]
    v = next(s for s in streams if s["codec_type"] == "video")
    a = next(s for s in streams if s["codec_type"] == "audio")
    dv, da = float(v["duration"]), float(a["duration"])
    esperado = sum(y-x for x,y in mantidos)/1000
    taxa = Fraction(v["avg_frame_rate"])
    tolerancia = 1/float(taxa) + 1024/int(a["sample_rate"])
    deslocamento = abs(float(v.get("start_time", 0))-float(a.get("start_time", 0)))
    medida = medir(arquivo, a["index"])
    loud, pico = float(medida["input_i"]), float(medida["input_tp"])
    largura, altura = dimensoes(v)
    problemas = []
    if max(abs(dv-da), abs(esperado-dv), abs(esperado-da), deslocamento) > tolerancia:
        problemas.append("Duração ou início das trilhas fora da tolerância. Conferir a sincronia.")
    if not math.isfinite(loud) or abs(loud+14) > .5 or pico > -1:
        problemas.append("Loudness ou true peak fora da meta ou sem medição finita.")
    dim_esperada = (
        [composicao["output"]["width"], composicao["output"]["height"]]
        if composicao
        else list(meta["dimensoes"])
    )
    if [largura, altura] != dim_esperada or (
        composicao is None and v.get("sample_aspect_ratio", "1:1") != meta["sar"]
    ):
        problemas.append("A geometria da imagem difere da fonte.")
    if any(b > round(dv*1000+tolerancia*1000) for _,b,_ in cues):
        problemas.append("Há legendas além da duração medida.")
    preto = ff("-i", arquivo, "-map", f"0:{v['index']}", "-vf", "blackdetect=d=0:pix_th=0.1",
               "-an", "-f", "null", "-").stderr
    escuros = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", preto)
    pausas = detectar_pausas(arquivo, a["index"], PERFIS[meta["perfil"]][0]/1000, meta["limiar_db"])
    descricao = []
    for inicio,fim in pausas:
        motivos = set()
        offset = 0
        for x,y in mantidos:
            u, w = max(x,x+inicio-offset), min(y,x+fim-offset)
            if u < w:
                for it in itens:
                    if it["tipo"] == "pausa" and it["decisao"] == "preservar" and it["inicio_ms"] < w and it["fim_ms"] > u:
                        motivos.add(it["justificativa"])
            offset += y-x
        descricao.append(f"- {tempo(inicio)} – {tempo(fim)} · " +
                         (", ".join(sorted(motivos)) if motivos else "Rever esta pausa e registrar o motivo."))
        if not motivos:
            problemas.append(f"Pausa sem justificativa correspondente em {tempo(inicio)}.")
    if escuros:
        problemas.append("Há quadros pretos. Verificar se são intencionais.")
    linhas = ["# Controle de qualidade", "", f"Arquivo analisado · {arquivo.name}", "",
              f"- Vídeo · {dv:.3f} s · {largura} × {altura} · proporção {v.get('display_aspect_ratio', 'indisponível')}.",
              f"- Áudio · {da:.3f} s · {a['sample_rate']} Hz · {a['channels']} canal(is).",
              f"- Diferença A/V · {abs(dv-da):.3f} s · diferença no início {deslocamento:.3f} s · tolerância {tolerancia:.3f} s.",
              f"- Duração planejada · {esperado:.3f} s.",
              f"- Áudio medido após codificação · {loud:.2f} LUFS · {pico:.2f} dBTP.",
              f"- Legendas da montagem · {len(cues)} entradas.", "", "## Ocorrências técnicas", ""]
    linhas += [f"- {p}" for p in problemas] or ["Nenhum desvio nas medições automáticas."]
    linhas += ["", "## Pausas na exportação", ""] + (descricao or ["Nenhuma acima do limite."])
    linhas += ["", "## Intervalos de imagem preta", ""]
    linhas += [f"- {a}–{b} s" for a,b in escuros] or ["Nenhum detectado."]
    if composicao and composicao.get("blurs"):
        desfoques = []
        for bl in composicao["blurs"]:
            motivo = bl.get("reason") or "Privacidade"
            for ma, mb in mapear_intervalo(bl["start_ms"], bl["end_ms"], mantidos):
                desfoques.append(f"- {tempo(ma)} – {tempo(mb)} · {motivo}")
        linhas += ["", "## Intervalos desfocados (privacidade)", ""]
        linhas += desfoques or ["Nenhum ativo nos trechos mantidos."]
    linhas += ["", "## Revisão audiovisual pendente", "",
               "- [ ] Ouvir as emendas e confirmar que as palavras e respirações estão inteiras.",
               "- [ ] Verificar sincronia labial, continuidade, cliques, estados da interface e resultados.",
               "- [ ] Conferir texto, nomes próprios, termos técnicos, legibilidade e sincronismo das legendas.",
               "- [ ] Verificar sobreposições e enquadramento na resolução de entrega.",
               "- [ ] Confirmar que dados sensíveis (e-mails pessoais, chaves, tokens, notificações) estão desfocados na imagem e ausentes do áudio e das legendas.",
               "- [ ] Resolver as ocorrências acima e registrar a decisão editorial."]
    return "\n".join(linhas)+"\n"
