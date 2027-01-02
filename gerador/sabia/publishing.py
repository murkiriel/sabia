"""As travas e a subida da publicação: o que precisa estar certo antes de uma geração ir para a release e para o
catálogo, e a própria release.

A linha de comando fica em scripts/publish.py; aqui só a lógica, testável sem o GitHub: o `gh` entra como uma função
`gh(args) -> (código, stdout, stderr)`, e os testes passam uma falsa.

A release é criada como RASCUNHO, sem arquivos; cada pacote que ainda não está lá (ou está com outro tamanho ou sha256)
sobe; só com todos presentes e conferidos ela é publicada. Uma queda no meio deixa um rascunho que ninguém vê, e
rodar de novo retoma do que falta. Release já publicada com o mesmo tag não é mexida: se o catálogo da raiz ainda não
aponta para ela (a publicação caiu entre a release e o push), o que vai para a raiz é o catalogo.json que ela traz
(`published_catalog`).

Depois que o catálogo novo está publicado, as releases antigas são apagadas (`prune_releases`): ficam a do catálogo
e as anteriores mais recentes.
"""
from __future__ import annotations

import json
import re
import subprocess
import unicodedata
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import config, conformance, database, validation
from .util import file_hash

Gh = Callable[[Sequence[str]], Tuple[int, str, str]]

ANONYMOUS_SUFFIX = "@users.noreply.github.com"
CATALOG_FILE = "catalogo.json"


class GhError(RuntimeError):
    """Um comando do gh falhou; a mensagem traz o comando e o que o gh disse."""


class ReleaseAlreadyPublished(RuntimeError):
    """Já existe uma release publicada (não rascunho) com este tag."""


def run_program(command: Sequence[str]) -> "subprocess.CompletedProcess[str]":
    """Roda `command` por até config.GH_TIMEOUT segundos; o que não termina vira um erro como outro (código 124)."""
    try:
        return subprocess.run(list(command), capture_output=True, text=True, timeout=config.GH_TIMEOUT)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(list(command), 124, "", f"sem resposta em {config.GH_TIMEOUT} s")


def gh_real(args: Sequence[str]) -> Tuple[int, str, str]:
    """O `gh` de verdade, no repositório do projeto."""
    r = run_program(["gh", *args, "--repo", config.GITHUB_REPO])
    return r.returncode, r.stdout, r.stderr


def _run(gh: Gh, args: Sequence[str]) -> str:
    code, output, error = gh(list(args))
    if code != 0:
        raise GhError(f"gh {' '.join(args)} falhou (código {code}): {error.strip() or output.strip()}")
    return output


def release_state(gh: Gh, tag: str) -> Tuple[str, Dict[str, Tuple[int, Optional[str]]]]:
    """('inexistente' | 'rascunho' | 'publicada', {arquivo: (tamanho, sha256 ou None)}). Só 'release not found' conta
    como inexistente: sem rede ou sem login é erro, para nunca tentar criar uma release por engano."""
    args = ["release", "view", tag, "--json", "isDraft,assets"]
    code, output, error = gh(args)
    if code != 0:
        if "not found" in error.lower():
            return "inexistente", {}
        raise GhError(f"gh {' '.join(args)} falhou (código {code}): {error.strip() or output.strip()}")
    data = json.loads(output)
    assets = {}
    for asset in data.get("assets", []):
        digest = str(asset.get("digest") or "")
        assets[asset["name"]] = (int(asset["size"]), digest[7:] if digest.startswith("sha256:") else None)
    return ("rascunho" if data.get("isDraft") else "publicada"), assets


def _uploaded(assets: Dict[str, Tuple[int, Optional[str]]], file: Path) -> bool:
    """`file` já está inteiro na release: o mesmo tamanho e, quando o GitHub diz o sha256 do anexo, o mesmo conteúdo."""
    size, sha256 = assets.get(file.name, (None, None))
    return size == file.stat().st_size and sha256 in (None, file_hash(file))


