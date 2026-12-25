"""Os quilômetros das rodovias estaduais (sabia/state_roads.py): em São Paulo o km vai para onde as placas estão; em
Goiás só entra o que os endereços do Censo provam; e a leitura de cada arquivo."""
import csv
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import geo, snv, state_roads  # noqa: E402
from sabia.state_roads import Address, Sign, Stretch  # noqa: E402
from tests.osm_builder import east, north  # noqa: E402

START = (-22.0, -47.5)
PLATE, COMMON = 1.0, 0.0


def spot(meters, away=0.0):
    """O ponto a `meters` do começo da estrada de teste, reta para o leste, e a `away` metros dela."""
    return north(*east(*START, meters), away)


def stretch(start, end, road="SP-330", at=0.0, meters=None):
    """O trecho do km `start` ao `end`, que começa `at` metros depois do começo da estrada."""
    length = (end - start) * 1000.0 if meters is None else meters
    return Stretch(road, start, end, [[spot(at), spot(at + length / 3), spot(at + length)]])


def names(points):
    return [p.name for p in points]


class RoadCase(unittest.TestCase):
    def assertAt(self, meters, point, delta=15.0):
        self.assertAlmostEqual(0, geo.dist_m(point.lat, point.lng, *spot(meters)), delta=delta, msg=point.name)


class LinesTest(RoadCase):
    def test_the_stretches_come_in_order_of_km_whatever_the_drawing(self):
        first, second = stretch(10, 14), stretch(14, 20, at=4000)
        first.parts = [part[::-1] for part in first.parts]  # desenhado do fim para o começo
        second.parts = [[spot(7000), spot(10000)], [spot(4000), spot(7000)]]  # em pedaços, fora de ordem
        line, = state_roads.lines([second, first], 150.0)["SP-330"]
        self.assertEqual((10, 20), (line.start, line.end))
        for km in (10, 13, 15, 20):
            self.assertAlmostEqual(0, geo.dist_m(*line.at(line.meters(km)), *spot((km - 10) * 1000)), delta=15)
            self.assertAlmostEqual(km, line.km((km - 10) * 1000.0), delta=0.02)

    def test_a_gap_in_the_road_or_in_the_count_starts_another_line(self):
        found = state_roads.lines([stretch(0, 5), stretch(5, 9, at=9000), stretch(12, 15, at=13000)], 150.0)["SP-330"]
        self.assertEqual([(0, 5), (5, 9), (12, 15)], [(line.start, line.end) for line in found])

    def test_the_whole_kms_of_the_network(self):
        self.assertEqual(11, state_roads.whole_kms([stretch(10, 14), stretch(14, 20, at=4000)]))
        self.assertEqual(4, state_roads.whole_kms([stretch(0.4, 4.6)]))

    def test_a_road_that_comes_back_passes_twice(self):
        there_and_back = Stretch("SP-330", 0, 20, [[spot(0), spot(10000), spot(10000, 60), spot(0, 60)]])
        line, = state_roads.lines([there_and_back], 150.0)["SP-330"]
        found = line.passes(spot(3000, 30))
        self.assertEqual([3000, 17060], [round(meters, -1) for _, meters in found])
        self.assertEqual([], line.passes(spot(3000, 300)))


