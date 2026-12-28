"""Bairros (G4): áreas de bairro das relações e das vias fechadas, e o bairro de cada registro pelo polígono, pelos
endereços do Censo em volta, pelo ponto de bairro mais próximo (até 500 m, no mesmo município) ou pelo distrito."""
import sys
import tempfile
import unittest
from pathlib import Path

from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import districts, geo, osm_reader, records  # noqa: E402
from sabia.sources import Municipality  # noqa: E402
from tests.osm_builder import ANAPOLIS, GOIANIA, MUNICIPALITIES, OsmBuilder, east, north  # noqa: E402
from tests.test_census_districts import votes  # noqa: E402
from tests.test_postal_codes import along  # noqa: E402

LAT, LNG = -16.68, -49.26  # dentro de Goiânia


def square(lat, lng, size_deg):
    return [(lat, lng), (lat, lng + size_deg), (lat + size_deg, lng + size_deg), (lat + size_deg, lng)]


def closed_way(osm, ring, **tags):
    refs = [osm.node(*p) for p in ring]
    return osm.way(refs + [refs[0]], **tags)


def run(osm, states=("GO",), municipalities=MUNICIPALITIES, census=()):
    """`census`: linhas do CNEFE de Goiás (test_postal_codes.along)."""
    with tempfile.TemporaryDirectory() as tmp:
        data = osm_reader.read(osm.write(Path(tmp) / "x.osm.pbf"))
    items = records.build(data, municipalities, list(states))
    found = districts.build(data, municipalities, list(states))
    districts.assign(items, found, lambda uf: votes(list(census)) if census and uf == "GO" else None)
    return items, found


def district_of(items, name, cls="street"):
    (item,) = [i for i in items["GO"] if i.name == name and i.cls == cls]
    return item.district


