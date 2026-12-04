#!/usr/bin/env python3
"""Fluxo local de edição com decisões editoriais por revisão."""
import argparse
import hashlib
import html
import json
import math
import shutil
import sys
import tempfile
from pathlib import Path
from string import Template
from fractions import Fraction

from editing.media import (assinatura, audio_editado, detectar_pausas, ff, ler, normalizar_e_montar,
                           salvar, sondar, transcrever, video_editado)
from editing.plan import PERFIS, candidatos, exportar_legendas, legendas, relatorio, validar
from editing.quality import dimensoes, relatorio_qc

RAIZ = Path(__file__).resolve().parent


def revisao(dados):
    return hashlib.sha256(json.dumps(dados, sort_keys=True).encode()).hexdigest()[:16]


def carregar(pasta):
    return (ler(pasta/"_tecnico"/"fonte.json"), ler(pasta/"_tecnico"/"transcricao.json"),
            ler(pasta/"decisoes.json"))


def preparar(args):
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
    meta = dict(fonte=str(fonte), sha256=assinatura(fonte), duracao_ms=duracao, video=v["index"],
                audio=audio, dimensoes=dimensoes(v), sar=v.get("sample_aspect_ratio","1:1"),
                perfil=args.perfil, limiar_db=args.limiar_db)
    minimo,respiro = PERFIS[args.perfil]
    args.pasta.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.pasta.parent) as tmp:
        projeto = Path(tmp)/"projeto"
        tecnico = projeto/"_tecnico"
        tecnico.mkdir(parents=True)
        palavras = transcrever(fonte, audio, tecnico, modelo, args.idioma)
        pausas = detectar_pausas(fonte, audio, minimo/1000, args.limiar_db, duracao)
        itens = candidatos(pausas, palavras, respiro, duracao)
        salvar(tecnico/"fonte.json", meta)
        salvar(tecnico/"transcricao.json", palavras)
        salvar(tecnico/"pausas.json", pausas)
        salvar(projeto/"decisoes.json", itens)
        dados = meta,palavras,itens
        (projeto/"plano.md").write_text(relatorio(meta,itens,[],revisao(dados)))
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


def plano(args):
    dados = carregar(args.pasta)
    cortes,_ = validar(*dados)
    md = relatorio(dados[0],dados[2],cortes,revisao(dados))
    # Substituição atômica preserva qualquer arquivo externo referenciado por um link.
    with tempfile.NamedTemporaryFile(mode="w", dir=args.pasta, delete=False, encoding="utf-8") as f:
        f.write(md)
    Path(f.name).replace(args.pasta/"plano.md")
    print(md)


def montar(args):
    meta, palavras, itens = dados = carregar(args.pasta)
    codigo = revisao(dados)
    if args.aprovar != codigo:
        raise ValueError("A revisão mudou ou está incorreta. Gere e apresente o plano atualizado.")
    cortes, mantidos = validar(*dados, aprovar=True)
    if assinatura(Path(meta["fonte"])) != meta["sha256"]:
        raise ValueError("O arquivo de origem mudou desde a análise.")
    saida = args.pasta/"montagens"/codigo
    if saida.exists():
        raise ValueError(f"Esta montagem já existe em {saida}.")
    saida.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=saida.parent) as tmp:
        trabalho = Path(tmp)
        pacote = trabalho/"montagem"
        pacote.mkdir()
        audio, video = trabalho/"audio.flac", trabalho/"imagem.mp4"
        audio_editado(meta, mantidos, itens, audio, trabalho/"audio.ffscript")
        video_editado(meta, cortes, video, trabalho/"video.ffscript")
        mp4 = pacote/"montagem.mp4"
        normalizar_e_montar(video, audio, mp4)
        # A tentativa intermediária fica fora da entrega.
        for resto in pacote.glob("mix-*.mp4"):
            resto.unlink()
        cues = legendas(palavras,mantidos)
        exportar_legendas(pacote, cues)
        salvar(pacote/"registro.json", dict(revisao=codigo, fonte=meta, decisoes=itens,
               mantidos=mantidos, legendas=cues, sha256_montagem=assinatura(mp4)))
        (pacote/"plano-aprovado.md").write_text(relatorio(meta,itens,cortes,codigo))
        (pacote/"qualidade.md").write_text(relatorio_qc(mp4,meta,itens,mantidos,cues))
        pacote.rename(saida)
    print(f"Primeira montagem, legendas e relatório em {saida.resolve()}.")


