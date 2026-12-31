#!/usr/bin/env python3
"""Fluxo local de edição com decisões editoriais por revisão."""
import argparse
import math
import os
import shutil
import sys
import tempfile
from time import perf_counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from fractions import Fraction

from editing.beats import carregar_beats, efeitos_revisao
from editing.captions import validar_termos
from editing.delivery import dados_entrega
from editing.framing import (GRADE, GRADE_VERTICAL, PREVIA, assinaturas_visuais,
                             montar_video_composto, planejar_transicoes, tamanho_montagem,
                             validar_composicao)
from editing.media import (ENCODERS, assinatura, assinatura_pcm, audio_editado, detectar_pausas, ff, ler,
                           medir, normalizar_e_montar, salvar, sondar, transcrever, video_editado)
from editing.motion import grade_efeitos
from editing.overlays import gerar_composicao_html
from editing.paths import (ASSEMBLIES, DELIVERIES, TECHNICAL, new_revision, technical_dir,
                           validate_new_work_dir)
from editing.plan import (PERFIS, candidatos, exportar_legendas, legendas, ler_srt_revisado,
                          relatorio, revisao, revisao_projeto, validar)
from editing.quality import comparar_video, dimensoes, extrair_quadros, relatorio_qc
from editing.privacy import ErroPrivacidade, conferir, resumo
from editing.recovery import recuperar
from editing.speech import SessaoWhisper
from editing.review import janelas_revisao, revisar
from editing.storyboard import storyboard
from editing.sound import misturar, preparar_sons
from editing.sync import sincronizar_cameras
from editing.versions import relatorio_pos_entrega, relatorio_versoes

RAIZ = Path(__file__).resolve().parent


def carregar(pasta):
    tecnico = technical_dir(pasta)
    return (ler(tecnico/"fonte.json"), ler(tecnico/"transcricao.json"),
            ler(pasta/"decisoes.json"))


def carregar_composicao(pasta, duracao_ms):
    caminho = pasta / "composition.json"
    if not caminho.is_file():
        return None
    return validar_composicao(ler(caminho), duracao_ms)


