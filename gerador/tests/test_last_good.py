"""A última cópia boa das fontes ao vivo (sabia/last_good.py): uma fonte que não responde não derruba a geração. Tudo
contra um servidor HTTP local, que faz o papel das fontes e da release, e um `gh` falso em memória: NENHUM teste aqui
acessa a internet nem o GitHub."""
import gzip
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import tests  # o índice publicado, que os testes não leem
from sabia import (alert, anp, catalog, config, conformance, geonames, last_good, localities, preflight, publishing,
                   schools, sources, wikidata)
from tests.fake_server import FakeServer
from tests.osm_builder import MUNICIPALITIES
from tests.test_anp import page, station
from tests.test_catalog import packages
from tests.test_geonames import alt, wd_row, write_wd
from tests.test_geonames import one_per_state as geonames_rows
from tests.test_geonames import write_zip as write_geonames
from tests.test_localities import one_per_state as localities_rows
from tests.test_localities import write_zip as write_localities
from tests.test_publishing_release import FakeGh
from tests.test_schools import one_per_state as schools_rows
from tests.test_schools import write_schools

GENERATOR = Path(__file__).resolve().parent.parent
BLOCKED = b"<html><body>Request Rejected</body></html>"
BUILD, NEXT, THIRD = "2026-12-08-aaaaaaaa", "2027-01-06-bbbbbbbb", "2027-02-04-cccccccc"


def damaged_zip(body: bytes) -> bytes:
    """O mesmo zip com o começo do corpo do último arquivo trocado: o índice do zip ainda abre, o arquivo não."""
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        last = z.infolist()[-1]
    start = last.header_offset + 30 + len(last.filename)
    return body[:start] + b"\xff" * 8 + body[start + 8:]


class ReleaseGh(FakeGh):
    """O `gh` falso da publicação que também serve os arquivos da release pelo servidor local, como o GitHub faz."""

    def __init__(self, server):
        super().__init__()
        self.server = server

    def __call__(self, args):
        if args[1] == "list":
            self.commands.append(list(args))
            return 0, json.dumps([{"tagName": t, "isDraft": r["draft"], "publishedAt": f"{t[:10]}T06:00:00Z"}
                                  for t, r in self.releases.items()]), ""
        if args[1] == "delete-asset":
            self.commands.append(list(args))
            if self.fixed_error:
                return self.fixed_error[0], "", self.fixed_error[1]
            del self.releases[args[2]]["assets"][args[3]]
            del self.server.files[f"/{args[2]}/{args[3]}"]
            return 0, "", ""
        if args[1] == "download":  # `--output -`: o arquivo vem na saída
            self.commands.append(list(args))
            return 0, self.server.files[f"/{args[2]}/{args[args.index('--pattern') + 1]}"].decode("utf-8"), ""
        answer = super().__call__(args)
        if args[1] == "upload" and answer[0] == 0:
            path = Path(args[3])
            self.server.files[f"/{args[2]}/{path.name}"] = path.read_bytes()
        return answer

    def verbs(self):
        return [c[1] for c in self.commands if c[1] != "view"]


