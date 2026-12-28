"""O CEP na etapa build do generate.py: os do CNEFE e os do mapa nos bancos do estado e da base."""
import io
import sqlite3
import sys
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import search  # noqa: E402
from tests.osm_builder import OsmBuilder, east, north  # noqa: E402
from tests.test_build_stage import StageFixture  # noqa: E402
from tests.test_postal_codes import ANAPOLIS, along, write_cnefe  # noqa: E402

START = (-16.68, -49.26)


class PostalCodeStage(StageFixture):
    def setUp(self):
        super().setUp()
        osm = OsmBuilder()
        osm.street(START, 400, "Rua 10")
        osm.street(north(*START, 700), 400, "Rua Nova", postal_code="74120-095")   # CEP que o Censo não tem
        osm.street((-15.79, -47.88), 400, "Eixo Rodoviário", highway="trunk")
        osm.write(self.pbf)
        streets = [x for k in range(6) for x in along(74120020 + 10 * k, f"RUA {10 + k}", north(*START, 100 * k), 20)]
        write_cnefe(self.raw / "cnefe_52_GO.zip",
                    streets + along(75000000, "RUA 1", (-16.33, -48.95), 9, municipality=ANAPOLIS, place="CENTRO"))

    def build_go(self, states=("GO",)):
        out = io.StringIO()
        with redirect_stdout(out):
            packages = self.script.build_stage(list(states), self.osm, today="2026-09-30")
        return packages, out.getvalue()

    def test_the_codes_of_the_census_and_of_the_map(self):
        packages, log = self.build_go()
        counts = packages["states"]["GO"]["counts"]
        self.assertEqual((8, 1), (counts["postal_code"], counts["house_number"]))
        self.assertIn("GO: 8 CEPs: 0 no pedaço dos vizinhos, 0 no ponto do OpenStreetMap, 1 só dele, 0 em dúvida, "
                      "0 descartados", log)
        with closing(sqlite3.connect(self.build / "sabia-GO.sqlite")) as db:
            got = db.execute("SELECT p.cep, p.kind, p.municipality, coalesce(i.name, p.name), p.street IS NULL "
                             "FROM postal_code p LEFT JOIN item i ON i.id = p.street ORDER BY cep").fetchall()
            census = db.execute("SELECT d.name, d.kind, d.polygon, p.district = d.id, p.place FROM item i "
                                "JOIN district d ON d.id = i.district JOIN postal_code p ON p.street = i.id "
                                "WHERE i.name = 'Rua 10'").fetchall()
        self.assertEqual((74120020, 0, 5208707, "Rua 10", 0), got[0], "the street of the package")
        self.assertEqual((74120030, 0, 5208707, "Rua 11", 1), got[1], "a street the map does not have")
        self.assertIn((74120095, 0, 5208707, "Rua Nova", 0), got)
        self.assertEqual((75000000, 2, 5201108, None, 1), got[-1], "the code of the whole city")
        self.assertEqual([("Setor Oeste", "neighbourhood", None, 1, None)], census, "the district the census gives")
        self.assertIn("GO: bairro de 0 registros pela área,", log)
        with closing(sqlite3.connect(self.build / "sabia-base.sqlite")) as db:
            self.assertEqual([(74120, 5208707), (75000, 5201108)],
                             db.execute("SELECT prefix, municipality FROM postal_area").fetchall())
        self.assertEqual(2, packages["base"]["counts"]["postal_area"])
        self.assertEqual([], [p.name for p in self.build.iterdir()
                              if p.name.startswith(("cep-", "bairros-", "tmp"))])

    def test_an_address_is_found_by_the_district_of_the_census(self):
        osm = OsmBuilder()
        osm.multipolygon([north(*east(*START, x), y) for x, y in ((-500, -50), (900, -50), (900, 50), (-500, 50))],
                         place="suburb", name="Vila do Mapa")
        osm.street(START, 400, "Rua 10")
        osm.write(self.pbf)
        self.build_go()
        with closing(sqlite3.connect(self.build / "sabia-GO.sqlite")) as db:
            for query in ("rua 10 vila do mapa", "rua 10, 5, setor oeste, goiania"):
                self.assertEqual("Vila do Mapa", search.search(db, query)[0].district, query)

    def test_a_code_belongs_to_one_state(self):
        """Tuparendi (RS) e Mazagão (AP): a cidade do outro estado tem mais endereços com o CEP, e nem assim fica com
        ele, no pacote ou na base."""
        ours, theirs = (-16.68, -49.26), (-15.79, -47.88)
        write_cnefe(self.raw / "cnefe_52_GO.zip",
                    along(74120020, "RUA 10", ours, 20) + along(71693703, "RUA 3", ours, 9))
        write_cnefe(self.raw / "cnefe_53_DF.zip", along(71693703, "RUA 3", theirs, 2, municipality=5300108),
                    name="53_DF.csv")
        _, log = self.build_go(("DF", "GO"))
        self.assertIn("GO: 2 CEPs: 0 no pedaço dos vizinhos, 0 no ponto do OpenStreetMap, 1 só dele, 0 em dúvida, "
                      "0 descartados, 1 da faixa de outro estado", log)
        got = {}
        for name, query in (("DF", "SELECT cep FROM postal_code"), ("GO", "SELECT cep FROM postal_code"),
                            ("base", "SELECT prefix, municipality FROM postal_area")):
            with closing(sqlite3.connect(self.build / f"sabia-{name}.sqlite")) as db:
                got[name] = db.execute(query).fetchall()
        self.assertEqual({"DF": [(71693703,)], "GO": [(74120020,), (74120095,)],
                          "base": [(71693, 5300108), (74120, 5208707)]}, got)

    def test_the_same_database_every_time(self):
        self.build_go()
        first = (self.build / "sabia-GO.sqlite").read_bytes()
        self.build_go()
        self.assertEqual(first, (self.build / "sabia-GO.sqlite").read_bytes())

    def test_a_state_without_the_cnefe_has_no_codes(self):
        packages, _ = self.build_go(["DF"])
        self.assertEqual(0, packages["states"]["DF"]["counts"]["postal_code"])


if __name__ == "__main__":
    unittest.main()
