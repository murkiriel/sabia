"""Publica a geração de data/dist/: sobe os pacotes numa release do GitHub e grava o catalogo.json na raiz.

    python scripts/publish.py                  # só confere (nada é publicado)
    python scripts/publish.py --release        # confere, sobe a release <build_id> e grava o catálogo
    python scripts/publish.py --release --commit --push   # e ainda faz commit e push do catálogo, do README e do índice
    python scripts/publish.py --accept-drop    # passa por cima da trava de queda (publishing.drops)
    python scripts/publish.py --accept-older   # publica uma geração de OSM mais antigo que a publicada
    python scripts/publish.py --prune --dry-run   # só lista as releases antigas que a limpeza apagaria
    python scripts/publish.py --prune          # apaga as releases antigas (a publicação com --push já faz isso)

Com --push, o commit é refeito sobre o ramo de agora (`git pull --rebase`) antes do push, e o push é tentado duas vezes:
a geração dura ~90 min e alguém pode ter empurrado nesse intervalo.

A ordem importa: primeiro os pacotes sobem para a release, só depois o catalogo.json e a tabela "Baixar por estado"
do README mudam, no mesmo commit que os outros números que a geração escreve nos documentos (publishing.BLOCKS). Assim
ninguém lê um catálogo que aponta para arquivos que ainda não existem. A release sobe como rascunho e só é publicada
com todos os pacotes presentes, do tamanho certo e com o sha256 do arquivo; se a subida cair no meio, rodar de novo
retoma do que falta. Se cair depois da release no ar e antes do push, rodar de novo com o mesmo build_id leva para a
raiz o catalogo.json que a release traz.
Usa o `gh` (GitHub CLI) já logado.

Não publica se:
- a geração ainda roda ou caiu no meio (marca GERACAO_EM_ANDAMENTO em data/dist/),
- a versão do formato do catálogo não é a do gerador (database.FORMAT_VERSION),
- a geração foi feita de um extrato local (--osm-file),
- a geração não passou nas travas (data/dist/relatorio.json com problemas, ou sem ele),
- algum pacote falta, não bate o sha256 ou passa do limite do GitHub Releases,
- falta o conjunto de conformidade da busca (sabia-conformidade.json.zst, da etapa conformance), ele não bate com o
  sha256 ao lado ou é de outra geração,
- algum estado sumiu ou perdeu mais de 5% dos registros em relação ao catalogo.json publicado, no total ou numa
  classe com 1.000 registros ou mais (--accept-drop),
- a geração usa um OpenStreetMap mais antigo que o da publicada (--accept-older),
- o README não tem os marcadores da tabela "Baixar por estado",
- já existe uma release PUBLICADA com o mesmo build_id (um rascunho é retomado), salvo quando o catálogo da raiz ainda
  não aponta para ela e ela confere com o catálogo que traz,
- com --commit, o git do repositório não está com o e-mail anônimo do GitHub.

Com a release publicada, as fontes pequenas que a geração leu na hora são guardadas na release fixa fontes-ultima, e o
índice delas (gerador/fontes-ultima.json) vai no mesmo commit do catálogo: é a última cópia boa, que a geração seguinte
usa se a fonte não responder (sabia/last_good.py). Se guardar falhar, pelo motivo que for, vira aviso e vale a cópia
de antes: com a release no ar, nada disso pode segurar o catálogo.

Depois do push do catálogo novo, as releases antigas são apagadas: ficam a do catálogo e as anteriores mais recentes,
config.KEEP_GENERATIONS no total (publishing.releases_to_delete). Só depois do push, porque até ali o catálogo
publicado ainda aponta para a geração anterior. Se a limpeza falhar, vira aviso: a geração já está publicada, e a
próxima publicação tenta de novo.

A lógica fica em sabia/publishing.py.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import config, last_good, publishing  # noqa: E402


def _git(*args: str) -> "subprocess.CompletedProcess[str]":
    return publishing.run_program(["git", "-C", str(config.REPO), *args])


def prune(dry_run: bool) -> None:
    """O modo --prune: a limpeza das releases antigas sozinha, pela geração do catalogo.json da raiz."""
    root_catalog = config.REPO / "catalogo.json"
    if not root_catalog.exists():
        sys.exit("Sem catalogo.json na raiz: nada publicado, nada a apagar.")
    tag = json.loads(root_catalog.read_text(encoding="utf-8"))["build_id"]
    try:
        doomed = publishing.prune_releases(publishing.gh_real, tag, config.KEEP_GENERATIONS, dry_run)
    except (publishing.GhError, publishing.PruneRefused) as e:
        sys.exit(f"Limpeza não feita: {e}")
    kept = f"catálogo em {tag}, ficam {config.KEEP_GENERATIONS} gerações"
    if not doomed:
        print(f"Nenhuma release antiga a apagar ({kept}).")
    elif dry_run:
        print(f"Apagaria ({kept}): {', '.join(doomed)}.")
    else:
        print(f"Releases antigas apagadas ({kept}): {', '.join(doomed)}.")


def main() -> None:
    for stream in (sys.stdout, sys.stderr):  # acentos certos também com a saída redirecionada para arquivo
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--release", action="store_true", help="sobe a release e grava o catalogo.json na raiz")
    ap.add_argument("--commit", action="store_true", help="commit só do catalogo.json (exige --release)")
    ap.add_argument("--push", action="store_true", help="push do commit (exige --commit)")
    ap.add_argument("--accept-drop", action="store_true", help="publica mesmo com estado que perdeu registros")
    ap.add_argument("--accept-older", action="store_true",
                    help="publica mesmo com OpenStreetMap mais antigo que o da geração publicada")
    ap.add_argument("--prune", action="store_true",
                    help=f"só apaga as releases antigas (ficam {config.KEEP_GENERATIONS} gerações); não publica nada")
    ap.add_argument("--dry-run", action="store_true", help="com --prune: lista o que apagaria, sem apagar")
    args = ap.parse_args()
    problem = publishing.flags_problem(args.release, args.commit, args.push, args.prune, args.dry_run)
    if problem:
        ap.error(problem)
    if args.prune:
        prune(args.dry_run)
        return

    text = (config.DIST / publishing.CATALOG_FILE).read_text(encoding="utf-8")
    cat = json.loads(text)
    root_catalog = config.REPO / publishing.CATALOG_FILE
    published = json.loads(root_catalog.read_text(encoding="utf-8")) if root_catalog.exists() else None
    readme = config.REPO / "README.md"

    problems = publishing.check(cat, published, args.accept_drop, args.accept_older)
    try:  # agora, e não depois de a release ir ao ar
        publishing.update_readme(readme.read_text(encoding="utf-8"), publishing.downloads_table(cat))
    except (OSError, ValueError) as e:
        problems.append(str(e))
    if args.commit:
        identity = publishing.identity_problem(_git("config", "user.email").stdout)
        if identity:
            problems.append(identity)
    if problems:
        print("Não publicado:")
        for p in problems:
            print("  -", p)
        sys.exit(1)
    packages = publishing.entries(cat)
    total = sum(e["bytes"] for e in packages.values())
    print(f"Geração {cat['build_id']} conferida: {len(packages)} pacotes, {total / 1e6:.1f} MB, "
          f"formato {cat['format_version']}, OSM de {cat['osm']['timestamp']}")
    if not args.release:
        print("Nada publicado (use --release).")
        return

    tag = cat["build_id"]
    files = [config.DIST / name for name in publishing.release_files(cat)]
    report = json.loads((config.DIST / "relatorio.json").read_text(encoding="utf-8"))  # publishing.check já o leu
    notes = publishing.release_notes(cat, report, published)
    try:
        publishing.publish_release(publishing.gh_real, tag, files, f"Sabiá {tag}", notes)
        print(f"Release {tag} publicada com {len(files)} arquivos (os pacotes, o conjunto de conformidade e o "
              "catálogo).")
    except publishing.GhError as e:
        sys.exit(f"Release não publicada: {e}")
    except publishing.ReleaseAlreadyPublished as e:
        if (published or {}).get("build_id") == tag:
            sys.exit(f"Release não publicada: {e}")
        try:
            text = publishing.published_catalog(publishing.gh_real, tag)
        except (publishing.GhError, publishing.ReleaseAlreadyPublished, ValueError, KeyError) as reason:
            sys.exit(f"Release não publicada: {e}. O catálogo dela não serve: {reason}")
        cat = json.loads(text)
        print(f"A release {tag} já estava no ar e o catálogo da raiz não apontava para ela: segue o catálogo dela.")

    root_catalog.write_text(text, encoding="utf-8", newline="\n")
    readme.write_text(publishing.update_readme(readme.read_text(encoding="utf-8"), publishing.downloads_table(cat)),
                      encoding="utf-8")
    print(f"catalogo.json e a tabela de downloads do README gravados ({config.REPO})")
    changed = [publishing.CATALOG_FILE, "README.md"]
    documents, stale = publishing.refresh_documents(config.REPO, cat)
    changed += [name for name in documents if name not in changed]
    for line in stale:
        print(f"::warning::{line}")
    try:
        saved = last_good.save(publishing.gh_real, tag)
        print(f"Última cópia boa das fontes guardada na release {config.LAST_GOOD_TAG}: {', '.join(saved) or 'nada'}.")
    except Exception as e:  # a release já está no ar: nada disto, nem um defeito daqui, pode parar o catálogo
        said = str(e) if isinstance(e, publishing.GhError) else f"{e.__class__.__name__}: {e}"
        print(f"::warning::a última cópia boa das fontes não foi guardada, vale a de antes: {said}")
    if config.LAST_GOOD_INDEX.exists():
        changed.append(config.LAST_GOOD_INDEX.relative_to(config.REPO).as_posix())
    if args.commit:
        try:
            publishing.commit_and_push(_git, f"Geração {tag}", changed, args.push)
        except publishing.GitError as e:
            sys.exit(str(e))
    if args.push:  # só agora o catálogo e o índice das cópias publicados são os novos
        deleted, warning = publishing.prune_after_publish(publishing.gh_real, tag, config.KEEP_GENERATIONS)
        if deleted:
            print(f"Releases antigas apagadas: {', '.join(deleted)}.")
        old_copies, copies_warning = last_good.prune(publishing.gh_real)
        if old_copies:
            print(f"Cópias antigas das fontes apagadas: {', '.join(old_copies)}.")
        for message in (warning, copies_warning):
            if message:
                print(f"::warning::{message}")


if __name__ == "__main__":
    main()