def upload_missing(gh: Gh, tag: str, files: Sequence[Path]) -> None:
    """Sobe para a release `tag`, que já existe, os arquivos que não estão lá (ou estão com outro tamanho ou sha256) e
    confere que ficaram todos. GhError se algum falta."""
    _, assets = release_state(gh, tag)
    for file in files:
        size = file.stat().st_size
        if _uploaded(assets, file):
            continue  # já subiu inteiro numa tentativa anterior
        extra = ["--clobber"] if file.name in assets else []
        print(f"[release] subindo {file.name} ({size / 1e6:.1f} MB)...")
        _run(gh, ["release", "upload", tag, str(file), *extra])
    _, assets = release_state(gh, tag)
    missing = [a.name for a in files if not _uploaded(assets, a)]
    if missing:
        raise GhError(f"a release {tag} continua sem {', '.join(missing)} (ou com outro tamanho ou sha256); "
                      "rode de novo")


def publish_release(gh: Gh, tag: str, files: List[Path], title: str, notes: str) -> None:
    """Cria (ou retoma) o rascunho, sobe o que falta e publica. Levanta ReleaseAlreadyPublished ou GhError."""
    state, _ = release_state(gh, tag)
    if state == "publicada":
        raise ReleaseAlreadyPublished(f"a release {tag} já está publicada; gere de novo (outro build_id) "
                                      "ou apague-a antes")
    if state == "inexistente":
        _run(gh, ["release", "create", tag, "--draft", "--title", title, "--notes", notes])
    upload_missing(gh, tag, files)
    _run(gh, ["release", "edit", tag, "--draft=false"])


def published_catalog(gh: Gh, tag: str) -> str:
    """O texto do catalogo.json que a release publicada `tag` traz, se ela está inteira segundo ele: cada pacote, e o
    conjunto de conformidade, do mesmo tamanho e com o mesmo sha256. É o que vai para a raiz quando a publicação
    anterior caiu depois da release e antes do push: o extrato é o mesmo (mesmo build_id), mas os pacotes feitos de
    novo não precisam sair iguais, e a release no ar não é mexida. ReleaseAlreadyPublished com o motivo, ou GhError."""
    _, assets = release_state(gh, tag)
    if CATALOG_FILE not in assets:
        raise ReleaseAlreadyPublished(f"a release {tag} não traz o {CATALOG_FILE}")
    text = _run(gh, ["release", "download", tag, "--pattern", CATALOG_FILE, "--output", "-"])
    cat = json.loads(text)
    if cat["build_id"] != tag or cat["format_version"] != database.FORMAT_VERSION:
        raise ReleaseAlreadyPublished(f"o catálogo da release {tag} é da geração {cat['build_id']}, no formato "
                                      f"{cat['format_version']}")
    described = [*entries(cat).values(), *([cat["conformance"]] if cat.get("conformance") else [])]
    wrong = []
    for entry in described:
        size, sha256 = assets.get(entry["file"], (None, None))
        if size != entry["bytes"] or sha256 not in (None, entry["sha256"]):
            wrong.append(entry["file"])
    if wrong:
        raise ReleaseAlreadyPublished(f"a release {tag} não confere com o catálogo dela em {', '.join(wrong[:5])}")
    return text


class PruneRefused(RuntimeError):
    """A limpeza não apaga nada: a release do catálogo publicado não está no ar."""


# Só releases com tag no formato do build_id (data + 8 primeiros do md5 do extrato) são desta automação.
BUILD_ID_TAG = re.compile(r"^\d{4}-\d{2}-\d{2}-[0-9a-f]{8}$")


def _age_key(release: dict) -> Tuple[str, str]:
    """Ordem das gerações: a data do build_id e, no mesmo dia, a hora da publicação."""
    return release["tagName"][:10], release.get("publishedAt") or ""


def releases_to_delete(releases: List[dict], current_tag: str, keep: int) -> List[str]:
    """Tags a apagar, da mais antiga para a mais nova. Ficam a release do catálogo publicado (`current_tag`) e as
    `keep - 1` gerações publicadas mais recentes além dela; saem as demais e os rascunhos órfãos (uma subida que caiu
    deixa um rascunho que a geração seguinte, com outro build_id, nunca retoma). Release com tag fora do formato do
    build_id nunca entra. `keep` 0 (ou menos) desliga a limpeza."""
    if keep <= 0:
        return []
    ours = [r for r in releases if BUILD_ID_TAG.match(r["tagName"]) and r["tagName"] != current_tag]
    published = sorted((r for r in ours if not r.get("isDraft")), key=_age_key, reverse=True)
    doomed = published[keep - 1:] + [r for r in ours if r.get("isDraft")]
    return [r["tagName"] for r in sorted(doomed, key=_age_key)]


