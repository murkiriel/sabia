"""Avisos em issues fixas do repositório: "Geração falhando", "Publicação parada", "Cópias para renovar" e "Fonte fora
do ar".

De 2026-11-04 a 2026-11-10, 12 gerações agendadas falharam (IBGE, DNIT e ANTT não respondiam ao Actions) sem ninguém
saber: o GitHub só manda e-mail para quem editou o cron por último, e só com as notificações de Actions ligadas. Uma
issue notifica quem acompanha o repositório e fica visível na página dele.

O mesmo desenho para todas: falhou, abre a issue (ou comenta nela, se já estiver aberta) com o link da execução; deu
certo, comenta e fecha, se estiver aberta; não houve o que conferir, não faz nada, nem consulta o GitHub.

O job `notify` do workflow gerar chama scripts/alert.py no fim de toda execução agendada:
- "Geração falhando": o interval ou o generate falhou ou foi cancelado (passar do tempo); passou quando o generate
  gerou e publicou.

O workflow vigia, separado, chama scripts/watch.py uma vez por dia, para o que depende só do que está no repositório:
- "Publicação parada": a geração publicada (`built_at` do catalogo.json) tem mais de `STALE_DAYS` dias. Pega o silêncio,
  que a outra não vê: o gerar desligado, com erro no arquivo ou sem disparar, o interval que diz "ainda não" por engano.
  Fica fora do gerar porque um aviso que roda dentro dele cala junto com ele. Lembra uma vez por semana.
- "Cópias para renovar": alguma cópia versionada (IBGE, SNV, rodovias estaduais, ANAC, PRF) passou do limite de
  copies.STALE_DAYS dias. Nada parou e a renovação é à mão, então ela abre uma vez e fica, sem comentários. Fecha
  quando as cópias novas entram no repositório.
- "Fonte fora do ar": a geração publicada leu alguma fonte da última cópia boa, porque ela não respondeu
  (last_good.in_use, pelo índice do repositório). Sem isto, uma geração verde esconderia a fonte perdida até a cópia
  vencer. Também abre uma vez e fica; fecha na primeira geração publicada que lê a fonte de novo.

Só a stdlib e módulos do gerador que também só usam ela no topo: os dois rodam no python3 da máquina, sem instalar as
dependências.
"""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, Optional, Sequence, Tuple

from . import config, copies, last_good, schedule

# A geração é de 29 dias: a próxima já devia ter saído, e mais 6 dias de folga cobrem um agendamento atrasado (7 a
# 8 horas em 2026-11), uma falha que o disparo seguinte conserta e uma fonte que volta depois de alguns dias (a
# geração de 2026-11 saiu com 6 dias de atraso e só avisaria no 7º). Conferido todo dia, o silêncio aparece entre o 35º
# e o 36º dia.
STALE_DAYS = 35

# "In a public repository, scheduled workflows are automatically disabled when no repository activity has occurred in
# 60 days" (docs.github.com, Events that trigger workflows, `schedule`; lido em 2026-12-24): o vigia também.
IDLE_DAYS = 60

# O rótulo das issues; criado na primeira vez que uma abre.
LABEL = "alerta-geracao"
LABEL_DESCRIPTION = "Aviso automático dos workflows gerar e vigia"

# O autor das issues dos avisos, como o gh o escreve: o robô do Actions. O login de uma pessoa não tem barra.
ROBOT = "app/github-actions"

Gh = Callable[[Sequence[str]], Tuple[int, str, str]]


class AlertError(RuntimeError):
    """Um comando do gh falhou; a mensagem traz o comando e o que o gh disse."""


