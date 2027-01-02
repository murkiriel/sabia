#!/usr/bin/env python3
"""Baixa o pacote de um estado, confere o sha256 e busca nele. Só a biblioteca padrão do Python.

    python3 buscar.py SE "rodoviaria aracaju"

Para descompactar (zstd) serve qualquer um destes: Python 3.14 ou mais novo, o módulo `zstandard`
(pip install zstandard) ou o programa `zstd`. Os arquivos ficam na pasta de onde você rodar; na segunda vez não baixa.

Isto é o começo de um leitor, não a busca completa: não corrige erro de digitação, não posiciona o número da casa, não
busca por CEP nem ordena como a busca de referência. As regras todas: docs/CONSUMO.md.
"""
import hashlib
import itertools
import json
import shutil
import sqlite3
import subprocess
import sys
import unicodedata
import urllib.request
from pathlib import Path

CATALOG = "https://raw.githubusercontent.com/Murkiriel/sabia/main/catalogo.json"
FORMAT_VERSION = 1   # a versão do formato que este programa conhece
STOP_WORDS = {"de", "da", "do", "das", "dos", "e"}
NUMBER_IN_NAME = {"rua", "r", "avenida", "av", "travessa", "tv", "quadra", "qd", "lote", "lt", "km", "br"}


def fold(text):
    """'R. Capitão Caldas' -> 'r capitao caldas', como o índice guarda."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join("".join(c if c.isalnum() else " " for c in plain).split())


def install(uf, folder):
    """O caminho do .sqlite do estado `uf`, baixado e conferido se ainda não está em `folder`."""
    with urllib.request.urlopen(CATALOG, timeout=60) as answer:
        catalog = json.load(answer)
    package = catalog["states"].get(uf)
    if package is None:
        sys.exit(f"Não há a UF {uf} no catálogo. As que há: {', '.join(sorted(catalog['states']))}.")
    packed = folder / package["file"]
    database = folder / f"sabia-{uf}-{catalog['build_id']}.sqlite"
    if database.exists():
        return database
    print(f"Baixando {package['file']} ({package['bytes'] / 1e6:.1f} MB, geração {catalog['build_id']})...")
    urllib.request.urlretrieve(catalog["release_url"] + package["file"], packed)
    if hashlib.sha256(packed.read_bytes()).hexdigest() != package["sha256"]:
        packed.unlink()
        sys.exit("O sha256 do arquivo não bate com o do catálogo.")
    decompress(packed, database)
    packed.unlink()
    return database


def decompress(packed, database):
    partial = database.with_suffix(".parcial")
    try:
        from compression import zstd   # Python 3.14
        with zstd.open(packed, "rb") as source, partial.open("wb") as target:
            shutil.copyfileobj(source, target)
    except ImportError:
        try:
            import zstandard
            with packed.open("rb") as source, partial.open("wb") as target:
                zstandard.ZstdDecompressor().copy_stream(source, target)
        except ImportError:
            if not shutil.which("zstd"):
                sys.exit("Falta como descompactar: pip install zstandard, ou instale o programa zstd.")
            subprocess.run(["zstd", "-dqf", str(packed), "-o", str(partial)], check=True)
    partial.replace(database)


def search(path, text, limit=5):
    """Os `limit` registros que casam com todas as palavras de `text`: (nome, tipo, cidade, lat, lng)."""
    db = sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)
    try:
        version = db.execute("SELECT value FROM meta WHERE key = 'format_version'").fetchone()[0]
        if int(version) > FORMAT_VERSION:
            raise ValueError(f"o pacote está no formato {version}; este programa conhece até o {FORMAT_VERSION}")
        words = fold(text).split()
        words = [w for w in words if w not in STOP_WORDS] or words
        # As abreviações vêm do próprio pacote: "r" casa com "rua", e "capitao" com "cap".
        options = []
        for word in words:
            full = db.execute("SELECT form FROM word_form WHERE rule = 'abbr' AND word = ?", (word,)).fetchall()
            short = db.execute("SELECT word FROM word_form WHERE rule = 'abbr' AND form = ?", (word,)).fetchall()
            options.append([(word, False)] + [(f, False) for f, in full] + [(s, True) for s, in short])
        found = set()
        for combination in itertools.islice(itertools.product(*options), 16):
            if not combination:
                break
            # Cada palavra vale como começo ("itab*"), menos número, letra solta e abreviação, que valem inteiras.
            terms = [w if whole or w.isdigit() or (len(w) == 1 and n + 1 < len(combination)) else w + "*"
                     for n, (w, whole) in enumerate(combination)]
            found.update(row[0] for row in db.execute("SELECT docid FROM item_text WHERE item_text MATCH ?",
                                                      (" ".join(terms),)))
        rows = []
        for docid in found:
            name, kind, city, lat, lng, rank = db.execute(
                "SELECT i.name, i.kind, m.name, i.lat, i.lng, i.rank FROM item i "
                "JOIN municipality m ON m.id = i.municipality WHERE i.id = ?", (docid,)).fetchone()
            in_name = fold(name).split()
            hits = sum(any(w.startswith(o) for o, _ in alternatives for w in in_name) for alternatives in options)
            rows.append((-hits, -rank, len(name), name, kind, city, lat / 1e5, lng / 1e5))
        return [row[3:] for row in sorted(rows)[:limit]]
    finally:
        db.close()


def without_house_number(text):
    """'avenida beira mar 500 aracaju' -> ('avenida beira mar aracaju', '500'). 'rua 10' fica: o número é do nome."""
    words = fold(text).split()
    for n in range(len(words) - 1, 0, -1):
        if words[n].isdigit() and words[n - 1] not in NUMBER_IN_NAME:
            return " ".join(words[:n] + words[n + 1:]), words[n]
    return text, None


def main():
    if len(sys.argv) < 3:
        sys.exit('Uso: python3 buscar.py UF "o que procurar"   (ex.: python3 buscar.py SE "rodoviaria aracaju")')
    database = install(sys.argv[1].upper(), Path.cwd())
    text = " ".join(sys.argv[2:])
    results = search(database, text)
    if not results:
        shorter, number = without_house_number(text)
        if number:
            results = search(database, shorter)
            if results:
                print(f"(o número {number} não foi posicionado: ver docs/CONSUMO.md, passo 7)")
    for name, kind, city, lat, lng in results:
        print(f"{name}  [{kind}]  {city}  {lat:.5f},{lng:.5f}")
    if not results:
        print("Nada encontrado.")


if __name__ == "__main__":
    main()