def preparar(args):
    inicio = perf_counter()
    validate_new_work_dir(args.pasta, RAIZ)
    fonte, modelo = args.video.resolve(strict=True), args.modelo.resolve(strict=True)
    if not math.isfinite(args.limiar_db) or args.limiar_db >= 0:
        raise ValueError("--limiar-db precisa ser um número finito negativo.")
    if args.pasta.exists():
        raise ValueError("Escolha uma pasta nova para a análise.")
    probe = sondar(fonte)
    v = next((s for s in probe["streams"] if s["codec_type"] == "video" and
              not s.get("disposition", {}).get("attached_pic")), None)
    audios = [s for s in probe["streams"] if s["codec_type"] == "audio"]
    if not v or not audios:
        raise ValueError("A fonte precisa conter vídeo e áudio.")
    if len(audios) > 1 and args.audio is None:
        raise ValueError(f"Fonte com {len(audios)} faixas de áudio. Selecione --audio de 0 a {len(audios)-1}.")
    idx = args.audio or 0
    if not 0 <= idx < len(audios):
        raise ValueError("Faixa de áudio fora do intervalo.")
    audio = audios[idx]["index"]
    duracao = round(float(probe["format"]["duration"])*1000)
    meta = dict(fonte=str(fonte), duracao_ms=duracao, video=v["index"],
                audio=audio, dimensoes=dimensoes(v), sar=v.get("sample_aspect_ratio","1:1"),
                perfil=args.perfil, limiar_db=args.limiar_db)
    if args.duracao_alvo_ms is not None:
        if args.duracao_alvo_ms <= 0:
            raise ValueError("--duracao-alvo-ms deve ser positiva.")
        meta["duracao_alvo_ms"] = args.duracao_alvo_ms
    if args.termo_legenda:
        validar_termos(args.termo_legenda)
        meta["termos_legenda"] = args.termo_legenda
    for campo in ("rastreamento_facial", "privacidade"):
        escolha = getattr(args, campo)
        if escolha is not None:
            meta[campo] = escolha == "sim"
    cameras = _caminhos_cameras(args.cameras)
    minimo,respiro = PERFIS[args.perfil]
    etapas = {}

    def executar_etapa(nome, funcao, *parametros):
        comeco = perf_counter()
        resultado = funcao(*parametros)
        etapas[nome] = dict(inicio_s=round(comeco-inicio, 4), duracao_s=round(perf_counter()-comeco, 4))
        return resultado

    args.pasta.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.pasta.parent) as tmp:
        projeto = Path(tmp)/"project"
        tecnico = projeto/TECHNICAL
        tecnico.mkdir(parents=True)
        # Os originais são somente leitura. A recuperação depende da fala
        # e das pausas e pode começar antes do fim da sincronização.
        with ThreadPoolExecutor(max_workers=1 if args.sequencial else 4) as pool:
            digest = pool.submit(executar_etapa, "sha256", assinatura, fonte)
            whisper = SessaoWhisper()
            silencios = pool.submit(executar_etapa, "pausas", detectar_pausas,
                                    fonte, audio, minimo/1000, args.limiar_db, duracao)
            fala = pool.submit(executar_etapa, "transcricao", transcrever,
                               fonte, audio, tecnico, modelo, args.idioma, args.cpu, whisper,
                               silencios.result if args.reiniciar_apos_pausa else None)
            if cameras:
                sync = pool.submit(executar_etapa, "sync", _alinhar, fonte, audio, cameras)
            palavras, pausas = fala.result(), silencios.result()
            if not args.sem_recuperacao:
                recuperacao = pool.submit(executar_etapa, "recuperacao", recuperar,
                                         tecnico, palavras, pausas, duracao, modelo,
                                         args.idioma, args.cpu, args.vocabulario, whisper)
                palavras, tentativas = recuperacao.result()
                if tentativas:
                    total = sum(x["estado"] == "proposta" for x in tentativas)
                    print(f"Recuperação · {total}/{len(tentativas)} blocos com proposta. "
                          "Confira todos os intervalos de recovery.json no áudio.")
            meta["sha256"] = digest.result()
            if cameras:
                resultados, tempos = sync.result()
                _salvar_sincronia(projeto, meta, resultados, tempos)
                etapas["sync"].update(extracao_s=round(tempos["extracao"], 4),
                                      alinhamento_s=round(tempos["alinhamento"], 4))
        itens = executar_etapa("candidatos", candidatos, pausas, palavras, respiro, duracao)
        salvar(tecnico/"fonte.json", meta)
        salvar(tecnico/"transcricao.json", palavras)
        salvar(tecnico/"pausas.json", pausas)
        salvar(projeto/"decisoes.json", itens)
        comp = carregar_composicao(projeto, duracao)
        codigo = revisao_projeto(meta, palavras, itens, comp)
        (projeto/"plano.md").write_text(relatorio(meta, itens, [], codigo, comp, [(0, duracao)]), encoding="utf-8")
        janelas = janelas_revisao(itens, [(0, duracao)])
        revisao_inicial = dict(candidatos=len(itens), janelas=len(janelas["janelas"]),
                               contexto_ms=janelas["contexto_ms"], individual_ms=janelas["individual_ms"],
                               agrupado_ms=janelas["agrupado_ms"])
        salvar(tecnico/"analysis-timings.json", dict(
            paralelo=not args.sequencial, total_s=round(perf_counter()-inicio, 4),
            etapas=etapas, revisao_inicial=revisao_inicial, whisper=whisper.resumo()))
        # Reserva exclusiva. Falhas anteriores a este ponto não deixam análise parcial.
        args.pasta.mkdir()
        for arquivo in projeto.iterdir():
            arquivo.rename(args.pasta/arquivo.name)
    print(f"Plano e material de revisão em {args.pasta.resolve()}.")
    try:
        validar(meta, palavras, itens)
    except ValueError as exc:
        print(f"A transcrição exige correção antes da montagem: {exc}")
    if not palavras:
        print("Nenhuma fala reconhecida. Conferir a faixa selecionada antes de aprovar.")


def privacidade(args):
    try:
        meta, palavras, itens = carregar(args.pasta)
        comp = carregar_composicao(args.pasta, meta["duracao_ms"])
        resultado = conferir(args.pasta, meta, palavras, itens, comp, args.referencias)
    except ErroPrivacidade as exc:
        sys.exit(str(exc))
    except (ValueError, KeyError, OSError, TypeError, AttributeError):
        sys.exit("Verificação inconclusiva. Confira o plano, as referências, a prévia e o Swift local.")
    print("\n".join(resumo(resultado)))
    if resultado["ausentes"] or resultado["alerts"]:
        sys.exit(1)