def efeitos(args):
    reg = ler(args.pasta/"registro.json")
    video = args.pasta/"montagem.mp4"
    if assinatura(video) != reg["sha256_montagem"]:
        raise ValueError("O vídeo difere da montagem registrada.")
    saida = args.pasta/"hyperframes"
    w,h = reg["fonte"]["dimensoes"]
    dur = float(sondar(video)["format"]["duration"])
    with tempfile.TemporaryDirectory(dir=args.pasta) as tmp:
        pacote = Path(tmp)/"hyperframes"
        pacote.mkdir()
        shutil.copyfile(video,pacote/"montagem.mp4")
        legendas_html = []
        for i,(a,b,txt) in enumerate(reg["legendas"]):
            legendas_html.append(f'<div id="legenda-{i}" class="clip legenda" data-start="{a/1000:.3f}" '
                                 f'data-duration="{(b-a)/1000:.3f}" data-track-index="2">'
                                 f'<span>{html.escape(txt)}</span></div>')
        modelo = (RAIZ/"editing"/"composition.html").read_text()
        (pacote/"index.html").write_text(Template(modelo).substitute(
            largura=w, altura=h, duracao=dur, legendas="\n".join(legendas_html)))
        if saida.exists():
            raise ValueError("A composição já existe. Abra a versão existente para editar.")
        pacote.rename(saida)
    print(f"Composição com legendas da montagem aprovada em {saida.resolve()}.")


def qualidade(args):
    reg = ler(args.pasta/"registro.json")
    print(relatorio_qc(args.video,reg["fonte"],reg["decisoes"],reg["mantidos"],reg["legendas"]))


def finalizar(args):
    reg = ler(args.pasta/"registro.json")
    base = args.pasta/"montagem.mp4"
    if assinatura(base) != reg["sha256_montagem"]:
        raise ValueError("A montagem de referência mudou.")
    video = next(s for s in sondar(args.video)["streams"] if s["codec_type"] == "video")
    ref = next(s for s in sondar(base)["streams"] if s["codec_type"] == "video")
    tolerancia = 1 / float(Fraction(video["avg_frame_rate"])) + .001
    if abs(float(video["duration"]) - float(ref["duration"])) > tolerancia:
        raise ValueError("A duração da composição difere da montagem aprovada. Revise a linha do tempo.")
    saida = args.pasta/"entregas"/assinatura(args.video)[:16]
    if saida.exists():
        raise ValueError(f"A entrega já existe em {saida}.")
    saida.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=saida.parent) as tmp:
        pacote = Path(tmp)/"entrega"
        pacote.mkdir()
        final = pacote/"final.mp4"
        ff("-i", args.video, "-i", base, "-map", "0:v:0", "-map", "1:a:0",
           "-c", "copy", "-movflags", "+faststart", final)
        exportar_legendas(pacote, reg["legendas"])
        (pacote/"qualidade.md").write_text(relatorio_qc(final,reg["fonte"],reg["decisoes"],
                                                       reg["mantidos"],reg["legendas"]))
        pacote.rename(saida)
    print(f"Versão final com o áudio aprovado e relatório em {saida.resolve()}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="comando", required=True)
    p = sub.add_parser("analisar", help="transcrever e propor decisões em uma pasta nova")
    p.add_argument("video", type=Path)
    p.add_argument("pasta", type=Path)
    p.add_argument("--perfil", choices=PERFIS, default="Educational")
    p.add_argument("--modelo", type=Path,
                   default=(RAIZ/"models"/"ggml-base.bin" if (RAIZ/"models"/"ggml-base.bin").exists() else RAIZ/"modelos"/"ggml-base.bin"))
    p.add_argument("--idioma", default="pt")
    p.add_argument("--limiar-db", type=float, default=-35)
    p.add_argument("--audio", type=int, help="índice da faixa entre as faixas de áudio, começando em zero")
    p.set_defaults(func=preparar)
    p = sub.add_parser("plano", help="validar decisões e apresentar a revisão para aprovação")
    p.add_argument("pasta", type=Path)
    p.set_defaults(func=plano)
    p = sub.add_parser("montar", help="executar uma revisão aprovada")
    p.add_argument("pasta", type=Path)
    p.add_argument("--aprovar", required=True, metavar="REVISAO")
    p.set_defaults(func=montar)
    p = sub.add_parser("efeitos", help="preparar composição HyperFrames após aprovar a montagem")
    p.add_argument("pasta", type=Path, help="pasta da montagem")
    p.add_argument("--aprovar-montagem", required=True, action="store_true")
    p.set_defaults(func=efeitos)
    p = sub.add_parser("finalizar", help="combinar a composição visual com o áudio aprovado")
    p.add_argument("pasta", type=Path, help="pasta da montagem de referência")
    p.add_argument("video", type=Path, help="composição renderizada na mesma linha do tempo")
    p.set_defaults(func=finalizar)
    p = sub.add_parser("qualidade", help="medir novamente uma exportação MP4 da montagem")
    p.add_argument("pasta", type=Path, help="pasta da montagem de referência")
    p.add_argument("video", type=Path)
    p.set_defaults(func=qualidade)
    args = parser.parse_args()
    try:
        args.func(args)
    except (ValueError, KeyError, OSError, StopIteration, TypeError) as exc:
        sys.exit(f"Erro: {exc}")

if __name__ == "__main__":
    main()