class SignsTest(RoadCase):
    """São Paulo. A malha de teste vai do km 10 ao 40 e as placas estão 300 m adiante dela."""

    def markers(self, signs, roads=None):
        return state_roads.sign_markers(roads or [stretch(10, 40)], signs)

    def test_the_km_goes_where_its_sign_is_and_proportional_between_two(self):
        found = {p.name: p for p in self.markers([Sign("SP-330", 12, spot(2300, 20), PLATE),
                                                  Sign("SP-330", 14, spot(4700, -20), PLATE)])}
        self.assertEqual("highway=milestone", found["SP-330 km 12"].kind)
        self.assertAt(2300, found["SP-330 km 12"])
        self.assertAt(3500, found["SP-330 km 13"])  # 2.400 m de estrada entre o 12 e o 14
        self.assertAt(4700, found["SP-330 km 14"])
        self.assertAt(5700, found["SP-330 km 15"])  # depois da última, 1.000 m por km

    def test_no_sign_no_km(self):
        self.assertEqual([], self.markers([]))
        self.assertEqual([], self.markers([Sign("SP-333", 12, spot(2300), PLATE)]))    # de outra rodovia
        self.assertEqual([], self.markers([Sign("SP-330", 12, spot(2300, 400), PLATE)]))  # longe da pista

    def test_too_far_from_any_sign_there_is_no_km(self):
        roads = [stretch(0, 60)]
        found = names(self.markers([Sign("SP-330", 10, spot(10000), PLATE)], roads))
        self.assertEqual([f"SP-330 km {km}" for km in range(0, 31)], found)

    def test_a_sign_with_the_wrong_km_is_left_out(self):
        good = [Sign("SP-330", km, spot((km - 10) * 1000 + 300), PLATE) for km in range(11, 21)]
        found = {p.name: p for p in self.markers(good + [Sign("SP-330", 15, spot(9300), PLATE)])}
        self.assertAt(5300, found["SP-330 km 15"])

    def test_three_common_signs_that_agree_make_a_km_and_two_do_not(self):
        curve = [Sign("SP-330", 12.2, spot(2500), COMMON), Sign("SP-330", 11.7, spot(2010), COMMON)]
        self.assertEqual([], self.markers(curve))
        self.assertEqual([], self.markers(curve + [Sign("SP-330", 12.4, spot(6000), COMMON)]))  # a terceira discorda
        found = {p.name: p for p in self.markers(curve + [Sign("SP-330", 12.4, spot(2700), COMMON)])}
        self.assertAt(2300, found["SP-330 km 12"])

    def test_the_plate_of_the_km_beats_the_common_signs(self):
        signs = [Sign("SP-330", 12 + d / 10, spot(3000 + d * 100), COMMON) for d in range(-4, 5)]
        found = {p.name: p for p in self.markers(signs + [Sign("SP-330", 12, spot(2300), PLATE)])}
        self.assertAt(2300, found["SP-330 km 12"])


class CensusTest(RoadCase):
    """Goiás. A malha de teste vai do km 0 ao 100."""

    def markers(self, said, road="GO-222"):
        """`said`: (o km que o endereço diz, o km da malha onde ele está)."""
        addresses = [Address(road, dito, spot(km * 1000, 200)) for dito, km in said]
        return state_roads.census_markers([stretch(0, 100, road)], addresses)

    def test_the_addresses_confirm_the_kms_around_them(self):
        found = self.markers([(40, 40.1), (43, 43), (46, 45.8), (49, 49.2), (52, 52)])
        self.assertEqual([f"GO-222 km {km}" for km in range(29, 64)], names(found))
        self.assertAt(29000, found[0])

    def test_without_addresses_or_with_too_few_there_is_no_km(self):
        self.assertEqual([], self.markers([]))
        self.assertEqual([], self.markers([(40, 40), (43, 43), (46, 46)]))  # concordam, mas não há como provar
        same_gate = [(40, 40 + n / 100) for n in range(9)]
        self.assertEqual([], self.markers(same_gate))  # nove casas no mesmo portão são um km dito só

    def test_a_count_from_the_nearest_town_confirms_nothing(self):
        self.assertEqual([], self.markers([(n, 60 + n) for n in range(1, 12)]))

    def test_a_km_said_in_two_places_is_left_out(self):
        """O "GO-222 km 2" de Anápolis é outro em Inhumas."""
        agree = [(km, km) for km in range(30, 60, 3)]
        self.assertIn("GO-222 km 42", names(self.markers(agree)))
        found = names(self.markers(agree + [(42, 80), (42, 82), (42, 84)]))
        self.assertNotIn("GO-222 km 42", found)
        self.assertIn("GO-222 km 33", found)

    def test_the_others_have_to_find_each_address(self):
        """Quatro em seis a até 3 km não bastam: a prova pede nove em dez."""
        agree = [(40, 40), (44, 44), (48, 48), (52, 52), (56, 56)]
        self.assertTrue(self.markers(agree))
        self.assertEqual([], self.markers(agree + [(46, 66), (50, 72)]))

    def test_a_constant_difference_moves_the_km(self):
        found = {p.name: p for p in self.markers([(km, km + 1.5) for km in range(30, 60, 3)])}
        self.assertAt(46500, found["GO-222 km 45"], delta=60)
        near = {p.name: p for p in self.markers([(km, km + 0.3) for km in range(30, 60, 3)])}
        self.assertAt(45000, near["GO-222 km 45"])  # menos de meio km é o ruído da porta

    def test_an_address_far_from_the_road_says_nothing(self):
        far = [Address("GO-222", km, spot(km * 1000, 1500)) for km in range(30, 60, 3)]
        self.assertEqual([], state_roads.census_markers([stretch(0, 100, "GO-222")], far))


class ReadersTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "arquivo"

    def kmz(self, *marks):
        """Um KMZ com cada trecho: (campos da descrição, linhas de (lat, lng))."""
        body = "".join(
            "<Placemark><description><![CDATA[<table>"
            + "".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in fields.items())
            + "</table>]]></description><MultiGeometry>"
            + "".join("<LineString><coordinates>" + " ".join(f"{lng},{lat},0" for lat, lng in part)
                      + "</coordinates></LineString>" for part in parts)
            + "</MultiGeometry></Placemark>" for fields, parts in marks)
        with zipfile.ZipFile(self.path, "w") as z:
            z.writestr("doc.kml", '<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2">'
                                  f"<Document>{body}</Document></kml>")
        return self.path

    def test_the_network_of_sao_paulo(self):
        a, b, c = (-22.1, -47.1), (-22.2, -47.2), (-22.3, -47.3)
        axis = {"Rodovia": "SP 330", "TipoRodovi": "Eixo", "KmInicial": "49,500", "KmFinal": "52,1"}
        found = state_roads.sp_roads(self.kmz((axis, [[c, b], [b, a]]),
                                              (dict(axis, TipoRodovi="Dispositivo"), [[a, b]]),
                                              (dict(axis, Rodovia="SPA 052/330"), [[a, b]])))
        # o DER desenha do fim para o começo: sai na ordem do km
        self.assertEqual([Stretch("SP-330", 49.5, 52.1, [[a, b], [b, c]])], found)

    def test_the_network_of_goias(self):
        a, b = (-16.1, -49.1), (-16.2, -49.2)
        built = {"go": "GO-060", "km_inicial": "", "km_final": "12.4", "principal": "Sim", "situacao": "DUP"}
        found = state_roads.go_roads(self.kmz((built, [[a, b]]), (dict(built, situacao="PLA"), [[a, b]]),
                                              (dict(built, principal="Não"), [[a, b]]),
                                              (dict(built, go="BR-060"), [[a, b]])))
        self.assertEqual([Stretch("GO-060", 0.0, 12.4, [[a, b]])], found)

    def test_the_signs_of_sao_paulo(self):
        texts = ["Rodovia", "KM", "Latitude", "Longitude", "Código placa", "SP 330", "IL-1", "A-2B", "SPA 052/330"]
        shared = "".join(f"<si><t>{t}</t></si>" for t in texts)

        def cells(row, *values):
            return f'<row r="{row}">' + "".join(
                f'<c r="{column}{row}"' + (f' t="s"><v>{texts.index(v)}</v></c>' if isinstance(v, str)
                                           else f"><v>{v}</v></c>")
                for column, v in zip("ABCDE", values) if v is not None) + "</row>"
        rows = (cells(1, *texts[:5]) + cells(2, "SP 330", 50, -22.1, -47.1, "IL-1")
                + cells(3, "SP 330", 50.25, -22.2, -47.2, "A-2B")
                + cells(4, "SP 330", 51, None, None, "IL-1") + cells(5, "SPA 052/330", 1, -22.1, -47.1, "IL-1"))
        space = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        with zipfile.ZipFile(self.path, "w") as z:
            z.writestr("xl/sharedStrings.xml", f"<sst {space}>{shared}</sst>")
            z.writestr("xl/worksheets/sheet1.xml", f"<worksheet {space}><sheetData>{rows}</sheetData></worksheet>")
        self.assertEqual([Sign("SP-330", 50.0, (-22.1, -47.1), PLATE), Sign("SP-330", 50.25, (-22.2, -47.2), COMMON)],
                         state_roads.sp_signs(self.path))

    def test_the_markers_of_the_concessions(self):
        def post(road, km, lat=-22.1):
            return {"type": "Feature", "geometry": None,
                    "properties": {"RODOVIA": road, "KM": km, "LAT": lat, "LONG": -47.1}}
        self.path.write_text(json.dumps({"features": [
            post("SP 330", 50), post("SP 330", 51, None), post("SPI 102/330", 60), post(None, 1)]}), encoding="utf-8")
        found, = state_roads.artesp_markers(self.path)
        self.assertEqual(("SP-330", 50.0, (-22.1, -47.1)), found[:3])
        self.assertGreater(found.weight, PLATE)

    def test_the_addresses_of_the_census(self):
        head = ["NOM_TIPO_SEGLOGR", "NOM_TITULO_SEGLOGR", "NOM_SEGLOGR", "NUM_ENDERECO", "DSC_MODIFICADOR",
                "NOM_COMP_ELEM1", "VAL_COMP_ELEM1", "LATITUDE", "LONGITUDE"]
        lines = [["RODOVIA", "", "GO 060", "45", "KM", "", "", "-16.71236", "-49.51234"],
                 ["RODOVIA", "", "GO 060", "45", "KM", "CASA", "2", "-16.71241", "-49.51229"],  # o mesmo portão
                 ["RODOVIA", "", "GO222 KM 2", "0", "SN", "", "", "-16.3", "-48.9"],
                 ["ESTRADA", "", "GO 330", "0", "SN", "FAZENDA KM", "12,3", "-17.1", "-48.2"],
                 ["RODOVIA", "", "GO 164 1KM DO SETOR XAVIER", "0", "SN", "", "", "-13.1", "-50.2"],  # distância
                 ["RODOVIA", "", "GO 060 COM GO 222", "9", "KM", "", "", "-16.5", "-49.4"],     # duas rodovias
                 ["RODOVIA", "", "BR 060", "120", "KM", "", "", "-16.9", "-49.9"],
                 ["RODOVIA", "", "GO 060", "150", "", "", "", "-16.7", "-49.5"],                # número, e não km
                 ["RODOVIA", "", "GO 060", "7803", "KM", "", "", "-16.7", "-49.5"],
                 ["RODOVIA", "", "GO 060", "46", "KM", "", "", "", ""]]                         # sem ponto
        out = io.StringIO()
        csv.writer(out, delimiter=";", lineterminator="\n").writerows([head, *lines])
        with zipfile.ZipFile(self.path, "w") as z:
            z.writestr("52_GO.csv", out.getvalue().encode("utf-8"))
        self.assertEqual([Address("GO-060", 45.0, (-16.7124, -49.5123)), Address("GO-222", 2.0, (-16.3, -48.9)),
                          Address("GO-330", 12.3, (-17.1, -48.2))], state_roads.census_addresses(self.path, "GO"))