def prune_releases(gh: Gh, current_tag: str, keep: int, dry_run: bool = False) -> List[str]:
    """Apaga as releases antigas (e as tags delas) e devolve as tags apagadas; com `dry_run`, só devolve o que
    apagaria. Levanta PruneRefused, sem apagar nada, se a release do catálogo não estiver publicada."""
    if keep <= 0:
        return []
    releases = json.loads(_run(gh, ["release", "list", "--limit", "1000", "--json", "tagName,isDraft,publishedAt"]))
    current = next((r for r in releases if r["tagName"] == current_tag), None)
    if current is None or current.get("isDraft"):
        raise PruneRefused(f"a release {current_tag} do catálogo não está publicada; nenhuma release foi apagada")
    drafts = {r["tagName"] for r in releases if r.get("isDraft")}
    doomed = releases_to_delete(releases, current_tag, keep)
    if not dry_run:
        for tag in doomed:
            print(f"[release] apagando a release antiga {tag}...")
            # um rascunho ainda não tem tag no git
            _run(gh, ["release", "delete", tag, "--yes"] + ([] if tag in drafts else ["--cleanup-tag"]))
    return doomed


def prune_after_publish(gh: Gh, current_tag: str, keep: int) -> Tuple[List[str], Optional[str]]:
    """A limpeza no fim de uma publicação: (tags apagadas, aviso). Nunca levanta: a geração já está publicada, e o
    que falhar aqui a próxima publicação tenta de novo."""
    try:
        return prune_releases(gh, current_tag, keep), None
    except (GhError, PruneRefused, ValueError, KeyError) as e:
        return [], f"releases antigas não apagadas: {e}"


def identity_problem(email: str) -> Optional[str]:
    """Commits do projeto só com o e-mail anônimo do GitHub."""
    if not email.strip().endswith(ANONYMOUS_SUFFIX):
        return f"o git deste repositório está com o e-mail '{email.strip()}', não o anônimo (*{ANONYMOUS_SUFFIX})"
    return None


class GitError(RuntimeError):
    """Um comando do git falhou; a mensagem traz o comando e o que o git disse."""


Git = Callable[..., "subprocess.CompletedProcess[str]"]


def _said(r: "subprocess.CompletedProcess[str]") -> str:
    return (r.stderr or r.stdout).strip()


def _git_run(git: Git, *args: str) -> None:
    r = git(*args)
    if r.returncode != 0:
        raise GitError(f"git {' '.join(args[:2])} falhou: {_said(r)}")


def commit_and_push(git: Git, message: str, files: Sequence[str], push: bool, attempts: int = 2) -> None:
    """Commit só de `files` e, com `push`, o push com `git pull --rebase` antes. O job de geração dura ~90 min sobre o
    commit do disparo: se alguém deu push no ramo nesse intervalo, o push direto seria recusado (não é fast-forward),
    com a release já publicada e o catálogo sem mudar. Por isso o commit é refeito sobre o ramo de agora; se o push
    ainda for recusado (alguém empurrou entre o pull e o push), puxa e empurra de novo, até `attempts` vezes.

    Conflito no rebase (alguém mexeu no catalogo.json ou na tabela do README) não se resolve sozinho: o rebase é
    desfeito, o commit local fica e o erro diz isso. `git` é `git(*args) -> CompletedProcess` (texto, no repositório);
    os testes passam um repositório temporário."""
    _git_run(git, "add", *files)
    _git_run(git, "commit", "-m", message, "--", *files)
    if not push:
        return
    for attempt in range(1, attempts + 1):
        pulled = git("pull", "--rebase")
        if pulled.returncode != 0:
            git("rebase", "--abort")  # sem rebase em andamento falha sem mexer em nada
            raise GitError("git pull --rebase falhou, o commit ficou só aqui (a release já subiu; o catalogo.json "
                           f"e o README precisam ser refeitos sobre o ramo): {_said(pulled)}")
        pushed = git("push")
        if pushed.returncode == 0:
            return
        print(f"[publicar] push recusado na tentativa {attempt} de {attempts}: {_said(pushed)}")
    raise GitError(f"git push falhou nas {attempts} tentativas: {_said(pushed)}")