class PolygonTest(unittest.TestCase):
    def test_street_inside_a_suburb_relation(self):
        osm = OsmBuilder()
        osm.multipolygon(square(LAT, LNG, 0.01), place="suburb", name="Setor Oeste")
        osm.street((LAT + 0.005, LNG + 0.001), 300, "Rua 10")
        items, found = run(osm)
        self.assertEqual("Setor Oeste", district_of(items, "Rua 10"))
        (d,) = found["GO"]
        self.assertEqual(("Setor Oeste", GOIANIA.code, "suburb"), (d.name, d.municipality, d.kind))
        self.assertIsNotNone(d.polygon)

    def test_street_inside_a_closed_way_neighbourhood(self):
        osm = OsmBuilder()
        closed_way(osm, square(LAT, LNG, 0.01), place="neighbourhood", name="Jardim América")
        osm.street((LAT + 0.005, LNG + 0.001), 300, "Rua C-1")
        items, _ = run(osm)
        self.assertEqual("Jardim América", district_of(items, "Rua C-1"))

    def test_admin_level_10_boundary_is_a_district(self):
        osm = OsmBuilder()
        osm.multipolygon(square(LAT, LNG, 0.01), boundary="administrative", admin_level="10", name="Centro")
        osm.multipolygon(square(LAT + 0.02, LNG, 0.01), boundary="administrative", admin_level="8", name="Distrito")
        osm.street((LAT + 0.005, LNG + 0.001), 300, "Rua 3")
        items, found = run(osm)
        self.assertEqual("Centro", district_of(items, "Rua 3"))
        self.assertEqual(["Centro"], [d.name for d in found["GO"]])

    def test_suburb_wins_over_a_neighbourhood_inside_it(self):
        osm = OsmBuilder()
        osm.multipolygon(square(LAT, LNG, 0.02), place="suburb", name="Setor Bueno")
        closed_way(osm, square(LAT + 0.005, LNG + 0.005, 0.005), place="neighbourhood", name="Condomínio Azul")
        osm.street((LAT + 0.007, LNG + 0.006), 200, "Rua T-30")
        items, _ = run(osm)
        self.assertEqual("Setor Bueno", district_of(items, "Rua T-30"))

    def test_smallest_wins_between_overlapping_suburbs(self):
        osm = OsmBuilder()
        osm.multipolygon(square(LAT, LNG, 0.03), place="suburb", name="Grande")
        osm.multipolygon(square(LAT + 0.01, LNG + 0.01, 0.01), place="suburb", name="Pequeno")
        osm.street((LAT + 0.015, LNG + 0.011), 200, "Rua 5")
        items, _ = run(osm)
        self.assertEqual("Pequeno", district_of(items, "Rua 5"))

    def test_seat_district_with_the_name_of_the_municipality_says_nothing(self):
        """O distrito-sede tem o nome do município e cobre a cidade toda: ele não toma a rua do ponto de bairro."""
        osm = OsmBuilder()
        osm.multipolygon(square(LAT - 0.05, LNG - 0.05, 0.1), boundary="administrative", admin_level="9",
                         place="district", name="Goiânia")
        osm.multipolygon(square(LAT, LNG, 0.01), boundary="administrative", admin_level="10", name="Centro")
        osm.node(*north(LAT, LNG, 2000), place="suburb", name="Setor Oeste")
        osm.street((LAT + 0.005, LNG + 0.001), 300, "Rua 3")
        osm.street(north(LAT, LNG, 2300), 300, "Rua 10")
        osm.street(north(LAT, LNG, -4000), 300, "Rua Afastada")
        items, found = run(osm)
        self.assertEqual("Centro", district_of(items, "Rua 3"))
        self.assertEqual("Setor Oeste", district_of(items, "Rua 10"))
        self.assertIsNone(district_of(items, "Rua Afastada"))
        self.assertEqual(["Centro", "Setor Oeste"], [d.name for d in found["GO"]])

    def test_seat_district_called_sede_says_nothing_either(self):
        for name in ("Sede", "Distrito Sede", "Sede Municipal"):
            with self.subTest(name):
                osm = OsmBuilder()
                osm.multipolygon(square(LAT, LNG, 0.03), boundary="administrative", admin_level="9", name=name)
                osm.node(LAT + 0.017, LNG + 0.001, place="suburb", name="Vila Nova")
                osm.street((LAT + 0.015, LNG + 0.001), 200, "Rua 5")
                items, found = run(osm)
                self.assertEqual("Vila Nova", district_of(items, "Rua 5"))
                self.assertEqual(["Vila Nova"], [d.name for d in found["GO"]])

    def test_poi_gets_a_district_too_and_the_suburb_place_does_not(self):
        osm = OsmBuilder()
        osm.multipolygon(square(LAT, LNG, 0.01), place="suburb", name="Setor Marista")
        osm.node(LAT + 0.004, LNG + 0.004, amenity="pharmacy", name="Drogaria X")
        items, _ = run(osm)
        self.assertEqual("Setor Marista", district_of(items, "Drogaria X", cls="poi"))
        self.assertIsNone(district_of(items, "Setor Marista", cls="place"))


class FallbackPointTest(unittest.TestCase):
    def test_nearest_district_point_within_500m(self):
        osm = OsmBuilder()
        osm.node(LAT, LNG, place="suburb", name="Vila Nova")
        osm.node(*north(LAT, LNG, -100), place="suburb", name="Longe")
        osm.street(north(LAT, LNG, 400), 200, "Rua 200")
        items, found = run(osm)
        self.assertEqual("Vila Nova", district_of(items, "Rua 200"))
        self.assertEqual({"Vila Nova", "Longe"}, {d.name for d in found["GO"]})
        self.assertTrue(all(d.polygon is None for d in found["GO"]))

    def test_beyond_500m_there_is_no_district(self):
        """O ponto de bairro a mais de 1 km é o certo em uma de cada vinte ruas: melhor nenhum que o errado."""
        osm = OsmBuilder()
        osm.node(LAT, LNG, place="suburb", name="Vila Nova")
        osm.street(east(LAT, LNG, 550), 200, "Rua Afastada")
        items, _ = run(osm)
        self.assertIsNone(district_of(items, "Rua Afastada"))

    def test_point_of_another_municipality_is_not_used(self):
        """Dois municípios vizinhos: o ponto de bairro a 400 m, do outro lado da divisa, não vale."""
        left = Municipality("5200001", "Esquerda", "GO", box(-50.0, -17.0, -49.9, -16.9))
        right = Municipality("5200002", "Direita", "GO", box(-49.9, -17.0, -49.8, -16.9))
        osm = OsmBuilder()
        osm.node(-16.95, -49.899, place="suburb", name="Bairro da Direita")
        osm.street((-16.95, -49.9025), 100, "Rua da Divisa")
        items, _ = run(osm, municipalities=[left, right])
        self.assertIsNone(district_of(items, "Rua da Divisa"))

    def test_polygon_and_point_of_same_name_are_one_district(self):
        osm = OsmBuilder()
        osm.multipolygon(square(LAT, LNG, 0.01), place="suburb", name="Setor Sul")
        osm.node(LAT + 0.005, LNG + 0.005, place="suburb", name="Setor Sul")
        _, found = run(osm)
        (d,) = found["GO"]
        self.assertIsNotNone(d.polygon)

    def test_districts_of_each_state(self):
        osm = OsmBuilder()
        osm.node(-16.33, -48.95, place="suburb", name="Jundiaí")
        osm.node(-15.79, -47.88, place="suburb", name="Asa Sul")
        _, found = run(osm, states=("GO", "DF"))
        self.assertEqual(["Jundiaí"], [d.name for d in found["GO"]])
        self.assertEqual(ANAPOLIS.code, found["GO"][0].municipality)
        self.assertEqual(["Asa Sul"], [d.name for d in found["DF"]])