class CopyTest(unittest.TestCase):
    """A conferência da cópia: a mesma forma da dos marcos federais, com o mínimo de cada estado."""

    def problem(self, rows, version="SP 2026-12-23, GO 2025-04-04"):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(state_roads.MIN_MARKERS, SP=2, GO=1):
            path = Path(tmp) / "m.json"
            path.write_text(json.dumps({"version": version, "date": "2026-12-23", "markers": rows}), encoding="utf-8")
            return state_roads.problem(path)

    def test_each_state_has_its_minimum(self):
        sp, go = ["SP-330 km 50", -23.1, -47.0], ["GO-060 km 45", -16.7, -49.5]
        self.assertIsNone(self.problem([sp, sp, go]))
        self.assertIn("marcos de GO", self.problem([sp, sp, sp]))
        self.assertIn("marcos de SP", self.problem([sp, go]))
        self.assertIn("versão", self.problem([sp, sp, go], version=""))

    def test_another_road_is_refused(self):
        sp, go = ["SP-330 km 50", -23.1, -47.0], ["GO-060 km 45", -16.7, -49.5]
        for other in ("BR-060 km 45", "RS-040 km 19", "SP-330", "Rodovia Anhanguera km 50"):
            self.assertIn("formato", self.problem([sp, sp, go, [other, -23.1, -47.0]]), other)

    def test_the_federal_copy_does_not_take_a_state_road(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(snv, "MIN_MARKERS", 1):
            path = Path(tmp) / "m.json"
            for name, wrong in (("BR-060 km 45", False), ("GO-060 km 45", True)):
                path.write_text(json.dumps({"version": "202610A", "date": "2026-10-21",
                                            "markers": [[name, -16.7, -49.5]]}), encoding="utf-8")
                self.assertEqual(wrong, snv.markers_problem(path) is not None, name)


if __name__ == "__main__":
    unittest.main()
