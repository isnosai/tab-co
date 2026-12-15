#!/usr/bin/env python3
"""Fill the generated blocks of site/index.html from the repository's own data,
and check the copy typed by hand against the same data.

Every number drawn or checked by this script comes from:
  - docs/taxonomia.md        (areas and their v1.0 targets: the "Areas" table)
  - tasks/**/task.json       (criteria and instructions per task)
  - tasks/**/metadata.co.json and documents/  (status, issues, hours, documents)
  - reviews/adversarial/*-pilot-rN.md         (review rounds and their verdicts)

Usage, from the repository root:
  python3 site/charts.py           regenerate the <!-- gen:NAME --> blocks; write the page only if the
                                   typed copy also matches (otherwise write nothing and fail)
  python3 site/charts.py --check   write nothing; fail if a block is stale or the typed copy is wrong

What the check covers, in ES and EN (and nothing else):
  - counts typed in the copy: criteria per case and in total, documents, the e-mails of the close
    case, problems, the trap situations, the words of the request, hours, review rounds and the
    run of clean rounds (read from each log's "Verdict: N blockers, M majors" line), public cases,
    flagged criteria and the rows that depend on them, areas, the v1.0 target, the ~30 % public share,
    and the hero list's aria-label;
  - that the public, non-retired cases are exactly the two the page describes, and that they are all
    drafts while the copy calls them drafts;
  - that both quoted requests equal their task's instructions;
  - for every issue row of both cases: the severity dots and label, the document chips (ES and EN
    labels) and which rows are marked «por confirmar».
Not checked: COP amounts, percentages, article numbers, the round 3 scores (24/24, 25/25), «Dos errores
de registro», «6 en la ronda 4 y 1 en la 5», and any count typed in a new place until it is added below.
Standard library only.
"""
from __future__ import annotations

import html
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "site" / "index.html"
TAXONOMY = ROOT / "docs" / "taxonomia.md"
TASKS = ROOT / "tasks"
REVIEWS = ROOT / "reviews" / "adversarial"

# The two cases the page describes, and the order of their issue rows on the page.
CLOSE = "financial-close/conciliar-bancos-y-ajustar-cierre-mensual/escenario-01"
VAT = "tax/liquidar-iva-bimestral-con-prorrateo/escenario-01"
ROWS = {
    CLOSE: ["I-01", "I-02", "I-03", "I-04", "I-05", "I-06", "I-10", "I-07", "I-08", "I-09"],
    VAT: ["I-04", "I-10", "I-03", "I-01", "I-02", "I-06", "I-07", "I-09", "I-05", "I-08"],
}
# Issues the page shows as routine items, not problems (title asserted, so a renumbering fails).
ROUTINE = {CLOSE: {"I-08": "Partidas conciliatorias legítimas"}, VAT: {}}
DOTS = {"critica": 4, "alta": 3, "media": 2, "baja": 1, "ninguna": 0}
# Severity label shown on each row (ES, EN); a ROUTINE row adds ROUTINE_LABEL.
LABELS = {"critica": ("Crítica", "Critical"), "alta": ("Alta", "High"), "media": ("Media", "Medium"),
          "baja": ("Baja", "Low"), "ninguna": ("Trampa", "Trap")}
ROUTINE_LABEL = (" · partida normal", " · routine item")
# Rows marked «por confirmar»: issue -> the flagged criterion it depends on.
CONFIRM_ROWS = {CLOSE: {}, VAT: {"I-04": "C-019", "I-02": "C-002"}}
# Chip label (ES) -> (chip label EN, start of the document's file name).
CHIPS = {
    "Extracto del banco": ("Bank statement", "extracto-banco-"),
    "Auxiliar de bancos": ("Bank ledger", "auxiliar-cuenta-"),
    "Conciliación de octubre": ("October reconciliation", "conciliacion-bancaria-octubre-"),
    "Control de chequera": ("Checkbook log", "control-chequera-"),
    "Relación de pagos": ("Payment list", "relacion-pagos-"),
    "Cartera por cliente": ("Receivables by customer", "cartera-por-cliente-"),
    "Correo de cartera": ("Receivables email", "correo-cartera-"),
    "Plan de cuentas": ("Chart of accounts", "plan-de-cuentas-"),
    "Política contable": ("Accounting policy", "politica-contable-"),
    "Libro de compras": ("Purchase ledger", "libro-compras-"),
    "Libro de ventas": ("Sales ledger", "libro-ventas-"),
    "Soportes de facturas": ("Invoice copies", "soportes-facturas-"),
    "Inmuebles y su uso": ("Properties and their use", "inmuebles-y-uso-"),
    "Certificados de retenciones": ("Withholding certificates", "certificados-retenciones-"),
    "Correo del gerente general": ("General manager’s email", "correo-gerente-general-"),
    "Correo del gerente financiero": ("Finance manager’s email", "correo-gerente-financiero-"),
}
WORDS_ES = {2: "dos", 3: "tres", 4: "cuatro", 5: "cinco", 6: "seis", 7: "siete", 8: "ocho", 9: "nueve", 10: "diez"}
WORDS_EN = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten"}
PUBLIC_SHARE = 0.3  # docs/taxonomia.md: "A matching dev set of roughly 30% of that size stays public."

