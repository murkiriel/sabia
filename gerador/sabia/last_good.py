"""A última cópia boa das fontes pequenas baixadas na hora: se uma delas não responde (rede, bloqueio, página de erro),
a geração usa a cópia da última geração publicada, com aviso e a data, em vez de cair.

De 2026-11-04 a 2026-11-10, 12 gerações caíram porque o IBGE, o DNIT, a ANAC e a ANTT passaram a não responder ao
Actions, por arquivos que quase não mudam. Aqueles viraram cópias versionadas (sabia/copies.py), renovadas à mão; as
fontes que ainda respondem são lidas na hora e ficam cobertas aqui.

- **Quais.** As de FILES: as localidades do IBGE, o GeoNames, o Wikidata, a ANP e as escolas do INEP. O extrato do
  OpenStreetMap (2,3 GB), o CNEFE (6 GB), a Overture (190 MB) e o CNES (56 MB) ficam fora, pelo tamanho: sem um deles a
  geração falha, e a issue "Geração falhando" avisa.
- **Onde.** Os arquivos, em gzip, numa release fixa (config.LAST_GOOD_TAG), que o workflow já pode escrever; no git,
  seriam uns 35 MB por geração, para sempre. O índice (config.LAST_GOOD_INDEX: o arquivo na release, o sha256 do
  conteúdo e a data), no repositório, no mesmo commit do catálogo: a sonda de pré-voo o lê sem rede, e um arquivo
  trocado na release não passa no sha256.
- **Quando guarda** (`save`). Só depois de a geração passar nas travas e a release dela estar publicada. O nome do
  arquivo na release leva o começo do sha256: o novo sobe ao lado do antigo, e o antigo só sai depois do push do índice
  (`prune`). Uma publicação que cai no meio deixa valendo o índice e os arquivos de antes.
- **Quando usa.** Se a fonte falha depois das tentativas dela (`restore`, chamada em sources.py). A sonda de pré-voo
  deixa passar uma fonte fora do ar que tem cópia (`usable`). O registro da geração diz que foi a cópia, e a data
  continua a dela.
- **Até quando.** config.LAST_GOOD_MAX_AGE_DAYS dias depois do download; mais velha que isso, a geração falha de
  verdade. Enquanto a cópia está em uso, a issue "Fonte fora do ar" fica aberta (`in_use`).

Uma fonte nova e pequena entra com uma linha em FILES e `_or_last_good` na função dela em sources.py.

No topo, só a stdlib e o config: a sonda de pré-voo e o workflow vigia rodam no python3 da máquina, sem as dependências
do gerador.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import tempfile
import zlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from . import config

# Arquivo em data/raw/ (os nomes do sources.py) -> o que é, para os avisos.
FILES = {
    "ibge_localidades.zip": "as localidades do IBGE",
    "geonames_lugares.zip": "os lugares do GeoNames",
    "geonames_nomes.zip": "os nomes alternativos do GeoNames",
    "wikidata_turismo.json": "os pontos turísticos do Wikidata",
    "anp_postos.json": "os postos da ANP",
    "inep_escolas.parquet": "as escolas do INEP",
}
ANP_FILE = "anp_postos.json"

RELEASE_TITLE = "Última cópia boa das fontes"
RELEASE_NOTES = (
    "Cópias das fontes pequenas que a geração baixa na hora, da última geração publicada: entram no lugar da fonte se "
    "ela não responder. Não são os pacotes de busca (esses estão nas releases com data). O índice, com a data e o "
    f"sha256 de cada uma, é o `gerador/{config.LAST_GOOD_INDEX.name}` do repositório.\n\n"
    "Créditos: localidades, IBGE; GeoNames (CC BY 4.0); Wikidata (CC0); postos de combustível, ANP (dados abertos); "
    "escolas, INEP (no arquivo do pacote geobr, do Ipea).")

Gh = Callable[[Sequence[str]], Tuple[int, str, str]]


def today_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def load() -> Dict[str, dict]:
    """{arquivo em data/raw: {asset, sha256, url, date, downloaded_at, used_by?}}, do índice do repositório; vazio se
    ainda não há índice (ou se ele não se lê: sem cópia, vale a falha da fonte)."""
    try:
        files = json.loads(config.LAST_GOOD_INDEX.read_text(encoding="utf-8"))["files"]
        return {name: entry for name, entry in files.items() if name in FILES}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def write(files: Mapping[str, dict]) -> None:
    doc = {"release": config.LAST_GOOD_TAG, "files": {name: files[name] for name in sorted(files)}}
    config.LAST_GOOD_INDEX.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def day(entry: Mapping[str, str]) -> str:
    """O dia em que a cópia foi baixada da fonte (AAAA-MM-DD)."""
    return entry["downloaded_at"][:10]


def valid_until(entry: Mapping[str, str]) -> str:
    """O último dia em que a cópia ainda serve."""
    return (date.fromisoformat(day(entry)) + timedelta(days=config.LAST_GOOD_MAX_AGE_DAYS)).isoformat()


def usable(name: str, today: str) -> Tuple[Optional[dict], str]:
    """(a cópia de `name`, '') se ela serve em `today` (AAAA-MM-DD); senão (None, por quê), com o porquê vazio quando a
    fonte não tem cópia nenhuma."""
    entry = load().get(name)
    if entry is None:
        return None, ""
    if today > valid_until(entry):
        return None, (f"a última cópia boa é de {day(entry)}, mais velha que o limite de "
                      f"{config.LAST_GOOD_MAX_AGE_DAYS} dias")
    return entry, ""


def url(entry: Mapping[str, str]) -> str:
    """O endereço público da cópia na release fixa (sem conta e sem segredo)."""
    return config.RELEASE_URL.format(tag=config.LAST_GOOD_TAG) + entry["asset"]


def restore(name: str, problem: Callable[[Path], Optional[str]], failure: Exception,
            today: Optional[str] = None) -> Path:
    """Põe a última cópia boa em data/raw/<name>, no lugar da fonte que falhou com `failure`: baixa da release fixa,
    confere o sha256 do índice e a regra da fonte (`problem`), e avisa no log com a data. Sem cópia, com ela velha
    demais ou estragada, levanta RuntimeError com a falha da fonte."""
    entry, why = usable(name, today or today_utc())
    if entry is None:
        if not why:
            raise failure
        raise RuntimeError(f"{failure}; {why}") from failure
    from . import net, sources  # aqui: sources importa este módulo
    packed = config.RAW / (name + ".ultima.gz")
    updated = config.RAW / (name + ".novo")
    try:
        net.download(url(entry), packed, attempts=sources.DOWNLOAD_ATTEMPTS, delay=sources.RETRY_DELAY,
                     timeout=sources.DOWNLOAD_TIMEOUT)
        body = gzip.decompress(packed.read_bytes())
        if hashlib.sha256(body).hexdigest() != entry["sha256"]:
            raise RuntimeError("o sha256 não é o do índice")
        updated.write_bytes(body)
        found = sources.problem_in(problem, updated)
        if found is not None:
            raise RuntimeError(found)
    except (RuntimeError, OSError, EOFError, zlib.error) as e:
        updated.unlink(missing_ok=True)
        raise RuntimeError(f"{failure}; a última cópia boa, de {day(entry)}, não serviu ({e})") from failure
    finally:
        packed.unlink(missing_ok=True)
    updated.replace(config.RAW / name)
    sources._write_record(name, {"url": entry["url"], "date": entry["date"], "downloaded_at": entry["downloaded_at"],
                                 "last_good_copy": True, "failure": str(failure)})
    print(f"[cópia] {FILES[name]}: a fonte falhou ({failure})")
    print(f"::warning::{_used_text(name, entry)}")
    return config.RAW / name


def _used_text(name: str, entry: Mapping[str, str]) -> str:
    return (f"{FILES[name]}: a fonte não respondeu, a geração usa a última cópia boa, de {day(entry)} (ela serve até "
            f"{valid_until(entry)})")


def used(records: Mapping[str, object]) -> List[str]:
    """Um aviso para cada fonte que a geração leu da cópia, a partir do registro das fontes (data/build/fontes.json)."""
    return [_used_text(name, record) for name, record in records.items()
            if name in FILES and isinstance(record, dict) and record.get("last_good_copy")]


def in_use() -> List[str]:
    """Um aviso para cada cópia que a geração publicada teve de usar, a partir do índice."""
    return [f"{FILES[name]}: a geração publicada {entry['used_by']} usou a cópia de {day(entry)}, porque a fonte não "
            f"respondeu; ela serve até {valid_until(entry)}"
            for name, entry in load().items() if entry.get("used_by")]


def _content(name: str) -> bytes:
    """O que vai para a cópia: o arquivo como a fonte o deu; da ANP, só os campos que o gerador lê."""
    if name == ANP_FILE:
        from . import anp
        return anp.essential(config.RAW / name)
    return (config.RAW / name).read_bytes()


def save(gh: Gh, build_id: str) -> List[str]:
    """Depois de publicar a geração `build_id`: sobe na release fixa (criada na primeira vez) as fontes que ela leu na
    hora e grava o índice novo. A fonte que ela leu da cópia fica com a entrada que tinha, marcada com `used_by`, e a
    idade segue contando. Devolve os arquivos guardados; publishing.GhError se algo não subiu, com o índice como
    estava."""
    from . import copies, publishing, sources  # aqui: pedem as dependências do gerador
    entries = load()
    saved = []
    with tempfile.TemporaryDirectory() as tmp:
        packed = []
        for name in FILES:
            record, old = sources.source_record(name), entries.get(name)
            if record is None or "downloaded_at" not in record or not (config.RAW / name).exists():
                continue
            if record.get("last_good_copy"):
                if old is not None:
                    entries[name] = {**old, "used_by": build_id}
                continue
            if old is not None and record["downloaded_at"] < old["downloaded_at"]:
                continue  # geração local com um data/raw/ antigo: a cópia não volta no tempo
            body = _content(name)
            asset = f"{name}.{hashlib.sha256(body).hexdigest()[:8]}.gz"
            packed.append(Path(tmp) / asset)
            sha256 = copies.write_copy(body, packed[-1])
            entries[name] = {"asset": asset, "sha256": sha256, "url": record["url"], "date": record["date"],
                             "downloaded_at": record["downloaded_at"]}
            saved.append(name)
        if packed:
            state, _ = publishing.release_state(gh, config.LAST_GOOD_TAG)
            if state == "inexistente":
                # prerelease: nunca vira a "Latest", que é a da geração
                publishing._run(gh, ["release", "create", config.LAST_GOOD_TAG, "--prerelease", "--latest=false",
                                     "--title", RELEASE_TITLE, "--notes", RELEASE_NOTES])
            publishing.upload_missing(gh, config.LAST_GOOD_TAG, packed)
    if entries:
        write(entries)
    return saved


def prune(gh: Gh) -> Tuple[List[str], Optional[str]]:
    """Depois do push do índice: apaga da release fixa o que ele não cita mais. (arquivos apagados, aviso); nunca
    levanta: o que sobrar sai na próxima publicação."""
    from . import publishing
    deleted: List[str] = []
    wanted = {entry["asset"] for entry in load().values()}
    if not wanted:
        return deleted, None
    try:
        _, assets = publishing.release_state(gh, config.LAST_GOOD_TAG)
        for asset in sorted(set(assets) - wanted):
            publishing._run(gh, ["release", "delete-asset", config.LAST_GOOD_TAG, asset, "--yes"])
            deleted.append(asset)
    except publishing.GhError as e:
        return deleted, f"cópias antigas das fontes não apagadas: {e}"
    return deleted, None