def _preparar_revisao(pasta, *, aprovar=False):
    meta, palavras, itens = carregar(pasta)
    comp = carregar_composicao(pasta, meta["duracao_ms"])
    cortes, mantidos = validar(meta, palavras, itens, aprovar=aprovar)
    transicoes = planejar_transicoes(meta, comp, mantidos, RAIZ)
    codigo = revisao_projeto(meta, palavras, itens, comp, transicoes)
    reg = dict(revisao=codigo, fonte=meta, decisoes=itens, mantidos=mantidos,
               legendas=legendas(palavras, mantidos, termos=meta.get("termos_legenda", ())))
    if comp is not None:
        reg["composicao"] = comp
    if transicoes:
        reg["transicoes"] = transicoes
    return reg, cortes, relatorio(meta, itens, cortes, codigo, comp, mantidos, transicoes)


def plano(args):
    _, _, md = _preparar_revisao(args.pasta)
    # Substituição atômica preserva qualquer arquivo externo referenciado por um link.
    with tempfile.NamedTemporaryFile(mode="w", dir=args.pasta, delete=False, encoding="utf-8") as f:
        f.write(md)
    Path(f.name).replace(args.pasta/"plano.md")
    print(md)


def montar(args):
    reg, cortes, md = _preparar_revisao(args.pasta, aprovar=True)
    meta, itens, mantidos = reg["fonte"], reg["decisoes"], reg["mantidos"]
    comp, transicoes = reg.get("composicao"), reg.get("transicoes", [])
    codigo = reg["revisao"]
    if args.aprovar != codigo:
        raise ValueError("A revisão mudou ou está incorreta. Gere e apresente o plano atualizado.")
    if assinatura(Path(meta["fonte"])) != meta["sha256"]:
        raise ValueError("O arquivo de origem mudou desde a análise.")
    registro = ler(args.reusar_video/"registro.json") if args.reusar_video else None
    # Uma cópia de áudio de uma montagem HD antiga não comprova os originais.
    tamanho = tamanho_montagem(comp) if comp else None
    verificar = comp and (transicoes or tamanho in (PREVIA, GRADE_VERTICAL) or
                          (tamanho == GRADE and (registro is None or "sha256_visuais" in registro)))
    originais = assinaturas_visuais(comp, RAIZ) if verificar else None
    saida = new_revision(args.pasta, ASSEMBLIES, codigo)
    saida.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=saida.parent) as tmp:
        trabalho = Path(tmp)
        pacote = trabalho/"assembly"
        pacote.mkdir()
        audio, video = trabalho/"audio.flac", trabalho/"imagem.mp4"
        audio_editado(meta, mantidos, itens, audio, trabalho/"audio.ffscript")
        if args.reusar_video:
            video = args.reusar_video/"montagem.mp4"
            if registro["revisao"] != codigo or assinatura(video) != registro["sha256_montagem"]:
                raise ValueError("A imagem a reutilizar não corresponde à montagem desta revisão.")
            if originais is not None and originais != registro.get("sha256_visuais"):
                raise ValueError("As mídias visuais da prévia mudaram ou não puderam ser verificadas.")
        elif comp is not None:
            montar_video_composto(meta, comp, cortes, mantidos, video, trabalho/"video.ffscript",
                                  RAIZ, args.encoder, transicoes=transicoes)
        else:
            video_editado(meta, cortes, video, trabalho/"video.ffscript", args.encoder,
                          transicoes=transicoes, raiz=RAIZ)
        mp4 = pacote/"montagem.mp4"
        normalizar_e_montar(video, audio, mp4)
        # A tentativa intermediária fica fora da entrega.
        for resto in pacote.glob("mix-*.mp4"):
            resto.unlink()
        v_mp4 = next(s for s in sondar(mp4)["streams"] if s["codec_type"] == "video")
        cues = reg["legendas"]
        exportar_legendas(pacote, cues)
        reg.update(sha256_montagem=assinatura(mp4), dimensoes_montagem=list(dimensoes(v_mp4)))
        if originais is not None:
            reg["sha256_visuais"] = originais
        salvar(pacote/"registro.json", reg)
        (pacote/"plano-aprovado.md").write_text(md, encoding="utf-8")
        (pacote/"qualidade.md").write_text(
            relatorio_qc(mp4, meta, itens, mantidos, cues, composicao=comp, transicoes=transicoes), encoding="utf-8"
        )
        pacote.rename(saida)
    print(f"Primeira montagem, legendas e relatório em {saida.resolve()}.")


