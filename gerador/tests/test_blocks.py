"""Os endereços por quadra do Distrito Federal (D19): o nome como o CNEFE escreve, a quadra que o mapa não tem, a que
ele já tem e os lotes na escada."""
import csv
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import blocks  # noqa: E402
from sabia.records import Item, order_key  # noqa: E402
from sabia.search import ladder_position  # noqa: E402

BSB = "5300108"
HEAD = ["COD_MUNICIPIO", "DSC_LOCALIDADE", "NOM_TIPO_SEGLOGR", "NOM_TITULO_SEGLOGR", "NOM_SEGLOGR", "NUM_ENDERECO",
        "NOM_COMP_ELEM1", "VAL_COMP_ELEM1", "LATITUDE", "LONGITUDE", "NV_GEO_COORD"]


def _doors(name, count, lat=-15.80, lng=-47.90, place="SAMAMBAIA SUL", kind="EDF", level="1", unit="LOTE"):
    """Uma porta por lote, uma a cada 11 m para o sul."""
    return [[BSB, place, kind, "", name, "0", unit, str(n), f"{lat - n / 10_000:.6f}", f"{lng:.6f}", level]
            for n in range(1, count + 1)]


class ReadName(unittest.TestCase):
    def test_the_census_spelling_becomes_the_usual_one(self):
        for raw, name in {
            "SQS 111 BLOCO D": "SQS 111 Bloco D", "SETOR L NORTE QNL 12 BL C": "QNL 12 Bloco C",
            "QUADRA QN 12B CONJUNTO 4": "QN 12B Conjunto 4", "QR 425 CONJUNTO 1 COMERCIO": "QR 425 Conjunto 1",
            "Q 3 CJ C": "Quadra 3 Conjunto C", "SQS 410 BLOCO E": "SQS 410 Bloco E", "SHPS QUADRA 203 CONJUNTO A":
            "SHPS Quadra 203 Conjunto A", "QNO 18 CONJUNTO 05": "QNO 18 Conjunto 5", "QND 8": "QND 8",
            "SHSN CHAC 125 CONJ H": "SHSN Chácara 125 Conjunto H",
        }.items():
            self.assertEqual(name, blocks.read_name(raw), raw)

    def test_what_is_not_a_block(self):
        for raw in ("RUA DAS FLORES", "FAZENDA TITARA", "", "SETOR CENTRAL", "SHIS QI 11 ENTRE CONJUNTO 2 E 4"):
            self.assertIsNone(blocks.read_name(raw), raw)


class Add(unittest.TestCase):
    def _run(self, rows, items):
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            csv.writer(out, delimiter=";", lineterminator="\n").writerows([HEAD, *rows])
            path = Path(tmp) / "cnefe_53_DF.zip"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("53_DF.csv", out.getvalue())
            count = blocks.Count()
            blocks.add(items, blocks.read(path, count), count)
        return count

    def test_a_block_the_map_does_not_have_is_a_street_with_its_lots(self):
        items = [Item("place", "place=suburb", "Samambaia", BSB, -15.87, -48.08)]
        count = self._run(_doors("QR 425 CONJUNTO 1", 30), items)
        self.assertEqual((1, 0, 0), (count.added, count.known, count.scattered))
        new = next(i for i in items if i.kind == blocks.KIND)
        self.assertEqual(("street", "QR 425 Conjunto 1", ["Samambaia sul"]), (new.cls, new.name, new.aliases))
        rungs = [v if k < 3 else round(v * 100_000) for r in new.numbers for k, v in enumerate(r)]
        self.assertAlmostEqual(-15.8014, ladder_position(rungs, 14)[0], 4)
        self.assertEqual(sorted(items, key=order_key), items)

    def test_a_street_of_the_map_only_gets_the_lots(self):
        street = Item("street", "highway=residential", "QNM 36 - Conjunto K", BSB, -15.8005, -47.90)
        numbered = Item("street", "highway=residential", "QNM 36 Conjunto L", BSB, -15.8005, -47.90,
                        numbers=[(0, 0, 2, -15.8, -47.9)])
        items = [street, numbered]
        count = self._run(_doors("QNM 36 CJ K", 10) + _doors("QNM 36 CJ L", 10), items)
        self.assertEqual((0, 2), (count.added, count.known))
        self.assertGreater(len(street.numbers), 0)
        self.assertEqual(1, len(numbered.numbers))

    def test_a_place_with_the_name_of_the_block_does_not_take_its_lots(self):
        """"CSB 9" é um restaurante no mapa e "Quadra 24", um bairro: a porta 14 delas não existia na busca."""
        items = [Item("poi", "amenity=restaurant", "CSB 9", BSB, -15.8005, -47.90),
                 Item("place", "place=quarter", "Quadra 24", BSB, -15.8005, -47.90)]
        count = self._run(_doors("CSB 9", 30) + _doors("QUADRA 24", 30, unit="PORTAO"), items)
        self.assertEqual((1, 1), (count.added, count.known), "sem lote nenhum, a quadra já está no mapa")
        (new,) = [i for i in items if i.kind == blocks.KIND]
        self.assertEqual("CSB 9", new.name)
        self.assertGreater(len(new.numbers), 0)

    def test_the_same_name_in_two_places_is_two_blocks(self):
        items = []
        self._run(_doors("QUADRA 1 CONJUNTO D", 6) +
                  _doors("QUADRA 1 CONJUNTO D", 6, lat=-15.65, place="PLANALTINA"), items)
        self.assertEqual([["Planaltina"], ["Samambaia sul"]], sorted(i.aliases for i in items))

    def test_few_doors_estimated_points_and_scattered_names_stay_out(self):
        items = []
        far = [row for n in range(6) for row in _doors("CHACARA 5", 1, lat=-15.6 - n / 20)]
        count = self._run(_doors("QR 1 CONJUNTO 1", 4) + _doors("QR 2 CONJUNTO 1", 9, level="4") + far, items)
        self.assertEqual(([], 1), (items, count.scattered))


if __name__ == "__main__":
    unittest.main()