# English names for the areas of docs/taxonomia.md (the Spanish names are read from the table).
AREA_EN = {
    "financial-close": "Month-end close",
    "financial-reporting": "Financial statements and disclosures",
    "tax": "National taxes",
    "local-tax": "Local taxes",
    "payroll": "Payroll and social security",
    "e-invoicing": "E-invoicing and support documents",
    "audit-assurance": "Statutory audit and assurance",
    "fixed-assets-leases": "Fixed assets and leases",
    "inventory-costing": "Inventory and costing",
    "treasury-cash": "Treasury and cash flow",
    "deferred-tax": "Deferred tax and tax reconciliation",
    "foreign-currency": "Foreign currency and exchange",
}


def bi(es: str, en: str) -> str:
    return f'<span class="es">{es}</span><span class="en">{en}</span>'


def cifra(n: int | str) -> str:
    return f'<span class="cifra">{n}</span>'


def word(n: int, lang: str) -> str:
    table = WORDS_ES if lang == "es" else WORDS_EN
    if n not in table:
        raise SystemExit(f"charts.py: add the word for {n} to WORDS_{lang.upper()} and rewrite the copy")
    return table[n]


def squares(n: int, ok: int) -> str:
    return "<i></i>" * ok + '<i class="f"></i>' * (n - ok)


def load(task: str) -> tuple[dict, dict, list[str]]:
    d = TASKS / task
    t = json.loads((d / "task.json").read_text(encoding="utf-8"))
    m = json.loads((d / "metadata.co.json").read_text(encoding="utf-8"))
    docs = sorted(p.name for p in (d / "documents").iterdir() if not p.name.startswith("."))
    return t, m, docs


def problems(task: str, meta: dict) -> int:
    for iid, title in ROUTINE[task].items():
        got = next((i for i in meta["issues"] if i["id"] == iid), None)
        if got is None or not got.get("title", "").startswith(title):
            raise SystemExit(f"{task}: ROUTINE expects {iid} to be «{title}…»; update ROUTINE and the page")
    return sum(1 for i in meta["issues"] if i["severity"] != "ninguna" and i["id"] not in ROUTINE[task])


def areas_from_taxonomy() -> list[tuple[str, str, int]]:
    """(slug, Spanish name, v1.0 target) for each row of the "## Areas" table, in its order."""
    text = TAXONOMY.read_text(encoding="utf-8")
    section = text.split("## Areas", 1)[1].split("\n## ", 1)[0]
    rows = []
    for line in section.splitlines():
        m = re.match(r"\|\s*`([a-z-]+)`\s*\|\s*([^|]+?)\s*\|[^|]*\|\s*(\d+)\s*\|\s*$", line)
        if m:
            rows.append((m.group(1), m.group(2), int(m.group(3))))
    total = re.search(r"\|\s*\*\*Total\*\*\s*\|[^|]*\|[^|]*\|\s*\*\*(\d+)\*\*\s*\|", section)
    if not rows or not total or sum(t for _, _, t in rows) != int(total.group(1)):
        raise SystemExit("docs/taxonomia.md: the Areas table changed shape or its total does not add up")
    unknown = [s for s, _, _ in rows if s not in AREA_EN]
    if unknown:
        raise SystemExit(f"add an English name to AREA_EN for: {', '.join(unknown)}")
    return rows


