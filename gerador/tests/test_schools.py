"""As escolas do INEP (sabia/schools.py): o arquivo conferido, o casamento com o pacote, quais entram e quais ficam de
fora."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import config, schools, sources  # noqa: E402
from sabia.municipalities import MunicipalityIndex  # noqa: E402
from sabia.records import Item  # noqa: E402
from sabia.school_names import CITY, STATE  # noqa: E402
from tests.fake_server import FakeServer  # noqa: E402
from tests.osm_builder import MUNICIPALITIES, east  # noqa: E402

SPOT = (-16.7, -49.2)   # em Goiânia
PRIVATE = 4
CODES = {uf: int(code) for code, uf in config.IBGE_STATE_CODES.items()}


def row(name="EM SOL NASCENTE", spot=SPOT, code=52000001, network=CITY, uf="GO", municipality=5208707, active=True,
        address=None, precision="numero", error=10.0):
    """Uma escola como no arquivo do geobr (só os campos lidos). `spot` None: sem ponto no cadastro; `address`: o
    endereço geocodificado."""
    lat, lng = spot or (None, None)
    a, b = address or (None, None)
    return {"code_muni": float(municipality), "code_school": float(code), "name_school": name, "abbrev_state": uf,
            "tp_dependencia": float(network), "tp_situacao_funcionamento": 1.0 if active else 2.0, "lat_inep": lat,
            "lon_inep": lng, "lat_geocodebr": a, "lon_geocodebr": b,
            "precisao_geocodebr": precision if address else None,
            "desvio_metros_geocodebr": error if address else None}


def write_schools(path: Path, rows):
    text = {"name_school", "abbrev_state", "precisao_geocodebr"}
    pq.write_table(pa.table({c: pa.array([r[c] for r in rows], pa.string() if c in text else pa.float64())
                             for c in schools.COLUMNS}), path)


def one_per_state():
    return [row(uf=uf, code=code * 1_000_000 + 1, municipality=code * 100_000 + 1) for uf, code in CODES.items()]


def school(name, spot=SPOT, kind="amenity=school", municipality="5208707", **extra):
    """Um registro do pacote."""
    return Item("poi", kind, name, municipality, *spot, **extra)


class FileCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "escolas.parquet"


class ProblemTest(FileCase):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(schools, "MIN_SCHOOLS", 27)
        p.start()
        self.addCleanup(p.stop)

    def test_the_whole_country(self):
        write_schools(self.path, one_per_state())
        self.assertIsNone(schools.problem(self.path))

    def test_what_is_not_the_catalog(self):
        self.path.write_bytes(b"<html>erro</html>")
        self.assertIn("parquet", schools.problem(self.path))
        pq.write_table(pa.table({"code_school": [1.0]}), self.path)
        self.assertIn("name_school", schools.problem(self.path))

    def test_a_missing_state_or_too_few_schools(self):
        write_schools(self.path, [r for r in one_per_state() if r["abbrev_state"] != "AC"])
        self.assertIn("AC", schools.problem(self.path))
        rows = one_per_state()
        rows[0]["tp_situacao_funcionamento"] = 2.0   # a única do estado está parada
        write_schools(self.path, rows)
        self.assertIn(rows[0]["abbrev_state"], schools.problem(self.path))
        write_schools(self.path, one_per_state())
        with mock.patch.object(schools, "MIN_SCHOOLS", 28):
            self.assertIn("só 27 escolas", schools.problem(self.path))


class OwnWordsTest(unittest.TestCase):
    def test_only_the_words_that_say_which_school(self):
        self.assertEqual({"joao", "silva"}, schools.own_words("EMEF Dr. João Silva"))
        self.assertEqual({"sol", "nascente"}, schools.own_words("Escola Municipal de Ensino Infantil Sol Nascente II"))
        self.assertEqual(set(), schools.own_words("Creche Municipal"))
        self.assertEqual(schools.own_words("CEI DIRET SAO JOSE"), schools.own_words("CEI São José"))


class AddTest(FileCase):
    """Uma escola do cadastro contra os registros do pacote: entra, já está, ou fica de fora."""

    def add(self, rows, *existing, states=("GO",)):
        write_schools(self.path, rows)
        items = {"GO": list(existing)}
        stats = schools.add(items, self.path, MunicipalityIndex(MUNICIPALITIES), states)
        return stats, items

    def left_out(self, rows, *existing):
        """O motivo de a única escola não entrar."""
        stats, items = self.add(rows, *existing)
        self.assertEqual((0, len(existing)), (stats.added, len(items["GO"])))
        self.assertEqual(1, sum(stats.left_out.values()), stats)
        return next(iter(stats.left_out))

    def test_a_new_school(self):
        stats, items = self.add([row("ESC MUN SOL NASCENTE")], school("Escola São João", east(*SPOT, 700)))
        self.assertEqual((1, 0), (stats.added, stats.known))
        new = next(i for i in items["GO"] if i.origin)
        self.assertEqual(("poi", "amenity=school", "Escola Municipal Sol Nascente", "5208707", *SPOT, "inep", ""),
                         (new.cls, new.kind, new.name, new.municipality, new.lat, new.lng, new.origin, new.source))
        self.assertEqual(sorted(items["GO"], key=schools.order_key), items["GO"])

    def test_the_words_of_the_network_go_to_the_search(self):
        _, items = self.add([row("EMEF SOL NASCENTE")])
        self.assertEqual(("EMEF Sol Nascente", ["escola municipal"]), (items["GO"][0].name, items["GO"][0].aliases))

    def test_a_closed_school_stays_out(self):
        stats, items = self.add([row(active=False)])
        self.assertEqual(schools.Stats(), stats)
        self.assertEqual([], items["GO"])

    def test_the_same_school_with_another_spelling(self):
        for name in ("Escola Sol Nascente", "Colégio Sol", "E.M. Sol Nascente Ensino Fundamental"):
            stats, items = self.add([row("EM SOL NASCENTE")], school(name, east(*SPOT, 900)))
            self.assertEqual((0, 1), (stats.added, stats.known), name)
            self.assertEqual(1, len(items["GO"]))

    def test_the_official_name_goes_to_the_search_of_the_record_that_has_it_shorter(self):
        stats, items = self.add([row("EM SOL NASCENTE")], school("Colégio Sol", east(*SPOT, 90)))
        self.assertEqual(1, stats.aliased)
        self.assertEqual("Colégio Sol", items["GO"][0].name)
        self.assertEqual(["Escola Municipal Sol Nascente"], items["GO"][0].aliases)
        stats, items = self.add([row("EM SOL NASCENTE")], school("Colégio Sol", east(*SPOT, 900)))   # longe demais
        self.assertEqual((0, []), (stats.aliased, items["GO"][0].aliases))

    def test_another_name_beside_may_be_the_same_school(self):
        near = school("Escola Dom Bosco", east(*SPOT, 90))
        self.assertEqual("a até 100 m de outra", self.left_out([row()], near))
        stats, _ = self.add([row()], school("Escola Dom Bosco", east(*SPOT, 110)))
        self.assertEqual(1, stats.added)

    def test_the_code_proves_that_the_one_beside_is_another(self):
        """A vizinha é outra escola do cadastro: as duas existem."""
        stats, _ = self.add([row(), row("COLEGIO DOM BOSCO", code=52000002, spot=east(*SPOT, 80), network=PRIVATE)],
                            school("Escola Dom Bosco", east(*SPOT, 90)))
        self.assertEqual((1, 1), (stats.added, stats.known))

    def test_a_closed_school_also_explains_the_one_beside(self):
        stats, _ = self.add([row(), row("ESCOLA DOM BOSCO", code=52000002, spot=east(*SPOT, 80), active=False)],
                            school("Escola Dom Bosco", east(*SPOT, 90)))
        self.assertEqual((1, 0), (stats.added, stats.known))

    def test_a_name_that_only_says_the_type_gets_the_name_of_the_catalog(self):
        for plain in ("Escola Municipal", "Escola", ""):
            stats, items = self.add([row("EMEF SOL NASCENTE")], school(plain, east(*SPOT, 60)))
            self.assertEqual((0, 1), (stats.added, stats.named), plain)
            self.assertEqual(("EMEF Sol Nascente", ["escola municipal"], ""),
                             (items["GO"][0].name, items["GO"][0].aliases, items["GO"][0].origin))

    def test_but_not_of_another_network_or_kind_of_school(self):
        for name, network, plain in (("EE SOL NASCENTE", STATE, "Escola Municipal"),
                                     ("COLEGIO SOL NASCENTE", PRIVATE, "Creche"),
                                     ("EE SOL NASCENTE", STATE, "Escola Militar"),
                                     ("COLEGIO SOL NASCENTE", PRIVATE, "SESI")):
            reason = self.left_out([row(name, network=network)], school(plain, east(*SPOT, 60)))
            self.assertEqual("a até 100 m de outra", reason, plain)

    def test_the_name_already_in_the_municipality(self):
        far = school("Escola Sol Nascente", east(*SPOT, 8000))
        self.assertEqual("com o nome de uma que já está no município", self.left_out([row()], far))
        other = school("Escola Sol Nascente", east(*SPOT, 8000), municipality="5201108")
        self.assertEqual(1, self.add([row()], other)[0].added)

    def test_a_word_in_common_nearby(self):
        near = school("Creche Lua Nascente", east(*SPOT, 400))
        self.assertEqual("com palavra em comum com outra a até 500 m", self.left_out([row()], near))
        self.assertEqual(1, self.add([row()], school("Creche Lua Nascente", east(*SPOT, 600)))[0].added)

    def test_a_spot_that_is_not_hers(self):
        for wrong in (row(municipality=5201108), row(address=east(*SPOT, 6000))):
            self.assertEqual("com o ponto errado", self.left_out([wrong]))
        self.assertEqual(1, self.add([row(address=east(*SPOT, 4000))])[0].added)
        # o endereço achado só pelo município não prova nada
        self.assertEqual(1, self.add([row(address=east(*SPOT, 6000), precision="municipio")])[0].added)

    def test_three_schools_on_one_spot_are_the_city_hall(self):
        rows = [row(f"EM {name}", code=52000001 + i) for i, name in enumerate(("SOL", "LUA", "MAR"))]
        stats, items = self.add(rows)
        self.assertEqual((0, {"com o ponto errado": 3}), (stats.added, dict(stats.left_out)))
        self.assertEqual(2, self.add(rows[:2])[0].added)

    def test_twice_in_the_catalog(self):
        stats, _ = self.add([row(), row("COLEGIO SOL NASCENTE", code=52000002, spot=east(*SPOT, 300))])
        self.assertEqual((1, {"repetidas no cadastro": 1}), (stats.added, dict(stats.left_out)))

    def test_what_is_not_a_place_of_its_own(self):
        self.assertEqual("em presídio ou unidade de internação",
                         self.left_out([row("PENITENCIARIA ODENIR GUIMARAES", network=STATE)]))
        self.assertEqual("dentro de outra escola", self.left_out([row("UD DE CALMON", network=STATE)]))
        self.assertEqual("sem nome próprio", self.left_out([row("CRECHE MUNICIPAL")]))

    def test_a_school_the_map_calls_something_else(self):
        """A Overture diz que a creche é "home_service": é o nome que diz que ela é uma escola."""
        home = school("Creche Sol Nascente", east(*SPOT, 200), kind="overture=home_service")
        self.assertEqual((0, 1), (lambda s: (s.added, s.known))(self.add([row()], home)[0]))
        shop = school("Loja Sol Nascente", east(*SPOT, 50), kind="shop=clothes")
        self.assertEqual(1, self.add([row()], shop)[0].added)

    def test_only_the_states_asked_for(self):
        stats, items = self.add([row(), row(uf="DF", municipality=5300108, spot=(-15.8, -47.9), code=53000001)],
                                states=("DF",))
        self.assertEqual((1, []), (stats.added, items["GO"]))
        self.assertEqual("5300108", items["DF"][0].municipality)

    def test_the_result_does_not_depend_on_the_order_of_the_file(self):
        rows = [row(), row("EM LUA NOVA", code=52000002, spot=east(*SPOT, 40)),
                row("COLEGIO SOL NASCENTE", code=52000003, spot=east(*SPOT, 300))]
        first, again = self.add(rows)[1], self.add(rows[::-1])[1]
        self.assertEqual(first, again)

    def test_what_was_left_out_in_words(self):
        self.assertEqual("3 b, 1 a, 1 c", schools.left_out_text({"a": 1, "b": 3, "c": 1}))


class SourceTest(FileCase):
    def test_downloaded_and_checked(self):
        write_schools(self.path, one_per_state())
        with FakeServer() as server, tempfile.TemporaryDirectory() as raw, \
                mock.patch.object(config, "SCHOOLS_URL", server.url("/escolas")), \
                mock.patch.object(config, "RAW", Path(raw)), mock.patch.object(schools, "MIN_SCHOOLS", 27), \
                mock.patch.object(sources, "RETRY_DELAY", 0), mock.patch.object(sources, "IBGE_RETRY_DELAY", 0):
            server.files["/escolas"] = b"<html>erro</html>"
            with self.assertRaises(RuntimeError) as ctx:
                sources.inep_schools()
            self.assertIn("INEP", str(ctx.exception))
            self.assertFalse((Path(raw) / sources.SCHOOLS_FILE).exists())
            server.files["/escolas"] = self.path.read_bytes()
            self.assertEqual(self.path.read_bytes(), sources.inep_schools().read_bytes())
        self.assertIn(sources.SCHOOLS_FILE, sources.CHECKED_FILES)

    def test_the_credit(self):
        self.assertIn("escolas: INEP", config.ATTRIBUTION)


if __name__ == "__main__":
    unittest.main()
