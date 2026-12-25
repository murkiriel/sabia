"""A renovação das cópias versionadas (sabia/copies.py, scripts/update_copies.py): as fontes que não respondem aos
executores do GitHub Actions (IBGE malha e municípios, SNV do DNIT, aeródromos da ANAC, rodovias estaduais) baixadas de
uma conexão que as alcança, conferidas e gravadas em gzip, com o sha256 para o config."""
import gzip
import hashlib
import io
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import anac, config, copies, snv, sources, state_roads  # noqa: E402
from sabia.state_roads import Address, Sign, Stretch  # noqa: E402
from tests.fake_server import FakeServer  # noqa: E402
from tests.test_anac import aerodrome, write_list  # noqa: E402
from tests.test_prf import unit, write_prf  # noqa: E402
from tests.test_snv import one_per_state, write_snv  # noqa: E402
from tests.test_sources import ERROR_PAGE, fake_mesh, fake_names  # noqa: E402
from tests.test_state_roads import COMMON, PLATE, spot, stretch  # noqa: E402


class WriteCopyTest(unittest.TestCase):
    def test_gzip_without_date_and_the_sha256_of_the_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a.gz", Path(tmp) / "b.gz"
            sha = copies.write_copy(b"conteudo", a)
            copies.write_copy(b"conteudo", b)
            self.assertEqual(a.read_bytes(), b.read_bytes())  # sem data no cabeçalho: mesmos bytes
            self.assertEqual(b"\x00\x00\x00\x00", a.read_bytes()[4:8])  # o campo MTIME do gzip
            self.assertEqual(b"conteudo", gzip.decompress(a.read_bytes()))
        self.assertEqual(hashlib.sha256(b"conteudo").hexdigest(), sha)


class RefreshTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name)
        self.dest = tmp / "copias"
        snv_file, anac_file = tmp / "snv.json", tmp / "anac.json"
        write_snv(snv_file, one_per_state())
        write_list(anac_file, [aerodrome()], copies=3)
        self.server = FakeServer().__enter__()
        prf_file = tmp / "prf.json"
        write_prf(prf_file, [unit()], copies=200)
        self.server.files.update({"/malha": fake_mesh(), "/nomes": fake_names(), "/snv": snv_file.read_bytes(),
                                  "/publicos": anac_file.read_bytes(), "/privados": anac_file.read_bytes(),
                                  "/prf": prf_file.read_bytes()})
        self._patches = [mock.patch.object(config, "RAW", tmp / "raw"),
                         mock.patch.object(config, "IBGE_MESH_URL", self.server.url("/malha")),
                         mock.patch.object(config, "IBGE_NAMES_URL", self.server.url("/nomes")),
                         mock.patch.object(snv, "url", lambda day: self.server.url("/snv")),
                         mock.patch.object(config, "ANAC_PUBLIC_URL", self.server.url("/publicos")),
                         mock.patch.object(config, "ANAC_PRIVATE_URL", self.server.url("/privados")),
                         mock.patch.object(config, "PRF_URL", self.server.url("/prf")),
                         mock.patch.object(config, "MIN_MUNICIPALITIES", 27),
                         mock.patch.object(snv, "MIN_SEGMENTS", 27), mock.patch.object(snv, "MIN_MARKERS", 27),
                         mock.patch.object(anac, "MIN_PUBLIC", 3), mock.patch.object(anac, "MIN_PRIVATE", 3),
                         mock.patch.object(sources, "RETRY_DELAY", 0),
                         mock.patch.object(sources, "IBGE_RETRY_DELAY", 0)]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        self.server.__exit__(None, None, None)
        self._tmp.cleanup()

    def test_every_copy_is_written_and_checked(self):
        found = copies.refresh(self.dest, "2026-11-10")
        self.assertEqual({"IBGE_MESH_COPY_SHA256", "IBGE_NAMES_COPY_SHA256", "SNV_COPY_SHA256",
                          "ANAC_PUBLIC_COPY_SHA256", "ANAC_PRIVATE_COPY_SHA256", "PRF_COPY_SHA256"}, set(found))
        for name in ("ibge_malha_municipios.json.gz", "ibge_municipios.json.gz", "dnit_snv_marcos.json.gz",
                     "anac_aerodromos_publicos.json.gz", "anac_aerodromos_privados.json.gz", "antt_postos_prf.json.gz"):
            self.assertTrue((self.dest / name).exists(), name)
        body = gzip.decompress((self.dest / "dnit_snv_marcos.json.gz").read_bytes())
        self.assertEqual(hashlib.sha256(body).hexdigest(), found["SNV_COPY_SHA256"])
        marcos = self.dest / "m.json"
        marcos.write_bytes(body)
        self.assertEqual(("202607A", "2026-07-28"), snv.markers_version(marcos))
        self.assertEqual(27 * 3, len(snv.load_markers(marcos)))  # km 10, 11 e 12 em cada UF
        self.assertEqual(fake_mesh(), gzip.decompress((self.dest / "ibge_malha_municipios.json.gz").read_bytes()))

    def test_too_few_markers_writes_nothing(self):
        with mock.patch.object(snv, "MIN_MARKERS", 82), self.assertRaises(RuntimeError) as ctx:
            copies.refresh(self.dest, "2026-11-10")
        self.assertIn("marcos", str(ctx.exception))
        self.assertFalse(list(self.dest.glob("*.gz")))

    def test_a_bad_answer_writes_nothing(self):
        self.server.files["/privados"] = ERROR_PAGE
        with self.assertRaises(RuntimeError):
            copies.refresh(self.dest, "2026-11-10")
        self.assertFalse(list(self.dest.glob("*.gz")))

    def test_the_file_of_a_generation_is_not_taken_for_the_new_one(self):
        """data/raw/ de uma geração local tem a cópia de antes, com o mesmo nome do download."""
        config.RAW.mkdir(parents=True)
        old = fake_mesh().replace(b"FeatureCollection", b"FeatureCollection ")
        (config.RAW / sources.MESH_FILE).write_bytes(old)
        self.assertIsNone(sources.mesh_problem(config.RAW / sources.MESH_FILE))  # é boa, mas é a velha
        copies.refresh(self.dest, "2026-11-10")
        self.assertEqual(fake_mesh(), gzip.decompress((self.dest / "ibge_malha_municipios.json.gz").read_bytes()))


