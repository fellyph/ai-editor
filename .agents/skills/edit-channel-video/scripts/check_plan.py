#!/usr/bin/env python3
"""Check an edit plan and map its cuts without rendering or printing transcript content."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from editor import carregar, carregar_composicao
from editing.framing import mapear_intervalo, zooms_montagem
from editing.plan import opcoes_edicao, tempo, validar
from editing.privacy import conferir, resumo


class PlanIssue(ValueError):
    """Diagnostic containing only trusted labels, indices and dimensions."""


def check_bounds(rect, width, height, field):
    if rect["x"] + rect["w"] > width or rect["y"] + rect["h"] > height:
        raise PlanIssue(f"{field} extends outside {width} × {height}.")


def review(work, referencias=None):
    meta, words, decisions = carregar(work)
    incomplete = [str(i) for i, item in enumerate(decisions)
                  if item.get("decisao") == "pendente" or not item.get("justificativa", "").strip()]
    if incomplete:
        raise PlanIssue("Pending decision or missing justificativa at zero-based indices "
                        + ", ".join(incomplete))
    # Use montar's stricter decision checks. This never approves or writes a revision.
    cuts, kept = validar(meta, words, decisions, aprovar=True)
    comp = carregar_composicao(work, meta["duracao_ms"])
    if comp and comp["screen_crop"]:
        check_bounds(comp["screen_crop"], *meta["dimensoes"], "screen_crop")

    rows = opcoes_edicao(meta)
    removed = 0
    for start, end in cuts:
        rows.append(f"Cut {tempo(start)}–{tempo(end)} → {tempo(start - removed)}")
        removed += end - start

    if comp:
        for i, curve in enumerate(zooms_montagem(comp, kept)):
            rows.append(f"screen_zooms[{i}] → {tempo(curve[0][0])}–{tempo(curve[-1][0])}")
        output = comp["output"]
        for i, mask in enumerate(comp["blurs"]):
            check_bounds(mask, output["width"], output["height"], f"blurs[{i}]")
            intervals = mapear_intervalo(mask["start_ms"], mask["end_ms"], kept)
            times = ", ".join(f"{tempo(a)}–{tempo(b)}" for a, b in intervals)
            rows.append(f"blurs[{i}] → {times or 'removed by cuts'}")
    if meta.get("privacidade") is False:
        rows.append("Varredura de referências desativada neste projeto.")
    elif referencias is not None:
        result = conferir(work, meta, words, decisions, comp, referencias)
        rows.extend(resumo(result))
        if result["alerts"] or result["ausentes"]:
            raise PlanIssue("\n".join(resumo(result)))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--referencias", type=Path, help="Local visual references for macOS")
    args = parser.parse_args()
    try:
        rows = review(args.work, args.referencias)
    except PlanIssue as error:
        parser.error(str(error))
    except (ValueError, KeyError, OSError, TypeError, AttributeError):
        # The editor's validation errors can include the offending word or field value.
        parser.error("Check project files and run editor.py plano locally. "
                     "Details omitted for privacy.")
    print("Source cuts and blur indices → planned montage times")
    for row in rows:
        print(row)


if __name__ == "__main__":
    main()
