"""As linhas de `postal_code` e de `postal_area` (postal_table.py): a rua do pacote, os nomes com acento, o bairro e o
município de cada CEP."""
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import database, postal_table  # noqa: E402
from sabia.districts import District  # noqa: E402
from sabia.postal_codes import AREA, CITY, STREET, PostalCode  # noqa: E402
from sabia.records import Item  # noqa: E402
from tests.osm_builder import ANAPOLIS, GOIANIA, MUNICIPALITIES, east, north  # noqa: E402

GYN = GOIANIA.code
LAT, LNG = -16.70, -49.25
META = {"build_id": "2026-09-29-aaaaaaaa", "osm_timestamp": "2026-09-29T00:59:51Z"}


def street(name, point=(LAT, LNG), municipality=GYN, extent=0.0):
    return Item("street", "highway=residential", name, municipality, *point, extent_m=extent)


def code(cep, kind=STREET, name=None, point=(LAT, LNG), municipality=GYN, place=None, radius=80.4):
    return PostalCode(cep, kind, municipality, *point, radius, name, place)


def district(name, lat, lng, size=0.01, did=7, municipality=GYN):
    return District(name, municipality, "suburb", lat + size / 2, lng + size / 2, box(lng, lat, lng + size, lat + size),
                    id=did)


ITEMS = [Item("place", "municipality", "Goiânia", GYN, -16.68, -49.26), street("Rua 10"),
         street("Avenida República do Líbano"), street("Rua São José"), street("Travessa São João")]


def table(codes, items=ITEMS, found=()):
    return list(postal_table.rows(codes, items, list(found)))


class Names(unittest.TestCase):
    def test_the_accents_come_from_the_names_of_the_package(self):
        accents = postal_table.Accents(i.name for i in ITEMS)
        self.assertEqual("Rua São José do Líbano", accents("RUA SAO JOSE DO LIBANO"))
        self.assertEqual("Rua Xpto 3", accents("RUA XPTO 3"), "a word the package does not have")
        self.assertEqual("Rua Goiânia", accents("Rua Goiânia"), "already accented")

    def test_the_most_common_spelling_wins(self):
        accents = postal_table.Accents(["Rua Jose", "Rua José", "Avenida José"])
        self.assertEqual("José", accents("JOSE"))

    def test_the_street_to_show(self):
        accents = postal_table.Accents([])
        self.assertEqual("SBN Quadra 1", postal_table.display_street("EDF SBN QUADRA 1", accents))
        self.assertEqual("Edf", postal_table.display_street("EDF", accents))


class Rows(unittest.TestCase):
    def test_a_street_of_the_package(self):
        (row,) = table([code(74120020, name="RUA DEZ", place="SETOR OESTE")])
        self.assertEqual((74120020, STREET, int(GYN), None, 1, None, "Setor Oeste", 80),
                         (row.cep, row.kind, row.municipality, row.district, row.item, row.name, row.place, row.radius))

    def test_the_nearest_street_with_the_same_name(self):
        items = [*ITEMS, street("Rua 10", north(LAT, LNG, 1500))]
        near, far, other = table([code(74120020, name="RUA 10", point=north(LAT, LNG, 1400)),
                                  code(74120030, name="RUA 10", point=north(LAT, LNG, 4000)),
                                  code(75120020, name="RUA 10", municipality=ANAPOLIS.code)], items)
        self.assertEqual(5, near.item)
        self.assertEqual((None, "Rua 10"), (far.item, far.name), "too far from both")
        self.assertEqual((None, "Rua 10"), (other.item, other.name), "another municipality")

    def test_a_long_street_is_near_along_all_its_length(self):
        items = [ITEMS[0], street("Avenida Goiás", extent=8000)]
        near, far = table([code(74000010, name="AVENIDA GOIAS", point=north(LAT, LNG, 5500)),
                           code(74000020, name="AVENIDA GOIAS", point=north(LAT, LNG, 6500))], items)
        self.assertEqual((1, None), (near.item, far.item))

    def test_the_district_that_contains_the_point_replaces_the_place_of_the_source(self):
        found = [district("Setor Oeste", LAT - 0.005, LNG - 0.005)]
        inside, outside = table([code(74120020, name="RUA 10", place="VILA NOVA"),
                                 code(74120030, name="RUA 10", point=east(LAT, LNG, 9000), place="VILA NOVA")],
                                found=found)
        self.assertEqual((7, None), (inside.district, inside.place))
        self.assertEqual((None, "Vila Nova"), (outside.district, outside.place))

    def test_an_area_is_named_by_its_place(self):
        (row,) = table([code(72901562, AREA, place="PARQUE SAO JOSE")],
                       found=[district("Setor Oeste", LAT - 0.005, LNG - 0.005)])
        self.assertEqual((AREA, "Parque São José", None, 7, None),
                         (row.kind, row.name, row.place, row.district, row.item))

    def test_the_code_of_a_city_is_the_city(self):
        (row,) = table([code(72930000, CITY, point=north(LAT, LNG, 9000), radius=7000.0)],
                       found=[district("Setor Oeste", LAT - 0.005, LNG - 0.005)])
        self.assertEqual((CITY, None, None, None, None, -16.68, -49.26, 7000),
                         (row.kind, row.item, row.name, row.place, row.district, row.lat, row.lng, row.radius))
        (row,) = table([code(75000000, CITY, municipality=ANAPOLIS.code)])   # sem a sede no pacote: o ponto do CNEFE
        self.assertEqual((LAT, LNG), (row.lat, row.lng))


