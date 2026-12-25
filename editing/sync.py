"""Sincronização de câmeras com a gravação de tela por correlação cruzada de áudio."""
from array import array
import math
from operator import mul
from pathlib import Path
import subprocess
import sys
from time import perf_counter

LIMIAR_DERIVA_MS = 30
LIMIAR_CORRELACAO = 0.35


def _extrair_pcm(path: Path, audio: int | str, taxa_hz: int) -> array:
    if not path.is_file():
        raise ValueError(f"Arquivo de mídia não encontrado: {path}")
    args = [
        "ffmpeg", "-hide_banner", "-nostats", "-nostdin",
        "-i", str(path), "-map", f"0:{audio}",
        "-af", "aresample=async=1:first_pts=0",
        "-ac", "1", "-ar", str(taxa_hz), "-f", "s16le", "-",
    ]
    res = subprocess.run(args, capture_output=True)
    if res.returncode:
        erro = res.stderr.decode("utf-8", "replace")[-2500:]
        raise ValueError(f"ffmpeg falhou ao extrair áudio de {path}:\n{erro}")
    bruto = res.stdout
    if len(bruto) % 2:
        bruto = bruto[:-1]
    amostras = array("h")
    amostras.frombytes(bruto)
    if sys.byteorder != "little":
        amostras.byteswap()
    return amostras


def _envelope_rms(amostras: array, passo: int) -> list[float]:
    n = len(amostras) // passo
    env = [0.0] * n
    inv = 1.0 / passo
    for i in range(n):
        bloco = amostras[i * passo : (i + 1) * passo]
        env[i] = math.sqrt(sum(map(mul, bloco, bloco)) * inv)
    return env


def _prefixos(sinal: list[float]) -> tuple[list[float], list[float]]:
    n = len(sinal)
    ps = [0.0] * (n + 1)
    ps2 = [0.0] * (n + 1)
    acc = 0.0
    acc2 = 0.0
    for i, v in enumerate(sinal):
        acc += v
        acc2 += v * v
        ps[i + 1] = acc
        ps2[i + 1] = acc2
    return ps, ps2


def _melhor_lag(
    ref: list[float],
    alvo: list[float],
    alvo_inicio: int,
    janela: int,
    lag_min: int | None = None,
    lag_max: int | None = None,
    prefixos_ref: tuple[list[float], list[float]] | None = None,
) -> tuple[int, float]:
    n = min(janela, len(alvo) - alvo_inicio, len(ref))
    if n < 2:
        return 0, 0.0
    bloco = alvo[alvo_inicio : alvo_inicio + n]
    media_b = sum(bloco) / n
    db = [v - media_b for v in bloco]
    energia_b = sum(map(mul, db, db))
    if energia_b <= 1e-12:
        return 0, 0.0
    norma_b = math.sqrt(energia_b)

    ps, ps2 = prefixos_ref if prefixos_ref is not None else _prefixos(ref)
    pos_min = 0 if lag_min is None else max(0, alvo_inicio + lag_min)
    pos_max = len(ref) - n if lag_max is None else min(len(ref) - n, alvo_inicio + lag_max)
    if pos_min > pos_max:
        return 0, 0.0

    melhor_pos = pos_min
    melhor_corr = -1.0
    for pos in range(pos_min, pos_max + 1):
        soma_a = ps[pos + n] - ps[pos]
        soma_a2 = ps2[pos + n] - ps2[pos]
        var_a = soma_a2 - (soma_a * soma_a) / n
        if var_a <= 1e-12:
            continue
        corr = sum(map(mul, ref[pos : pos + n], db)) / (math.sqrt(var_a) * norma_b)
        if corr > melhor_corr:
            melhor_corr = corr
            melhor_pos = pos

    if melhor_corr < -1.0:
        return 0, 0.0
    return melhor_pos - alvo_inicio, max(-1.0, min(1.0, melhor_corr))


