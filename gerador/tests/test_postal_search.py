"""A busca pelo CEP (docs/CEP.md): o que é um CEP no texto, o lugar dele em cada banco, os vizinhos do que falta, e o
endereço ou a outra busca que vêm junto."""
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import conformance, database, postal_search, postal_table, search  # noqa: E402
from sabia.districts import District  # noqa: E402
from sabia.postal_codes import AREA, CITY, STREET, PostalCode  # noqa: E402
from sabia.records import Item  # noqa: E402
from tests.osm_builder import ANAPOLIS, GOIANIA, MUNICIPALITIES, east, north  # noqa: E402

GYN, ANA = GOIANIA.code, ANAPOLIS.code
HOME = (-16.70, -49.25)
FAR = (-16.33, -48.95)                       # Anápolis, a cidade do CEP geral
META = {"build_id": "2026-09-29-aaaaaaaa", "osm_timestamp": "2026-09-29T00:59:51Z"}


class Parse(unittest.TestCase):
    def codes(self, *texts):
        return [q.cep if (q := postal_search.parse(t)) else None for t in texts]

    def test_every_way_of_writing_one(self):
        written = ["74120-020", "74120020", "74120 020", "74.120-020", "74120 - 020", "74120–020", "74120\u00a0020",
                   "CEP 74120-020", "cep:74120020", "CEP74120020", "(74120-020)", "Goiânia,74120-020", "152,74120-020",
                   "74120-020, 152", "74120-020,152", "Goiânia - GO, 74120-020, Brasil"]
        self.assertEqual([74120020] * len(written), self.codes(*written))
        self.assertEqual([1310100], self.codes("01310-100"))

    def test_what_is_not_a_postal_code(self):
        other = ["", "74120", "74120-02", "7412002", "741200201", "74120-0201", "rua 10 152", "99999-9999",
                 "(62) 3212-3456", "62999998888", "-16.68695049, -49.26502000", "-16,68695049 -49,26502000",
                 "123.456.789-00", "12.345.678/0001-90", "00000-000", "00123-456", "٧٤١٢٠-٠٢٠", "24/12/2026"]
        self.assertEqual([None] * len(other), self.codes(*other))

    def test_the_rest_of_the_text(self):
        for text, words, head in (
                ("74120-020", "", ""),
                ("CEP 74120-020 GO", "", ""),
                ("Rua 10, 152 - Setor Oeste, Goiânia - GO, 74120-020, Brasil", "rua 10 152 setor oeste goiania",
                 "rua 10"),
                ("74120-020 - Av. T-30, 2515", "av t 30 2515", "av t 30"),
                ("farmácia 74120-020", "farmacia", "farmacia"),
                ("Rua Goiás 74120-020 Alexânia/GO", "rua goias alexania", "rua goias")):
            found = postal_search.parse(text)
            self.assertEqual((words, head), (" ".join(found.words), " ".join(found.head)), text)

    def test_the_first_of_two(self):
        found = postal_search.parse("00000-000 74120-020 74120-030")
        self.assertEqual((74120020, ("00000", "000", "74120", "030")), (found.cep, found.words))


class AddressNumber(unittest.TestCase):
    def test_the_first_number_that_is_not_of_the_street_or_of_the_unit(self):
        for words, number, rest in (
                ("rua 10 152 apto 302", 152, "rua 10 apto 302"), ("152", 152, ""), ("n 152", 152, ""),
                ("avenida t 63 1200 sala 5", 1200, "avenida t 63 sala 5"), ("rua 15 de novembro 200", 200,
                                                                            "rua 15 de novembro"),
                ("rua 10 no 152 qd 5 lt 3", 152, "rua 10 qd 5 lt 3"), ("rua goias 0152", 152, "rua goias")):
            found = search._address_number(words.split())
            self.assertEqual((number, rest), (found.number, " ".join(found.others)), words)
        for words in ("", "rua 10", "quadra 5 lote 3", "br 153 km 500", "rua 0", "rua x 100000", "centro"):
            self.assertIsNone(search._address_number(words.split()), words)


def _street(name, point, numbers=()):
    item = Item("street", "highway=residential", name, GYN, *point, district="Setor Oeste", district_id=1)
    item.numbers.extend(numbers)
    return item