class StateRoadsTest(unittest.TestCase):
    """--state-roads: os marcos das rodovias estaduais saem das malhas e das placas de agora, à parte das outras cópias.
    A leitura de cada arquivo tem os testes dela (test_state_roads.py)."""

    FILES = {"STATE_ROADS_SP_URL": "/malha-sp", "STATE_ROADS_SP_SIGNS_URL": "/placas-sp",
             "STATE_ROADS_SP_MARKERS_URL": "/marcos-sp", "STATE_ROADS_GO_URL": "/malha-go"}

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        tmp = Path(self._tmp.name)
        self.dest = tmp / "copias"
        server = FakeServer().__enter__()
        self.addCleanup(server.__exit__, None, None, None)
        self.server = server
        server.files.update({path: b"arquivo" for path in self.FILES.values()})
        # o resto de cada arquivo (o mínimo de linhas), que não faz marco nenhum
        self.rest = [Stretch("SP-999", 1, 1, [])]
        other_signs = [Sign("SP-999", 1, spot(0), COMMON)]
        signs = [Sign("SP-330", 12, spot(2300), PLATE)] + other_signs * 200_000
        posts = [Sign("SP-330", 20, spot(10300), PLATE)] + other_signs * 6000
        said = [Address("GO-222", km, spot(km * 1000)) for km in range(30, 60, 3)]
        for target, name, value in (
                (config, "RAW", tmp / "raw"), (sources, "RETRY_DELAY", 0), (sources, "IBGE_RETRY_DELAY", 0),
                (sources, "cnefe_files", lambda states: [Path(f"cnefe_{uf}") for uf in states]),
                (state_roads, "sp_roads", lambda path: [stretch(10, 40)] + self.rest * 3000),
                (state_roads, "sp_signs", lambda path: signs), (state_roads, "artesp_markers", lambda path: posts),
                (state_roads, "go_roads", lambda path: [stretch(0, 100, "GO-222")] + self.rest * 1500),
                (state_roads, "census_addresses", lambda path, uf: said),
                (state_roads, "MIN_MARKERS", {"SP": 31, "GO": 50}),
                *((config, name, server.url(path)) for name, path in self.FILES.items())):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def refresh(self):
        with redirect_stdout(io.StringIO()):
            return copies.refresh_state_roads(self.dest)

    def test_the_markers_of_both_states_in_one_copy(self):
        found = self.refresh()
        self.assertEqual(["STATE_ROADS_COPY_SHA256"], list(found))
        body = gzip.decompress((self.dest / config.STATE_ROADS_COPY.name).read_bytes())
        self.assertEqual(hashlib.sha256(body).hexdigest(), found["STATE_ROADS_COPY_SHA256"])
        path = self.dest / "m.json"
        path.write_bytes(body)
        names = [p.name for p in snv.load_markers(path)]
        self.assertEqual(["SP-330 km 10", "SP-330 km 40"], [names[0], names[30]])
        self.assertTrue(names[31].startswith("GO-222 km "))
        version, day = snv.markers_version(path)
        self.assertRegex(version, r"^SP \d{4}-\d\d-\d\d, GO \d{4}-\d\d-\d\d$")
        self.assertIn(day, version)
        again = self.dest / "de-novo"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(found, copies.refresh_state_roads(again))  # os mesmos bytes para as mesmas fontes

    def test_a_short_file_or_an_error_page_writes_nothing(self):
        with mock.patch.object(state_roads, "go_roads", lambda path: self.rest * 9), \
                self.assertRaises(RuntimeError) as ctx:
            self.refresh()
        self.assertIn("só 9 linhas", str(ctx.exception))
        self.assertIn("GOINFRA", str(ctx.exception))

        def broken(path):
            raise zipfile.BadZipFile("não é zip")
        with mock.patch.object(state_roads, "sp_roads", broken), self.assertRaises(RuntimeError) as ctx:
            self.refresh()
        self.assertIn("não deu para ler", str(ctx.exception))
        self.assertFalse(self.dest.exists())

    def test_too_few_markers_writes_nothing(self):
        with mock.patch.dict(state_roads.MIN_MARKERS, GO=500), self.assertRaises(RuntimeError) as ctx:
            self.refresh()
        self.assertIn("marcos de GO", str(ctx.exception))
        self.assertFalse(self.dest.exists())


