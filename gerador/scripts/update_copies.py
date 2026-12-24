"""Renova as cópias versionadas das fontes que não respondem aos executores do GitHub Actions (IBGE malha e
municípios, marcos do SNV do DNIT, aeródromos da ANAC, postos da PRF da ANTT), de uma conexão que alcança as fontes:

    python scripts/update_copies.py              # grava em gerador/ e imprime os sha256 e as datas para o config

Cada fonte é baixada e conferida como a geração conferia o download (sabia/copies.py). Depois, à mão: as linhas
impressas no sabia/config.py (os sha256 e as datas), a data da próxima renovação no README do gerador, os testes e uma
geração local, porque uma cópia nova muda o resultado da geração. Uma cópia com mais de 120 dias (copies.STALE_DAYS)
vira aviso no log, nas notas da release e na issue "Cópias para renovar"; renovar 3 vezes por ano basta (a malha do
IBGE muda uma vez por ano, o SNV algumas vezes por ano).
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import config, copies  # noqa: E402


def main() -> int:
    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    found = copies.refresh(config.GENERATOR_DIR, today)
    print(f"[cópias] gravadas em {config.GENERATOR_DIR} em {today}; para o sabia/config.py:")
    for line in copies.config_lines(found, today):
        print(line)
    next_date = (now + timedelta(days=copies.STALE_DAYS)).strftime("%Y-%m-%d")
    print(f"E no gerador/README.md: Próxima renovação: até {next_date}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
