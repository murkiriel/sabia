"""Os CEPs do OpenStreetMap (osm_postal.py): casas, lugares e ruas, a posição dos nós das vias e o município."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import osm_postal  # noqa: E402
from sabia.municipalities import MunicipalityIndex  # noqa: E402
from tests.osm_builder import MUNICIPALITIES, OsmBuilder, east  # noqa: E402

LAT, LNG = -16.70, -49.25


class OsmPostal(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.osm = OsmBuilder()

    def tearDown(self):
        self._tmp.cleanup()

    def read(self):
        return osm_postal.read(self.osm.write(Path(self._tmp.name) / "x.osm.pbf"))

    def test_the_ways_of_writing_a_postal_code(self):
        for text in ("74115-030", "74115030", "74.115-030", "74115 030"):
            self.assertEqual(74115030, osm_postal.digits(text))
        self.assertEqual(1310100, osm_postal.digits("01310-100"))
        for text in ("", "74115", "74115-0300", "CEP 74115-030", "7411503O", "74115-030;74115-040", "٧٤١١٥٠٣٠"):
            self.assertEqual(0, osm_postal.digits(text), text)

    def test_houses_places_buildings_and_streets(self):
        self.osm.node(LAT, LNG, **{"addr:postcode": "74115-030", "addr:street": "Avenida  Goiás",
                                   "addr:suburb": "Setor Central"})
        self.osm.node(LAT, LNG, **{"addr:postcode": "Goiânia"})                       # não é CEP
        self.osm.node(LAT, LNG, name="Sem CEP")
        corner = east(LAT, LNG, 1000)
        self.osm.way([corner, east(LAT, LNG, 1010), east(LAT, LNG, 1020), corner],
                     building="yes", name="Edifício", **{"addr:postcode": "74115030"})  # um canto basta
        self.osm.street(east(LAT, LNG, 2000), 1200, "Rua 10", postal_code="74120-020")  # 25 nós
        self.osm.street(east(LAT, LNG, 5000), 50, "Rua 11", postal_code="74120-030")    # 2 nós
        rows = self.read()
        self.assertEqual([74115030] * 2 + [74120020] * 13 + [74120030] * 2, rows.cep.tolist())
        self.assertEqual(["Avenida Goiás", "", "Rua 10", "Rua 11"], rows.streets)
        self.assertEqual([0, 1] + [2] * 13 + [3] * 2, rows.street.tolist())
        self.assertEqual("Setor Central", rows.places[rows.place[0]])
        self.assertAlmostEqual(LNG, rows.lng[0], places=6)
        self.assertAlmostEqual(corner[1], rows.lng[1], places=6)
        self.assertAlmostEqual(east(LAT, LNG, 2000)[1], rows.lng[2], places=6)
        self.assertAlmostEqual(east(LAT, LNG, 3200)[1], rows.lng[14], places=6)

    def test_a_way_without_its_nodes_is_left_out(self):
        """O extrato recortado traz vias sem os nós de fora."""
        kept = self.osm.node(LAT, LNG)
        self.osm.way([kept, 999], highway="residential", name="Rua 10", postal_code="74120-020")
        self.osm.way([998, 999], highway="residential", name="Rua 11", postal_code="74120-030")
        self.assertEqual([74120020], self.read().cep.tolist())

    def test_the_municipality_is_the_one_that_contains_the_point(self):
        index = MunicipalityIndex(MUNICIPALITIES)
        self.osm.street((LAT, LNG), 400, "Rua 10", postal_code="74120-020")
        self.osm.street((-15.79, -47.88), 400, "Eixo", postal_code="70040-010")
        self.osm.node(-23.5, -46.6, **{"addr:postcode": "01310-100"})   # fora dos municípios pedidos
        got = osm_postal.pieces(self.read(), index)
        self.assertEqual([(70040010, 5300108), (74120020, 5208707)],
                         list(zip(got.cep.tolist(), got.municipality.tolist())))
        self.assertEqual("Rua 10", got.streets[got.street[1]])
        self.assertAlmostEqual(200, float(got.radius[1]), delta=30)

    def test_an_extract_without_postal_codes(self):
        self.osm.street((LAT, LNG), 400, "Rua 10")
        rows = self.read()
        self.assertEqual(0, len(rows.cep))
        self.assertEqual(0, len(osm_postal.pieces(rows, MunicipalityIndex(MUNICIPALITIES)).cep))


if __name__ == "__main__":
    unittest.main()
