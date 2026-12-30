"""Checagem somente leitura dos arquivos regeneráveis de uma montagem entregue."""
from pathlib import Path
import re

from .media import assinatura, ler
from .paths import ASSEMBLIES, DELIVERIES, LEGACY, technical_dir
from .plan import revisao
from .quality import DECISAO_EDITORIAL, chave_quadros


class EntregaPendente(ValueError):
    """Motivo da retenção que pode ser mostrado sem expor o conteúdo da revisão."""


def _arquivo(path: Path) -> bool:
    return not path.is_symlink() and path.is_file()


def _revisao_registrada(texto: str) -> bool:
    if re.search(r"^\s*[-*] \[ \]", texto, re.M):
        return False
    # O formulário do editor termina com a resolução das ocorrências. Relatórios
    # anteriores também podem registrar a revisão e a verificação em texto livre.
    if re.search(r"^- \[[xX]\] " + re.escape(DECISAO_EDITORIAL), texto, re.M):
        return True
    for titulo in ("## Revisão da entrega", "### Verificação independente"):
        _, separador, corpo = texto.partition(titulo + "\n")
        secao = corpo.strip().split("\n#", 1)[0]
        if not separador or not secao or secao.startswith("#") or re.search(r"\bpendentes?\b", secao, re.I):
            return False
    return True


def _conferir_entrega(pasta: Path, reg: dict) -> str:
    recibos = [pasta/n for n in ("exportacao-4k.json", "delivery.json")
               if (pasta/n).is_symlink() or (pasta/n).exists()]
    if len(recibos) != 1 or not _arquivo(recibos[0]):
        raise EntregaPendente("missing or ambiguous delivery receipt")
    dados = ler(recibos[0])
    legado = recibos[0].name == "exportacao-4k.json" and "sha256_montagem" not in dados
    if (dados["revisao"] != reg["revisao"] or
            (not legado and dados.get("sha256_montagem") != reg["sha256_montagem"])):
        raise EntregaPendente("delivery belongs to a different assembly")

    qc = pasta/"qualidade.md"
    if not _arquivo(qc):
        raise EntregaPendente("missing QC report")
    if not _revisao_registrada(qc.read_text(encoding="utf-8")):
        raise EntregaPendente("manual QC pending in qualidade.md · rerun versoes after review")

    for nome in ("legendas.srt", "legendas.vtt", "final.mp4"):
        arquivo = pasta/nome
        digest = dados["sha256_video"] if nome == "final.mp4" else dados["legendas"][nome]
        vazio_permitido = nome == "legendas.srt" and reg["legendas"] == []
        if (not _arquivo(arquivo) or (not vazio_permitido and not arquivo.stat().st_size)
                or assinatura(arquivo) != digest):
            raise EntregaPendente(f"missing or modified {nome}")
    return dados["sha256_video"]


def _pacote_quadros(pasta: Path, codigo: str, videos: set[str]) -> int:
    """A extração só pode ser refeita se o pacote sair inteiro, inclusive o índice."""
    indice = pasta/"frames.json"
    if not _arquivo(indice):
        return 0
    dados = ler(indice)
    if dados["revisao"] != codigo or dados["sha256_video"] not in videos:
        return 0
    frames = dados["frames"]
    nomes = [f"{i:04}.png" for i in range(1, len(frames)+1)]
    if not nomes or [f["png"] for f in frames] != nomes:
        return 0
    if pasta.name != chave_quadros(dados["sha256_video"], codigo, frames):
        return 0
    if set(p.name for p in pasta.iterdir()) != {"frames.json", *nomes}:
        return 0
    total = 0
    for p in [indice, *(pasta/n for n in nomes)]:
        if not _arquivo(p) or p.stat().st_nlink != 1:
            return 0
        if p != indice and assinatura(p) != dados["sha256_png"][p.name]:
            return 0
        total += p.stat().st_size
    return total


def _previa_recriavel(montagem: Path, fonte: dict | None) -> Path | None:
    if montagem.parent.name not in (ASSEMBLIES, LEGACY[ASSEMBLIES]) or not fonte:
        return None
    tecnico = technical_dir(montagem.parent.parent)
    previa = tecnico/f"review-{revisao(fonte)}.mp4"
    if tecnico.is_symlink() or not _arquivo(previa) or previa.stat().st_nlink != 1:
        return None
    meta = tecnico/"fonte.json"
    if not _arquivo(meta) or ler(meta) != fonte:
        return None
    original = Path(fonte["fonte"])
    if not original.is_file() or previa.samefile(original) or assinatura(original) != fonte["sha256"]:
        raise EntregaPendente("review proxy retained because the source is missing or changed")
    return previa


def conferir_limpeza(montagem: Path) -> tuple[str, dict[Path, int]]:
    """Qualquer entrega incompleta impede sugestões para a revisão inteira."""
    if montagem.is_symlink() or montagem.parent.is_symlink():
        return "linked assembly", {}
    entregas = []
    for nome in (DELIVERIES, LEGACY[DELIVERIES]):
        raiz = montagem/nome
        if raiz.is_symlink():
            return "delivery folder is a symbolic link", {}
        if raiz.is_dir():
            for pasta in sorted(raiz.iterdir()):
                if pasta.is_symlink():
                    return "delivery is a symbolic link", {}
                if pasta.is_dir() and not pasta.name.startswith("."):
                    entregas.append(pasta)
    if (montagem/"final.mp4").exists():
        return "legacy final protected, no delivery receipt", {}
    if not entregas:
        return "no delivery", {}

    registro = montagem/"registro.json"
    video = montagem/"montagem.mp4"
    if not _arquivo(registro) or not _arquivo(video):
        return "missing assembly or record", {}
    reg = ler(registro)
    if reg["revisao"] != montagem.name:
        return "assembly revision mismatch", {}
    videos = {_conferir_entrega(p, reg) for p in entregas}
    if assinatura(video) != reg["sha256_montagem"]:
        return "modified assembly", {}
    videos.add(reg["sha256_montagem"])

    candidatos = {}
    quadros = montagem/"qc-frames"
    if not quadros.is_symlink() and quadros.is_dir():
        for pasta in sorted(quadros.iterdir()):
            if (not pasta.is_symlink() and pasta.is_dir()
                    and re.fullmatch("[0-9a-f]{16}", pasta.name)):
                tamanho = _pacote_quadros(pasta, reg["revisao"], videos)
                if tamanho:
                    candidatos[pasta] = tamanho
    status = f"{len(entregas)} verified delivery package(s)"
    try:
        previa = _previa_recriavel(montagem, reg.get("fonte"))
    except EntregaPendente as aviso:
        return f"{status} · {aviso}", candidatos
    if previa:
        candidatos[previa] = previa.stat().st_size
    return status, candidatos
