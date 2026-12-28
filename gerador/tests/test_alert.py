"""Os avisos em issues (sabia/alert.py, scripts/alert.py e scripts/watch.py), com um `gh` falso em memória: NENHUM teste
aqui chama o GitHub nem o programa gh."""
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

GENERATOR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(GENERATOR))
from sabia import alert, config, copies  # noqa: E402

RUN = "https://github.com/x/y/actions/runs/1"
BUILT = "2026-11-10T07:10:00Z"


def utc(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


NOW = utc("2026-12-09T14:50:00Z")


class FakeGh:
    """O `gh` com as issues numa lista: guarda cada chamada e responde como o gh responderia. `now` é o relógio do
    GitHub, que marca quando cada issue mudou. As de `open_titles` são do robô do Actions, como o gh o escreve."""

    def __init__(self, open_titles=(), fail_on=None, label_ok=True, now=NOW):
        self.issues = {i + 1: t for i, t in enumerate(open_titles)}
        self.authors = {n: "app/github-actions" for n in self.issues}
        self.now = now
        self.updated = {n: now for n in self.issues}
        self.calls = []
        self.fail_on = fail_on
        self.label_ok = label_ok

    def visitor(self, title):
        """Uma issue aberta por uma pessoa qualquer: o repositório é público."""
        number = max(self.issues, default=0) + 1
        self.issues[number], self.authors[number], self.updated[number] = title, "visitante", self.now
        return number

    def __call__(self, args):
        args = list(args)
        self.calls.append(args)
        if self.fail_on and args[:2] == self.fail_on:
            return 1, "", "HTTP 403"
        if args[:2] == ["issue", "list"]:
            fields = args[args.index("--json") + 1].split(",")
            newest = sorted(self.issues, reverse=True)[:int(args[args.index("--limit") + 1])]   # a ordem do gh
            return 0, json.dumps([{k: v for k, v in {
                "number": n, "title": self.issues[n], "updatedAt": self.updated[n].strftime("%Y-%m-%dT%H:%M:%SZ"),
                "author": {"is_bot": "/" in self.authors[n], "login": self.authors[n]}}.items() if k in fields}
                                  for n in newest]), ""
        if args[:2] == ["label", "create"]:
            return (0 if self.label_ok else 1), "", ""
        if args[:2] == ["issue", "create"]:
            number = max(self.issues, default=0) + 1
            self.issues[number] = args[args.index("--title") + 1]
            self.authors[number] = "app/github-actions"
            self.updated[number] = self.now
        if args[:2] == ["issue", "comment"]:
            self.updated[int(args[2])] = self.now
        if args[:2] == ["issue", "close"]:
            del self.issues[int(args[2])]
        return 0, "", ""

    def verbs(self):
        return [" ".join(c[:2]) for c in self.calls]

    def said(self, verb):
        """O texto de cada chamada `verb` (issue create, issue comment ou issue close)."""
        option = "--comment" if verb == "issue close" else "--body"
        return [c[c.index(option) + 1] for c in self.calls if " ".join(c[:2]) == verb]


class OutcomeTest(unittest.TestCase):
    def test_generate_failure_or_interval_failure_is_a_failure(self):
        self.assertEqual("falhou", alert.outcome("success", "failure"))
        self.assertEqual("falhou", alert.outcome("failure", "skipped"))

    def test_published_generation_is_ok(self):
        self.assertEqual("ok", alert.outcome("success", "success"))

    def test_not_due_says_nothing(self):
        self.assertEqual("nada", alert.outcome("success", "skipped"))

    def test_cancelled_is_how_a_job_that_ran_out_of_time_ends(self):
        """O aviso só roda em execução agendada: o cancelamento à mão de um disparo à mão nem chega aqui."""
        self.assertEqual("falhou", alert.outcome("success", "cancelled"))
        self.assertEqual("falhou", alert.outcome("cancelled", "skipped"))


class StaleTest(unittest.TestCase):
    def test_limit_is_the_cycle_plus_six_days(self):
        self.assertEqual(35, alert.STALE_DAYS)

    def stale(self, **delta):
        return alert.stale_outcome(BUILT, utc(BUILT) + timedelta(**delta))

    def test_up_to_35_days_is_ok(self):
        self.assertEqual("ok", self.stale(days=29)[0])
        self.assertEqual("ok", self.stale(days=35)[0])

    def test_over_35_days_fails_and_says_how_old(self):
        result, detail = self.stale(days=35, hours=1)
        self.assertEqual("falhou", result)
        self.assertIn("(35,0 dias)", detail)
        self.assertIn("limite de 35 dias", detail)
        self.assertIn(BUILT, detail)

    def test_a_catalog_without_a_date_is_a_failure(self):
        """Quem baixa os pacotes lê o mesmo arquivo: sumido ou ilegível, a publicação está quebrada."""
        for built_at in (None, "", "ontem"):
            result, detail = alert.stale_outcome(built_at, utc(BUILT))
            self.assertEqual("falhou", result, built_at)
            self.assertIn("catalogo.json", detail)

    def test_says_when_github_turns_the_schedules_off(self):
        """60 dias depois do último commit. Só na falha: em dia, a data não interessa a ninguém."""
        commit = utc("2026-11-12T10:00:00Z")
        self.assertIn("2027-01-11 (60 dias", alert.stale_outcome(BUILT, utc(BUILT) + timedelta(days=36), commit)[1])
        self.assertIn("2027-01-11 (60 dias", alert.stale_outcome(None, utc(BUILT), commit)[1])
        self.assertNotIn("60 dias", alert.stale_outcome(BUILT, utc(BUILT) + timedelta(days=30), commit)[1])

    def test_the_issue_opens_well_before_the_schedules_go_off(self):
        self.assertGreaterEqual(alert.IDLE_DAYS - alert.STALE_DAYS, 21)  # três lembretes semanais, pelo menos


def copies_of(day):
    """As cópias versionadas todas do dia `day`: os testes não mudam quando elas são renovadas."""
    return mock.patch.multiple(config, **{constant: day for constant, _ in copies.DATES})


class CopiesOutcomeTest(unittest.TestCase):
    def test_up_to_the_limit_is_ok_and_says_until_when(self):
        with copies_of("2026-11-10"):
            result, detail = alert.copies_outcome("2027-03-10")  # 120 dias
        self.assertEqual("ok", result)
        self.assertIn("2027-03-10", detail)

    def test_over_the_limit_lists_every_old_copy(self):
        with copies_of("2026-11-10"):
            result, detail = alert.copies_outcome("2027-03-11")
        self.assertEqual("falhou", result)
        self.assertEqual(len(copies.DATES), len(detail.splitlines()))
        for line in detail.splitlines():
            self.assertTrue(line.startswith("- a cópia "), line)
            self.assertIn("121 dias", line)


class SyncTest(unittest.TestCase):
    def sync(self, gh, result, notice=alert.GENERATION, detail=""):
        return alert.sync(gh, result, RUN, gh.now, notice, detail)

    def test_failure_opens_the_issue_with_the_run_link_and_the_label(self):
        gh = FakeGh()
        self.assertEqual("aberta", self.sync(gh, "falhou"))
        create = gh.calls[-1]
        self.assertEqual(["issue", "create"], create[:2])
        self.assertEqual("Geração falhando", create[create.index("--title") + 1])
        self.assertIn(RUN, create[create.index("--body") + 1])
        self.assertIn("2026-12-09 14:50 UTC", create[create.index("--body") + 1])
        self.assertEqual(alert.LABEL, create[create.index("--label") + 1])
        self.assertEqual(["label create", "issue create"], [v for v in gh.verbs() if v != "issue list"])

    def test_failure_without_the_label_still_opens_the_issue(self):
        gh = FakeGh(label_ok=False)
        self.assertEqual("aberta", self.sync(gh, "falhou"))
        self.assertNotIn("--label", gh.calls[-1])

    def test_failure_with_the_issue_open_only_comments(self):
        gh = FakeGh(["Geração falhando"])
        self.assertEqual("comentada", self.sync(gh, "falhou"))
        self.assertEqual(["issue list", "issue comment"], gh.verbs())
        self.assertEqual("1", gh.calls[-1][2])
        self.assertIn(RUN, gh.calls[-1][-1])

    def test_ok_closes_the_open_issue(self):
        gh = FakeGh(["outra", "Geração falhando"])
        self.assertEqual("fechada", self.sync(gh, "ok"))
        self.assertEqual({1: "outra"}, gh.issues)
        self.assertIn(RUN, gh.calls[-1][-1])

    def test_ok_without_an_open_issue_does_nothing(self):
        gh = FakeGh(["outra"])
        self.assertEqual("nada", self.sync(gh, "ok"))
        self.assertEqual(["issue list"], gh.verbs())

    def test_nothing_to_check_never_calls_github(self):
        gh = FakeGh()
        self.assertEqual("nada", self.sync(gh, "nada"))
        self.assertEqual([], gh.calls)

    def test_title_must_match_exactly(self):
        gh = FakeGh(["Geração falhando em SP", "geração falhando"])
        self.assertEqual("aberta", self.sync(gh, "falhou"))

    def test_an_issue_with_the_same_title_opened_by_someone_else_is_left_alone(self):
        """O repositório é público: qualquer pessoa abre uma issue com este título. O robô comentava nela em vez de
        abrir a dele, e a fechava quando a geração passava."""
        gh = FakeGh()
        other = gh.visitor("Geração falhando")
        self.assertEqual("nada", self.sync(gh, "ok"))
        self.assertEqual("aberta", self.sync(gh, "falhou"))
        self.assertEqual("comentada", self.sync(gh, "falhou"))
        self.assertEqual("fechada", self.sync(gh, "ok"))
        self.assertEqual({other: "Geração falhando"}, gh.issues)
        self.assertNotIn(str(other), [c[2] for c in gh.calls if c[:2] in (["issue", "comment"], ["issue", "close"])])

    def test_hundreds_of_issues_do_not_hide_the_one_of_the_robot(self):
        gh = FakeGh(["Geração falhando"])
        for n in range(300):
            gh.visitor(f"Geração falhando {n}")
        self.assertEqual("comentada", self.sync(gh, "falhou"))
        self.assertEqual("fechada", self.sync(gh, "ok"))

    def test_the_two_issues_are_independent(self):
        gh = FakeGh(["Publicação parada"])
        self.assertEqual("aberta", self.sync(gh, "falhou"))
        self.assertEqual("fechada", self.sync(gh, "ok", alert.STALE, "a geração publicada é de x (1,0 dias)"))
        self.assertEqual(["Geração falhando"], list(gh.issues.values()))

    def test_stale_text_carries_the_detail(self):
        gh = FakeGh()
        self.sync(gh, "falhou", alert.STALE, "a geração publicada é de X (40,0 dias)")
        self.assertIn("a geração publicada é de X (40,0 dias)", gh.calls[-1][gh.calls[-1].index("--body") + 1])

    def test_every_failed_generation_comments(self):
        gh = FakeGh(["Geração falhando"])
        self.assertEqual("comentada", self.sync(gh, "falhou"))
        gh.now += timedelta(hours=6)
        self.assertEqual("comentada", self.sync(gh, "falhou"))

    def test_a_stale_publication_comments_once_a_week(self):
        gh = FakeGh()
        self.assertEqual("aberta", self.sync(gh, "falhou", alert.STALE, "velha"))
        gh.now += timedelta(days=6, hours=11)
        self.assertEqual("avisada há pouco", self.sync(gh, "falhou", alert.STALE, "velha"))
        gh.now += timedelta(hours=1)
        self.assertEqual("comentada", self.sync(gh, "falhou", alert.STALE, "velha"))
        gh.now += timedelta(days=1)
        self.assertEqual("avisada há pouco", self.sync(gh, "falhou", alert.STALE, "velha"))
        self.assertEqual("fechada", self.sync(gh, "ok", alert.STALE, "nova"))  # fechar não espera o silêncio

    def test_old_copies_open_once_and_never_comment(self):
        """Uma conferência por dia, por semanas, até alguém renovar: comentar em cada uma seria só barulho."""
        gh = FakeGh()
        self.assertEqual("aberta", self.sync(gh, "falhou", alert.COPIES, "- a cópia X é de 2026-11-10"))
        body = gh.calls[-1][gh.calls[-1].index("--body") + 1]
        self.assertIn("- a cópia X é de 2026-11-10", body)
        self.assertIn(RUN, body)
        self.assertEqual("já aberta", self.sync(gh, "falhou", alert.COPIES, "- a cópia X é de 2026-11-10"))
        self.assertNotIn("issue comment", gh.verbs())
        self.assertEqual("fechada", self.sync(gh, "ok", alert.COPIES, "nenhuma cópia tem mais de 120 dias"))
        self.assertEqual({}, gh.issues)

    def test_gh_error_names_the_command_and_what_it_said(self):
        with self.assertRaises(alert.AlertError) as cm:
            self.sync(FakeGh(fail_on=["issue", "list"]), "falhou")
        self.assertIn("gh issue list", str(cm.exception))
        self.assertIn("403", str(cm.exception))

    def test_texts_are_anonymous_and_fill_every_placeholder(self):
        for notice in (alert.GENERATION, alert.STALE, alert.COPIES, alert.SOURCES):
            for text in (notice.opening, notice.again, notice.closing):
                self.assertNotIn("{", text.format(when="a", run_url="b", detail="c"))


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"{name}_script", GENERATOR / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def runs_without_the_dependencies(name):
    """Roda `scripts/<name>.py --help` com as dependências do gerador bloqueadas; devolve o processo terminado."""
    code = ("import runpy, sys\n"
            "for name in ('osmium', 'shapely', 'zstandard', 'pyarrow', 'numpy'):\n"
            "    sys.modules[name] = None\n"  # importar qualquer um vira ImportError
            f"sys.argv = ['{name}.py', '--help']\n"
            f"runpy.run_path({str(GENERATOR / 'scripts' / (name + '.py'))!r}, run_name='__main__')\n")
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, encoding="utf-8")