class StaleTest(unittest.TestCase):
    """O aviso de cópia velha: a geração não trava, mas o relatório e o log do Actions dizem que é hora de renovar."""

    def test_fresh_copies_say_nothing(self):
        self.assertEqual([], copies.stale("2026-11-10"))

    def test_every_copy_older_than_the_limit(self):
        found = copies.stale("2027-06-01")  # 203 dias depois de 2026-11-10
        self.assertEqual(5, len(found), found)  # IBGE, SNV, ANAC, PRF e rodovias estaduais
        *others, roads = found
        for text in others:
            self.assertIn("2026-11-10", text)
            self.assertIn("203 dias", text)
            self.assertIn("scripts/update_copies.py de uma", text)
        self.assertIn("rodovias estaduais", roads)
        self.assertIn("scripts/update_copies.py --state-roads", roads)
        self.assertTrue(any("IBGE" in t for t in found))
        self.assertTrue(any("SNV" in t for t in found))
        self.assertTrue(any("ANAC" in t for t in found))
        self.assertTrue(any("PRF" in t for t in found))

    def test_the_limit_is_inclusive(self):
        self.assertEqual(120, copies.STALE_DAYS)
        with mock.patch.multiple(config, IBGE_COPIES_DATE="2026-01-01", SNV_COPY_DATE="2026-11-10",
                                 ANAC_COPIES_DATE="2026-11-10", PRF_COPY_DATE="2026-11-10",
                                 STATE_ROADS_COPY_DATE="2026-11-10"):
            self.assertEqual("2026-05-01", copies.renew_by())  # a mais velha manda
            self.assertEqual([], copies.stale("2026-05-01"))  # 120 dias
            found = copies.stale("2026-05-02")  # 121
        self.assertEqual(1, len(found))
        self.assertIn("IBGE", found[0])

    def test_the_generator_readme_says_when_to_renew(self):
        """A data da próxima renovação no README do gerador é a das cópias de agora: renovou, o README muda junto."""
        readme = (config.GENERATOR_DIR / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"Próxima renovação: até {copies.renew_by()}", readme)
        self.assertIn(f"mais de {copies.STALE_DAYS} dias", readme)

    def test_config_lines_bring_the_dates(self):
        """Só as da renovação que rodou: as cinco fontes, ou as rodovias estaduais."""
        self.assertEqual(['SNV_COPY_SHA256 = "abc"', 'IBGE_COPIES_DATE = "2027-01-05"', 'SNV_COPY_DATE = "2027-01-05"',
                          'ANAC_COPIES_DATE = "2027-01-05"', 'PRF_COPY_DATE = "2027-01-05"'],
                         copies.config_lines({"SNV_COPY_SHA256": "abc"}, "2027-01-05"))
        self.assertEqual(['STATE_ROADS_COPY_SHA256 = "abc"', 'STATE_ROADS_COPY_DATE = "2027-01-05"'],
                         copies.config_lines({"STATE_ROADS_COPY_SHA256": "abc"}, "2027-01-05"))

    def test_the_next_date_counts_what_was_not_renewed(self):
        with mock.patch.multiple(config, **{constant: "2026-11-10" for constant, _ in copies.DATES}):
            five = copies.new_dates({"SNV_COPY_SHA256": "abc"}, "2027-01-05")
            roads = copies.new_dates({"STATE_ROADS_COPY_SHA256": "abc"}, "2027-01-05")
            self.assertEqual("2027-03-10", copies.renew_by(renewed=five))  # as rodovias seguem de novembro
            self.assertEqual("2027-03-10", copies.renew_by(renewed=roads))
            self.assertEqual("2027-05-05", copies.renew_by(renewed={**five, **roads}))


class ScriptTest(unittest.TestCase):
    """scripts/update_copies.py: sem opção, as cinco fontes; com --state-roads, só as rodovias estaduais."""

    def run_script(self, *args):
        from tests.test_alert import load_script

        out = io.StringIO()
        with mock.patch.object(copies, "refresh", return_value={"SNV_COPY_SHA256": "abc"}), \
                mock.patch.object(copies, "refresh_state_roads", return_value={"STATE_ROADS_COPY_SHA256": "def"}), \
                redirect_stdout(out):
            self.assertEqual(0, load_script("update_copies").main(list(args)))
        return out.getvalue()

    def test_each_option_renews_its_group(self):
        five, roads = self.run_script(), self.run_script("--state-roads")
        self.assertIn('SNV_COPY_SHA256 = "abc"', five)
        self.assertIn("PRF_COPY_DATE", five)
        self.assertNotIn("STATE_ROADS", five)
        self.assertIn('STATE_ROADS_COPY_SHA256 = "def"', roads)
        self.assertNotIn("PRF_COPY_DATE", roads)
        for text in (five, roads):
            self.assertIn("Próxima renovação: até ", text)


if __name__ == "__main__":
    unittest.main()