class LiveCase(unittest.TestCase):
    """As seis fontes pequenas e a release fixa num servidor local, com um data/raw/ e um índice temporários."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.server = FakeServer().__enter__()
        self.gh = ReleaseGh(self.server)
        self.today = BUILD[:10]
        patches = [
            mock.patch.object(config, "RAW", self.tmp / "raw"), mock.patch.object(config, "BUILD", self.tmp / "build"),
            mock.patch.object(config, "LAST_GOOD_INDEX", self.tmp / "fontes-ultima.json"),
            mock.patch.object(config, "RELEASE_URL", self.server.url("/{tag}/")),
            mock.patch.object(config, "IBGE_LOCALITIES_URL", self.server.url("/localidades")),
            mock.patch.object(config, "GEONAMES_PLACES_URL", self.server.url("/lugares")),
            mock.patch.object(config, "GEONAMES_NAMES_URL", self.server.url("/nomes")),
            mock.patch.object(config, "WIKIDATA_SPARQL_URL", self.server.url("/sparql")),
            mock.patch.object(config, "ANP_API_URL", self.server.url("/anp")),
            mock.patch.object(config, "SCHOOLS_URL", self.server.url("/escolas")),
            mock.patch.object(localities, "MIN_LOCALITIES", 27), mock.patch.object(geonames, "MIN_PLACES", 27),
            mock.patch.object(geonames, "MIN_NAMES", 2), mock.patch.object(wikidata, "MIN_ITEMS", 3),
            mock.patch.object(anp, "MIN_STATIONS", 27), mock.patch.object(anp, "PAUSE", 0),
            mock.patch.object(schools, "MIN_SCHOOLS", 27),
            mock.patch.object(sources, "RETRY_DELAY", 0), mock.patch.object(sources, "IBGE_RETRY_DELAY", 0),
            mock.patch.object(last_good, "today_utc", lambda: self.today),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(self.server.__exit__, None, None, None)
        self.live = self.contents()
        self.server.files.update(self.live)

    def contents(self):
        """{caminho no servidor: o que cada fonte responde}."""
        write_localities(self.tmp / "l.zip", localities_rows())
        write_geonames(self.tmp / "p.zip", geonames_rows())
        write_geonames(self.tmp / "n.zip", [alt(1, "Um"), alt(2, "Dois")])
        write_wd(self.tmp / "w.json", [wd_row(item=f"Q{i}") for i in range(1, 4)])
        write_schools(self.tmp / "e.parquet", schools_rows())
        found = {"/localidades": (self.tmp / "l.zip").read_bytes(), "/lugares": (self.tmp / "p.zip").read_bytes(),
                 "/nomes": (self.tmp / "n.zip").read_bytes(), "/escolas": (self.tmp / "e.parquet").read_bytes(),
                 wikidata.url()[len(self.server.base):]: (self.tmp / "w.json").read_bytes()}
        for uf in config.STATES:
            found[f"/anp?uf={uf}&numeropagina=1"] = page([station(uf=uf, cnpj=f"{uf}1", brand="IPIRANGA")])
        return found

    def read_all(self):
        """As seis fontes de uma geração, num data/raw/ novo (o executor do Actions começa vazio)."""
        shutil.rmtree(config.RAW, ignore_errors=True)
        out = io.StringIO()
        with redirect_stdout(out):
            sources.ibge_localities()
            sources.geonames_files()
            sources.wikidata_tourism()
            sources.anp_stations()
            sources.inep_schools()
        self.log = out.getvalue()
        return {name: (config.RAW / name).read_bytes() for name in last_good.FILES}

    def publish(self, build_id):
        with redirect_stdout(io.StringIO()):
            return last_good.save(self.gh, build_id)

    def index(self):
        return json.loads(config.LAST_GOOD_INDEX.read_text(encoding="utf-8"))["files"]

    def date_the_copies(self, day):
        """Põe todas as cópias do índice como baixadas em `day`."""
        last_good.write({n: {**e, "downloaded_at": f"{day}T10:00:00Z"} for n, e in last_good.load().items()})

    def all_down(self, how="recusa"):
        """Todas as fontes fora do ar: status 503, ou uma página de bloqueio com status 200 (a ANTT em 2026-11-10)."""
        self.server.code.clear()
        for path in self.live:
            if how == "recusa":
                self.server.code[path] = 503
            else:
                self.server.files[path] = BLOCKED


class RestoreTest(LiveCase):
    def setUp(self):
        super().setUp()
        self.first = self.read_all()
        self.publish(BUILD)
        self.date_the_copies("2026-12-08")
        self.today = NEXT[:10]

    def test_every_small_source_can_be_down(self):
        for how in ("recusa", "bloqueio"):
            self.all_down(how)
            again = self.read_all()
            for name in last_good.FILES:
                if name != sources.ANP_FILE:
                    self.assertEqual(self.first[name], again[name], name)
                self.assertIn(f"::warning::{last_good.FILES[name]}: a fonte não respondeu, a geração usa a última "
                              "cópia boa, de 2026-12-08 (ela serve até 2027-03-08)", self.log)
                record = sources.source_record(name)
                self.assertTrue(record["last_good_copy"], name)
                self.assertEqual("2026-12-08T10:00:00Z", record["downloaded_at"])
                self.assertIn("3 tentativas" if name != sources.ANP_FILE else "ANP" if how == "bloqueio" else "503",
                              record["failure"])
            self.assertEqual([], sorted(p.name for p in config.RAW.glob("*.ultima.gz")))

    def test_the_stations_from_the_copy_are_the_same(self):
        """A cópia da ANP só tem os campos que o gerador lê: os postos que saem dela são os mesmos."""
        live = anp.load(sources.anp_stations())
        self.all_down()
        self.read_all()
        self.assertEqual(live, anp.load(config.RAW / sources.ANP_FILE))
        text = (config.RAW / sources.ANP_FILE).read_text(encoding="utf-8")
        self.assertIn("razaoSocial", text)
        for field in ("cnpj", "endereco"):
            self.assertNotIn(field, text)

    def test_a_source_that_answers_never_asks_for_the_copy(self):
        self.server.requests.clear()
        self.assertEqual(self.first, self.read_all())
        self.assertEqual([], [path for path, _ in self.server.requests if config.LAST_GOOD_TAG in path])
        self.assertNotIn("::warning::", self.log)

    def test_the_copy_serves_until_the_limit(self):
        self.assertEqual(90, config.LAST_GOOD_MAX_AGE_DAYS)
        self.server.code["/localidades"] = 503
        self.today = "2027-03-08"  # 90 dias
        self.read_all()
        self.today = "2027-03-09"  # 91: velha demais, falha de verdade, com a falha da fonte e a idade da cópia
        with self.assertRaises(RuntimeError) as cm:
            self.read_all()
        self.assertIn("as localidades do IBGE veio inválida nas 3 tentativas", str(cm.exception))
        self.assertIn("a última cópia boa é de 2026-12-08, mais velha que o limite de 90 dias", str(cm.exception))
        self.assertFalse((config.RAW / sources.LOCALITIES_FILE).exists())

    def test_without_a_copy_the_failure_is_the_one_of_the_source(self):
        config.LAST_GOOD_INDEX.unlink()
        self.server.code["/lugares"] = 403
        with self.assertRaises(RuntimeError) as cm:
            self.read_all()
        self.assertIn("a lista de lugares do GeoNames do GeoNames veio inválida", str(cm.exception))
        self.assertNotIn("cópia boa", str(cm.exception))

    def test_a_copy_changed_in_the_release_is_refused(self):
        asset = f"/{config.LAST_GOOD_TAG}/{self.index()[sources.LOCALITIES_FILE]['asset']}"
        self.server.code["/localidades"] = 503
        for body, said in ((gzip.compress(b"outro"), "sha256"), (b"nem gzip", "não serviu"), (None, "404")):
            if body is None:
                del self.server.files[asset]
            else:
                self.server.files[asset] = body
            with self.assertRaises(RuntimeError) as cm:
                self.read_all()
            self.assertIn("a última cópia boa, de 2026-12-08, não serviu", str(cm.exception))
            self.assertIn(said, str(cm.exception))
            self.assertEqual([], [p.name for p in config.RAW.iterdir() if p.suffix != ".invalido"])

    def test_a_copy_that_no_longer_passes_the_rule_is_refused(self):
        """A regra da fonte ficou mais exigente depois da cópia: ela não entra calada."""
        self.server.code["/localidades"] = 503
        with mock.patch.object(localities, "MIN_LOCALITIES", 28), self.assertRaises(RuntimeError) as cm:
            self.read_all()
        self.assertIn("só 27 localidades (mínimo 28)", str(cm.exception))

    def test_a_file_damaged_inside_is_a_source_down(self):
        """O zip de tamanho certo com um byte trocado no miolo, o JSON com `null` no lugar da lista: a conferência
        deixava escapar a exceção (zlib.error, TypeError), sem outra tentativa e sem a última cópia boa."""
        for path in ("/lugares", "/nomes"):
            self.server.files[path] = damaged_zip(self.live[path])
        self.server.files[wikidata.url()[len(self.server.base):]] = b'{"results": {"bindings": null}}'
        self.server.files["/anp?uf=AC&numeropagina=1"] = json.dumps({"data": {"uf": "AC"}}).encode()
        self.server.requests.clear()
        again = self.read_all()
        used = (sources.GEONAMES_PLACES_FILE, sources.GEONAMES_NAMES_FILE, sources.WIKIDATA_FILE, sources.ANP_FILE)
        for name in last_good.FILES:
            self.assertEqual(name in used, "last_good_copy" in sources.source_record(name), name)
            if name != sources.ANP_FILE:
                self.assertEqual(self.first[name], again[name], name)
        self.assertEqual(3, [path for path, _ in self.server.requests].count("/lugares"))
        self.assertIn("não deu para conferir (error: ", self.log)  # a zlib.error, com o que ela disse
        self.assertTrue((config.RAW / f"{sources.GEONAMES_PLACES_FILE}.1.invalido").exists())

    def test_a_damaged_file_in_the_cache_is_downloaded_again(self):
        (config.RAW / sources.GEONAMES_PLACES_FILE).write_bytes(damaged_zip(self.live["/lugares"]))
        with redirect_stdout(io.StringIO()):
            sources.geonames_files()
        self.assertEqual(self.live["/lugares"], (config.RAW / sources.GEONAMES_PLACES_FILE).read_bytes())

    def test_a_bug_is_not_a_source_down(self):
        with mock.patch.object(sources, "_checked_download", side_effect=TypeError("defeito")):
            with self.assertRaises(TypeError):
                sources.ibge_localities()


class SaveTest(LiveCase):
    def test_the_first_publication_creates_the_release_and_the_index(self):
        first = self.read_all()
        self.assertEqual(list(last_good.FILES), self.publish(BUILD))
        self.assertEqual(["create"] + ["upload"] * 6, self.gh.verbs())
        create = next(c for c in self.gh.commands if c[1] == "create")
        self.assertIn("--prerelease", create)  # nunca vira a "Latest", que é a da geração
        self.assertIn("--latest=false", create)
        self.assertNotIn("--draft", create)
        index = self.index()
        self.assertEqual(sorted(last_good.FILES), list(index))
        entry = index[sources.LOCALITIES_FILE]
        sha256 = hashlib.sha256(first[sources.LOCALITIES_FILE]).hexdigest()
        self.assertEqual((sha256, f"ibge_localidades.zip.{sha256[:8]}.gz", config.IBGE_LOCALITIES_URL),
                         (entry["sha256"], entry["asset"], entry["url"]))
        self.assertEqual({e["asset"] for e in index.values()}, set(self.gh.releases[config.LAST_GOOD_TAG]["assets"]))
        self.assertNotIn("used_by", entry)

    def test_the_same_content_is_not_sent_again_but_the_date_is_new(self):
        self.read_all()
        self.publish(BUILD)
        self.date_the_copies("2026-12-08")
        self.gh.commands.clear()
        self.read_all()
        self.publish(NEXT)
        self.assertEqual([], self.gh.verbs())
        self.assertNotIn("2026-12-08", {last_good.day(e) for e in self.index().values()})

    def test_a_source_read_from_the_copy_keeps_its_age_and_is_marked(self):
        self.read_all()
        self.publish(BUILD)
        self.date_the_copies("2026-12-08")
        before = self.index()[sources.WIKIDATA_FILE]
        self.today = NEXT[:10]
        path = wikidata.url()[len(self.server.base):]
        self.server.code[path] = 503
        for build_id in (NEXT, THIRD):  # duas gerações seguidas sem a fonte
            self.read_all()
            self.assertNotIn(sources.WIKIDATA_FILE, self.publish(build_id))
            self.assertEqual({**before, "used_by": build_id}, self.index()[sources.WIKIDATA_FILE])
        self.assertEqual(1, len(last_good.in_use()))
        self.assertIn(THIRD, last_good.in_use()[0])
        self.assertIn("2027-03-08", last_good.in_use()[0])
        del self.server.code[path]  # a fonte voltou
        self.read_all()
        self.assertIn(sources.WIKIDATA_FILE, self.publish("2027-03-05-dddddddd"))
        self.assertEqual([], last_good.in_use())

    def test_a_failed_upload_keeps_the_old_index_and_the_old_files(self):
        self.read_all()
        self.publish(BUILD)
        before = config.LAST_GOOD_INDEX.read_bytes()
        assets = dict(self.gh.releases[config.LAST_GOOD_TAG]["assets"])
        write_localities(self.tmp / "l.zip", localities_rows("Vila"))
        self.server.files["/localidades"] = (self.tmp / "l.zip").read_bytes()
        body = self.read_all()[sources.LOCALITIES_FILE]
        self.gh.fail_upload_of.add(f"ibge_localidades.zip.{hashlib.sha256(body).hexdigest()[:8]}.gz")
        with self.assertRaises(publishing.GhError):
            self.publish(NEXT)
        self.assertEqual(before, config.LAST_GOOD_INDEX.read_bytes())
        self.assertLessEqual(set(assets), set(self.gh.releases[config.LAST_GOOD_TAG]["assets"]))

    def test_old_files_go_away_only_when_the_index_no_longer_names_them(self):
        self.read_all()
        self.publish(BUILD)
        old = self.index()[sources.LOCALITIES_FILE]["asset"]
        write_localities(self.tmp / "l.zip", localities_rows("Vila"))
        self.server.files["/localidades"] = (self.tmp / "l.zip").read_bytes()
        self.read_all()
        self.publish(NEXT)
        self.assertIn(old, self.gh.releases[config.LAST_GOOD_TAG]["assets"])  # ainda lá até o push do índice
        self.assertEqual(([old], None), last_good.prune(self.gh))
        self.assertEqual({e["asset"] for e in self.index().values()},
                         set(self.gh.releases[config.LAST_GOOD_TAG]["assets"]))

    def test_a_failed_cleanup_is_only_a_warning(self):
        self.read_all()
        self.publish(BUILD)
        self.gh.fixed_error = (1, "HTTP 403")
        deleted, warning = last_good.prune(self.gh)
        self.assertEqual([], deleted)
        self.assertIn("403", warning)

    def test_nothing_to_clean_without_an_index(self):
        self.assertEqual(([], None), last_good.prune(self.gh))
        self.assertEqual([], self.gh.commands)

    def test_a_local_generation_with_old_files_does_not_go_back_in_time(self):
        self.read_all()
        self.publish(BUILD)
        self.date_the_copies("2099-01-01")
        self.assertEqual([], self.publish(NEXT))
        self.assertEqual({"2099-01-01"}, {last_good.day(e) for e in self.index().values()})


class IndexTest(unittest.TestCase):
    def test_the_small_live_sources_and_only_them(self):
        names = {sources.LOCALITIES_FILE, sources.GEONAMES_PLACES_FILE, sources.GEONAMES_NAMES_FILE,
                 sources.WIKIDATA_FILE, sources.ANP_FILE, sources.SCHOOLS_FILE}
        self.assertEqual(names, set(last_good.FILES))
        self.assertEqual(names, {s.file for s in preflight.sources() if s.file})  # a sonda conhece as mesmas
        self.assertLessEqual(names, set(sources.CHECKED_FILES))

    def test_a_missing_or_broken_index_has_no_copies(self):
        with tempfile.TemporaryDirectory() as tmp:
            index = Path(tmp) / "i.json"
            with mock.patch.object(config, "LAST_GOOD_INDEX", index):
                self.assertEqual({}, last_good.load())
                for text in ("", "[]", '{"files": []}', '{"files": {"desconhecida.zip": {}}}'):
                    index.write_text(text, encoding="utf-8")
                    self.assertEqual({}, last_good.load(), text)
                self.assertEqual((None, ""), last_good.usable(sources.ANP_FILE, "2027-01-01"))
                self.assertEqual([], last_good.in_use())

    def test_the_fixed_release_is_never_pruned_as_a_generation(self):
        self.assertIsNone(publishing.BUILD_ID_TAG.match(config.LAST_GOOD_TAG))

    def test_the_published_index_is_well_formed(self):
        if not tests.PUBLISHED_INDEX.exists():
            self.skipTest("nenhuma publicação gravou o índice ainda")
        doc = json.loads(tests.PUBLISHED_INDEX.read_text(encoding="utf-8"))
        self.assertEqual(config.LAST_GOOD_TAG, doc["release"])
        for name, entry in doc["files"].items():
            self.assertIn(name, last_good.FILES)
            self.assertRegex(entry["sha256"], r"^[0-9a-f]{64}$")
            self.assertEqual(f"{name}.{entry['sha256'][:8]}.gz", entry["asset"])
            self.assertRegex(entry["downloaded_at"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def load_script(name):
    path = GENERATOR / name
    spec = importlib.util.spec_from_file_location(path.stem + "_script", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PreflightTest(LiveCase):
    """A sonda de pré-voo com as fontes e a release no servidor local."""

    def setUp(self):
        super().setUp()
        for path in ("/osm", "/state", "/cnefe/12_AC.zip", "/cnes", "/overture"):
            self.server.files[path] = b"x"
        for p in (mock.patch.object(config, "OSM_PBF_URL", self.server.url("/osm")),
                  mock.patch.object(config, "OSM_STATE_URL", self.server.url("/state")),
                  mock.patch.object(config, "CNEFE_UF_URL", self.server.url("/cnefe/")),
                  mock.patch.object(config, "CNES_URL", self.server.url("/cnes")),
                  mock.patch.object(config, "OVERTURE_LISTING_URL", self.server.url("/overture")),
                  mock.patch.object(preflight, "WIKIDATA_PROBE", wikidata.url()),
                  mock.patch.object(preflight, "ANP_PROBE", self.server.url("/anp?uf=AC&numeropagina=1")),
                  mock.patch.object(preflight, "PAUSE", 0),
                  mock.patch.object(preflight.probe, "__defaults__", (5, 1, 0, None))):
            p.start()
            self.addCleanup(p.stop)
        self.read_all()
        self.publish(BUILD)
        self.date_the_copies("2026-12-08")
        self.today = NEXT[:10]
        self.script = load_script("scripts/preflight.py")

    def run_script(self):
        out = io.StringIO()
        with redirect_stdout(out):
            try:
                self.script.main([])
            finally:
                self.out = out.getvalue()
        return self.out

    def test_everything_up(self):
        self.assertIn("11 fontes responderam.", self.run_script())
        self.assertNotIn("::warning::", self.out)

    def test_a_small_source_down_is_a_warning_with_the_date(self):
        self.server.code["/lugares"] = 403
        out = self.run_script()
        self.assertIn("FALHA GeoNames, lugares: HTTP 403", out)
        self.assertIn("::warning::GeoNames, lugares não respondeu (HTTP 403 (1 tentativas)); a geração segue: a última "
                      "cópia boa, de 2026-12-08, serve até 2027-03-08", out)
        self.assertIn("10 fontes responderam; 1 pela última cópia boa.", out)

    def test_a_big_source_down_stops(self):
        self.server.code["/cnes"] = 503
        self.server.code["/lugares"] = 403
        with self.assertRaises(SystemExit) as cm:
            self.run_script()
        self.assertEqual("1 de 11 fontes não responderam: CNES, estabelecimentos (HTTP 503 (1 tentativas))",
                         str(cm.exception))
        self.assertIn("::warning::GeoNames, lugares", self.out)

    def test_a_copy_too_old_or_off_the_air_stops(self):
        self.server.code["/lugares"] = 403
        self.today = "2027-03-09"
        with self.assertRaises(SystemExit) as cm:
            self.run_script()
        self.assertIn("GeoNames, lugares (HTTP 403 (1 tentativas); a última cópia boa é de 2026-12-08, mais velha que "
                      "o limite de 90 dias)", str(cm.exception))
        self.today = NEXT[:10]
        self.server.code[f"/{config.LAST_GOOD_TAG}/{self.index()[sources.GEONAMES_PLACES_FILE]['asset']}"] = 404
        with self.assertRaises(SystemExit) as cm:
            self.run_script()
        self.assertIn("a última cópia boa, de 2026-12-08, também não respondeu: HTTP 404", str(cm.exception))

    def test_without_an_index_it_is_as_before(self):
        config.LAST_GOOD_INDEX.unlink()
        self.server.code["/lugares"] = 403
        with self.assertRaises(SystemExit) as cm:
            self.run_script()
        self.assertEqual("1 de 11 fontes não responderam: GeoNames, lugares (HTTP 403 (1 tentativas))",
                         str(cm.exception))


class GenerationTest(LiveCase):
    """Três gerações seguidas pela etapa sources do generate.py, como no Actions (data/raw/ vazio a cada uma). As
    fontes grandes e as cópias versionadas ficam de fora: têm os testes delas."""

    def setUp(self):
        super().setUp()
        self.generate = load_script("generate.py")
        extract = {"path": "x", "url": "https://exemplo/brazil", "timestamp": "2026-12-08T00:00:00Z", "md5": "ab"}
        for name, value in (("osm_extract", extract), ("municipal_mesh", None), ("municipality_names", None),
                            ("prf_units", None), ("cnes_units", None), ("overture_places", None), ("snv_roads", None),
                            ("state_roads", None), ("anac_aerodromes", None), ("cnefe_files", None)):
            p = mock.patch.object(sources, name, lambda *args, value=value: value)
            p.start()
            self.addCleanup(p.stop)

    def run_sources(self):
        shutil.rmtree(config.RAW, ignore_errors=True)
        out = io.StringIO()
        with redirect_stdout(out):
            self.generate.sources_stage(None)
        return out.getvalue(), self.generate.sources_record()

    def test_the_generation_survives_the_sources_down_and_says_so(self):
        log, records = self.run_sources()
        self.assertNotIn("::warning::", log)
        self.assertEqual([], last_good.used(records))
        self.publish(BUILD)
        self.date_the_copies("2026-12-08")
        self.assertEqual("ok", alert.sources_outcome()[0])

        self.today = NEXT[:10]
        self.all_down("bloqueio")
        log, records = self.run_sources()  # as seis fora do ar: a geração segue
        self.assertEqual(6, log.count("::warning::"))
        warnings = last_good.used(records)
        self.assertEqual(6, len(warnings))
        notes = publishing.release_notes(
            {"format_version": 1, "osm": {"timestamp": "2027-01-06T00:00:00Z"}}, {"last_good_copies": warnings})
        self.assertIn("Fontes fora do ar nesta geração:\n- as localidades do IBGE: a fonte não respondeu", notes)
        self.assertEqual([], self.publish(NEXT))
        result, detail = alert.sources_outcome()
        self.assertEqual(("falhou", 6), (result, len(detail.splitlines())))

        self.today = "2027-03-09"  # a fonte não voltou e a cópia venceu: agora a falha é de verdade
        with self.assertRaises(RuntimeError):
            self.run_sources()

        self.server.files.update(self.live)  # voltaram
        log, records = self.run_sources()
        self.assertEqual([], last_good.used(records))
        self.publish(THIRD)
        self.assertEqual("ok", alert.sources_outcome()[0])

    def test_no_index_yet_has_nothing_to_say(self):
        self.assertEqual("nada", alert.sources_outcome()[0])


@unittest.skipUnless(shutil.which("git"), "sem git")
class PublishScriptTest(LiveCase):
    """O scripts/publish.py inteiro, com o `gh` falso e um repositório git de verdade numa pasta temporária."""

    def setUp(self):
        super().setUp()
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
        self.remote, self.repo = self.tmp / "remoto.git", self.tmp / "repo"
        self.git("init", "--bare", "-b", "main", str(self.remote), cwd=self.tmp)
        self.git("clone", str(self.remote), str(self.repo), cwd=self.tmp)
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@users.noreply.github.com")
        (self.repo / "gerador").mkdir()
        (self.repo / "docs").mkdir()
        (self.repo / "README.md").write_text(f"{publishing.START_MARKER}\n{publishing.END_MARKER}\n", encoding="utf-8")
        for name, block, _ in publishing.BLOCKS:
            with open(self.repo / name, "a", encoding="utf-8") as f:
                f.write(f"<!-- {block}:start -->\n<!-- {block}:end -->\n")
        self.git("add", ".")
        self.git("commit", "-m", "base")
        self.git("push", "origin", "HEAD:main")
        self.git("branch", "--set-upstream-to=origin/main")
        self.dist = self.tmp / "dist"
        self.dist.mkdir()
        for p in (mock.patch.object(config, "REPO", self.repo), mock.patch.object(config, "DIST", self.dist),
                  mock.patch.object(config, "LAST_GOOD_INDEX", self.repo / "gerador" / "fontes-ultima.json"),
                  mock.patch.object(publishing, "gh_real", self.gh), mock.patch.dict(os.environ, self.env)):
            p.start()
            self.addCleanup(p.stop)
        self.script = load_script("scripts/publish.py")

    def git(self, *args, cwd=None):
        r = subprocess.run(["git", *args], cwd=cwd or self.repo, env=self.env, capture_output=True, text=True)
        self.assertEqual(0, r.returncode, r.stderr)
        return r.stdout

    def generation(self, commit="abc1234", go=None):
        """Uma geração pronta em data/dist/, que passa em publishing.check (`go`: outro conteúdo para o pacote de
        Goiás). Devolve o build_id, o mesmo a cada vez."""
        made = packages(self.dist)
        if go is not None:
            (self.dist / "sabia-GO.sqlite.zst").write_bytes(go)
        cat = catalog.build_catalog(made, MUNICIPALITIES, generator_commit=commit)
        (self.dist / "catalogo.json").write_text(json.dumps(cat), encoding="utf-8")
        (self.dist / "relatorio.json").write_text(json.dumps({"problems": []}), encoding="utf-8")
        conformance.save({"conformance_version": conformance.CONFORMANCE_VERSION, "build_id": cat["build_id"],
                          "format_version": cat["format_version"], "unit": [], "search": [], "which_street": []},
                         self.dist / conformance.FILE)
        return cat["build_id"]

    def run_script(self):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["publish.py", "--release", "--commit", "--push"]), redirect_stdout(out):
            self.script.main()
        return out.getvalue()

    def published_files(self):
        return sorted(self.git("show", "--name-only", "--format=", "main", cwd=self.remote).split())

    def test_the_copies_go_with_the_catalog_in_the_same_commit(self):
        self.read_all()
        build_id = self.generation()
        out = self.run_script()
        self.assertNotIn("::warning::", out)
        self.assertEqual(["README.md", "catalogo.json", "docs/FORMATO.md", "docs/QUALIDADE.md",
                          "gerador/fontes-ultima.json"], self.published_files())
        index = json.loads(self.git("show", "main:gerador/fontes-ultima.json", cwd=self.remote))["files"]
        self.assertEqual({e["asset"] for e in index.values()}, set(self.gh.releases["fontes-ultima"]["assets"]))
        self.assertFalse(self.gh.releases[build_id]["draft"])
        self.assertEqual({build_id, "fontes-ultima"}, set(self.gh.releases))  # a limpeza não mexe na release fixa

    def test_failing_to_keep_the_copies_does_not_stop_the_publication(self):
        self.read_all()
        self.generation()
        with mock.patch.object(last_good, "save", side_effect=publishing.GhError("sem espaço")):
            out = self.run_script()
        self.assertIn("::warning::a última cópia boa das fontes não foi guardada, vale a de antes: sem espaço", out)
        self.assertEqual(["README.md", "catalogo.json", "docs/FORMATO.md", "docs/QUALIDADE.md"], self.published_files())

    def test_not_even_an_unexpected_error_stops_the_publication(self):
        """A release já está no ar: um erro que ninguém previu nas cópias deixava o catálogo velho na raiz."""
        self.read_all()
        (config.RAW / sources.ANP_FILE).write_text("[1]", encoding="utf-8")  # anp.essential: AttributeError
        self.generation()
        out = self.run_script()
        self.assertIn("::warning::a última cópia boa das fontes não foi guardada, vale a de antes: AttributeError", out)
        self.assertEqual(["README.md", "catalogo.json", "docs/FORMATO.md", "docs/QUALIDADE.md"], self.published_files())

    def test_a_document_without_its_marks_keeps_the_old_numbers_and_the_publication_goes_on(self):
        self.read_all()
        build_id = self.generation()
        (self.repo / "docs" / "QUALIDADE.md").write_text("sem as marcas\n", encoding="utf-8")
        (self.repo / "docs" / "FORMATO.md").unlink()
        self.git("commit", "-am", "documentos sem as marcas")
        out = self.run_script()
        for name, block, error in (("docs/QUALIDADE.md", "cobertura", "ValueError"),
                                   ("docs/FORMATO.md", "tamanhos", "FileNotFoundError")):
            self.assertIn(f"::warning::{name} ficou com os números da geração anterior ({block}): {error}", out)
        self.assertEqual(build_id, json.loads(self.git("show", "main:catalogo.json", cwd=self.remote))["build_id"])
        self.assertIn(build_id, self.git("show", "main:README.md", cwd=self.remote).split("<!-- resumo:start -->")[1])

    def test_a_readme_without_the_markers_stops_before_the_release(self):
        self.generation()
        (self.repo / "README.md").write_text("sem a tabela\n", encoding="utf-8")
        with self.assertRaises(SystemExit) as cm:
            self.run_script()
        self.assertEqual(1, cm.exception.code)
        self.assertEqual({}, self.gh.releases)

    def fall_before_the_push(self):
        """Uma publicação que cai com a release no ar e o catálogo da raiz ainda o de antes. Devolve o build_id."""
        build_id = self.generation()
        with mock.patch.object(publishing, "commit_and_push", side_effect=publishing.GitError("git push falhou")):
            with self.assertRaises(SystemExit):
                self.run_script()
        self.assertFalse(self.gh.releases[build_id]["draft"])
        self.git("checkout", "--", ".")  # o job seguinte começa de um checkout limpo
        self.git("clean", "-fdq")
        return build_id

    def test_the_next_run_finishes_a_publication_that_fell_before_the_push(self):
        """O segundo disparo do dia lê o mesmo extrato (mesmo build_id) e os pacotes não precisam sair iguais: o que
        vai para a raiz é o catálogo que a release no ar traz."""
        build_id = self.fall_before_the_push()
        before = dict(self.gh.releases[build_id]["digests"])
        self.assertEqual(build_id, self.generation("def5678", b"feito de novo, outros bytes"))
        out = self.run_script()
        self.assertIn("segue o catálogo dela", out)
        root = json.loads(self.git("show", "main:catalogo.json", cwd=self.remote))
        self.assertEqual("abc1234", root["generator_commit"])  # o da primeira vez
        self.assertEqual(before, self.gh.releases[build_id]["digests"])  # a release no ar não é mexida
        for entry in (root["base"], *root["states"].values()):
            self.assertEqual(before[entry["file"]], entry["sha256"])
        self.assertIn(root["states"]["GO"]["file"], self.git("show", "main:README.md", cwd=self.remote))

    def test_a_release_that_does_not_match_its_catalog_is_not_adopted(self):
        build_id = self.fall_before_the_push()
        self.gh.releases[build_id]["digests"]["sabia-GO.sqlite.zst"] = "0" * 64
        self.generation()
        for said in ("não confere com o catálogo dela em sabia-GO.sqlite.zst", "não traz o catalogo.json"):
            with self.assertRaises(SystemExit) as cm:
                self.run_script()
            self.assertIn(said, str(cm.exception))
            self.gh.releases[build_id]["assets"].pop("catalogo.json", None)
        self.assertEqual("", self.git("ls-tree", "--name-only", "main", "catalogo.json", cwd=self.remote))

    def test_a_release_the_root_already_points_to_is_refused(self):
        self.generation()
        self.run_script()
        with self.assertRaises(SystemExit) as cm:
            self.run_script()
        self.assertIn("já está publicada", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