def _correlacao_em_lag(ref: list[float], alvo: list[float], lag: int) -> float:
    ini_alvo = max(0, -lag)
    ini_ref = ini_alvo + lag
    n = min(len(alvo) - ini_alvo, len(ref) - ini_ref)
    if n < 4:
        return 0.0
    a = ref[ini_ref : ini_ref + n]
    b = alvo[ini_alvo : ini_alvo + n]
    ma = sum(a) / n
    mb = sum(b) / n
    da = [x - ma for x in a]
    db = [x - mb for x in b]
    denom = math.sqrt(sum(map(mul, da, da)) * sum(map(mul, db, db)))
    if denom <= 1e-12:
        return 0.0
    return max(-1.0, min(1.0, sum(map(mul, da, db)) / denom))


def _janela_mais_energetica(env: list[float], janela: int) -> int:
    if len(env) <= janela:
        return 0
    ps, _ = _prefixos(env)
    melhor_i = 0
    melhor_energia = -1.0
    passo = max(1, janela // 4)
    for i in range(0, len(env) - janela + 1, passo):
        energia = ps[i + janela] - ps[i]
        if energia > melhor_energia:
            melhor_energia = energia
            melhor_i = i
    return melhor_i


def _refinar_janela(
    tela_pcm: list[float],
    cam_pcm: list[float],
    tela_env_fino: list[float],
    cam_env_fino: list[float],
    cam_inicio_s: float,
    janela_s: float,
    lag_base_ms: int,
    raio_ms: int,
    taxa_hz: int,
    taxa_env_fino: int,
) -> tuple[int, float]:
    # 1. Refino no envelope de 200 Hz (5 ms por amostra)
    ini_ef = int(cam_inicio_s * taxa_env_fino)
    jan_ef = max(4, int(janela_s * taxa_env_fino))
    lag_ef_min = int((lag_base_ms - raio_ms) * taxa_env_fino / 1000)
    lag_ef_max = int((lag_base_ms + raio_ms) * taxa_env_fino / 1000)
    lag_ef, corr_ef = _melhor_lag(
        tela_env_fino, cam_env_fino, ini_ef, jan_ef, lag_ef_min, lag_ef_max
    )
    offset_ef_ms = round(lag_ef * 1000 / taxa_env_fino)

    # 2. Refino na forma de onda em taxa_hz (ex.: 2000 Hz = 0,5 ms)
    ini_pcm = int(cam_inicio_s * taxa_hz)
    jan_pcm = max(16, int(min(janela_s, 6.0) * taxa_hz))
    raio_pcm_ms = 40
    lag_pcm_min = int((offset_ef_ms - raio_pcm_ms) * taxa_hz / 1000)
    lag_pcm_max = int((offset_ef_ms + raio_pcm_ms) * taxa_hz / 1000)
    lag_pcm, corr_pcm = _melhor_lag(
        tela_pcm, cam_pcm, ini_pcm, jan_pcm, lag_pcm_min, lag_pcm_max
    )
    offset_pcm_ms = round(lag_pcm * 1000 / taxa_hz)

    if corr_pcm >= LIMIAR_CORRELACAO or corr_pcm >= corr_ef:
        return offset_pcm_ms, corr_pcm
    return offset_ef_ms, corr_ef


def _sincronizar_amostras(
    tela_raw: array,
    camera: Path,
    cam_raw: array,
    janela_s: float,
    taxa_hz: int,
) -> dict:
    duracao_ms = round(len(cam_raw) * 1000 / taxa_hz) if taxa_hz > 0 else 0
    if len(tela_raw) < 16 or len(cam_raw) < 16:
        return {
            "id": camera.stem,
            "path": str(camera),
            "offset_ms": 0,
            "drift_ms": 0,
            "correlation": 0.0,
            "duracao_ms": duracao_ms,
            "aviso": "Áudio insuficiente para sincronização.",
        }

    taxa_grosso = 25
    passo_grosso = max(1, taxa_hz // taxa_grosso)
    taxa_grosso_real = taxa_hz / passo_grosso

    taxa_env_fino = 200
    passo_fino = max(1, taxa_hz // taxa_env_fino)
    taxa_fino_real = taxa_hz // passo_fino

    tela_env_g = _envelope_rms(tela_raw, passo_grosso)
    cam_env_g = _envelope_rms(cam_raw, passo_grosso)
    tela_env_f = _envelope_rms(tela_raw, passo_fino)
    cam_env_f = _envelope_rms(cam_raw, passo_fino)

    tela_dur_s = len(tela_raw) / taxa_hz
    cam_dur_s = len(cam_raw) / taxa_hz
    jan_busca_s = min(janela_s, cam_dur_s * 0.5, tela_dur_s * 0.5)
    jan_busca_s = max(1.0, min(jan_busca_s, cam_dur_s, tela_dur_s))

    jan_g = max(4, int(jan_busca_s * taxa_grosso_real))
    max_ini_g = max(0, len(cam_env_g) - jan_g)
    ancoras_g = sorted({
        0,
        max_ini_g // 4,
        max_ini_g // 2,
        (3 * max_ini_g) // 4,
        max_ini_g,
        _janela_mais_energetica(cam_env_g, jan_g),
    })
    prefixos_g = _prefixos(tela_env_g)
    ini_g, lag_g, corr_g = 0, 0, -1.0
    for cand_ini in ancoras_g:
        cand_lag, cand_corr = _melhor_lag(
            tela_env_g, cam_env_g, cand_ini, jan_g, prefixos_ref=prefixos_g
        )
        if cand_corr > corr_g:
            ini_g, lag_g, corr_g = cand_ini, cand_lag, cand_corr
    lag_base_ms = round(lag_g * 1000 / taxa_grosso_real)

    tela_pcm = [float(x) for x in tela_raw]
    cam_pcm = [float(x) for x in cam_raw]

    # Fallback para sinais de envelope plano (ex.: ruído contínuo) em trechos curtos
    if corr_g < LIMIAR_CORRELACAO and max(tela_dur_s, cam_dur_s) <= 30.0:
        passo_sub = max(1, taxa_hz // 500)
        taxa_sub = taxa_hz / passo_sub
        tela_sub = tela_pcm[::passo_sub]
        cam_sub = cam_pcm[::passo_sub]
        jan_sub = max(16, int(min(jan_busca_s, 4.0) * taxa_sub))
        ini_sub = min(int((ini_g / taxa_grosso_real) * taxa_sub), max(0, len(cam_sub) - jan_sub))
        lag_sub, corr_sub = _melhor_lag(tela_sub, cam_sub, ini_sub, jan_sub)
        if corr_sub > corr_g:
            lag_base_ms = round(lag_sub * 1000 / taxa_sub)

    ini_base_s = ini_g / taxa_grosso_real
    offset_base_ms, corr_base = _refinar_janela(
        tela_pcm, cam_pcm, tela_env_f, cam_env_f,
        ini_base_s, jan_busca_s, lag_base_ms, 150, taxa_hz, taxa_fino_real,
    )

    # Medir início, meio e fim da sobreposição para detectar deriva (drift)
    overlap_ini_s = max(0.0, -offset_base_ms / 1000.0)
    overlap_fim_s = min(cam_dur_s, tela_dur_s - offset_base_ms / 1000.0)
    overlap_s = overlap_fim_s - overlap_ini_s

    medicoes: list[tuple[int, float]] = []
    if overlap_s >= 9.0:
        jan_local_s = min(janela_s, overlap_s / 3.0)
        posicoes = [
            overlap_ini_s,
            overlap_ini_s + (overlap_s - jan_local_s) / 2.0,
            overlap_fim_s - jan_local_s,
        ]
        for pos_s in posicoes:
            ini_ef = int(pos_s * taxa_fino_real)
            jan_ef = max(4, int(jan_local_s * taxa_fino_real))
            bloco_ef = cam_env_f[ini_ef : ini_ef + jan_ef]
            if not bloco_ef or max(bloco_ef) <= 1e-6:
                continue
            off_ms, corr = _refinar_janela(
                tela_pcm, cam_pcm, tela_env_f, cam_env_f,
                pos_s, jan_local_s, offset_base_ms, 200, taxa_hz, taxa_fino_real,
            )
            medicoes.append((off_ms, corr))

    if len(medicoes) >= 2:
        offset_ms = medicoes[0][0]
        drift_ms = medicoes[-1][0] - medicoes[0][0]
        correlacao = sum(c for _, c in medicoes) / len(medicoes)
    else:
        offset_ms = offset_base_ms
        drift_ms = 0
        lag_ef = round(offset_ms * taxa_fino_real / 1000)
        lag_pcm = round(offset_ms * taxa_hz / 1000)
        corr_global = max(
            _correlacao_em_lag(tela_env_f, cam_env_f, lag_ef),
            _correlacao_em_lag(tela_pcm, cam_pcm, lag_pcm),
        )
        correlacao = min(corr_base, corr_global)

    correlacao = round(max(-1.0, min(1.0, correlacao)), 4)
    avisos = []
    if abs(drift_ms) > LIMIAR_DERIVA_MS:
        avisos.append(f"Deriva de áudio de {drift_ms} ms entre início e fim")
    if correlacao < LIMIAR_CORRELACAO:
        avisos.append(f"Correlação baixa ({correlacao:.2f}); verificar sincronização manualmente")

    return {
        "id": camera.stem,
        "path": str(camera),
        "offset_ms": int(offset_ms),
        "drift_ms": int(drift_ms),
        "correlation": correlacao,
        "duracao_ms": int(duracao_ms),
        "aviso": "; ".join(avisos) if avisos else None,
    }


def sincronizar_camera(
    tela: Path,
    camera: Path,
    audio_tela: int | str = "a:0",
    audio_cam: int | str = "a:0",
    janela_s: float = 12.0,
    taxa_hz: int = 2000,
) -> dict:
    """Mede offset_ms (screen_t = cam_t + offset_ms), deriva e correlação de uma câmera."""
    tela = Path(tela)
    camera = Path(camera)
    if janela_s <= 0 or taxa_hz < 400:
        raise ValueError("janela_s deve ser > 0 e taxa_hz >= 400.")
    tela_raw = _extrair_pcm(tela, audio_tela, taxa_hz)
    cam_raw = _extrair_pcm(camera, audio_cam, taxa_hz)
    return _sincronizar_amostras(tela_raw, camera, cam_raw, janela_s, taxa_hz)


def sincronizar_cameras(
    tela: Path,
    cameras: list[Path],
    audio_tela: int | str = "a:0",
    *,
    tempos: dict | None = None,
) -> list[dict]:
    """Sincroniza uma lista de câmeras contra a gravação de tela."""
    tela = Path(tela)
    if tempos is not None:
        tempos.update(extracao=0.0, alinhamento=0.0)
    if not cameras:
        return []
    taxa_hz = 2000
    inicio = perf_counter()
    tela_raw = _extrair_pcm(tela, audio_tela, taxa_hz)
    resultados = []
    for cam in cameras:
        cam_path = Path(cam)
        cam_raw = _extrair_pcm(cam_path, "a:0", taxa_hz)
        extraido = perf_counter()
        resultados.append(_sincronizar_amostras(tela_raw, cam_path, cam_raw, 12.0, taxa_hz))
        if tempos is not None:
            tempos["extracao"] += extraido - inicio
            tempos["alinhamento"] += perf_counter() - extraido
        inicio = perf_counter()
    return resultados
