"""As travas da publicação (publishing.check) e a tabela "Baixar por estado" do README."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sabia import catalog, config, conformance, publishing  # noqa: E402
from tests.osm_builder import MUNICIPALITIES  # noqa: E402
from tests.test_catalog import packages  # noqa: E402


class CheckTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dist = Path(self._tmp.name)
        self._patch = mock.patch.object(config, "DIST", self.dist)
        self._patch.start()
        self.cat = catalog.build_catalog(packages(self.dist), MUNICIPALITIES, generator_commit="abc1234")
        self.report({"problems": []})
        self.conformance(self.cat["build_id"])

    def conformance(self, build_id, format_version=None):
        doc = {"conformance_version": conformance.CONFORMANCE_VERSION, "build_id": build_id,
               "format_version": self.cat["format_version"] if format_version is None else format_version,
               "unit": [], "search": [], "which_street": []}
        conformance.save(doc, self.dist / conformance.FILE)

    def tearDown(self):
        self._patch.stop()
        self._tmp.cleanup()

    def report(self, data):
        (self.dist / "relatorio.json").write_text(json.dumps(data), encoding="utf-8")

    def check(self, published=None, **kw):
        return publishing.check(self.cat, published, kw.get("accept_drop", False), kw.get("accept_older", False))

    def test_good_generation_passes(self):
        self.assertEqual([], self.check())

    def test_generation_still_running(self):
        (self.dist / config.IN_PROGRESS_MARKER).write_text("x")
        self.assertEqual(1, len(self.check()))

    def test_newer_format_than_the_generator(self):
        self.cat["format_version"] = 99
        self.assertIn("formato", self.check()[0])

    def test_local_extract_is_never_published(self):
        self.cat["osm"]["url"] = "local"
        self.assertIn("local", self.check()[0])

    def test_missing_or_changed_file(self):
        (self.dist / "sabia-DF.sqlite.zst").unlink()
        (self.dist / "sabia-GO.sqlite.zst").write_bytes(b"outro")
        self.assertEqual(["DF: falta sabia-DF.sqlite.zst", "GO: sha256 de sabia-GO.sqlite.zst não bate com o catálogo"],
                         self.check())

    def test_file_over_the_release_limit(self):
        with mock.patch.object(config, "MAX_ASSET_BYTES", 10):
            self.assertEqual(3, len(self.check()))

    def test_gates_must_have_passed(self):
        self.report({"problems": ["GO: busca 'x' ..."]})
        self.assertIn("travas", self.check()[0])
        (self.dist / "relatorio.json").unlink()
        self.assertIn("relatorio.json", self.check()[0])

    def test_drop_against_the_published_catalog(self):
        published = json.loads(json.dumps(self.cat))
        published["states"]["GO"]["counts"]["items"] = 1000
        self.assertEqual(1, len(self.check(published)))
        self.assertEqual([], self.check(published, accept_drop=True))

    def test_older_osm_than_the_published(self):
        published = json.loads(json.dumps(self.cat))
        published["osm"]["timestamp"] = "2026-11-01T00:00:00Z"
        self.assertEqual(1, len(self.check(published)))
        self.assertEqual([], self.check(published, accept_older=True))

    def test_files_of_the_release(self):
        self.assertEqual(["sabia-base.sqlite.zst", "sabia-DF.sqlite.zst", "sabia-GO.sqlite.zst"],
                         publishing.package_files(self.cat))
        # o conjunto de conformidade sobe junto, depois dos pacotes, com o sha256 ao lado (fora do catálogo), e o
        # catálogo da geração por último, como o contrato comum manda (docs/CATALOGO.md)
        self.assertEqual(publishing.package_files(self.cat) + ["sabia-conformidade.json.zst",
                                                                "sabia-conformidade.json.zst.sha256",
                                                                "catalogo.json"],
                         publishing.release_files(self.cat))
        self.assertNotIn("conformidade", json.dumps(self.cat))

    def test_conformance_set_is_required(self):
        (self.dist / conformance.FILE).unlink()
        self.assertEqual(["falta sabia-conformidade.json.zst: a geração não passou pela etapa conformance"],
                         self.check())

    def test_conformance_set_of_another_generation(self):
        self.conformance("2026-01-01-00000000")
        self.assertIn("2026-01-01-00000000", self.check()[0])
        self.conformance(self.cat["build_id"], format_version=2)
        self.assertIn("formato 2", self.check()[0])

    def test_conformance_set_must_match_its_sha256(self):
        (self.dist / conformance.SHA_FILE).write_text("0" * 64 + "  " + conformance.FILE + "\n", encoding="utf-8")
        self.assertIn("não bate", self.check()[0])
        (self.dist / conformance.SHA_FILE).unlink()
        self.assertIn("falta", self.check()[0])


class HangTest(unittest.TestCase):
    def test_a_gh_that_never_answers_is_an_error(self):
        """Uma subida presa segurava o job até o limite de 6 horas, com a geração pronta."""
        with mock.patch.object(publishing.subprocess, "run",
                               side_effect=subprocess.TimeoutExpired(["gh"], config.GH_TIMEOUT)) as run:
            with self.assertRaises(publishing.GhError) as cm:
                publishing.release_state(publishing.gh_real, "2026-10-05-93a54bc6")
        self.assertIn("sem resposta", str(cm.exception))
        self.assertEqual(config.GH_TIMEOUT, run.call_args.kwargs["timeout"])


@unittest.skipUnless(shutil.which("git"), "sem git")
class CommitAndPushTest(unittest.TestCase):
    """O commit e o push do catálogo (publishing.commit_and_push) em repositórios git de verdade: um remoto vazio
    (bare) e dois clones, o do job de geração (`job`) e o de quem empurra no meio (`other`). Nada sai da pasta
    temporária."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
                    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@users.noreply.github.com",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@users.noreply.github.com"}
        self.remote = root / "remoto.git"
        self.sh("init", "--bare", "-b", "main", str(self.remote), cwd=root)
        self.job, self.other = root / "job", root / "outro"
        self.sh("clone", str(self.remote), str(self.job), cwd=root)
        (self.job / "catalogo.json").write_text('{"build_id": "antigo"}\n', encoding="utf-8")
        (self.job / "README.md").write_text("tabela antiga\n", encoding="utf-8")
        self.sh("add", ".", cwd=self.job)
        self.sh("commit", "-m", "base", cwd=self.job)
        self.sh("push", "origin", "HEAD:main", cwd=self.job)
        self.sh("clone", str(self.remote), str(self.other), cwd=root)

    def tearDown(self):
        self._tmp.cleanup()

    def sh(self, *args, cwd):
        r = subprocess.run(["git", *args], cwd=cwd, env=self.env, capture_output=True, text=True)
        self.assertEqual(0, r.returncode, r.stderr)
        return r.stdout

    def git(self, repo):
        return lambda *args: subprocess.run(["git", "-C", str(repo), *args], env=self.env, capture_output=True,
                                            text=True)

    def push_from_other(self, name, text):
        (self.other / name).write_text(text, encoding="utf-8")
        self.sh("add", ".", cwd=self.other)
        self.sh("commit", "-m", f"outro {name}", cwd=self.other)
        self.sh("pull", "--rebase", cwd=self.other)
        self.sh("push", cwd=self.other)

    def publish(self, git=None, push=True):
        (self.job / "catalogo.json").write_text('{"build_id": "novo"}\n', encoding="utf-8")
        (self.job / "README.md").write_text("tabela nova\n", encoding="utf-8")
        publishing.commit_and_push(git or self.git(self.job), "Geração novo", ["catalogo.json", "README.md"], push)

    def remote_file(self, name):
        return self.sh("show", f"main:{name}", cwd=self.remote)

    def remote_log(self):
        return self.sh("log", "--format=%s", "main", cwd=self.remote).splitlines()

    def test_push_with_nobody_in_the_way(self):
        self.publish()
        self.assertEqual(["Geração novo", "base"], self.remote_log())
        self.assertIn("novo", self.remote_file("catalogo.json"))

    def test_without_push_only_commits(self):
        self.publish(push=False)
        self.assertEqual(["base"], self.remote_log())
        self.assertEqual("Geração novo", self.sh("log", "-1", "--format=%s", cwd=self.job).strip())

    def test_commit_has_only_the_catalog_and_the_readme(self):
        (self.job / "lixo.txt").write_text("não vai", encoding="utf-8")
        self.publish()
        self.assertEqual(["README.md", "catalogo.json"],
                         sorted(self.sh("show", "--name-only", "--format=", "main", cwd=self.remote).split()))

    def test_push_by_someone_else_in_the_meantime_is_rebased(self):
        """O caso real: o job começou no commit do disparo e, 90 min depois, o ramo já andou."""
        self.push_from_other("NOTAS.md", "uma nota\n")
        self.publish()
        self.assertEqual(["Geração novo", "outro NOTAS.md", "base"], self.remote_log())
        self.assertIn("novo", self.remote_file("catalogo.json"))
        self.assertEqual("uma nota\n", self.remote_file("NOTAS.md"))

    def test_push_refused_once_is_tried_again(self):
        """Alguém empurra entre o pull e o push: a primeira tentativa é recusada e a segunda passa."""
        real, pushes = self.git(self.job), []

        def git(*args):
            if args[0] == "push":
                pushes.append(args)
                if len(pushes) == 1:
                    self.push_from_other("NOTAS.md", "entre o pull e o push\n")
            return real(*args)
        self.publish(git)
        self.assertEqual(2, len(pushes))
        self.assertEqual(["Geração novo", "outro NOTAS.md", "base"], self.remote_log())

    def test_gives_up_after_two_tries(self):
        real, calls = self.git(self.job), []

        def git(*args):
            calls.append(args[0])
            if args[0] == "push":
                return subprocess.CompletedProcess(args, 1, "", "remote: recusado")
            return real(*args)
        with self.assertRaises(publishing.GitError) as cm:
            self.publish(git)
        self.assertIn("2 tentativas", str(cm.exception))
        self.assertIn("recusado", str(cm.exception))
        self.assertEqual(2, calls.count("push"))
        self.assertEqual(2, calls.count("pull"))

    def test_conflict_aborts_the_rebase_and_keeps_the_commit(self):
        """Alguém mexeu no catalogo.json: não dá para resolver sozinho. O rebase é desfeito, nada fica pela metade."""
        self.push_from_other("catalogo.json", '{"build_id": "de outro"}\n')
        with self.assertRaises(publishing.GitError) as cm:
            self.publish()
        self.assertIn("pull --rebase", str(cm.exception))
        self.assertIn("release já subiu", str(cm.exception))
        git_dir = self.job / ".git"
        self.assertFalse((git_dir / "rebase-merge").exists() or (git_dir / "rebase-apply").exists())
        self.assertEqual("Geração novo", self.sh("log", "-1", "--format=%s", cwd=self.job).strip())
        self.assertIn("de outro", self.remote_file("catalogo.json"))

    def test_commit_failure_is_an_error(self):
        with self.assertRaises(publishing.GitError):
            publishing.commit_and_push(self.git(self.job), "x", ["nao-existe.json"], False)


