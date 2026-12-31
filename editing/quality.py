"""Medições da exportação e roteiro de inspeção audiovisual."""
from bisect import bisect_left
import math
from pathlib import Path
import tempfile
import re
from fractions import Fraction

from .approved_transitions import intervalo_ms, janela
from .captions import CPS, LARGURA
from .framing import mapear_intervalo, tamanho_montagem, transicoes_em_quadros, zooms_montagem
from .media import assinatura, detectar_pausas, executar, ff, ler, medir, salvar, sondar
from .plan import PERFIS, opcoes_edicao, revisao, tabela_transicoes, tempo


def dimensoes(video):
    largura, altura = video["width"], video["height"]
    angulo = next((s["rotation"] for s in video.get("side_data_list", []) if "rotation" in s), 0)
    return (altura, largura) if abs(angulo) % 180 == 90 else (largura, altura)


DETECTOR = "blackdetect=d=0:pix_th=0.1"
DECISAO_EDITORIAL = "Resolver as ocorrências acima e registrar a decisão editorial."


def intervalos_pretos(log):
    return re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", log)


def comparar_video(video, referencia):
    """Compara imagens decodificadas, sem exigir contêineres ou SEI idênticos."""
    def dados(path):
        v = next(s for s in sondar(path)["streams"] if s["codec_type"] == "video")
        campos = ("width", "height", "pix_fmt", "color_space", "color_range", "color_primaries",
                  "color_transfer", "sample_aspect_ratio", "avg_frame_rate", "nb_frames", "time_base")
        tempos = executar(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_packets",
                           "-show_entries", "packet=pts,duration", "-of", "csv=p=0", path]).stdout
        return {k: v.get(k) for k in campos}, sorted(tempos.splitlines())

    meta, tempos = dados(video)
    if (meta, tempos) != dados(referencia):
        raise ValueError("Formato, cor, quantidade de quadros ou tempos diferentes da referência.")
    # Compare por índice após validar os PTS. O detector ainda recebe o relógio real.
    grafo = (f"[0:v:0]{DETECTOR},setpts=N[a];[1:v:0]setpts=N[b];"
             "[a][b]psnr=stats_file=-:stats_version=2:shortest=1[out]")
    resultado = ff("-xerror", "-noauto_conversion_filters", "-threads", 6, "-i", video,
                   "-threads", 6, "-i", referencia, "-filter_complex", grafo, "-map", "[out]",
                   "-fps_mode", "passthrough", "-f", "null", "-")
    registros = [l for l in resultado.stdout.splitlines() if l.startswith("n:")]
    if not registros or len(registros) != len(tempos) or str(len(registros)) != meta["nb_frames"]:
        raise ValueError("A comparação não cobriu todos os quadros do MP4.")
    for i, linha in enumerate(registros):
        if "psnr_avg:inf" not in linha.split():
            raise ValueError(f"Pixels diferentes no quadro {i} (contagem a partir de zero).")
    return len(registros), intervalos_pretos(resultado.stderr)


def revisao_legendas(cues):
    """Sinaliza exceções de leitura sem repetir a fala no relatório."""
    rapidas, curtas, longas = [], [], []
    for i, (a, b, texto) in enumerate(cues, 1):
        if 1000*len(texto) > CPS*(b-a):
            rapidas.append(i)
        if b-a < 1000:
            curtas.append(i)
        if len(texto.splitlines()) > 2 or any(len(l) > LARGURA for l in texto.splitlines()):
            longas.append(i)
    for motivo, indices in ((f"Acima de {CPS} caracteres/s", rapidas),
                             ("Abaixo de 1 s", curtas),
                             (f"Mais de duas linhas ou acima de {LARGURA} caracteres por linha", longas)):
        if indices:
            yield f"- {motivo} · {len(indices)} · blocos " + ", ".join(map(str, indices))


