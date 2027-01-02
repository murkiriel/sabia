"""A medida da busca nos endereços dos cadastros (scripts/measure_addresses.py): o que entra no sorteio e a conta."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import database, osm_reader, records, street_lines  # noqa: E402
from tests.osm_builder import MUNICIPALITIES, OsmBuilder  # noqa: E402
from tests.test_cnes import write_zip  # noqa: E402

LAT, LNG = -16.68, -49.25

_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "measure_addresses.py"
_spec = importlib.util.spec_from_file_location("measure_addresses", _SCRIPT)
assert _spec and _spec.loader
measure_addresses = importlib.util.module_from_spec(_spec)
sys.modules["measure_addresses"] = measure_addresses
_spec.loader.exec_module(measure_addresses)


def station(street="AVENIDA GOIAS, 100", rest="", lat="-16,7", lng="-49,2"):
    return {"endereco": street, "complemento": rest, "bairro": "CENTRO", "municipio": "GOIANIA", "uf": "GO",
            "latitude": lat, "longitude": lng}


class MeasureAddressesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def stations(self, *rows):
        path = self.folder / "anp.json"
        path.write_text(json.dumps(rows), encoding="utf-8")
        return [(a.kind, a.text) for a in measure_addresses.stations(path)]

    def test_the_stations(self):
        self.assertEqual([("posto sem complemento", "AVENIDA GOIAS, 100, CENTRO, GOIANIA - GO"),
                          ("posto com complemento", "AVENIDA GOIAS, 100, LOJA 2, CENTRO, GOIANIA - GO")],
                         self.stations(station(), station(rest=" LOJA  2; ")))
        self.assertEqual([], self.stations(
            station("RODOVIA BR-153 KM 5"), station("GO-060"), station(rest="BR 153"), station(""),
            station(lat=""), station(lat="0", lng="0"), station(lat="48,8", lng="2,3"), station(lat="-16", lng="-49")))

    def test_the_health_units(self):
        header = ["CO_IBGE", "NO_LOGRADOURO", "NU_ENDERECO", "NO_BAIRRO", "NU_LATITUDE", "NU_LONGITUDE"]
        good = {"CO_IBGE": "520870", "NO_LOGRADOURO": "RUA 10", "NU_ENDERECO": "S/N", "NO_BAIRRO": "CENTRO",
                "NU_LATITUDE": "-16.7", "NU_LONGITUDE": "-49.2"}
        path = self.folder / "cnes.zip"
        others = ({"NU_ENDERECO": "50"}, {"CO_IBGE": "999999"}, {"NU_ENDERECO": ""}, {"NO_LOGRADOURO": "RODOVIA X"},
                  {"NU_LATITUDE": ""})
        write_zip(path, [good, *({**good, **other} for other in others)], header=header)
        found = list(measure_addresses.units(path, {"520870": ("Goiânia", "GO")}))
        self.assertEqual([("saúde sem número", "RUA 10, S/N - CENTRO, Goiânia - GO"),
                          ("saúde com número", "RUA 10, 50 - CENTRO, Goiânia - GO")], [(a.kind, a.text) for a in found])

    def test_the_sample_is_the_same_for_a_seed(self):
        many = [measure_addresses.Address(uf, kind, str(n), 0.0, 0.0) for n in range(50) for uf in ("GO", "DF")
                for kind in ("a", "b")]
        one = measure_addresses.sample(many, 3, 7)
        self.assertEqual(12, len(one))
        self.assertEqual(one, measure_addresses.sample(iter(many), 3, 7))
        self.assertNotEqual(one, measure_addresses.sample(many, 3, 8))
        self.assertEqual(4, len(measure_addresses.sample(many[:4], 3, 7)), "os poucos que há entram todos")

    def test_the_measure_and_the_table(self):
        osm = OsmBuilder()
        osm.street((LAT, LNG), 200, "Avenida Goiás")
        data = osm_reader.read(osm.write(self.folder / "x.osm.pbf"))
        items = records.build(data, MUNICIPALITIES, ["GO"])
        path = self.folder / "sabia-GO.sqlite"
        database.write_state(path, "GO", items["GO"], [], street_lines.build(items["GO"], data), MUNICIPALITIES,
                             {"build_id": "x", "osm_timestamp": "y", "uf": "GO"})
        address = measure_addresses.Address
        found = measure_addresses.measure((str(path), [
            address("GO", "a", "AVENIDA GOIAS, 100, CENTRO, GOIANIA - GO", LAT, LNG),
            address("GO", "a", "AVENIDA GOIAS, 100, CENTRO, GOIANIA - GO", LAT + 0.005, LNG),
            address("GO", "b", "RUA QUE NAO HA, 5, CENTRO, GOIANIA - GO", LAT, LNG)]))
        self.assertEqual(["Avenida Goiás, Goiânia", "Avenida Goiás, Goiânia", ""], [f.first for f in found])
        self.assertEqual(["| Tipo | endereços | nada | 1º até 300 m | 1º até 1000 m | algum até 1000 m |",
                          "|---|---:|---:|---:|---:|---:|", "| a | 2 | 0,0% | 50,0% | 100,0% | 100,0% |",
                          "| b | 1 | 100,0% | 0,0% | 0,0% | 0,0% |", "| todos | 3 | 33,3% | 33,3% | 66,7% | 66,7% |"],
                         measure_addresses.table(found).splitlines())


if __name__ == "__main__":
    unittest.main()
