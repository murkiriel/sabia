"""Confere o que está publicado e põe as issues fixas de acordo. Roda uma vez por dia, pelo workflow vigia.

    python scripts/watch.py --run-url https://github.com/.../runs/123

Três issues: "Publicação parada" (a idade da geração publicada, lida de `--catalog`), "Cópias para renovar" (a idade das
cópias versionadas, do sabia/config.py) e "Fonte fora do ar" (o índice gerador/fontes-ultima.json diz se a geração
publicada usou a última cópia boa de alguma fonte). A lógica fica em sabia/alert.py; o gh precisa de GH_TOKEN com
permissão de escrever issues.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import alert, config, schedule  # noqa: E402


def last_commit(repo: Path = config.REPO) -> Optional[datetime]:
    """A data do último commit do checkout, ou None (sem git, ou fora de um repositório)."""
    try:
        r = subprocess.run(["git", "-C", str(repo), "log", "-1", "--format=%ct"], capture_output=True, text=True)
        return datetime.fromtimestamp(int(r.stdout), timezone.utc)
    except (OSError, ValueError):
        return None


def main(argv: Optional[Sequence[str]] = None, gh: alert.Gh = alert.gh_real, now: Optional[datetime] = None,
         commit_date: Callable[[], Optional[datetime]] = last_commit) -> None:
    for stream in (sys.stdout, sys.stderr):  # acentos certos também com a saída redirecionada para arquivo
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run-url", required=True, help="link da execução")
    ap.add_argument("--catalog", type=Path, default=config.REPO / "catalogo.json",
                    help="catálogo publicado, de onde sai a idade da geração (padrão: o da raiz do repositório)")
    args = ap.parse_args(argv)

    moment = now or datetime.now(timezone.utc)
    checks = [
        (alert.STALE, alert.stale_outcome(schedule.catalog_built_at(args.catalog), moment, commit_date())),
        (alert.COPIES, alert.copies_outcome(moment.strftime("%Y-%m-%d"))),
        (alert.SOURCES, alert.sources_outcome()),
    ]
    # Uma issue que o gh não conseguiu mexer não impede as outras: todas rodam, e o erro derruba o job no fim.
    failed = False
    for notice, (result, detail) in checks:
        try:
            done = alert.sync(gh, result, args.run_url, moment, notice, detail)
        except alert.AlertError as e:
            failed = True
            done = f"ERRO ({e})"
        print(f"{detail} -> {result}; issue \"{notice.title}\": {done}")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
