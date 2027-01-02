"""O exemplo de exemplos/buscar.py, que o README manda colar no terminal: roda com a biblioteca padrão e entende o
banco como o gerador o grava."""
from __future__ import annotations

import ast
import contextlib
import importlib.util
import io
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sabia import config, database, search_rules, text

EXAMPLE = config.REPO / "exemplos" / "buscar.py"


def load():
    spec = importlib.util.spec_from_file_location("exemplo_buscar", EXAMPLE)
    module = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode, before = True, sys.dont_write_bytecode
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = before
    return module


class ExampleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.example = load()
        cls.folder = tempfile.TemporaryDirectory()
        cls.path = Path(cls.folder.name) / "sabia-GO.sqlite"
        db = sqlite3.connect(cls.path)
        db.executescript(database.STATE_TABLES)
        db.execute("INSERT INTO meta VALUES('format_version', ?)", (str(database.FORMAT_VERSION),))
        db.execute("INSERT INTO municipality VALUES(1, 'Goiânia', -1668000, -4925000)")
        db.executemany("INSERT INTO word_form VALUES(?,?,'abbr')",
                       [(k, v) for k, v in search_rules.ABBREVIATIONS.items()])
        names = {1: "Rua Capitão Caldas", 2: "Avenida Goiás", 3: "Rua 10", 4: "Rua 100", 5: "Rua Cap. Breno"}
        for key, name in names.items():
            db.execute("INSERT INTO item VALUES(?, 'street', 'highway=residential', ?, 1, NULL, -1668000, -4925000, "
                       "0, 0)", (key, name))
            db.execute("INSERT INTO item_text(docid, name, area) VALUES(?,?,?)",
                       (key, database.index_text(name), "goiania"))
        db.commit()
        db.close()

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def names(self, query):
        return [row[0] for row in self.example.search(self.path, query)]

    def test_folds_like_the_generator(self):
        for sample in ("R. Cap. Caldas, 280", "São-José d'Oeste", "Praça João XXIII", "  ÁGUA  BOA "):
            self.assertEqual(text.fold(sample), self.example.fold(sample))

    def test_abbreviations_come_from_the_package_both_ways(self):
        self.assertEqual(["Rua Capitão Caldas"], self.names("r cap caldas goiânia"))
        self.assertEqual(["Rua Cap. Breno"], self.names("rua capitao breno"))

    def test_a_number_is_a_whole_word(self):
        self.assertEqual(["Rua 10"], self.names("rua 10 goiania"))

    def test_house_number_is_dropped_but_not_the_number_of_the_name(self):
        self.assertEqual(("avenida goias goiania", "500"),
                         self.example.without_house_number("Avenida Goiás 500 Goiânia"))
        self.assertEqual(("rua 10", None), self.example.without_house_number("rua 10"))
        out = io.StringIO()
        with mock.patch.object(self.example, "install", return_value=self.path), \
                mock.patch.object(sys, "argv", ["buscar.py", "go", "avenida goias 500"]), \
                contextlib.redirect_stdout(out):
            self.example.main()
        self.assertIn("o número 500 não foi posicionado", out.getvalue())
        self.assertIn("Avenida Goiás", out.getvalue())

    def test_an_unknown_state_is_said_in_a_sentence(self):
        answer = io.BytesIO(b'{"states": {"SE": {}, "GO": {}}}')
        with mock.patch("urllib.request.urlopen", return_value=answer), self.assertRaises(SystemExit) as stopped:
            self.example.install("XX", Path(self.folder.name))
        self.assertEqual("Não há a UF XX no catálogo. As que há: GO, SE.", stopped.exception.code)

    def test_a_newer_format_is_refused(self):
        newer = Path(self.folder.name) / "novo.sqlite"
        db = sqlite3.connect(newer)
        db.execute("CREATE TABLE meta(key TEXT, value TEXT)")
        db.execute("INSERT INTO meta VALUES('format_version', ?)", (str(database.FORMAT_VERSION + 1),))
        db.commit()
        db.close()
        with self.assertRaises(ValueError):
            self.example.search(newer, "x")

    def test_only_the_standard_library_is_required(self):
        """Fora `zstandard` e `compression`, que são tentativas dentro de decompress, tudo é da biblioteca padrão."""
        tree = ast.parse(EXAMPLE.read_text(encoding="utf-8"))
        imported = {alias.name.split(".")[0] for node in tree.body if isinstance(node, ast.Import)
                    for alias in node.names}
        self.assertLessEqual(imported, set(sys.stdlib_module_names))
        self.assertEqual(database.FORMAT_VERSION, self.example.FORMAT_VERSION)


if __name__ == "__main__":
    unittest.main()