class AlertScriptTest(unittest.TestCase):
    """scripts/alert.py, do job notify do gerar: só a issue da geração que falhou."""

    def run_script(self, gh, interval="success", generate="skipped"):
        out = io.StringIO()
        with redirect_stdout(out):
            load_script("alert").main(["--interval", interval, "--generate", generate, "--run-url", RUN], gh=gh,
                                      now=gh.now)
        return out.getvalue()

    def test_failure_opens_and_a_published_generation_closes(self):
        gh = FakeGh()
        self.assertIn("aberta", self.run_script(gh, generate="failure"))
        self.assertEqual(["Geração falhando"], list(gh.issues.values()))
        self.assertIn("fechada", self.run_script(gh, generate="success"))
        self.assertEqual({}, gh.issues)

    def test_not_due_does_not_even_ask_github(self):
        gh = FakeGh(["Geração falhando", "Publicação parada"])
        self.run_script(gh)
        self.assertEqual([], gh.calls)

    def test_the_other_issues_are_not_its_business(self):
        gh = FakeGh(["Publicação parada", "Cópias para renovar", "Fonte fora do ar"])
        self.run_script(gh, generate="success")
        self.assertEqual(3, len(gh.issues))

    def test_runs_without_the_dependencies_of_the_generator(self):
        r = runs_without_the_dependencies("alert")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("--interval", r.stdout)