def relatorio_qc(arquivo, meta, itens, mantidos, cues, composicao=None, escuros=None, medida=None,
                 transicoes=(), *, guia_silencioso=False):
    streams = sondar(arquivo)["streams"]
    v = next(s for s in streams if s["codec_type"] == "video")
    a = next(s for s in streams if s["codec_type"] == "audio")
    dv, da = float(v["duration"]), float(a["duration"])
    esperado = sum(y-x for x,y in mantidos)/1000
    taxa = Fraction(v["avg_frame_rate"])
    tolerancia = 1/float(taxa) + 1024/int(a["sample_rate"])
    deslocamento = abs(float(v.get("start_time", 0))-float(a.get("start_time", 0)))
    if medida is None:
        medida = medir(arquivo, a["index"])
    loud, pico = float(medida["input_i"]), float(medida["input_tp"])
    largura, altura = dimensoes(v)
    problemas = []
    if max(abs(dv-da), abs(esperado-dv), abs(esperado-da), deslocamento) > tolerancia:
        problemas.append("Duração ou início das trilhas fora da tolerância. Conferir a sincronia.")
    if guia_silencioso:
        if not (loud == pico == -math.inf):
            problemas.append("Há áudio ou medição inválida em uma guia declarada silenciosa.")
    elif not all(map(math.isfinite, (loud, pico))) or abs(loud+14) > .5 or pico > -1:
        problemas.append("Loudness ou true peak fora da meta ou sem medição finita.")
    dim_esperada = (
        list(tamanho_montagem(composicao))
        if composicao
        else list(meta["dimensoes"])
    )
    if [largura, altura] != dim_esperada or (
        composicao is None and v.get("sample_aspect_ratio", "1:1") != meta["sar"]
    ):
        problemas.append("A geometria da imagem difere da fonte.")
    if any(b > round(dv*1000+tolerancia*1000) for _,b,_ in cues):
        problemas.append("Há legendas além da duração medida.")
    if escuros is None:
        preto = ff("-i", arquivo, "-map", f"0:{v['index']}", "-vf", DETECTOR,
                   "-an", "-f", "null", "-").stderr
        escuros = intervalos_pretos(preto)
    pausas = [] if guia_silencioso else detectar_pausas(arquivo, a["index"], PERFIS[meta["perfil"]][0]/1000, meta["limiar_db"])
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
              f"- Legendas · {len(cues)} " + ("entrada." if len(cues) == 1 else "entradas."),
              *(f"- {opcao}" for opcao in opcoes_edicao(meta)), "", "## Ocorrências técnicas", ""]
    if guia_silencioso:
        linhas[4:4] = ["Guia silenciosa para narração · verificar sincronismo e marcações de fala.", ""]
    linhas += [f"- {p}" for p in problemas] or ["Nenhum desvio nas medições automáticas."]
    if alertas := list(revisao_legendas(cues)):
        linhas += ["", "## Legendas para conferir", "", *alertas]
    if not guia_silencioso:
        linhas += ["", "## Pausas na exportação", ""] + (descricao or ["Nenhuma acima do limite."])
    linhas += ["", "## Intervalos de imagem preta", ""]
    if not escuros:
        linhas.append("Nenhum detectado.")
    for a, b in escuros:
        linha = f"- {a}–{b} s"
        for clipe in transicoes:
            inicio, fim = intervalo_ms(clipe, composicao)
            if float(a)*1000 < fim and float(b)*1000 > inicio:
                linha += f" · coincide com a transição {clipe.get('effect', 'canal').capitalize()}"
        linhas.append(linha)
    if composicao and composicao.get("blurs"):
        desfoques = []
        for bl in composicao["blurs"]:
            motivo = bl.get("reason") or "Privacidade"
            for ma, mb in mapear_intervalo(bl["start_ms"], bl["end_ms"], mantidos):
                desfoques.append(f"- {tempo(ma)} – {tempo(mb)} · {motivo}")
        linhas += ["", "## Intervalos desfocados (privacidade)", ""]
        linhas += desfoques or ["Nenhum ativo nos trechos mantidos."]
    linhas.extend(tabela_transicoes(transicoes))
    linhas += ["", "## Revisão audiovisual pendente", "",
               ("- [ ] Conferir o silêncio e os tempos previstos para a narração." if guia_silencioso else
                "- [ ] Ouvir as emendas e confirmar que as palavras e respirações estão inteiras."),
               "- [ ] Verificar sincronia labial, continuidade, cliques, estados da interface e resultados.",
               "- [ ] Conferir texto, nomes próprios, termos técnicos, legibilidade e sincronismo das legendas.",
               "- [ ] Verificar sobreposições e enquadramento na resolução de entrega."]
    if transicoes:
        linhas.append("- [ ] Conferir entrada, cobertura da emenda e saída de cada transição do canal.")
    if meta.get("privacidade", True):
        linhas.append("- [ ] Confirmar que dados sensíveis (e-mails pessoais, chaves, tokens, notificações) estão desfocados na imagem e ausentes do áudio e das legendas.")
    else:
        linhas.append("- [ ] Conferir as proteções já previstas e registrar exposições percebidas durante a revisão normal.")
    linhas.append(f"- [ ] {DECISAO_EDITORIAL}")
    return "\n".join(linhas)+"\n"