def public_list() -> list[tuple[str, str]]:
    """(task id, status) of every public task, retired tasks left out.

    Finds task.json at any depth, like the validator; fails on a task outside <area>/<task>/<scenario>/
    or in an area that is not in the taxonomy."""
    slugs = {s for s, _, _ in areas_from_taxonomy()}
    out = []
    for p in sorted(TASKS.rglob("task.json")):
        parts = p.relative_to(TASKS).parts
        if len(parts) != 4:
            raise SystemExit(f"{p.relative_to(ROOT)}: expected tasks/<area>/<task>/<scenario>/task.json")
        if parts[0] not in slugs:
            raise SystemExit(f"{p.relative_to(ROOT)}: area {parts[0]!r} is not in the docs/taxonomia.md Areas table")
        status = json.loads((p.parent / "metadata.co.json").read_text(encoding="utf-8"))["status"]
        if status != "retired":
            out.append(("/".join(parts[:3]), status))
    return out


def public_tasks() -> dict[str, list[str]]:
    """Statuses of the public tasks per area slug, retired tasks left out."""
    out: dict[str, list[str]] = {}
    for tid, status in public_list():
        out.setdefault(tid.split("/", 1)[0], []).append(status)
    return out


def review_rounds() -> tuple[int, int]:
    """(number of pilot review rounds, first round of the trailing run with no blocker and no major).

    Rounds are reviews/adversarial/*-pilot-rN.md, numbered 1..N with none missing. A round is clean when
    every "Verdict: N blockers, M majors" line of its log says 0 and 0; a log with no such line counts as
    not clean, and the newest log must have one."""
    logs = {}
    for p in REVIEWS.glob("*.md"):
        m = re.search(r"-pilot-r(\d+)\.md$", p.name)
        if m:
            if int(m.group(1)) in logs:
                raise SystemExit(f"two logs for pilot round {m.group(1)}")
            logs[int(m.group(1))] = p
    n = len(logs)
    if sorted(logs) != list(range(1, n + 1)):
        raise SystemExit(f"pilot round logs are not numbered 1..{n}: {sorted(logs)}")
    verdicts = {}
    for k, p in logs.items():
        found = re.findall(r"Verdict: (\d+) blockers?, (\d+) majors?", p.read_text(encoding="utf-8"))
        verdicts[k] = bool(found) and all(b == "0" and m == "0" for b, m in found)
        if k == n and not found:
            raise SystemExit(f"{p.relative_to(ROOT)}: the newest round log has no «Verdict: N blockers, M majors» line")
    first_clean = n + 1
    while first_clean > 1 and verdicts[first_clean - 1]:
        first_clean -= 1
    return n, first_clean


def gen_todo_o_nada() -> str:
    n = len(load(CLOSE)[0]["criteria"])
    return f'<span class="cuadros grande" style="--n:{n}" aria-hidden="true">{squares(n, n - 1)}</span>'


STATUS_TAG = {
    "draft": ("piloto público{s}, en borrador", "public draft pilot case{s}"),
    "in_review": ("público{s}, en revisión", "public case{s} in review"),
    "validated": ("público{s} validado{s}", "validated public case{s}"),
}


def pilot_tag(statuses: list[str]) -> str:
    """The public cases of an area. They are practice (dev) cases: they never count toward the private target."""
    parts_es, parts_en = [], []
    unknown = sorted(set(statuses) - set(STATUS_TAG))
    if unknown:
        raise SystemExit(f"status {unknown} has no tag in STATUS_TAG")
    for st, k in sorted(Counter(statuses).items(), key=lambda x: list(STATUS_TAG).index(x[0])):
        s = "s" if k > 1 else ""
        es, en = STATUS_TAG[st]
        parts_es.append(f"{cifra(k)} caso{s} {es.format(s=s)}")
        en_text = en.format(s=s)
        parts_en.append(f"{cifra(k)} {en_text}")
    if not parts_es:
        return ""
    return f'<span class="piloto">{bi(" · ".join(parts_es), " · ".join(parts_en))}</span>'


def gen_areas() -> str:
    public = public_tasks()
    out = ['<ul class="areas">']
    for slug, es, target in areas_from_taxonomy():
        out.append(
            f'<li><span class="area">{bi(es, AREA_EN[slug])}{pilot_tag(public.get(slug, []))}</span>'
            f'<span class="cuadros" aria-hidden="true">{squares(target, 0)}</span>'
            f'<span class="cifra meta"><span class="solo-lector">{bi("meta:", "target:")} </span>{target}</span></li>'
        )
    out.append("</ul>")
    return "\n".join(out)