def _caminhos_cameras(cameras):
    caminhos = [c.resolve(strict=True) for c in cameras]
    if len({c.stem for c in caminhos}) != len(caminhos):
        raise ValueError("Cada câmera precisa ter um nome de arquivo distinto sem a extensão.")
    return caminhos


def _alinhar(fonte, audio, cameras):
    tempos = {}
    resultados = sincronizar_cameras(fonte, cameras, audio_tela=audio, tempos=tempos)
    return resultados, tempos


def sincronizar(args):
    meta = ler(technical_dir(args.pasta) / "fonte.json")
    resultados, tempos = _alinhar(Path(meta["fonte"]), meta["audio"], _caminhos_cameras(args.cameras))
    _salvar_sincronia(args.pasta, meta, resultados, tempos)


def _salvar_sincronia(pasta, meta, resultados, tempos):
    comp_path = pasta / "composition.json"
    if comp_path.is_file():
        comp = ler(comp_path)
    else:
        w, h = meta["dimensoes"]
        comp = {"preview_height": PREVIA[1]} if w > h and meta["perfil"] != "Reels" else {}
    if not isinstance(comp, dict):
        raise ValueError("composition.json deve conter um objeto JSON.")
    existentes = {
        c["id"]: c for c in comp.get("cameras", [])
        if isinstance(c, dict) and "id" in c
    }
    cameras = []
    for res in resultados:
        entrada = dict(res)
        anterior = existentes.get(res["id"])
        if anterior and "face_center" in anterior:
            entrada["face_center"] = anterior["face_center"]
        cameras.append(entrada)
    comp["cameras"] = cameras
    salvar(comp_path, comp)
    print(f"Extração de áudio · {tempos['extracao']:.2f} s · alinhamento e deriva · "
          f"{tempos['alinhamento']:.2f} s", file=sys.stderr)
    print("| Câmera | Offset (ms) | Deriva (ms) | Correlação | Aviso |")
    print("|---|---:|---:|---:|---|")
    for res in resultados:
        aviso = res.get("aviso") or "—"
        print(f"| {res['id']} | {res['offset_ms']} | {res['drift_ms']} | {res['correlation']:.4f} | {aviso} |")


def efeitos(args):
    if (args.uhd or args.somente_camada) and not args.incremental:
        raise ValueError("--uhd e --somente-camada exigem --incremental.")
    reg = ler(args.pasta/"registro.json")
    video = args.pasta/"montagem.mp4"
    if assinatura(video) != reg["sha256_montagem"]:
        raise ValueError("O vídeo difere da montagem registrada.")
    saida = args.pasta/"hyperframes"
    overlays_spec = carregar_beats(args.pasta, reg, args.overlays, obrigatorio=bool(args.camada or args.incremental))
    if overlays_spec and not overlays_spec["overlays"] and (
            overlays_spec.get("screen_zooms") or (reg.get("composicao") or {}).get("screen_zooms")):
        raise ValueError("Para ampliar somente a tela, use finalizar --camada-4k sem fornecer um MOV.")
    if ((overlays_spec or {}).get("screen_zooms") and (args.camada or args.incremental)
            and not (args.somente_camada or args.uhd)):
        raise ValueError("screen_zooms adicionais exigem a camada UHD e finalizar --camada-4k.")
    if args.incremental and any("scene" in x for x in overlays_spec["overlays"]):
        raise ValueError("Cena personalizada requer o scaffold editável e --camada para preservar o JavaScript.")
    if args.camada or args.incremental:
        from editing.motion import aplicar_camada, camada_incremental
        if args.burn_subtitles:
            raise ValueError("Não é possível queimar legendas na camada compacta.")
        camada = args.camada or camada_incremental(args.pasta, video, overlays_spec, args.uhd)
        if args.uhd or args.somente_camada:
            return
        codigo = revisao([reg["sha256_montagem"], overlays_spec, assinatura(camada), args.encoder])
        destino = saida/f"efeitos-{codigo}.mp4"
        recibo = destino.with_suffix(".json")
        if not destino.exists():
            aplicar_camada(video, camada, overlays_spec, destino, args.encoder)
            salvar(recibo, dict(sha256=assinatura(destino), spec=overlays_spec,
                                montagem=reg["sha256_montagem"]))
        elif not recibo.is_file() or ler(recibo)["sha256"] != assinatura(destino):
            raise ValueError("Composição existente sem verificação.")
        print(f"Composição visual em {destino.resolve()}")
        return
    probe = sondar(video)
    v = next(s for s in probe["streams"] if s["codec_type"] == "video")
    w, h = dimensoes(grade_efeitos(v, overlays_spec) if overlays_spec else v)
    dur = float(probe["format"]["duration"])
    cues = reg["legendas"] if args.burn_subtitles else None
    conteudo = gerar_composicao_html(
        w, h, dur, video_src="montagem.mp4",
        legendas_cues=cues, overlays_spec=overlays_spec, montagem=args.pasta,
    )
    if saida.exists():
        # Não sobrescrever alterações manuais nem os arquivos das entregas anteriores.
        saida = saida/f"preview-{revisao(conteudo)}"
        if (saida/"index.html").is_file() and (saida/"index.html").read_text() == conteudo:
            print(f"Composição existente em {saida.resolve()}.")
            return
    with tempfile.TemporaryDirectory(dir=args.pasta) as tmp:
        pacote = Path(tmp)/"hyperframes"
        pacote.mkdir()
        destino = pacote/"montagem.mp4"
        try:
            os.link(video, destino)
        except OSError:
            shutil.copyfile(video, destino)
        (pacote/"index.html").write_text(conteudo, encoding="utf-8")
        pacote.rename(saida)
    print(f"Composição HyperFrames da montagem aprovada em {saida.resolve()}.")


