"""Intervenções discretas no áudio aprovado, no relógio da montagem."""
from pathlib import Path
import math

from .media import assinatura, ff, normalizar_e_montar

SFX = Path(__file__).resolve().parents[1]/"assets"/"sfx"


def preparar_sons(spec, duracao):
    sons = []
    for item in (spec or {}).get("overlays", []):
        if "sfx" not in item:
            if "sfx_db" in item:
                raise ValueError("sfx_db exige um arquivo sfx.")
            continue
        nome, db = item["sfx"], item.get("sfx_db", -18)
        if not isinstance(nome, str) or Path(nome).name != nome or not nome.endswith(".wav"):
            raise ValueError("sfx deve identificar um WAV de assets/sfx/.")
        arquivo = SFX/nome
        if not arquivo.is_file() or arquivo.is_symlink():
            raise ValueError("Som não encontrado na biblioteca local.")
        if type(db) not in (int, float) or not math.isfinite(db) or not -60 <= db <= 0:
            raise ValueError("sfx_db deve estar entre -60 e 0 dB.")
        ms = round(item["start"]*1000)
        if not 0 <= ms < duracao*1000:
            raise ValueError("Som fora da montagem.")
        sons.append(dict(ms=ms, nome=nome, db=db, sha256=assinatura(arquivo)))
    return sons


def misturar(base, sons, tmp, duracao, canais):
    if not sons:
        return base
    if canais not in (1, 2):
        raise ValueError("Mixagem de efeitos requer narração mono ou estéreo.")
    layout = "stereo" if canais == 2 else "mono"
    entradas = ["-i", base]
    filtros = [f"[0:a:0]aresample=48000,aformat=channel_layouts={layout},atrim=end={duracao}[a0]"]
    for i, som in enumerate(sons, 1):
        entradas.extend(["-i", SFX/som["nome"]])
        filtros.append(f"[{i}:a:0]aresample=48000,aformat=channel_layouts={layout},"
                       f"volume={som['db']}dB,adelay={som['ms']}:all=1[a{i}]")
    pads = "".join(f"[a{i}]" for i in range(len(sons)+1))
    filtros.append(f"{pads}amix=inputs={len(sons)+1}:duration=first:normalize=0[out]")
    bruto, mix = tmp/"mix.flac", tmp/"mix.m4a"
    ff(*entradas, "-filter_complex", ";".join(filtros), "-map", "[out]", "-c:a", "flac", bruto)
    normalizar_e_montar(None, bruto, mix)
    return mix