class Databases(unittest.TestCase):
    def test_the_state_and_the_national_base(self):
        codes = [code(74120020, name="RUA DEZ", place="SETOR OESTE"), code(74120030, name="RUA NOVA"),
                 code(74130000, AREA), code(75000000, CITY, municipality=ANAPOLIS.code),
                 code(74130010, name="RUA 10", municipality=ANAPOLIS.code)]
        with tempfile.TemporaryDirectory() as tmp:
            go, base = Path(tmp) / "sabia-GO.sqlite", Path(tmp) / "sabia-base.sqlite"
            counts = database.write_state(go, "GO", ITEMS, [], [], MUNICIPALITIES, META,
                                          postal_table.rows(codes, ITEMS, []))
            self.assertEqual(5, counts["postal_code"])
            areas = postal_table.areas([go])
            self.assertEqual([(74120, int(GYN)), (74130, int(ANAPOLIS.code)), (75000, int(ANAPOLIS.code))], areas)
            self.assertEqual(3, database.write_base(base, MUNICIPALITIES, {"GO": ITEMS}, META, areas)["postal_area"])
            with closing(sqlite3.connect(go)) as db:
                self.assertEqual(
                    [("Rua 10", "Setor Oeste", -1670000, -4925000, 80)],
                    db.execute("SELECT i.name, p.place, p.lat, p.lng, p.radius FROM postal_code p "
                               "JOIN item i ON i.id = p.street WHERE p.cep = 74120020").fetchall())
                self.assertEqual([("Rua Nova",)],
                                 db.execute("SELECT name FROM postal_code WHERE cep = 74120030").fetchall())
            with closing(sqlite3.connect(base)) as db:
                self.assertEqual(areas, db.execute("SELECT prefix, municipality FROM postal_area").fetchall())

    def test_the_most_common_municipality_of_a_prefix(self):
        codes = [code(74130000 + 10 * k, name="RUA 10", municipality=ANAPOLIS.code if k else GYN) for k in range(3)]
        with tempfile.TemporaryDirectory() as tmp:
            go = Path(tmp) / "sabia-GO.sqlite"
            database.write_state(go, "GO", ITEMS, [], [], MUNICIPALITIES, META, postal_table.rows(codes, ITEMS, []))
            self.assertEqual([(74130, int(ANAPOLIS.code))], postal_table.areas([go]))

    def test_a_database_without_postal_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            go = Path(tmp) / "sabia-GO.sqlite"
            self.assertEqual(0, database.write_state(go, "GO", ITEMS, [], [], MUNICIPALITIES, META)["postal_code"])
            self.assertEqual([], postal_table.areas([go]))


if __name__ == "__main__":
    unittest.main()