def typed_copy() -> list[str]:
    """Snippets the hand-typed copy must contain, ES and EN, one per place the page types the figure."""
    t1, m1, docs1 = load(CLOSE)
    t2, m2, docs2 = load(VAT)
    n1, n2 = len(t1["criteria"]), len(t2["criteria"])
    p1, p2 = problems(CLOSE, m1), problems(VAT, m2)
    areas = areas_from_taxonomy()
    na, total = len(areas), sum(t for _, _, t in areas)
    public = round(PUBLIC_SHARE * total)
    pilots = sum(len(v) for v in public_tasks().values())
    rounds, clean_from = review_rounds()
    clean = rounds - clean_from + 1
    if clean < 2:
        raise SystemExit("the last review rounds are no longer clean: rewrite «Las … últimas rondas, sin hallazgos graves»")
    hrs = [m1["estimated_associate_hours"], m2["estimated_associate_hours"]]
    if not all(isinstance(h, int) for h in hrs):
        raise SystemExit(f"estimated_associate_hours {hrs}: the page shows whole hours; a decimal needs a comma in ES")
    hours = "–".join(str(h) for h in sorted(set(hrs)))
    words = len(t1["instructions"].split())
    emails = sum(1 for d in docs1 if d.endswith(".eml"))
    traps = [i for i in m1["issues"] if i.get("is_distractor")]
    if len(traps) != 1:
        raise SystemExit(f"{CLOSE}: expected one distractor issue, found {len(traps)}")
    situations = len(traps[0]["title"].split(":", 1)[1].split(";"))
    flags1 = [c for c, v in m1["criteria_meta"].items() if v.get("needs_expert_confirmation")]
    flags2 = [c for c, v in m2["criteria_meta"].items() if v.get("needs_expert_confirmation")]
    if flags1:
        raise SystemExit(f"{CLOSE}: criteria {flags1} are flagged, but the copy says only the VAT case has flags")
    rows2 = len(CONFIRM_ROWS[VAT])
    P_es, P_en = word(pilots, "es"), word(pilots, "en")
    F_es, F_en = word(len(flags2), "es").capitalize(), word(len(flags2), "en").capitalize()
    return [
        f'aria-label="Los {P_es} casos piloto en tres cifras" data-aria-en="The {P_en} pilot cases in three numbers"',
        # criteria
        f'<span class="grande">{n1 + n2}</span>',
        f'en los {P_es} casos piloto: {cifra(n1)} del cierre mensual y {cifra(n2)} de la declaración de IVA.',
        f'across the {P_en} pilot cases: {cifra(n1)} in the month-end close and {cifra(n2)} in the VAT return.',
        bi(f'{cifra(n1)} criterios', f'{cifra(n1)} criteria'),
        f'{cifra(n2)} criterios.</span>', f'{cifra(n2)} criteria.</span>',
        f'Cumple {cifra(n1 - 1)} de {cifra(n1)} criterios', f'It meets {cifra(n1 - 1)} of {cifra(n1)} criteria',
        # documents, problems, words, hours
        bi(f'{cifra(len(docs1))} documentos', f'{cifra(len(docs1))} documents'),
        bi(f'{cifra(p1)} problemas por resolver en {cifra(len(docs1))} documentos, más partidas normales y trampas',
           f'{cifra(p1)} problems to solve in {cifra(len(docs1))} documents, plus routine items and traps'),
        f'con {cifra(p2)} problemas en {cifra(len(docs2))} documentos', f'with {cifra(p2)} problems in {cifra(len(docs2))} documents',
        bi(f'{cifra(words)} palabras', f'{cifra(words)} words'),
        f'<span class="grande">{hours}&nbsp;h</span>',
        f'la política contable y {word(emails, "es")} correos.', f'the accounting policy and {word(emails, "en")} emails.',
        f'<span class="es">{word(situations, "es").capitalize()} situaciones que parecen errores y no lo son',
        f'<span class="en">{word(situations, "en").capitalize()} situations that look like errors and are not',
        # flagged criteria (VAT only) and the rows that depend on them
        f'<span class="es">{F_es} de los criterios detrás de esta lista esperan la confirmación de un experto. '
        f'Las {word(rows2, "es")} filas marcadas «por confirmar» dependen de esos puntos; '
        f'en los otros {word(len(flags2) - rows2, "es")} criterios',
        f'<span class="en">{F_en} of the criteria behind this list await an expert’s confirmation. '
        f'The {word(rows2, "en")} rows marked “to be confirmed” rest on those points; '
        f'in the other {word(len(flags2) - rows2, "en")} criteria',
        bi(f'Ningún contador ha revisado todavía los casos. {F_es} criterios del caso de IVA ya están marcados para su confirmación.',
           f'No accountant has reviewed the cases yet. {F_en} criteria in the VAT case are already flagged for confirmation.'),
        # review rounds
        f'<span class="grande">{rounds}</span>',
        f'<span class="es">{word(rounds, "es").capitalize()} rondas buscando errores',
        f'<span class="en">{word(rounds, "en").capitalize()} rounds hunting for errors',
        bi(f'Las {word(clean, "es")} últimas rondas, sin hallazgos graves', f'The last {word(clean, "en")} rounds, with no serious findings'),
        f'en las rondas {cifra(clean_from)} a {cifra(rounds)}.', f'in rounds {cifra(clean_from)} to {cifra(rounds)}.',
        # public cases (all drafts while the copy says so)
        f': {P_es} casos en borrador, escritos con IA', f': {P_en} draft cases, written with AI',
        f'Hoy hay {P_es} casos,', f'Today there are {P_en} cases,',
        bi(f'Formato, herramientas, metodología y {P_es} casos piloto en borrador.', f'Format, tooling, methodology and {P_en} draft pilot cases.'),
        bi(f'{cifra(pilots)} casos', f'{cifra(pilots)} cases'),
        bi(f'{cifra(pilots)} casos validados', f'{cifra(pilots)} validated cases'),
        f'<span class="es">Los {P_es} casos validados por dos expertos cada uno',
        f'<span class="en">{"Both" if pilots == 2 else "All " + P_en} cases validated by two experts each',
        # areas, target, public share
        f'unos {cifra(total)} casos validados en {cifra(na)} áreas contables y tributarias, que serán privados',
        f'about {cifra(total)} validated cases across {cifra(na)} accounting and tax areas, kept private',
        f'y unos {cifra(public)} públicos para practicar.', f'plus about {cifra(public)} public ones to practice on.',
        bi(f'Hacia unos {cifra(total)} casos validados, en {cifra(na)} áreas contables y tributarias.',
           f'Working toward some {cifra(total)} validated cases, across {cifra(na)} accounting and tax areas.'),
        f'<span class="es">Unos {cifra(total)} casos validados en {cifra(na)} áreas, privados',
        f'<span class="en">About {cifra(total)} validated cases across {cifra(na)} areas, kept private',
        bi(f'{cifra("~" + str(total))} casos', f'{cifra("~" + str(total))} cases'),
    ]