class ReleaseNotesTest(unittest.TestCase):
    """As notas da release: o que ela é, e os avisos que não travam mas pedem alguém."""

    def notes(self, **report):
        return publishing.release_notes(sample_catalog(), {"problems": [], **report})

    def test_the_generation_and_the_credits(self):
        notes = self.notes(old_copies=[])
        self.assertIn("OpenStreetMap de 2026-10-05T00:58:57Z", notes)
        self.assertIn("sabia-conformidade.json.zst.sha256", notes)
        self.assertTrue(notes.endswith(config.ATTRIBUTION))  # sem aviso, nada depois dos créditos
        self.assertEqual(notes, self.notes())  # relatório de antes da chave

    def test_old_copies_are_listed(self):
        notes = self.notes(old_copies=["a cópia A é de 2026-11-10 (121 dias)", "a cópia B é de 2026-11-10 (121 dias)"])
        self.assertTrue(notes.endswith("Cópias de fontes para renovar:\n- a cópia A é de 2026-11-10 (121 dias)\n"
                                       "- a cópia B é de 2026-11-10 (121 dias)"))

    def test_missed_searches_are_listed(self):
        notes = self.notes(missed_searches=["GO: busca 'a' não traz A"], old_copies=["a cópia A é velha"])
        self.assertTrue(notes.endswith("Buscas de conferência que falharam (o mapa mudou?):\n- GO: busca 'a' não traz A"
                                       "\n\nCópias de fontes para renovar:\n- a cópia A é velha"))

    def previous(self):
        cat = sample_catalog()
        cat["build_id"], cat["osm"] = "2026-09-07-0011aabb", {"timestamp": "2026-09-07T01:00:00Z"}
        cat["states"]["GO"]["counts"] = {"items": 10, "street": 1500, "poi": 40}
        cat["states"]["ES"]["counts"] = {"items": 30, "street": 500}
        return cat

    def test_what_changed_since_the_published_generation(self):
        cat = sample_catalog()
        cat["states"]["GO"]["counts"] = {"items": 12, "street": 2750, "poi": 40, "postal_code": 7}
        cat["states"]["ES"]["counts"] = {"items": 25, "street": 495}
        notes = publishing.release_notes(cat, {"problems": []}, self.previous())
        self.assertIn("Desde a geração 2026-09-07-0011aabb (OpenStreetMap de 2026-09-07):", notes)
        self.assertIn("| Ruas | 2.000 | 3.245 | +1.245 |", notes)
        self.assertIn("| Comércios e serviços | 40 | 40 | 0 |", notes)
        self.assertIn("| CEPs | 0 | 7 | +7 |", notes)  # classe que a geração anterior não tinha
        self.assertIn("| Tamanho dos pacotes |", notes)
        self.assertIn("Estados com menos registros que antes: ES (-5).", notes)
        self.assertNotIn("Rodovias", notes)  # nada antes nem agora
        self.assertTrue(notes.endswith(config.ATTRIBUTION))

    def test_no_comparison_without_a_previous_generation_or_with_the_same_one(self):
        for published in (None, sample_catalog()):
            self.assertNotIn("Desde a geração", publishing.release_notes(sample_catalog(), {}, published))

    def test_a_broken_previous_catalog_never_stops_the_publication(self):
        for published in ({}, {"build_id": "x"}, {"build_id": "x", "osm": None, "states": []}):
            self.assertNotIn("Desde a geração", publishing.release_notes(sample_catalog(), {}, published))


