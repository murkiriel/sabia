"""O ponto da quadra na rua (D26, sabia/street_blocks.py): do CNEFE ao banco e à busca."""
import csv
import io
import sqlite3
import sys
import unittest
import zipfile
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import database, geo, search, street_blocks  # noqa: E402
from tests.osm_builder import OsmBuilder, east  # noqa: E402
from tests.test_build_stage import StageFixture  # noqa: E402

START = (-16.68, -49.26)
HEAD = ["COD_UNICO_ENDERECO", "COD_MUNICIPIO", "CEP", "DSC_LOCALIDADE", "NOM_TIPO_SEGLOGR", "NOM_TITULO_SEGLOGR",
        "NOM_SEGLOGR", "NUM_ENDERECO", "NOM_COMP_ELEM1", "VAL_COMP_ELEM1", "NOM_COMP_ELEM2", "VAL_COMP_ELEM2",
        "LATITUDE", "LONGITUDE", "NV_GEO_COORD"]


def row(quadra, meters, level="1", street="10", element="QUADRA"):
    lat, lng = east(*START, meters)
    return ["1", "5208707", "74000000", "SETOR OESTE", "RUA", "", street, "0", element, quadra, "LOTE", "3",
            f"{lat:.6f}", f"{lng:.6f}", level]


def as_dict(values):
    return dict(zip(HEAD, values))


class NamesTest(unittest.TestCase):
    def test_the_name_of_a_block(self):
        for raw, key in (("012", "12"), ("12-A", "12a"), ("A", "a"), ("QD 5", ""), ("", ""), ("0", ""),
                         ("ESQUINA", ""), ("B12", "b12"), ("12345", "")):
            self.assertEqual(key, search.block_key(raw), raw)

    def test_the_block_of_a_search(self):
        for text, key in (("rua 10 quadra 12 lote 5", "12"), ("rua 10 qd 012", "12"), ("qd 12 a lt 5 rua 10", "12a"),
                          ("rua 10 quadra 12 a", "12a"), ("rua 10 quadra 12 e lote 5", "12"), ("rua q 10", ""),
                          ("rua 10 quadra", ""), ("rua 10", "")):
            self.assertEqual(key, search.block_in(text.split()), text)


class CollectorTest(unittest.TestCase):
    def test_only_addresses_with_their_own_coordinate_and_a_block(self):
        found = street_blocks.Collector()
        for values in (row("1", 0), row("1", 10, level="3"), row("", 20), row("1", 30, element="CASA"),
                       row("02", 40, level="2")):
            found.add(as_dict(values))
        (names, quadras, _, _), = found.towns.values()
        self.assertEqual((["RUA 10"], ["1", "2"]), (list(found.streets), list(found.quadras)))
        self.assertEqual((2, 2), (len(names), len(quadras)))


class BlockStage(StageFixture):
    def setUp(self):
        super().setUp()
        osm = OsmBuilder()
        osm.street(START, 600, "Rua 10")
        osm.street((-15.79, -47.88), 400, "Eixo Rodoviário", highway="trunk")
        osm.write(self.pbf)
        lines = [row("1", m) for m in (10, 20, 30)] + [row("2", m) for m in (500, 510, 520)]
        lines += [row("3", m) for m in (0, 300, 600)] + [row("4", 100), row("4", 110)]
        out = io.StringIO()
        writer = csv.writer(out, delimiter=";", lineterminator="\n")
        writer.writerow(HEAD)
        writer.writerows(lines)
        with zipfile.ZipFile(self.raw / "cnefe_52_GO.zip", "w") as z:
            z.writestr("52_GO.csv", out.getvalue().encode("utf-8"))
        log = io.StringIO()
        with redirect_stdout(log):
            self.script.build_stage(["GO"], self.osm, today="2026-09-30")
        self.log = log.getvalue()
        self.db = sqlite3.connect(self.build / "sabia-GO.sqlite")
        self.addCleanup(self.db.close)

    def test_the_blocks_of_a_street(self):
        self.assertIn("GO: 2 quadras em 1 ruas; de fora, 1 com menos de 3 endereços e 1 espalhadas demais", self.log)
        (blob,), = self.db.execute("SELECT b.blocks FROM street_block b JOIN item i ON i.id = b.street "
                                   "WHERE i.name = 'Rua 10'").fetchall()
        points = search.decode_blocks(blob)
        self.assertEqual(["1", "2"], sorted(points))
        self.assertAlmostEqual(20, geo.dist_m(*points["1"], *START), delta=3)
        self.assertAlmostEqual(510, geo.dist_m(*points["2"], *START), delta=3)

    def test_the_search_goes_to_the_block(self):
        for query in ("rua 10 quadra 2 lote 3 goiania", "rua 10, qd 02, lt 3, setor oeste, goiania"):
            first = search.search(self.db, query)[0]
            self.assertEqual(("Rua 10", "2"), (first.name, first.block), query)
            self.assertAlmostEqual(510, geo.dist_m(first.lat, first.lng, *START), delta=3)
        near = search.search(self.db, "rua 10 quadra 1", near=START)[0]
        self.assertAlmostEqual(20, near.distance_m, delta=3)

    def test_without_the_block_nothing_changes(self):
        plain = search.search(self.db, "rua 10 goiania")[0]
        self.assertIsNone(plain.block)
        for query in ("rua 10 quadra 9 goiania", "rua 10 quadra 3 goiania"):
            first = search.search(self.db, query)[0]
            self.assertEqual((None, plain.lat, plain.lng), (first.block, first.lat, first.lng), query)

    def test_a_failure_leaves_the_pack_without_blocks(self):
        log = io.StringIO()
        with mock.patch.object(street_blocks, "_point", side_effect=ValueError("conta quebrada")), redirect_stdout(log):
            self.script.build_stage(["GO"], self.osm, today="2026-09-30")
        self.assertIn("::warning::GO: as quadras ficaram de fora", log.getvalue())
        with closing(sqlite3.connect(self.build / "sabia-GO.sqlite")) as db:
            self.assertEqual([], db.execute("SELECT 1 FROM sqlite_master WHERE name = 'street_block'").fetchall())
            self.assertEqual("Rua 10", search.search(db, "rua 10 goiania")[0].name)

    def test_an_older_pack_without_the_table(self):
        path = Path(self.build) / "velho.sqlite"
        path.write_bytes((self.build / "sabia-GO.sqlite").read_bytes())
        with closing(sqlite3.connect(path)) as db:
            db.execute("DROP TABLE street_block")
            first = search.search(db, "rua 10 quadra 2 lote 3 goiania")[0]
        self.assertEqual(("Rua 10", None), (first.name, first.block))

    def test_the_encoding(self):
        blob = database.encode_blocks([("12a", -16.5, -49.25), ("1", -16.0, -49.0)])
        self.assertEqual({"1": (-16.0, -49.0), "12a": (-16.5, -49.25)}, search.decode_blocks(blob))


if __name__ == "__main__":
    unittest.main()