class WatchScriptTest(unittest.TestCase):
    """scripts/watch.py, do workflow vigia: uma conferência por dia, com o relógio e o GitHub falsos."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.catalog = Path(self._tmp.name) / "catalogo.json"
        self.script = load_script("watch")

    def tearDown(self):
        self._tmp.cleanup()

    def watch(self, gh, built_at=BUILT, copies_day=None, last_commit=None):
        """Uma conferência no dia `gh.now`. As cópias ficam em dia, salvo se o teste disser o dia delas."""
        self.catalog.write_text(json.dumps({"built_at": built_at}), encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out), copies_of(copies_day or gh.now.strftime("%Y-%m-%d")):
            self.script.main(["--run-url", RUN, "--catalog", str(self.catalog)], gh=gh, now=gh.now,
                             commit_date=lambda: last_commit)
        return out.getvalue()

    def test_the_normal_life_never_opens_the_issue(self):
        """Uma geração a cada 29 dias, publicada até 5 dias depois, por um ano: nenhuma issue."""
        gh = FakeGh(now=utc("2026-01-01T21:23:00Z"))
        built = utc("2026-01-01T08:20:00Z")
        for day in range(365):
            if day and day % 34 == 0:
                built = utc("2026-01-01T08:20:00Z") + timedelta(days=day)
            gh.now = utc("2026-01-01T21:23:00Z") + timedelta(days=day)
            self.watch(gh, built.strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.assertEqual({"issue list"}, set(gh.verbs()))

    def test_a_silent_generator_opens_the_issue_on_the_36th_day_and_reminds_every_week(self):
        """O gerar desligado, com a conferência diária: abre quando passa de 35 dias, comenta de 7 em 7 dias e fecha
        com a geração nova."""
        start = utc("2026-11-10T21:23:00Z")
        gh = FakeGh(now=start)
        opened, reminded = None, []
        for day in range(60):
            gh.now = start + timedelta(days=day)
            before = len(gh.calls)
            self.watch(gh, last_commit=utc(BUILT))
            verbs = gh.verbs()[before:]
            if "issue create" in verbs:
                self.assertIsNone(opened, "a issue abriu duas vezes")
                opened = day
            if "issue comment" in verbs:
                reminded.append(day)
        self.assertEqual(35, opened)  # 35 dias e 14 horas depois da geração
        self.assertEqual([42, 49, 56], reminded)
        self.assertIn("2027-01-09 (60 dias", gh.said("issue create")[0])
        self.assertIn("actions/workflows/gerar.yml", gh.said("issue create")[0])
        self.watch(gh, gh.now.strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.assertEqual({}, gh.issues)

    def test_someone_else_cannot_silence_the_watch(self):
        """Uma issue alheia com o título do vigia, com um comentário por dia, fazia cada conferência dizer "avisada há
        pouco"; e a de cópias velhas, "já aberta"."""
        start = utc("2026-11-10T21:23:00Z")
        gh = FakeGh(now=start)
        others = [gh.visitor("Publicação parada"), gh.visitor("Cópias para renovar")]
        for day in range(34, 38):
            gh.now = start + timedelta(days=day)
            gh.updated.update({n: gh.now for n in others})
            self.watch(gh, copies_day="2026-08-10")
        self.assertEqual(["Cópias para renovar", "Publicação parada"],
                         sorted(gh.issues[n] for n, who in gh.authors.items() if who == "app/github-actions"))

    def test_a_missing_or_broken_catalog_opens_the_issue(self):
        for content in (None, "{", "[]", "{}"):
            gh = FakeGh()
            self.catalog.unlink(missing_ok=True)
            if content is not None:
                self.catalog.write_text(content, encoding="utf-8")
            with redirect_stdout(io.StringIO()), copies_of("2026-12-09"):
                self.script.main(["--run-url", RUN, "--catalog", str(self.catalog)], gh=gh, now=gh.now,
                                 commit_date=lambda: None)
            self.assertEqual(["Publicação parada"], list(gh.issues.values()), content)

    def test_old_copies_open_their_issue_and_new_ones_close_it(self):
        gh = FakeGh()
        self.watch(gh, copies_day="2026-08-10")  # 121 dias
        self.assertEqual(["Cópias para renovar"], list(gh.issues.values()))
        self.watch(gh, copies_day="2026-12-09")
        self.assertEqual({}, gh.issues)

    def test_a_source_read_from_the_last_good_copy_opens_its_issue(self):
        """O índice das últimas cópias boas diz que a geração publicada não leu a fonte; a geração seguinte leu."""
        index = Path(self._tmp.name) / "fontes-ultima.json"
        entry = {"asset": "x", "sha256": "0", "url": "u", "date": "2026-11-10", "downloaded_at": "2026-11-10T07:00:00Z"}
        gh = FakeGh()
        with mock.patch.object(config, "LAST_GOOD_INDEX", index):
            for used, expected in (({"used_by": "2026-12-09-abcdef12"}, ["Fonte fora do ar"]), ({}, [])):
                index.write_text(json.dumps({"files": {"anp_postos.json": {**entry, **used}}}), encoding="utf-8")
                self.watch(gh)
                self.assertEqual(expected, list(gh.issues.values()))
        self.assertIn("os postos da ANP: a geração publicada 2026-12-09-abcdef12 usou a cópia de 2026-11-10",
                      gh.said("issue create")[0])

    def test_a_failing_generation_is_not_its_business(self):
        gh = FakeGh(["Geração falhando"])
        self.watch(gh)
        self.assertEqual(["Geração falhando"], list(gh.issues.values()))

    def test_a_gh_error_in_one_issue_does_not_stop_the_others_but_fails_the_job(self):
        gh = FakeGh(["Publicação parada"], fail_on=["issue", "comment"], now=utc(BUILT) + timedelta(days=50))
        gh.updated[1] = utc(BUILT) + timedelta(days=40)
        with self.assertRaises(SystemExit):
            self.watch(gh, copies_day="2026-08-10")
        self.assertEqual({"Publicação parada", "Cópias para renovar"}, set(gh.issues.values()))

    def test_last_commit_of_a_checkout(self):
        """A data vem do git do checkout; fora de um repositório, o aviso sai sem ela."""
        self.assertIsNone(self.script.last_commit(Path(self._tmp.name)))
        when = "2026-11-12T10:00:00Z"
        repo = Path(self._tmp.name) / "repo"
        repo.mkdir()
        git = ["git", "-c", "user.name=teste", "-c", "user.email=teste@example.com", "-c", "commit.gpgsign=false"]
        for command in (["init", "--quiet"], ["commit", "--quiet", "--allow-empty", "--message", "x"]):
            subprocess.run([*git, *command], cwd=repo, check=True, capture_output=True,
                           env={**os.environ, "GIT_COMMITTER_DATE": when, "GIT_AUTHOR_DATE": when})
        self.assertEqual(utc(when), self.script.last_commit(repo))

    def test_runs_without_the_dependencies_of_the_generator(self):
        r = runs_without_the_dependencies("watch")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("--run-url", r.stdout)


if __name__ == "__main__":
    unittest.main()