def sample_catalog():
    def package(file, size):
        return {"file": file, "bytes": size, "sha256": "a" * 64, "bytes_db": size * 4, "bbox": [0, 0, 1, 1],
                "counts": {}}
    states = {uf: {"name": name, **package(f"sabia-{uf}.sqlite.zst", 1_000_000 + i)}
              for i, (uf, name) in enumerate(sorted(config.STATES.items()))}
    return {"build_id": "2026-10-05-93a54bc6", "format_version": 1, "osm": {"timestamp": "2026-10-05T00:58:57Z"},
            "release_url": "https://github.com/Murkiriel/sabia/releases/download/2026-10-05-93a54bc6/",
            "base": package("sabia-base.sqlite.zst", 312_909), "states": states}


class TableTest(unittest.TestCase):
    def test_one_row_per_package_with_release_link(self):
        table = publishing.downloads_table(sample_catalog())
        lines = [line for line in table.splitlines() if line.startswith("| ") and "sabia-" in line]
        self.assertEqual(28, len(lines))
        self.assertIn("(https://github.com/Murkiriel/sabia/releases/download/2026-10-05-93a54bc6/"
                      "sabia-GO.sqlite.zst)", table)

    def test_base_first_then_states_by_name(self):
        lines = [line for line in publishing.downloads_table(sample_catalog()).splitlines() if "sabia-" in line]
        self.assertIn("sabia-base.sqlite.zst", lines[0])
        names = [line.split("|")[1].strip() for line in lines[1:]]
        strip = lambda n: unicodedata.normalize("NFKD", n).encode("ascii", "ignore").decode()  # noqa: E731
        self.assertEqual(sorted(names, key=strip), names)
        self.assertLess(names.index("Pará (PA)"), names.index("Paraíba (PB)"))

    def test_size_and_generation_in_text(self):
        table = publishing.downloads_table(sample_catalog())
        self.assertIn("0,3 MB", table)
        self.assertIn("2026-10-05-93a54bc6", table)
        self.assertIn("2026-10-05", table)