def _items():
    ladder = [(0, 0, 2, *HOME), (0, 0, 102, *east(*HOME, 200)), (1, 0, 1, *HOME), (1, 0, 101, *east(*HOME, 200))]
    return [Item("place", "municipality", "Goiânia", GYN, -16.68, -49.26),
            Item("place", "municipality", "Anápolis", ANA, *FAR),
            _street("Rua 10", HOME, ladder), _street("Rua 11", north(*HOME, 100)), _street("Rua 12", north(*HOME, 200)),
            Item("poi", "amenity=pharmacy", "Farmácia Popular", GYN, *north(*HOME, 150), district="Setor Oeste",
                 district_id=1),
            Item("poi", "amenity=pharmacy", "Farmácia Longe", GYN, *north(*HOME, 9000)),
            Item("street", "highway=residential", "Rua 5", ANA, *north(*FAR, 2500),
                 numbers=type(_street("", HOME).numbers)([(0, 0, 100, *north(*FAR, 2500)),
                                                         (0, 0, 200, *north(*FAR, 2700))])),
            Item("street", "highway=residential", "Rua 5", GYN, *north(*HOME, 9000))]


def _codes():
    out = [PostalCode(74120000 + 10 * k, STREET, GYN, *north(*HOME, 100 * (k - 2)), 80.0, f"RUA {8 + k}", "SETOR OESTE")
           for k in range(1, 7)]   # 74120010 é a Rua 9, que o mapa não tem; ...020 a Rua 10; ...040 a 12
    out += [PostalCode(74125000, AREA, GYN, *north(*HOME, 5000), 900.0, None, "PARQUE SAO JOSE"),
            PostalCode(75000000, CITY, ANA, *FAR, 6000.0, None, None)]
    return sorted(out, key=lambda c: c.cep)


def write_databases(folder):
    """Os bancos de GO e da base com os CEPs de _codes(); devolve os caminhos."""
    items, (lat, lng) = _items(), HOME
    around = box(lng - .01, lat - .01, lng + .01, lat + .01)
    districts = [District("Setor Oeste", GYN, "suburb", lat, lng, around, 1)]
    go, base = folder / "sabia-GO.sqlite", folder / "sabia-base.sqlite"
    database.write_state(go, "GO", items, districts, [], MUNICIPALITIES, META,
                         postal_table.rows(_codes(), items, districts))
    database.write_base(base, MUNICIPALITIES, {"GO": items}, META, postal_table.areas([go]))
    return go, base