def gh_real(args: Sequence[str]) -> Tuple[int, str, str]:
    """O `gh` de verdade, no repositório do projeto."""
    r = subprocess.run(["gh", *args, "--repo", config.GITHUB_REPO], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def _run(gh: Gh, args: Sequence[str]) -> str:
    code, output, error = gh(list(args))
    if code != 0:
        raise AlertError(f"gh {' '.join(args[:2])} falhou (código {code}): {error.strip() or output.strip()}")
    return output


@dataclass(frozen=True)
class Notice:
    """Uma issue fixa: o título e os textos de abrir, comentar e fechar. `{when}`, `{run_url}` e `{detail}` entram. Sem
    o texto de comentar (`again` vazio), a issue já aberta fica como está. `quiet` é o silêncio mínimo antes de um novo
    comentário; zero comenta a cada falha."""
    title: str
    opening: str
    again: str
    closing: str
    quiet: timedelta = timedelta(0)


GENERATION = Notice(
    "Geração falhando",
    "A geração agendada de {when} falhou: {run_url}\n\n"
    "A release publicada continua valendo. O disparo seguinte tenta de novo (duas vezes por dia); cada nova falha "
    "comenta aqui, e esta issue fecha sozinha na primeira geração agendada que passar. Se a causa for uma fonte que "
    "não responde ao Actions, o log do passo \"Fontes respondem?\" diz qual.",
    "Falhou de novo em {when}: {run_url}",
    "A geração agendada de {when} passou: {run_url}")

STALE = Notice(
    "Publicação parada",
    "Conferido em {when}: {detail}.\n\n"
    f"A geração sai a cada {config.GENERATION_INTERVAL_DAYS} dias, e a última já devia ter saído. O que conferir, "
    "nesta ordem:\n\n"
    f"1. O workflow [gerar]({config.REPOSITORY_URL}/actions/workflows/gerar.yml). Se ele estiver desligado, o botão "
    "\"Enable workflow\" religa o agendamento.\n"
    "2. A última execução agendada dele. Se falhou, o motivo está nela e na issue \"Geração falhando\"; se passou sem "
    "gerar, o job interval diz por quê.\n"
    "3. Se não há execução nos últimos dias, o agendamento do GitHub não disparou. O botão \"Run workflow\", com "
    "\"publish\" marcado, gera e publica na hora.\n\n"
    "Execução que conferiu: {run_url}\n\n"
    "A conferência é diária: enquanto a publicação seguir parada, comenta aqui uma vez por semana, e fecha esta issue "
    "sozinha quando sair uma geração nova.",
    "Segue parada em {when}: {detail} ({run_url})",
    "A geração publicada voltou a ser recente em {when}: {detail} ({run_url})",
    quiet=timedelta(days=6, hours=12))  # uma vez por semana, com folga para o agendamento que atrasa

COPIES = Notice(
    "Cópias para renovar",
    "{detail}\n\nNada parou: a geração segue com elas, mas os dados envelhecem. O comando (na pasta `gerador/`) renova "
    "e imprime as linhas que mudam no `sabia/config.py` e no `README.md` do gerador; depois, os testes e uma geração "
    "local. Execução que conferiu: {run_url}\n\n"
    "Esta issue não recebe comentário a cada conferência e fecha sozinha quando as cópias novas entrarem no "
    "repositório.",
    "",
    "Cópias renovadas, conferido em {when}: {detail} ({run_url})")

SOURCES = Notice(
    "Fonte fora do ar",
    "{detail}\n\nNada parou: a geração saiu com a cópia. Mas, depois do último dia dela, a geração falha de verdade. O "
    "log do passo \"Fontes respondem?\" diz o que a fonte respondeu; se ela passou a recusar o Actions de vez (como o "
    "IBGE, o DNIT, a ANAC e a ANTT em 2026-11), o caminho é a cópia versionada, renovada à mão (`sabia/copies.py`). "
    "Execução que conferiu: {run_url}\n\n"
    "Esta issue não recebe comentário a cada conferência e fecha sozinha na primeira geração publicada que ler a fonte "
    "de novo.",
    "",
    "Conferido em {when}: {detail} ({run_url})")


def outcome(interval: str, generate: str) -> str:
    """'falhou', 'ok' ou 'nada', a partir dos resultados dos jobs (success, failure, cancelled, skipped). O job do aviso
    só roda em execução agendada (o `if` do workflow), e ali 'cancelled' conta como falha: é como termina o job que
    passa do timeout-minutes ("GitHub automatically cancels it"). Pulado (o interval disse "ainda não") não diz nada."""
    if {interval, generate} & {"failure", "cancelled"}:
        return "falhou"
    if generate == "success":
        return "ok"
    return "nada"


def stale_outcome(built_at: Optional[str], now: datetime, last_commit: Optional[datetime] = None) -> Tuple[str, str]:
    """('falhou' ou 'ok', detalhe) para a idade da geração publicada. Sem a data (sem catálogo, ou com um que não dá
    para ler) também é 'falhou': quem baixa os pacotes lê o mesmo arquivo. Com a data do último commit, o detalhe de uma
    publicação parada diz quando o GitHub desliga os agendamentos."""
    try:
        days = (now - schedule.parse_utc(built_at)) / timedelta(days=1)
    except ValueError:
        problem = "o `catalogo.json` publicado não existe ou não tem a data da geração"
    else:
        age = f"a geração publicada é de {built_at} (" + f"{days:.1f}".replace(".", ",") + " dias)"
        if days <= STALE_DAYS:
            return "ok", age
        problem = f"{age}, mais velha que o limite de {STALE_DAYS} dias"
    if last_commit is not None:
        off = (last_commit + timedelta(days=IDLE_DAYS)).strftime("%Y-%m-%d")
        problem += (f". Sem nenhum commit no repositório até {off} ({IDLE_DAYS} dias depois do último), o GitHub "
                    "desliga todos os agendamentos, o desta conferência também, e nada mais avisa")
    return "falhou", problem


def copies_outcome(today: str) -> Tuple[str, str]:
    """('falhou' ou 'ok', detalhe) para a idade das cópias versionadas em `today` (AAAA-MM-DD): cada cópia velha numa
    linha da lista; em dia, até quando elas valem."""
    old = copies.stale(today)
    if old:
        return "falhou", "\n".join(f"- {text}" for text in old)
    return "ok", f"nenhuma cópia tem mais de {copies.STALE_DAYS} dias até {copies.renew_by()}"


def sources_outcome() -> Tuple[str, str]:
    """('falhou', 'ok' ou 'nada', detalhe) para as fontes que a geração publicada leu da última cópia boa. Sem o índice
    das cópias (nenhuma publicação ainda o gravou), 'nada'."""
    if not last_good.load():
        return "nada", "ainda não há índice das últimas cópias boas"
    used = last_good.in_use()
    if used:
        return "falhou", "\n".join(f"- {text}" for text in used)
    return "ok", "a geração publicada leu todas as fontes na hora"


def open_issue(gh: Gh, title: str) -> Optional[Dict[str, Any]]:
    """A issue aberta pelo robô com o título exato (`number` e `updatedAt`), ou None. O repositório é público: a de
    outra pessoa, com o mesmo título, calaria o aviso. A lista, e não a busca, que demora a ver issue nova; e o autor
    é conferido aqui, porque o `--app` do gh não acha as do robô (2026-12-28)."""
    issues = json.loads(_run(gh, ["issue", "list", "--state", "open", "--limit", "1000",
                                  "--json", "number,title,updatedAt,author"]))
    found = [i for i in issues if i.get("title") == title and (i.get("author") or {}).get("login") == ROBOT]
    return min(found, key=lambda i: i["number"]) if found else None


def _ensure_label(gh: Gh) -> bool:
    """Cria o rótulo (ou atualiza, se já existe). False se o gh recusou: a issue abre sem rótulo, que o aviso vale
    mais que o enfeite."""
    code, _, _ = gh(["label", "create", LABEL, "--description", LABEL_DESCRIPTION, "--color", "B60205", "--force"])
    return code == 0


def sync(gh: Gh, result: str, run_url: str, now: datetime, notice: Notice = GENERATION, detail: str = "") -> str:
    """Põe a issue de `notice` de acordo com o resultado. Devolve o que fez: aberta, comentada, já aberta (a que não
    recebe comentário), avisada há pouco (dentro do silêncio dela), fechada ou nada."""
    if result not in ("falhou", "ok"):
        return "nada"
    text = dict(when=now.strftime("%Y-%m-%d %H:%M UTC"), run_url=run_url, detail=detail)
    issue = open_issue(gh, notice.title)
    if result == "falhou":
        if issue is None:
            create = ["issue", "create", "--title", notice.title, "--body", notice.opening.format(**text)]
            if _ensure_label(gh):
                create += ["--label", LABEL]
            _run(gh, create)
            return "aberta"
        if not notice.again:
            return "já aberta"
        if notice.quiet and now - schedule.parse_utc(issue["updatedAt"]) < notice.quiet:
            return "avisada há pouco"
        _run(gh, ["issue", "comment", str(issue["number"]), "--body", notice.again.format(**text)])
        return "comentada"
    if issue is None:
        return "nada"
    _run(gh, ["issue", "close", str(issue["number"]), "--comment", notice.closing.format(**text)])
    return "fechada"