def counted_catalog():
    """O catálogo de exemplo com contagens: o Acre é o menor pacote, São Paulo, o maior, e Goiás não tem ruas."""
    cat = sample_catalog()
    cat["base"]["counts"] = {"municipality": 5571, "road": 171, "postal_area": 9}
    for uf, e in cat["states"].items():
        e["counts"] = {"items": 1000, "street": 40_000, "house_number": 30_000, "place": 500, "poi": 90_000,
                       "postal_code": 35_000, "municipality": 200}
    cat["states"]["GO"]["counts"].update(street=0, house_number=0)
    cat["states"]["AC"]["bytes"], cat["states"]["SP"]["bytes"] = 900_000, 1_250_000_000
    return cat


class NumbersTest(unittest.TestCase):
    """Os trechos do README e dos documentos que cada geração reescreve (publishing.BLOCKS)."""

    def test_big_numbers_as_people_say_them(self):
        for n, what, said in ((1_639_838, "ruas", "1,6 milhão de ruas"), (2_401_456, "", "2,4 milhões"),
                              (951_727, "CEPs", "952 mil CEPs"), (999_499, "", "999 mil"), (999_500, "", "1,0 milhão"),
                              (1_960_000, "", "2,0 milhões"), (9_999, "ruas", "9.999 ruas")):
            self.assertEqual(said, publishing._about(n, what))

    def test_the_summary_says_size_content_and_age(self):
        text = publishing.summary_table(counted_catalog())
        self.assertIn("em 28 arquivos (a base e os 27 estados); um estado vai de 0,9 MB (AC) a 1.250,0 MB (SP)", text)
        self.assertIn("1,0 milhão de ruas (780 mil com número de casa), 2,4 milhões de comércios e serviços, "
                      "945 mil CEPs e os 5.400 municípios", text)
        self.assertIn("mapa de 2026-10-05, na geração 2026-10-05-93a54bc6; uma nova a cada 29 dias", text)

    def test_the_summary_of_a_generation_without_postal_codes_does_not_mention_them(self):
        cat = counted_catalog()
        for e in cat["states"].values():
            del e["counts"]["postal_code"]
        self.assertNotIn("CEP", publishing.summary_table(cat))

    def test_coverage_has_every_state_and_the_total(self):
        lines = publishing.coverage_table(counted_catalog()).splitlines()
        self.assertEqual("Geração 2026-10-05-93a54bc6, mapa de 2026-10-05:", lines[0])
        rows = [ln for ln in lines if ln.startswith("| ") and not ln.startswith("| Estado |")]
        self.assertEqual([*sorted(config.STATES), "**Estados**"], [ln.split("|")[1].strip() for ln in rows])
        self.assertIn("| AC | 40.000 | 75% | 500 | 90.000 | 35.000 | 0,9 MB |", rows)
        self.assertTrue(rows[-1].startswith("| **Estados** | 1.040.000 | 75% | 13.500 | 2.430.000 | 945.000 |"))
        self.assertIn("| GO | 0 | — |", publishing.coverage_table(counted_catalog()))  # sem rua não há conta a fazer

    def test_sizes_show_the_extremes_once_and_count_the_base(self):
        text = publishing.sizes_table(counted_catalog())
        names = [ln.split("|")[1].strip() for ln in text.splitlines() if ln.startswith("| ")][1:]
        self.assertEqual(["Base (5.571 municípios, 171 rodovias federais)", "Acre (AC), o menor",
                          "Distrito Federal (DF)", "Goiás (GO)", "São Paulo (SP), o maior",
                          "**Brasil inteiro** (a base e as 27 UFs)"], names)
        self.assertIn("rodovias federais) | 5.742 |", text)
        self.assertIn("27 UFs) | 32.742 |", text)
        cat = counted_catalog()
        cat["states"]["DF"]["bytes"] = 1
        text = publishing.sizes_table(cat)
        self.assertEqual(1, text.count("Distrito Federal"))
        self.assertIn("Distrito Federal (DF), o menor", text)

    def test_the_documents_of_the_repository_are_the_ones_of_the_published_catalog(self):
        cat = json.loads((config.REPO / "catalogo.json").read_text(encoding="utf-8"))
        for name, block, write in publishing.BLOCKS:
            text = (config.REPO / name).read_text(encoding="utf-8")
            self.assertEqual(text, publishing.replace_block(text, block, write(cat)), f"{name}: {block}")


class ReadmeTest(unittest.TestCase):
    def test_replaces_only_between_markers(self):
        text = "antes\n<!-- downloads:start -->\nvelho\n<!-- downloads:end -->\ndepois\n"
        updated = publishing.update_readme(text, "TABELA")
        self.assertEqual("antes\n<!-- downloads:start -->\nTABELA\n<!-- downloads:end -->\ndepois\n", updated)
        self.assertEqual(updated, publishing.update_readme(updated, "TABELA"))

    def test_missing_markers_is_error(self):
        with self.assertRaises(ValueError):
            publishing.update_readme("sem marcadores\n", "TABELA")

    def test_root_readme_has_markers(self):
        text = (config.REPO / "README.md").read_text(encoding="utf-8")
        publishing.update_readme(text, publishing.downloads_table(sample_catalog()))  # não levanta


class RulesTest(unittest.TestCase):
    def test_anonymous_identity(self):
        self.assertIsNone(publishing.identity_problem("14956419+Murkiriel@users.noreply.github.com"))
        self.assertIsNotNone(publishing.identity_problem("alguem@exemplo.com"))


if __name__ == "__main__":
    unittest.main()