def qualidade(args):
    reg = ler(args.pasta/"registro.json")
    cues, comp = dados_entrega(args.video, reg)
    pretos = None
    if args.frames:
        spec = efeitos_revisao(args.pasta, reg, args.video, args.overlays)
        destino, pretos = extrair_quadros(args.pasta, args.video, reg, spec)
        print("Quadros para revisão em", destino)
    if args.comparar_video:
        quantidade, pretos = comparar_video(args.video, args.comparar_video)
        print(f"Todos os {quantidade} quadros decodificados e seus tempos coincidem com a referência.")
    print(relatorio_qc(args.video, reg["fonte"], reg["decisoes"], reg["mantidos"],
                       cues, composicao=comp, escuros=pretos,
                       transicoes=reg.get("transicoes", []),
                       guia_silencioso=getattr(args, "guia_silencioso", False)))


def _blocos_legenda(arquivo):
    blocos = arquivo.read_text(encoding="utf-8").strip().split("\n\n")
    cabecalho = 2 if arquivo.suffix == ".srt" else 1
    for bloco in blocos:
        linhas = bloco.splitlines()
        yield linhas[:cabecalho], " ".join(linhas[cabecalho:])


def parte_visual(spec):
    return dict(spec, overlays=[{k: v for k, v in x.items() if k not in ("sfx", "sfx_db")}
                                for x in spec["overlays"]])