class Search(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.go, cls.base = map(sqlite3.connect, write_databases(Path(cls._tmp.name)))

    @classmethod
    def tearDownClass(cls):
        cls.go.close()
        cls.base.close()
        cls._tmp.cleanup()

    def one(self, query, **more):
        (found,) = search.search(self.go, query, **more)
        return found

    def labels(self, query, db=None):
        return [r.label for r in search.search(db or self.go, query)]

    def meters(self, found, point):
        return search.geo.dist_m(found.lat, found.lng, *point)

    def test_a_street(self):
        found = self.one("74120-020")
        self.assertEqual(("postal_code", "postal_code=street", 74120020, 80, "Rua 10, Setor Oeste, Goiânia"),
                         (found.cls, found.kind, found.postal_code, found.radius_m, found.label))
        self.assertLess(self.meters(found, HOME), 2)
        self.assertEqual("Rua 10", self.go.execute("SELECT name FROM item WHERE id = ?", (found.id,)).fetchone()[0])

    def test_a_street_the_map_does_not_have(self):
        found = self.one("74120010")
        self.assertEqual((0, "Rua 9, Setor Oeste, Goiânia"), (found.id, found.label))

    def test_several_streets_of_the_same_place(self):
        found = self.one("74125-000")
        self.assertEqual(("postal_code=area", "Parque Sao Jose, Goiânia", 900),
                         (found.kind, found.label, found.radius_m))

    def test_the_general_code_of_a_city_is_the_city(self):
        found = self.one("75000-000")
        self.assertEqual(("postal_code=city", "Anápolis", 6000), (found.kind, found.label, found.radius_m))
        self.assertLess(self.meters(found, FAR), 2)

    def test_a_code_that_is_not_in_the_list_is_near_its_neighbors(self):
        found = self.one("74120-035")
        self.assertEqual(("postal_code=nearby", 74120035, "Setor Oeste, Goiânia", postal_search.NEARBY_MIN_M),
                         (found.kind, found.postal_code, found.label, found.radius_m))
        self.assertLess(self.meters(found, HOME), 300)

    def test_the_neighbors_of_different_places_have_no_district(self):
        with closing(sqlite3.connect(":memory:")) as db:
            self.go.backup(db)
            db.execute("UPDATE postal_code SET district = NULL, place = 'Vila ' || cep WHERE cep > 74120010")
            self.assertEqual("Goiânia", search.search(db, "74120-035")[0].label)

    def test_a_single_neighbor_does_not_say_how_far_it_may_be(self):
        found = self.one("74125-010")
        self.assertEqual(("postal_code=nearby", "Parque Sao Jose, Goiânia", postal_search.NEARBY_ALONE_M),
                         (found.kind, found.label, found.radius_m))

    def test_a_prefix_that_only_has_the_general_code(self):
        found = self.one("75000-123")
        self.assertEqual(("postal_code=nearby", "Anápolis", 6000), (found.kind, found.label, found.radius_m))

    def test_a_code_of_another_state(self):
        self.assertEqual([], search.search(self.go, "01310-100"))
        self.assertEqual([], search.search(self.go, "rua 10 01310-100"))   # nem o resto do texto: o CEP diz onde é

    def test_the_base_only_knows_the_municipality(self):
        (found,) = search.search(self.base, "Rua 10, 152, 74120-020")
        self.assertEqual(("postal_code=municipality", "Goiânia", None), (found.kind, found.label, found.radius_m))
        self.assertEqual([], search.search(self.base, "01310-100"))

    def test_a_database_from_before_the_codes(self):
        with closing(sqlite3.connect(":memory:")) as db:
            self.go.backup(db)
            db.execute("DROP TABLE postal_code")
            self.assertEqual([], search.search(db, "74120-020"))

    def test_the_house_number_goes_to_the_ladder_of_the_street(self):
        for text in ("74120-020, 52", "52, 74120-020", "Rua 10, 52, apto 302, Setor Oeste, Goiânia - GO, 74120-020",
                     "R. Dez nº 52 - St. Oeste 74120-020"):
            found = search.search(self.go, text)[0]
            self.assertEqual((52, None, "Rua 10, 52, Setor Oeste, Goiânia"),
                             (found.house_number, found.radius_m, found.label), text)
            self.assertLess(self.meters(found, east(*HOME, 100)), 2)

    def test_a_number_the_street_does_not_have(self):
        found = self.one("74120-020, 9999")
        self.assertEqual((None, 80), (found.house_number, found.radius_m))
        self.assertLess(self.meters(found, HOME), 2)

    def test_the_address_of_the_code_is_only_the_code(self):
        self.assertEqual(["Rua 10, Setor Oeste, Goiânia"], self.labels("Rua 10, Setor Oeste, Goiânia - GO, 74120-020"))
        self.assertEqual(["Rua 10, Setor Oeste, Goiânia"], self.labels("r. dez, 74120-020"))

    def test_another_search_around_the_code(self):
        self.assertEqual(["Rua 10, Setor Oeste, Goiânia", "Farmácia Popular, Setor Oeste, Goiânia"],
                         self.labels("farmácia 74120-020"))
        self.assertEqual(["Rua 10, Setor Oeste, Goiânia", "Rua 12, Setor Oeste, Goiânia"],
                         self.labels("Rua 12, 74120-020"))

    def test_the_street_in_a_city_with_a_general_code_comes_first(self):
        self.assertEqual(["Rua 5, Anápolis", "Anápolis"], self.labels("Rua 5, 75000-000"))
        # com o número, e com o bairro que o pacote não conhece
        self.assertEqual(["Rua 5, 150, Anápolis", "Anápolis"],
                         self.labels("Rua 5, 150 - Vila Nova, Anápolis - GO, 75000-000"))
        self.assertEqual(["Rua 5, 150, Anápolis", "Anápolis"], self.labels("Rua 5, 0150 - Vila Nova, 75000-000"))
        self.assertEqual(["Anápolis"], self.labels("Rua Que Não Existe, 75000-000"))

    def test_the_distance_is_to_who_asks(self):
        here = north(*HOME, 3000)
        street, pharmacy = search.search(self.go, "farmacia 74120-020", near=here)
        self.assertAlmostEqual(3000, street.distance_m, delta=5)
        self.assertAlmostEqual(2850, pharmacy.distance_m, delta=5)
        self.assertIsNone(self.one("74120-020").distance_m)

    def test_the_limit_never_hides_the_code(self):
        self.assertEqual(["Anápolis"], [r.label for r in search.search(self.go, "Rua 5, 75000-000", limit=1)])


class Conformance(unittest.TestCase):
    """As buscas com CEP no conjunto de conformidade: em seções próprias, que um verificador antigo não lê."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        go, base = write_databases(Path(cls._tmp.name))
        cls.dbs = {"base": base, "GO": go}
        cls.doc = conformance.build(cls.dbs, [{"uf": "GO", "query": "74120-020", "name": "Rua 10"},
                                              {"uf": "GO", "query": "rua 12 goiania", "name": "Rua 12"}])

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_the_cases(self):
        self.assertTrue(all(postal_search.parse(c["query"]) is None for c in self.doc["search"]))
        cases = {c["id"]: c for c in self.doc["postal_code"]}
        first = {i: c["expected"][0] if c["expected"] else None for i, c in cases.items()}
        self.assertEqual({"base-05": "postal_code=municipality", "trava-GO-001": "postal_code=street",
                          "GO-cep_rua": "postal_code=street", "GO-cep_numero": "postal_code=street",
                          "GO-cep_endereco": "postal_code=street", "GO-cep_e_busca": "postal_code=street",
                          "GO-cep_so_nome": "postal_code=street", "GO-cep_area": "postal_code=area",
                          "GO-cep_cidade": "postal_code=city", "GO-cep_fora_da_lista": "postal_code=nearby",
                          "GO-cep_cidade_e_rua": "highway=residential"}, {i: r["kind"] for i, r in first.items()})
        self.assertEqual("Rua 10, 101 - Setor Oeste, Goiânia - GO, 74120-020, Brasil",
                         cases["GO-cep_endereco"]["query"])
        self.assertEqual((101, 74120020, None),
                         tuple(first["GO-cep_endereco"][k] for k in ("house_number", "postal_code", "radius_m")))

    def test_a_main_street_without_a_code_leaves_the_place_to_the_next_one(self):
        with closing(sqlite3.connect(self.dbs["GO"])) as disk, closing(sqlite3.connect(":memory:")) as db:
            disk.backup(db)
            # a Rua 11 passa a ser a mais importante e ganha números; com o CEP dela fora da lista, vale a Rua 10
            db.execute("UPDATE item SET rank = (SELECT max(rank) + 1 FROM item) WHERE name = 'Rua 11'")
            db.execute("INSERT INTO house_number(street, rungs) SELECT (SELECT id FROM item WHERE name = 'Rua 11'), "
                       "rungs FROM house_number LIMIT 1")
            self.assertEqual("Rua 11", conformance._postal_house(db, GYN)[1].name)
            db.execute("DELETE FROM postal_code WHERE cep = 74120030")
            self.assertEqual((74120020, "Rua 10"), (lambda h: (h[0], h[1].name))(conformance._postal_house(db, GYN)))
            db.execute("DELETE FROM postal_code WHERE cep = 74120020")
            self.assertIsNone(conformance._postal_house(db, GYN))
            self.assertFalse({"cep_rua", "cep_numero"} & {c["type"] for c in conformance.postal_cases(db, "GO")})

    def test_the_reference_passes_and_a_port_without_postal_codes_fails_only_there(self):
        self.assertEqual([], conformance.self_check(self.doc, self.dbs))

        class Port(conformance.Reference):
            def search(self, db, query, near, limit):
                return [] if postal_search.parse(query) else super().search(db, query, near, limit)

        port = Port(self.doc, self.dbs)
        try:
            report = conformance.check(self.doc, port, ["base", "GO"])
        finally:
            port.close()
        self.assertEqual((0, 0), (report["search"]["failed"], report["postal_code_query"]["failed"]))
        self.assertEqual(len(self.doc["postal_code"]), report["postal_code"]["failed"])


if __name__ == "__main__":
    unittest.main()