def older_generation(published: Optional[dict], updated: dict) -> List[str]:
    """Barra publicar por cima uma geração feita de um extrato do OpenStreetMap mais antigo que o publicado."""
    if published and updated["osm"]["timestamp"] < published["osm"]["timestamp"]:
        return [f"a geração {updated['build_id']} usa o OpenStreetMap de {updated['osm']['timestamp']}, "
                f"mais antigo que o da publicada ({published['build_id']}, {published['osm']['timestamp']})"]
    return []


START_MARKER = "<!-- downloads:start -->"
END_MARKER = "<!-- downloads:end -->"


def _strip_accents(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def _comma(n: float) -> str:
    """Um número com uma casa, como se escreve em português: 1.565,9."""
    return f"{n:,.1f}".translate(str.maketrans(",.", ".,"))


def _mb(n_bytes: int) -> str:
    return _comma(n_bytes / 1e6) + " MB"


def downloads_table(cat: dict) -> str:
    """A tabela "Baixar por estado" do README: a base primeiro, depois as UFs pelo nome, cada uma com o link direto
    para o arquivo na release desta geração."""
    url = cat["release_url"]
    lines = [
        f"Geração **{cat['build_id']}**: OpenStreetMap de {cat['osm']['timestamp'][:10]}, formato "
        f"{cat['format_version']}. Baixe a base e os estados que quiser; confira o sha256 pelo "
        f"[`catalogo.json`](catalogo.json).",
        "",
        "| Pacote | Arquivo | Tamanho |",
        "|---|---|---:|",
        f"| **Base** (os municípios do Brasil e as rodovias federais) | [{cat['base']['file']}]({url}"
        f"{cat['base']['file']}) | {_mb(cat['base']['bytes'])} |",
    ]
    for uf, e in sorted(cat["states"].items(), key=lambda item: _strip_accents(item[1]["name"])):
        lines.append(f"| {e['name']} ({uf}) | [{e['file']}]({url}{e['file']}) | {_mb(e['bytes'])} |")
    return "\n".join(lines)


def replace_block(text: str, name: str, content: str) -> str:
    """Troca só o que está entre as marcas `<!-- name:start -->` e `<!-- name:end -->`. Sem elas, ValueError."""
    first, last = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
    start, end = text.find(first), text.find(last)
    if start < 0 or end < start:
        raise ValueError(f"faltam as marcas {first} e {last}")
    return text[:start + len(first)] + "\n" + content + "\n" + text[end:]


def update_readme(text: str, table: str) -> str:
    """Troca só o que está entre os marcadores de downloads do README."""
    try:
        return replace_block(text, "downloads", table)
    except ValueError as e:
        raise ValueError(f"o README não tem a tabela de downloads: {e}") from e


def _about(n: int, what: str = "") -> str:
    """Um número grande como se fala: "1,6 milhão de ruas", "952 mil CEPs"."""
    if n >= 999_500:
        text = _comma(n / 1e6) + (" milhão" if round(n / 1e6, 1) < 2 else " milhões")
        return f"{text} de {what}" if what else text
    text = f"{round(n / 1000)} mil" if n >= 10_000 else _thousands(n)
    return f"{text} {what}" if what else text


def _sum(cat: dict, key: str) -> int:
    return sum(e["counts"].get(key, 0) for e in cat["states"].values())


def summary_table(cat: dict) -> str:
    """O resumo do começo do README, com os números desta geração."""
    states = sorted(cat["states"].items(), key=lambda item: item[1]["bytes"])
    (small, smallest), (big, largest) = states[0], states[-1]
    every = [cat["base"], *cat["states"].values()]
    total, opened = sum(e["bytes"] for e in every), sum(e["bytes_db"] for e in every)
    codes = _sum(cat, "postal_code")
    has = [f"{_about(_sum(cat, 'street'), 'ruas')} ({_about(_sum(cat, 'house_number'))} com número de casa)",
           _about(_sum(cat, "poi"), "comércios e serviços"), *([_about(codes, "CEPs")] if codes else []),
           f"os {_thousands(_sum(cat, 'municipality'))} municípios"]
    return "\n".join([
        "| | |",
        "|---|---|",
        f"| O Brasil inteiro | {total / 1e6:.0f} MB para baixar ({_comma(opened / 1e9)} GB depois de "
        f"abertos), em {len(every)} arquivos (a base e os {len(states)} estados); um estado vai de "
        f"{_mb(smallest['bytes'])} ({small}) a {_mb(largest['bytes'])} ({big}) |",
        f"| O que tem | {', '.join(has[:-1])} e {has[-1]} |",
        "| Onde roda | SQLite com FTS4, o que o Android tem desde a versão 10; para descompactar, zstd |",
        f"| De quando é | mapa de {cat['osm']['timestamp'][:10]}, na geração {cat['build_id']}; uma nova a cada "
        f"{config.GENERATION_INTERVAL_DAYS} dias |"])


def coverage_table(cat: dict) -> str:
    """A cobertura por estado de docs/QUALIDADE.md, com os números desta geração."""
    def row(name: str, n: Dict[str, int], n_bytes: int) -> str:
        streets = n.get("street", 0)
        numbered = f"{100 * n.get('house_number', 0) / streets:.0f}%" if streets else "—"
        others = " | ".join(_thousands(n.get(key, 0)) for key in ("place", "poi", "postal_code"))
        return f"| {name} | {_thousands(streets)} | {numbered} | {others} | {_mb(n_bytes)} |"
    keys = ("street", "house_number", "place", "poi", "postal_code")
    return "\n".join([
        f"Geração {cat['build_id']}, mapa de {cat['osm']['timestamp'][:10]}:",
        "",
        "| Estado | Ruas | com número | Bairros e povoados | Comércios e serviços | CEPs | Download |",
        "|---|---:|---:|---:|---:|---:|---:|",
        *(row(uf, e["counts"], e["bytes"]) for uf, e in sorted(cat["states"].items())),
        row("**Estados**", {k: _sum(cat, k) for k in keys}, sum(e["bytes"] for e in cat["states"].values()))])


def sizes_table(cat: dict) -> str:
    """Os tamanhos de docs/FORMATO.md: a base, o menor estado, o Distrito Federal, Goiás, o maior estado e o total."""
    def row(name: str, items: int, n_db: int, n_bytes: int) -> str:
        return f"| {name} | {_thousands(items)} | {_mb(n_db)} | {_mb(n_bytes)} |"
    states, base = cat["states"], cat["base"]
    by_size = sorted(states, key=lambda uf: states[uf]["bytes"])
    shown = {**{uf: "" for uf in ("DF", "GO") if uf in states}, by_size[0]: ", o menor", by_size[-1]: ", o maior"}
    cities, roads = base["counts"].get("municipality", 0), base["counts"].get("road", 0)
    every = [base, *states.values()]
    records = cities + roads + _sum(cat, "items")  # a base não conta os registros dela em `items`
    return "\n".join([
        f"Geração {cat['build_id']} (banco aberto, o espaço no aparelho, e compactado, o download):",
        "",
        "| Pacote | Registros | Banco | Compactado (zstd 19) |",
        "|---|---:|---:|---:|",
        row(f"Base ({_thousands(cities)} municípios, {_thousands(roads)} rodovias federais)", cities + roads,
            base["bytes_db"], base["bytes"]),
        *(row(f"{states[uf]['name']} ({uf}){shown[uf]}", states[uf]["counts"].get("items", 0), states[uf]["bytes_db"],
              states[uf]["bytes"]) for uf in by_size if uf in shown),
        row(f"**Brasil inteiro** (a base e as {len(states)} UFs)", records, sum(e["bytes_db"] for e in every),
            sum(e["bytes"] for e in every))])


# Os trechos que cada geração reescreve, além da tabela de downloads: o documento, a marca e quem o escreve.
BLOCKS: Tuple[Tuple[str, str, Callable[[dict], str]], ...] = (
    ("README.md", "resumo", summary_table),
    ("docs/QUALIDADE.md", "cobertura", coverage_table),
    ("docs/FORMATO.md", "tamanhos", sizes_table))


def refresh_documents(repo: Path, cat: dict) -> Tuple[List[str], List[str]]:
    """Reescreve os trechos de BLOCKS com os números da geração. Devolve os documentos mudados e os avisos: um documento
    sem as marcas, ou um catálogo sem um campo, fica com os números de antes e não segura a publicação."""
    changed, warnings = [], []
    for name, block, write in BLOCKS:
        path = repo / name
        try:
            text = path.read_text(encoding="utf-8")
            path.write_text(replace_block(text, block, write(cat)), encoding="utf-8")
            changed.append(name)
        except Exception as e:  # a release já está no ar: nada daqui pode parar o catálogo
            warnings.append(f"{name} ficou com os números da geração anterior ({block}): {e.__class__.__name__}: {e}")
    return changed, warnings


def flags_problem(release: bool, commit: bool, push: bool, prune: bool = False,
                  dry_run: bool = False) -> Optional[str]:
    if prune and (release or commit or push):
        return "--prune roda sozinho: a publicação (--release --commit --push) já faz a limpeza no fim"
    if dry_run and not prune:
        return "--dry-run só faz sentido com --prune"
    if commit and not release:
        return "--commit só faz sentido com --release (o catálogo só muda depois que a release sobe)"
    if push and not commit:
        return "--push só faz sentido com --commit"
    return None


def entries(cat: dict) -> dict:
    """{'base': {...}, 'GO': {...}, ...}: todos os pacotes do catálogo."""
    return {"base": cat["base"], **cat["states"]}


CHANGE_ROWS = (("street", "Ruas"), ("house_number_rungs", "Pontos de número nas ruas"), ("postal_code", "CEPs"),
               ("poi", "Comércios e serviços"), ("place", "Bairros e povoados"), ("road", "Rodovias"))


def _thousands(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _signed(n: int) -> str:
    return ("+" if n > 0 else "") + _thousands(n)


def changes_since(published: Optional[dict], cat: dict) -> str:
    """O que mudou em números desde a geração `published` (o catalogo.json da raiz antes desta), para as notas da
    release: a soma dos estados por classe, o tamanho dos pacotes e os estados que encolheram. Sem geração anterior,
    ou com um catálogo dela que não se entende, devolve vazio: é um enfeite e não segura a publicação."""
    try:
        if not published or published["build_id"] == cat["build_id"]:
            return ""
        old_states, new_states = published["states"], cat["states"]
        rows = []
        for key, label in CHANGE_ROWS:
            old = sum(e["counts"].get(key, 0) for e in old_states.values())
            new = sum(e["counts"].get(key, 0) for e in new_states.values())
            if old or new:
                rows.append(f"| {label} | {_thousands(old)} | {_thousands(new)} | {_signed(new - old)} |")
        old_size = sum(e["bytes"] for e in entries(published).values())
        new_size = sum(e["bytes"] for e in entries(cat).values())
        rows.append(f"| Tamanho dos pacotes | {_mb(old_size)} | {_mb(new_size)} | "
                    f"{'+' if new_size >= old_size else '-'}{_mb(abs(new_size - old_size))} |")
        shrunk = []
        for uf in sorted(new_states):
            lost = new_states[uf]["counts"].get("items", 0) - old_states.get(uf, {}).get("counts", {}).get("items", 0)
            if lost < 0:
                shrunk.append(f"{uf} ({_signed(lost)})")
        text = (f"Desde a geração {published['build_id']} (OpenStreetMap de {published['osm']['timestamp'][:10]}):"
                "\n\n| Soma dos estados | Antes | Agora | Diferença |\n|---|---:|---:|---:|\n" + "\n".join(rows))
        if shrunk:
            text += f"\n\nEstados com menos registros que antes: {', '.join(shrunk)}."
        return text
    except (KeyError, TypeError, AttributeError, ValueError):
        return ""


def release_notes(cat: dict, report: dict, published: Optional[dict] = None) -> str:
    """As notas da release: o que ela é, o conjunto de conformidade, o que mudou desde a geração `published`
    (`changes_since`) e, no fim, os avisos do relatorio.json que não
    travam mas pedem alguém: as fontes lidas da última cópia boa (`last_good_copies`), as buscas que falharam sem travar
    (`missed_searches`) e as cópias versionadas velhas (`old_copies`)."""
    name = conformance.FILE
    notes = (f"Busca de lugares sem internet, um banco por estado (formato {cat['format_version']}), OpenStreetMap "
             f"de {cat['osm']['timestamp']}. Índice: catalogo.json na raiz do repositório. Conjunto de conformidade "
             f"da busca (para conferir um porte da busca de referência): {name}, com o sha256 em "
             f"{name}.sha256 (docs/CONFORMIDADE.md).")
    changes = changes_since(published, cat)
    notes += (f"\n\n{changes}" if changes else "") + f"\n\n{config.ATTRIBUTION}"
    for title, key in (("Fontes fora do ar nesta geração", "last_good_copies"),
                       ("Buscas de conferência que falharam (o mapa mudou?)", "missed_searches"),
                       ("Cópias de fontes para renovar", "old_copies")):
        warnings = report.get(key) or []
        if warnings:
            notes += f"\n\n{title}:\n" + "\n".join(f"- {text}" for text in warnings)
    return notes


def package_files(cat: dict) -> List[str]:
    """Os pacotes da geração: a base e os estados, nessa ordem."""
    return [cat["base"]["file"]] + [cat["states"][uf]["file"] for uf in sorted(cat["states"])]


def release_files(cat: dict) -> List[str]:
    """Os arquivos que sobem na release: os pacotes, depois o conjunto de conformidade da busca com o sha256 dele
    (docs/CONFORMIDADE.md) e, por último, o catalogo.json desta geração (docs/CATALOGO.md), que diz o que ela tem mesmo
    depois de o da raiz passar para a seguinte. O catálogo lista o conjunto na chave `conformance` e na lista `files`
    do contrato comum; o nome fixo na release do `build_id` continua valendo."""
    return package_files(cat) + [conformance.FILE, conformance.SHA_FILE, CATALOG_FILE]


def conformance_problems(cat: dict) -> List[str]:
    """O conjunto de conformidade em data/dist/ é desta geração e bate com o sha256 ao lado."""
    file = config.DIST / conformance.FILE
    if not file.exists():
        return [f"falta {conformance.FILE}: a geração não passou pela etapa conformance"]
    problem = conformance.sha_problem(file)
    if problem:
        return [f"conformidade: {problem}"]
    try:
        doc = conformance.load(file)
    except (OSError, ValueError) as e:
        return [f"conformidade: {conformance.FILE} ilegível ({e})"]
    out = []
    if doc.get("build_id") != cat["build_id"]:
        out.append(f"conformidade: {conformance.FILE} é da geração {doc.get('build_id')}, não da {cat['build_id']}")
    if doc.get("format_version") != cat["format_version"]:
        out.append(f"conformidade: {conformance.FILE} no formato {doc.get('format_version')}, catálogo no "
                   f"{cat['format_version']}")
    return out


def _report_problem() -> Optional[str]:
    report = config.DIST / "relatorio.json"
    if not report.exists():
        return "falta data/dist/relatorio.json: a geração não passou pela etapa validate"
    problems = json.loads(report.read_text(encoding="utf-8")).get("problems")
    if problems:
        return f"a geração não passou nas travas ({len(problems)} problemas em data/dist/relatorio.json)"
    return None


def check(cat: dict, published: Optional[dict], accept_drop: bool, accept_older: bool = False) -> List[str]:
    """Tudo o que impede publicar a geração `cat` (vazio = pode publicar)."""
    problems = []
    if (config.DIST / config.IN_PROGRESS_MARKER).exists():
        problems.append("a geração ainda roda ou caiu no meio: rode python generate.py de novo")
    if cat["format_version"] != database.FORMAT_VERSION:
        problems.append(f"catálogo com o formato {cat['format_version']}, gerador no formato "
                        f"{database.FORMAT_VERSION}")
    if cat["osm"]["url"] == "local":
        problems.append("geração feita de um extrato local (--osm-file): só serve para conferir, não para publicar")
    report = _report_problem()
    if report:
        problems.append(report)
    for name, e in entries(cat).items():
        file = config.DIST / e["file"]
        if not file.exists():
            problems.append(f"{name}: falta {e['file']}")
        elif file.stat().st_size >= config.MAX_ASSET_BYTES:
            problems.append(f"{name}: {file.stat().st_size / 1e9:.2f} GB, acima do limite do GitHub Releases")
        elif file_hash(file) != e["sha256"]:
            problems.append(f"{name}: sha256 de {e['file']} não bate com o catálogo")
    problems += conformance_problems(cat)
    if published and not accept_drop:
        problems += validation.drops({uf: e["counts"] for uf, e in published["states"].items()},
                                     {uf: e["counts"] for uf, e in cat["states"].items()})
    if not accept_older:
        problems += older_generation(published, cat)
    return problems