def finalizar(args):
    reg = ler(args.pasta/"registro.json")
    base = args.pasta/"montagem.mp4"
    if assinatura(base) != reg["sha256_montagem"]:
        raise ValueError("A montagem de referência mudou.")
    streams = sondar(base)["streams"]
    ref = next(s for s in streams if s["codec_type"] == "video")
    voz = next(s for s in streams if s["codec_type"] == "audio")
    if not args.camada_4k:
        if args.video is None:
            raise ValueError("Informe o vídeo renderizado da composição.")
        video = next(s for s in sondar(args.video)["streams"] if s["codec_type"] == "video")
        tolerancia = 1 / float(Fraction(video["avg_frame_rate"])) + .001
        if abs(float(video["duration"]) - float(ref["duration"])) > tolerancia:
            raise ValueError("A duração da composição difere da montagem aprovada. Revise a linha do tempo.")
    comp = reg.get("composicao")
    sha = assinatura(args.video) if args.video else "sem-camada"
    srt = getattr(args, "legendas_revisadas", None)
    if srt:
        reg["legendas"] = ler_srt_revisado(srt, reg["legendas"], sum(b-a for a,b in reg["mantidos"]))
    codigo = sha[:16]
    recibo = args.video.with_suffix(".json") if args.video else None
    if recibo and args.video.stem.startswith("efeitos-") and recibo.is_file():
        dados = ler(recibo)
        if dados["sha256"] != sha or dados["montagem"] != reg["sha256_montagem"]:
            raise ValueError("A composição visual foi alterada.")
        spec = dados["spec"]
        if args.overlays:
            novo = carregar_beats(args.pasta, reg, args.overlays)
            if parte_visual(novo) != parte_visual(spec):
                raise ValueError("A composição visual mudou. Execute efeitos novamente.")
            spec = novo
    else:
        spec = carregar_beats(args.pasta, reg, args.overlays, obrigatorio=args.camada_4k)
    if not args.video and (spec["overlays"] or not (
            spec.get("screen_zooms") or (comp or {}).get("screen_zooms"))):
        raise ValueError("Informe o MOV da camada UHD, exceto para zooms de tela sem artes.")
    if (spec or {}).get("screen_zooms") and not args.camada_4k:
        raise ValueError("Use finalizar --camada-4k para aplicar os screen_zooms da entrega.")
    sons = preparar_sons(spec, float(voz["duration"]))
    anterior = None
    controle = {}
    if args.camada_4k:
        from editing.uhd import chave_imagem, imagem_verificada, pacotes_video, preparar_uhd, renderizar_uhd
        chave = chave_imagem(reg, parte_visual(spec), RAIZ, sha, args.encoder)
        legendas_base = ["srt-revisado-v1"] if srt else [
                         assinatura(args.pasta/nome) if (args.pasta/nome).is_file() else None
                         for nome in ("legendas.srt", "legendas.vtt")]
        codigo = revisao([chave, reg["revisao"], reg["legendas"], legendas_base, args.idioma_legenda, sons])
        anterior = imagem_verificada(args.pasta, chave, codigo)
        if anterior and anterior[0].parent.name == codigo:
            pasta = anterior[0].parent
            if (not (pasta/"qualidade.md").is_file() or
                    any(assinatura(pasta/nome) != anterior[1]["legendas"][nome]
                        for nome in ("legendas.srt", "legendas.vtt"))):
                raise ValueError("A entrega UHD existente está incompleta ou foi modificada.")
            print(f"Entrega UHD existente verificada em {pasta.resolve()}.")
            print(relatorio_pos_entrega(args.pasta), end="")
            return
    elif srt:
        codigo = revisao([reg["sha256_montagem"], codigo, args.idioma_legenda, sons, reg["legendas"]])
    elif sons:
        codigo = revisao([reg["sha256_montagem"], codigo, args.idioma_legenda, sons])
    saida = new_revision(args.pasta, DELIVERIES, codigo)
    saida.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=saida.parent) as tmp, ThreadPoolExecutor(max_workers=4) as pool:
        pacote = Path(tmp)/"delivery"
        pacote.mkdir()
        exportar_legendas(pacote, reg["legendas"], preservar_linhas=bool(srt))
        # Preserve a divisão revisada das linhas sem aceitar novos textos ou tempos.
        for nome in ("legendas.srt", "legendas.vtt"):
            revisada = args.pasta/nome
            if not srt and revisada.is_file() and list(_blocos_legenda(revisada)) == list(_blocos_legenda(pacote/nome)):
                shutil.copyfile(revisada, pacote/nome)
        final = pacote/"final.mp4"
        audio = misturar(base, sons, Path(tmp), voz["duration"], voz["channels"])
        if args.camada_4k:
            # A faixa AAC já foi codificada e será copiada para o MP4.
            medicao = pool.submit(medir, audio, "a:0", com_prova=True)
        if spec:
            salvar(pacote/"overlays.json", spec)
        if sons:
            salvar(pacote/"sfx.json", sons)
        if args.camada_4k and not anterior:
            comp = renderizar_uhd(reg, spec, RAIZ, base, args.video, final, args.idioma_legenda,
                                  Path(tmp)/"uhd.ffscript", args.encoder, audio, controle=controle)
        else:
            imagem = args.video
            if anterior:
                imagem, dados_uhd = anterior
                comp, _ = preparar_uhd(reg, spec)
                original = pool.submit(pacotes_video, imagem)
                print(f"Reutilizando vídeo UHD verificado de {imagem.parent.name}.")
            entrada, trilha = [], []
            if reg["legendas"]:
                entrada = ["-i", pacote/"legendas.srt"]
                trilha = ["-map", "2:0", "-c:s", "mov_text", "-metadata:s:s:0",
                          f"language={args.idioma_legenda}", "-disposition:s:0", "default"]
            ff("-i", imagem, "-i", audio, *entrada, "-map", "0:v:0", "-map", "1:a:0", *trilha,
               "-c:v", "copy", "-c:a", "copy", "-movflags", "+faststart", final)
            if anterior:
                copia = pool.submit(pacotes_video, final)
                controle["pretos"] = dados_uhd["pretos"]
        medida = None
        if args.camada_4k:
            pcm_final = pool.submit(assinatura_pcm, final)
        recibo_final = dict(
            revisao=reg.get("revisao", args.pasta.name), sha256_montagem=reg["sha256_montagem"],
            sha256_video=assinatura(final), srt_revisado=bool(srt),
            legendas={nome: assinatura(pacote/nome) for nome in ("legendas.srt", "legendas.vtt")})
        if args.camada_4k:
            recibo_final.update(output=comp["output"], imagem=chave, pretos=controle["pretos"])
            medida = medicao.result()
            if pcm_final.result() != medida["sha256_pcm"]:
                raise ValueError("As amostras ou os tempos do áudio UHD mudaram na cópia.")
        salvar(pacote/("exportacao-4k.json" if args.camada_4k else "delivery.json"), recibo_final)
        (pacote/"qualidade.md").write_text(
            relatorio_qc(final, reg["fonte"], reg["decisoes"], reg["mantidos"],
                         reg["legendas"], composicao=comp, escuros=controle.get("pretos"), medida=medida,
                         transicoes=reg.get("transicoes", [])),
            encoding="utf-8",
        )
        # A conferência dos pacotes roda junto com a medição do AAC final.
        if anterior and original.result() != copia.result():
            raise ValueError("A cópia do vídeo UHD alterou os pacotes ou os tempos.")
        pacote.rename(saida)
    print(f"Versão final com {len(sons)} efeito(s) de som e relatório em {saida.resolve()}.")
    print(relatorio_pos_entrega(args.pasta), end="")