class CensusTest(unittest.TestCase):
    """O bairro que os endereços do Censo em volta dizem, onde o mapa não tem a área de um."""

    def test_it_comes_before_the_nearest_point_and_the_wide_district(self):
        osm = OsmBuilder()
        osm.multipolygon(square(LAT - 0.02, LNG - 0.02, 0.05), boundary="administrative", admin_level="9",
                         name="Vila Rica")
        osm.node(*north(LAT, LNG, 100), place="suburb", name="Vila Nova")
        osm.street((LAT, LNG), 100, "Rua 10")
        osm.node(LAT, LNG, amenity="pharmacy", name="Drogaria X")
        osm.street(north(LAT, LNG, 1000), 100, "Rua Sem Casas")
        items, found = run(osm, census=along(74120020, "RUA 10", (LAT, LNG), 5, place="JARDIM AMERICA"))
        self.assertEqual("Jardim America", district_of(items, "Rua 10"))
        self.assertEqual("Jardim America", district_of(items, "Drogaria X", cls="poi"))
        self.assertEqual("Vila Rica", district_of(items, "Rua Sem Casas"))
        self.assertEqual([("Jardim America", 1), ("Vila Nova", 2), ("Vila Rica", 3)],
                         [(d.name, d.id) for d in found["GO"]])
        (new,) = [d for d in found["GO"] if d.name == "Jardim America"]
        self.assertEqual((GOIANIA.code, "neighbourhood", None), (new.municipality, new.kind, new.polygon))
        self.assertLess(geo.dist_m(LAT, LNG, new.lat, new.lng), 200)
        (rua,) = [i for i in items["GO"] if i.name == "Rua 10"]
        self.assertEqual(new.id, rua.district_id)

    def test_the_area_of_the_map_comes_before_it(self):
        osm = OsmBuilder()
        osm.multipolygon(square(LAT - 0.005, LNG - 0.005, 0.01), place="suburb", name="Setor Oeste")
        osm.street((LAT, LNG), 100, "Rua 10")
        items, found = run(osm, census=along(74120020, "RUA 10", (LAT, LNG), 5, place="JARDIM AMERICA"))
        self.assertEqual("Setor Oeste", district_of(items, "Rua 10"))
        self.assertEqual(["Setor Oeste"], [d.name for d in found["GO"]], "o bairro que ninguém usa não entra")

    def test_the_name_is_the_one_the_map_writes(self):
        """O CNEFE escreve em caixa alta, sem acento e às vezes sem o tipo: vale o bairro do mapa, se ele fica por
        perto; o de outro canto da cidade é outro."""
        near, far = north(LAT, LNG, 2000), north(LAT, LNG, 9000)
        osm = OsmBuilder()
        osm.node(*near, place="suburb", name="Setor Santo André")
        osm.street((LAT, LNG), 100, "Rua 10")
        osm.street(far, 100, "Rua 20")
        census = (along(74120020, "RUA 10", (LAT, LNG), 5, place="SANTO ANDRE")
                  + along(74120030, "RUA 20", far, 5, place="VILA SANTO ANDRE"))
        items, found = run(osm, census=census)
        self.assertEqual("Setor Santo André", district_of(items, "Rua 10"))
        self.assertEqual("Vila Santo André", district_of(items, "Rua 20"), "o acento vem dos nomes do pacote")
        self.assertEqual(["Setor Santo André", "Vila Santo André"], [d.name for d in found["GO"]])

    def test_two_spellings_of_the_census_are_one_district(self):
        osm = OsmBuilder()
        other = east(LAT, LNG, 800)
        osm.street((LAT, LNG), 100, "Rua 10")
        osm.street(other, 100, "Rua 11")
        items, found = run(osm, census=along(74120020, "RUA 10", (LAT, LNG), 5, place="MARISTA")
                           + along(74120030, "RUA 11", other, 9, place="SETOR MARISTA"))
        self.assertEqual(["Setor Marista"], [d.name for d in found["GO"]])
        self.assertEqual({"Setor Marista"}, {district_of(items, "Rua 10"), district_of(items, "Rua 11")})

    def test_a_locality_that_is_not_a_district(self):
        for place in ("GOIANIA", "ZONA RURAL", "SEDE"):
            with self.subTest(place):
                osm = OsmBuilder()
                osm.street((LAT, LNG), 100, "Rua 10")
                items, found = run(osm, census=along(74120020, "RUA 10", (LAT, LNG), 9, place=place))
                self.assertIsNone(district_of(items, "Rua 10"))
                self.assertEqual([], found["GO"])

    def test_only_streets_and_points_of_interest(self):
        """A rodovia passa por muitos bairros, e o povoado já é o lugar."""
        osm = OsmBuilder()
        osm.street((LAT, LNG), 100, "", highway="trunk", ref="BR-153")
        osm.node(LAT, LNG, place="hamlet", name="Povoado Alto")
        items, _ = run(osm, census=along(74120020, "RUA 10", (LAT, LNG), 9, place="JARDIM AMERICA"))
        self.assertIsNone(district_of(items, "BR-153", cls="road"))
        self.assertIsNone(district_of(items, "Povoado Alto", cls="place"))

    def test_the_count_of_each_answer(self):
        osm = OsmBuilder()
        osm.multipolygon(square(LAT + 0.02, LNG, 0.01), place="suburb", name="Setor Oeste")
        osm.street((LAT + 0.025, LNG + 0.001), 100, "Rua 1")
        osm.street((LAT, LNG), 100, "Rua 2")
        osm.street((LAT - 0.1, LNG), 100, "Rua 3")
        with tempfile.TemporaryDirectory() as tmp:
            data = osm_reader.read(osm.write(Path(tmp) / "x.osm.pbf"))
        items = records.build(data, MUNICIPALITIES, ["GO"])
        counts = districts.assign(items, districts.build(data, MUNICIPALITIES, ["GO"]),
                                  lambda uf: votes(along(74120020, "RUA 2", (LAT, LNG), 5, place="VILA NOVA")))
        self.assertEqual({"GO": districts.Count(area=1, census=1, point=0, wide=0, without=1, added=1)}, counts)

    def test_the_record_is_found_by_both_names(self):
        """A área do mapa diz um bairro e os endereços, outro: o registro mostra o do mapa, e o do Censo, que é o que
        os Correios escrevem, vai para o índice."""
        osm = OsmBuilder()
        osm.multipolygon(square(LAT - 0.005, LNG - 0.005, 0.01), place="suburb", name="Setor Oeste")
        osm.street((LAT, LNG), 100, "Rua 10")
        for place, extra in (("VILA SÃO JOSÉ", "vila sao jose"), ("SETOR OESTE", ""), ("OESTE", "")):
            with self.subTest(place):
                items, _ = run(osm, census=along(74120020, "RUA 10", (LAT, LNG), 5, place=place))
                (rua,) = [i for i in items["GO"] if i.name == "Rua 10"]
                self.assertEqual(("Setor Oeste", extra), (rua.district, rua.census_district))


if __name__ == "__main__":
    unittest.main()