def text_of(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", fragment))).strip()


def structural_errors(page: str) -> list[str]:
    errors = []
    ids = sorted(tid for tid, _ in public_list())
    if ids != sorted((CLOSE, VAT)):
        errors.append(f"public cases {ids}: the page describes exactly {CLOSE} and {VAT}; a new or retired public case "
                      "needs new copy (hero list, Qué, aria-label), not new numbers")
    statuses = [st for v in public_tasks().values() for st in v]
    if any(st != "draft" for st in statuses) and "en borrador" in page.split("<!-- gen:areas -->")[0]:
        errors.append("a public case is no longer a draft, but the copy still calls the cases drafts (seal, v0.1, Qué)")
    # The quoted requests.
    quotes = re.findall(r'<blockquote>\s*<p class="es">(.*?)</p>', page, re.S)
    for task, q in zip((CLOSE, VAT), quotes):
        want = text_of(load(task)[0]["instructions"].replace("`", ""))
        if text_of(q).strip("«»") != want:
            errors.append(f"{task}: the quoted request differs from task.json instructions")
    if len(quotes) != 2:
        errors.append(f"expected 2 quoted requests, found {len(quotes)}")
    # The issue rows: severity dots and document chips.
    blocks = page.split('<div class="problemas">')[1:]
    if len(blocks) != 2:
        errors.append(f"expected 2 issue lists, found {len(blocks)}")
    for task, block in zip((CLOSE, VAT), blocks):
        meta, docs = load(task)[1], load(task)[2]
        issues = {i["id"]: i for i in meta["issues"]}
        if sorted(ROWS[task]) != sorted(issues):
            errors.append(f"{task}: ROWS does not list every issue once")
            continue
        rows = re.findall(r'<li><span class="grav">(.*?)</li>', block.split("</ul>")[0], re.S)
        if len(rows) != len(ROWS[task]):
            errors.append(f"{task}: {len(rows)} rows on the page, {len(ROWS[task])} issues")
            continue
        crit = meta["criteria_meta"]
        for iid, row in zip(ROWS[task], rows):
            sev = issues[iid]["severity"]
            head = re.match(r'<span class="d"[^>]*>(.*?)</span><span class="es">([^<]+)</span><span class="en">([^<]+)</span>', row, re.S)
            if not head:
                errors.append(f"{task} {iid}: severity dots and label not found")
                continue
            dots = head.group(1).count('class="on"')
            if dots != DOTS[sev]:
                errors.append(f"{task} {iid}: {dots} dots, severity {sev}")
            want = LABELS[sev]
            if iid in ROUTINE[task]:
                want = (want[0] + ROUTINE_LABEL[0], want[1] + ROUTINE_LABEL[1])
            if (head.group(2), head.group(3)) != want:
                errors.append(f"{task} {iid}: label {head.group(2)!r}/{head.group(3)!r}, severity {sev} wants {want}")
            # «por confirmar»: exactly the rows of CONFIRM_ROWS, each resting on a flagged criterion of that issue.
            marks = (row.count('<em class="por-confirmar">Por confirmar con un experto:'),
                     row.count('<em class="por-confirmar">To be confirmed by an expert:'))
            want_marks = (1, 1) if iid in CONFIRM_ROWS[task] else (0, 0)
            if marks != want_marks or row.count('class="por-confirmar"') != sum(want_marks):
                errors.append(f"{task} {iid}: «por confirmar» marks (ES, EN) {marks}, expected {want_marks}; "
                              "update CONFIRM_ROWS or the row")
            if iid in CONFIRM_ROWS[task]:
                c = crit.get(CONFIRM_ROWS[task][iid], {})
                if not c.get("needs_expert_confirmation") or c.get("issue") != iid:
                    errors.append(f"{task} {iid}: {CONFIRM_ROWS[task][iid]} is no longer a flagged criterion of this issue")
            chips = re.findall(r'<span class="doc"><span class="es">([^<]+)</span><span class="en">([^<]+)</span>', row)
            unknown = [es for es, _ in chips if es not in CHIPS]
            if unknown:
                errors.append(f"{task} {iid}: unknown chip label(s) {unknown}; add them to CHIPS")
                continue
            wrong_en = [f"{es}/{en}" for es, en in chips if en != CHIPS[es][0]]
            if wrong_en:
                errors.append(f"{task} {iid}: EN chip label(s) {wrong_en} differ from CHIPS")
            shown = []
            for es, _ in chips:
                hits = [d for d in docs if d.startswith(CHIPS[es][1])]
                shown.append(hits[0] if len(hits) == 1 else f"?{es} ({len(hits)} files)")
            shown.sort()
            if shown != sorted(issues[iid]["documents"]):
                errors.append(f"{task} {iid}: chips {shown} != metadata {sorted(issues[iid]['documents'])}")
    return errors


def main() -> None:
    args = sys.argv[1:]
    if args not in ([], ["--check"]):
        raise SystemExit("usage: python3 site/charts.py [--check]")
    check_only = args == ["--check"]
    page = PAGE.read_text(encoding="utf-8")
    new = page
    for name, fn in (("todo-o-nada", gen_todo_o_nada), ("areas", gen_areas)):
        pat = re.compile(rf"(<!-- gen:{name} -->\n).*?(<!-- /gen:{name} -->)", re.S)
        if not pat.search(new):
            raise SystemExit(f"marker gen:{name} not found in {PAGE}")
        new = pat.sub(lambda m: m.group(1) + fn() + "\n" + m.group(2), new)
    if check_only and new != page:
        raise SystemExit("site/index.html: a generated block is stale; run python3 site/charts.py")
    errors = [f"missing: {s}" for s in typed_copy() if s not in new] + structural_errors(new)
    if errors:
        raise SystemExit("site/index.html: the typed copy no longer matches the data:\n  " + "\n  ".join(errors))
    if check_only:
        print("site/index.html: generated blocks and typed copy match the data")
    else:
        PAGE.write_text(new, encoding="utf-8")
        print(f"updated {PAGE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