def versoes(args):
    print(relatorio_versoes(args.pasta, limite=args.limite), end="")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="comando", required=True)
    p = sub.add_parser("analisar", help="transcrever e propor decisões em uma pasta nova")
    p.add_argument("video", type=Path)
    p.add_argument("pasta", type=Path)
    p.add_argument("--perfil", choices=PERFIS, default="Educational")
    p.add_argument("--modelo", type=Path, default=RAIZ/"models"/"ggml-base.bin")
    p.add_argument("--idioma", default="pt")
    p.add_argument("--cpu", action="store_true", help="desativar GPU no whisper-cli")
    p.add_argument("--reiniciar-apos-pausa", action="store_true",
                   help="experimental: reiniciar o Whisper no fim de uma pausa inicial longa")
    p.add_argument("--sem-recuperacao", action="store_true", help="usar só a primeira transcrição")
    p.add_argument("--duracao-alvo-ms", type=int, help="comparar a duração planejada com a meta do clipe")
    p.add_argument("--termo-legenda", action="append", metavar="NOME",
                   help="preferir manter juntas as palavras de um nome ou termo técnico (repetível)")
    p.add_argument("--vocabulario", default="", help="termos públicos para orientar a recuperação")
    p.add_argument("--limiar-db", type=float, default=-35)
    p.add_argument("--audio", type=int, help="índice da faixa entre as faixas de áudio, começando em zero")
    p.add_argument("--cameras", nargs="+", type=Path, default=[], help="alinhar as câmeras durante a análise")
    p.add_argument("--sequencial", action="store_true", help="executar uma tarefa de análise por vez")
    p.add_argument("--rastreamento-facial", choices=("sim", "nao", "não"),
                   help="registrar a escolha de rastreamento do retrato lateral para a edição")
    p.add_argument("--privacidade", choices=("sim", "nao", "não"),
                   help="registrar a escolha da revisão dedicada de privacidade para o plano")
    p.set_defaults(func=preparar)
    p = sub.add_parser("sync", help="sincronizar câmeras com a gravação de tela e atualizar composition.json")
    p.add_argument("pasta", type=Path, help="pasta da análise")
    p.add_argument("cameras", nargs="+", type=Path, help="arquivos de vídeo das câmeras")
    p.set_defaults(func=sincronizar)
    p = sub.add_parser("plano", help="validar decisões e apresentar a revisão para aprovação")
    p.add_argument("pasta", type=Path)
    p.set_defaults(func=plano)
    p = sub.add_parser("montar", help="executar uma revisão aprovada")
    p.add_argument("pasta", type=Path)
    p.add_argument("--aprovar", required=True, metavar="REVISAO")
    p.add_argument("--encoder", choices=ENCODERS, default="auto")
    p.add_argument("--reusar-video", type=Path, metavar="PASTA",
                   help="reutilizar a imagem verificada da mesma revisão ao refazer a mixagem")
    p.set_defaults(func=montar)
    p = sub.add_parser("storyboard", help="gerar uma página com uma prévia por intervenção")
    p.add_argument("pasta", type=Path)
    p.add_argument("--overlays", type=Path)
    p.set_defaults(func=storyboard)
    p = sub.add_parser("efeitos", help="preparar composição HyperFrames após aprovar a montagem")
    p.add_argument("pasta", type=Path, help="pasta da montagem")
    p.add_argument("--aprovar-montagem", required=True, action="store_true")
    p.add_argument("--encoder", choices=ENCODERS, default="auto")
    p.add_argument("--burn-subtitles", action="store_true", default=False,
                   help="incluir legendas queimadas na composição HTML")
    p.add_argument("--overlays", type=Path,
                   help="arquivo JSON de overlays (padrão: overlays.json na pasta da montagem, se existir)")
    grupo = p.add_mutually_exclusive_group()
    grupo.add_argument("--incremental", action="store_true", help="renderizar e reutilizar os clipes por conteúdo")
    p.add_argument("--uhd", action="store_true", help="gerar só a camada UHD com --incremental")
    p.add_argument("--somente-camada", action="store_true", help="gerar só o MOV com --incremental")
    grupo.add_argument("--camada", type=Path, help="aplicar MOV transparente com as animações em sequência, sem lacunas")
    p.set_defaults(func=efeitos)
    p = sub.add_parser("finalizar", help="combinar a composição visual com o áudio aprovado")
    p.add_argument("pasta", type=Path, help="pasta da montagem de referência")
    p.add_argument("video", type=Path, nargs="?", help="vídeo ou MOV (opcional para zooms sem artes em 4K)")
    p.add_argument("--overlays", type=Path, help="especificação de efeitos para esta entrega")
    p.add_argument("--legendas-revisadas", type=Path, metavar="ARQUIVO.srt",
                   help="usar tempos e quebras do SRT revisado, mantendo as palavras aprovadas")
    p.add_argument("--camada-4k", action="store_true",
                   help="usar como vídeo de entrada um MOV de efeitos UHD compactados e recompor as câmeras")
    p.add_argument("--encoder", choices=ENCODERS, default="auto")
    p.add_argument("--idioma-legenda", default="por",
                   help="código ISO 639-2 do idioma da legenda (padrão: por)")
    p.set_defaults(func=finalizar)
    p = sub.add_parser("qualidade", help="medir novamente uma exportação MP4 da montagem")
    p.add_argument("pasta", type=Path, help="pasta da montagem de referência")
    p.add_argument("video", type=Path)
    p.add_argument("--frames", action="store_true", help="extrair PNGs e índice de eventos para revisão")
    p.add_argument("--guia-silencioso", action="store_true",
                   help="conferir silêncio intencional de uma guia para narração")
    p.add_argument("--comparar-video", type=Path, metavar="REFERENCIA.mp4",
                   help="exigir pixels e tempos de apresentação idênticos aos de outro MP4")
    p.add_argument("--overlays", type=Path)
    p.set_defaults(func=qualidade)
    p = sub.add_parser("privacidade", help="conferir referências visuais antes de montar (macOS)")
    p.add_argument("pasta", type=Path)
    p.add_argument("--referencias", required=True, type=Path)
    p.set_defaults(func=privacidade)
    p = sub.add_parser("revisar", help="revisar vídeo, texto, decisões e notas no navegador local")
    p.add_argument("pasta", type=Path)
    p.add_argument("--porta", type=int, default=0)
    p.add_argument("--sem-navegador", action="store_true")
    p.add_argument("--contexto-ms", type=int, default=2000, help="margem de cada lado da decisão")
    p.add_argument("--listar-janelas", action="store_true", help="listar tempos e índices em JSON sem abrir o vídeo")
    p.set_defaults(func=revisar)
    p = sub.add_parser("versoes", help="conferir entregas e estimar a limpeza sem apagar arquivos")
    p.add_argument("pasta", type=Path, help="diretório assemblies da gravação")
    p.add_argument("--limite", type=int, default=3, help="limiar para o aviso de revisões antigas (padrão: 3)")
    p.set_defaults(func=versoes)
    args = parser.parse_args()
    inicio = perf_counter()
    try:
        args.func(args)
    except (ValueError, KeyError, OSError, StopIteration, TypeError) as exc:
        sys.exit(f"Erro: {exc}")
    if args.comando in {"analisar", "sync", "privacidade", "montar", "storyboard", "efeitos", "finalizar", "qualidade"}:
        print(f"Tempo de {args.comando} · {perf_counter()-inicio:.2f} s", file=sys.stderr)

if __name__ == "__main__":
    main()