def amostras(reg, tempos, spec=None):
    """Índices em ordem de apresentação, inclusive para vídeo com taxa variável."""
    pontos = {}

    def marcar(n, motivo):
        if 0 <= n < len(tempos):
            pontos.setdefault(n, []).append(motivo)

    def intervalo(a, b, motivo, animado=False):
        inicio, fim = bisect_left(tempos, a), bisect_left(tempos, b)
        marcar(inicio-1, motivo+" · antes")
        marcar(inicio, motivo+" · entrada")
        if fim > inicio:
            marcar((inicio+fim)//2, motivo+" · meio")
            marcar(fim-1, motivo+" · último")
            if animado:
                delta = min((b-a)/4, 250)
                marcar(bisect_left(tempos, a+delta), motivo+" · animação de entrada")
                marcar(bisect_left(tempos, b-delta), motivo+" · animação de saída")
        marcar(fim, motivo+" · saída")

    marcar(0, "Início")
    marcar(len(tempos)-1, "Fim")
    comp = reg.get("composicao") or {}
    transicoes = reg.get("transicoes", [])
    if comp.get("transitions_ms"):
        for i, (a, b) in enumerate(transicoes_em_quadros(comp, reg["mantidos"], transicoes), 1):
            marcar(a-1, f"Transição {i} · antes")
            marcar((a+b)//2, f"Transição {i} · meio")
            marcar(b+1, f"Transição {i} · depois")
    for clipe in transicoes:
        nome = f"Transição · {clipe.get('effect', 'canal').capitalize()}"
        if comp:
            a, b = janela(clipe, comp["output"]["fps"])
            marcar(a-1, nome+" · antes")
            marcar(a+(b-a)//4, nome+" · entrada")
            marcar((a+b)//2, nome+" · emenda")
            marcar(b-1-(b-a)//4, nome+" · saída")
            marcar(b, nome+" · depois")
        else:
            intervalo(*intervalo_ms(clipe, comp), nome, True)
    for i, curva in enumerate(zooms_montagem(comp, reg["mantidos"], spec), 1):
        nome = f"Zoom de tela {i}"
        indices = [bisect_left(tempos, ms) for ms, *_ in curva]
        marcar(indices[0]-1, nome+" · antes")
        for j, (a, b) in enumerate(zip(indices, indices[1:])):
            marcar(a, nome+f" · ponto {j+1}")
            movimento = curva[j][1:] != curva[j+1][1:]
            marcar((a+b)//2, nome+(" · movimento" if movimento else " · leitura"))
        marcar(indices[-1]-1, nome+" · último")
        marcar(indices[-1], nome+" · saída")
    sig = comp.get("signature") or {}
    if sig.get("enabled"):
        intervalo(0, sig["duration_s"]*1000, "Assinatura", True)
    for tipo, nome in (("blurs", "Desfoque"), ("segments", "Câmera")):
        for i, x in enumerate(comp.get(tipo, []), 1):
            for a, b in mapear_intervalo(x["start_ms"], x["end_ms"], reg["mantidos"]):
                intervalo(a, b, f"{nome} {i}")
    # A câmera de tela cheia pode ocultar a entrada ou saída de uma máscara.
    for i, mask in enumerate(comp.get("blurs", []), 1):
        for seg in comp.get("segments", []):
            if seg["layout"] == "fullscreen_cam":
                continue
            inicio = max(mask["start_ms"], seg["start_ms"])
            fim = min(mask["end_ms"], seg["end_ms"])
            for a, b in mapear_intervalo(inicio, fim, reg["mantidos"]):
                marcar(bisect_left(tempos, a), f"Desfoque {i} · primeira tela visível")
                marcar(bisect_left(tempos, b)-1, f"Desfoque {i} · última tela visível")
    for i, x in enumerate((spec or {}).get("overlays", []), 1):
        intervalo(x["start"]*1000, (x["start"]+x["duration"])*1000, f"Efeito {i}", True)
    return [{"frame": n, "ms": round(tempos[n], 3), "motivos": pontos[n]} for n in sorted(pontos)]


def chave_quadros(sha, codigo, frames):
    """O nome do PNG só é atribuído depois de escolhidos os pontos de revisão."""
    eventos = [{k: v for k, v in f.items() if k != "png"} for f in frames]
    return revisao([sha, codigo, eventos, DETECTOR])


def extrair_quadros(pasta, video, reg, spec=None):
    """Extrai em uma única decodificação, sem arredondar os cortes para o keyframe."""
    pts = executar(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                    "packet=pts_time", "-of", "csv=p=0", video]).stdout
    # Preserve os microssegundos do ffprobe antes da busca pelo primeiro PTS >= alvo.
    tempos = sorted(round(float(t.split(",")[0])*1000, 3) for t in pts.splitlines() if t.strip())
    frames = amostras(reg, tempos, spec)
    if not frames:
        raise ValueError("Não há quadros para inspecionar.")
    sha = assinatura(video)
    root = pasta/"qc-frames"
    root.mkdir(exist_ok=True)
    destino = root/chave_quadros(sha, reg["revisao"], frames)
    for i, frame in enumerate(frames, 1):
        frame["png"] = f"{i:04}.png"
    if destino.exists():
        indice = ler(destino/"frames.json")
        if (indice["sha256_video"] == sha and indice["frames"] == frames and
                all(assinatura(destino/f["png"]) == indice["sha256_png"].get(f["png"]) for f in frames)):
            return destino, indice["pretos"]
        raise ValueError(f"Quadros de revisão alterados em {destino}.")
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        pacote = Path(tmp)/"frames"
        pacote.mkdir()
        # A soma linear de muitos eq() excede a profundidade máxima do AVExpr.
        def selecionar(grupo):
            if len(grupo) < 8:
                return "+".join(f"eq(n,{p['frame']})" for p in grupo)
            meio = len(grupo)//2
            return (f"if(lt(n,{grupo[meio]['frame']}),"
                    f"{selecionar(grupo[:meio])},{selecionar(grupo[meio:])})")
        expr = selecionar(frames)
        script = Path(tmp)/"select.ffscript"
        script.write_text(f"[0:v:0]{DETECTOR},select='{expr}'[v]")
        log = ff("-i", video, "-/filter_complex", script, "-map", "[v]", "-fps_mode", "passthrough",
                 "-compression_level", 2, pacote/"%04d.png").stderr
        if len(list(pacote.glob("*.png"))) != len(frames):
            raise ValueError("Extração incompleta. Confira os timestamps do vídeo.")
        pretos = intervalos_pretos(log)
        hashes = {f["png"]: assinatura(pacote/f["png"]) for f in frames}
        salvar(pacote/"frames.json", dict(sha256_video=sha, revisao=reg["revisao"], frames=frames,
                                          sha256_png=hashes, pretos=pretos))
        pacote.rename(destino)
    return destino, pretos
