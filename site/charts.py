#!/usr/bin/env python3
"""Fill the generated blocks of site/index.html from the repository's own data,
and check the copy typed by hand against the same data.

Every number drawn or checked by this script comes from:
  - docs/taxonomia.md        (areas, their v1.0 targets and the public dev-set share)
  - tasks/**/task.json       (criteria, instructions and deliverables per task)
  - tasks/**/metadata.co.json and documents/  (status, issues, criterion types and flags, hours, documents,
                             the art. 600 UVT threshold in volatile_facts)
  - the VAT case's reference computation (authoring/.../reference/compute.py, named in its metadata)
  - reviews/adversarial/YYYY-MM-DD-pilot-rN.md (review rounds, their dates and their verdicts)
  - README.md (the v0.5 roadmap row) and pyproject.toml (version, lab-core pin)

Usage, from the repository root:
  python3 site/charts.py           regenerate the <!-- gen:NAME --> blocks; write the page only if the
                                   typed copy also matches (otherwise write nothing and fail)
  python3 site/charts.py --check   write nothing; fail if a block is stale or the typed copy is wrong
Both list every error at once. pytest runs the --check form (tests/test_site_page.py). Do not run with -O.

Generated blocks: todo-o-nada (Fig. 3), tipos (Fig. 4, criteria by type), iva (Fig. 7, where the VAT
recorded as creditable goes, and the amount due with its «por confirmar»), rondas (Fig. 8, one mark per
review round) and areas (Fig. 9).

What the check covers, in ES and EN (and nothing else):
  - counts typed in the copy: criteria per case and in total, documents, the e-mails of the close
    case, problems, the trap situations, the words of the request, hours, review rounds and the
    run of clean rounds, public cases, flagged criteria and the rows that depend on them, areas, the
    v1.0 target, the public share, the v0.5 roadmap row, the most frequent criterion type of each case,
    the version, the lab-core pin, the UVT threshold, and one Excel and one Word deliverable per case;
  - the VAT figures typed in the copy: the 17,3 million gap (asserted to equal the difference between
    the two amounts due), the generator's VAT and the proration ratio; that most of the recorded VAT is
    not credited; that C-002 is still flagged while Fig. 7 says the amount due rests on it;
  - each snippet as many times as the page types it, counted outside HTML comments and outside attribute
    values other than class, href and lang;
  - that the public, non-retired cases are exactly the two the page describes, and all drafts;
  - that both quoted requests equal their task's instructions, and their EN translations name the same files;
  - for every issue row of both cases: the severity dots and label, the document chips (ES and EN
    labels), the order (most to least severe, routine and trap rows last) and which rows are marked
    «por confirmar»; every flagged criterion is in CONFIRM_ROWS or OFF_ROW_FLAGS.
A round is clean when every "Verdict: N blockers, M majors" line of its log says 0 and 0 and no findings
table lists a blocker or major. A round with no such line must show a blocker or major in its findings
table, or the check fails. Logs are numbered 1..N and their dates never go back.
Not checked: the close case's COP amounts, invoice and cheque numbers, dates, article and decree numbers,
the round 3 scores (24/24, 25/25), «rondas 4 a 6 lo releyeron», which rounds had blind solvers or reviewed
only a diff, «Dos errores de registro», «6 en la ronda 4 y 1 en la 5», the examples' round tags, the
earthquake date, «más de seis meses», C-018's summary, the wording of the EN translations, Harvey's figures
(quoted from its post), the reading time, the share image, and any count typed in a new place until it is
added below.
Standard library only.
"""
from __future__ import annotations

import html
import importlib.util
import json
import re
import sys
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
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
# Flagged criteria whose doubt is on a point the issue list does not state (the copy says so). Every flagged
# criterion must be in CONFIRM_ROWS or here: a new flag means deciding whether its row needs «por confirmar».
OFF_ROW_FLAGS = {CLOSE: set(), VAT: {"C-016", "C-022"}}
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
MONTHS = {12: ("dic", "Dec"), 1: ("ene", "Jan"), 2: ("feb", "Feb"), 3: ("mar", "Mar"), 4: ("abr", "Apr"), 5: ("may", "May"),
          6: ("jun", "Jun"), 7: ("jul", "Jul"), 8: ("ago", "Aug"), 9: ("sep", "Sep"), 10: ("oct", "Oct"), 11: ("nov", "Nov")}
# Criterion types (methodology §3, `category`), in the order used for ties: slug, ES label, EN label,
# and how the copy names the type when it is a case's most frequent one (ES, EN).
CATEGORIES = [
    ("norma", "<strong>Norma:</strong> saber qué dice la norma y aplicarla",
     "<strong>Rule:</strong> know what the rule says and apply it", ("las normas", "the rules")),
    ("asiento", "<strong>Asiento:</strong> registrar el ajuste en las cuentas correctas",
     "<strong>Journal entry:</strong> book the adjustment to the right accounts", ("los asientos de ajuste", "adjusting entries")),
    ("recomendacion", "<strong>Recomendación:</strong> decir qué hacer",
     "<strong>Recommendation:</strong> say what to do", ("las recomendaciones", "recommendations")),
    ("calculo", "<strong>Cálculo:</strong> hacer bien las cuentas",
     "<strong>Calculation:</strong> get the numbers right", ("los cálculos", "calculations")),
    ("analisis", "<strong>Análisis:</strong> llegar a la conclusión correcta",
     "<strong>Analysis:</strong> reach the right conclusion", ("los análisis", "analysis")),
    ("formato", "<strong>Formato:</strong> entregar lo que se pidió, como se pidió",
     "<strong>Format:</strong> deliver what was asked, as asked", ("los criterios de formato", "format")),
    ("no_alucinacion", "<strong>No inventar:</strong> no ajustar ni restar lo que no corresponde",
     "<strong>No hallucination:</strong> don’t adjust or deduct what does not apply", ("los criterios de no inventar", "not inventing")),
    ("hecho", "<strong>Hecho:</strong> encontrar el dato en los documentos",
     "<strong>Fact:</strong> find it in the documents", ("los hechos", "facts")),
    ("plazo", "<strong>Plazo:</strong> el período o la fecha correctos",
     "<strong>Deadline:</strong> the right period or date", ("los plazos", "deadlines")),
]
# Fig. 7: where the VAT recorded as creditable goes. compute() key, ES label, EN label. The parts must add up
# to compute()["registered_iva"]; the first is what is credited in this return.
VAT_CREDITED = ("descontable", "Compras de los locales y su parte de los gastos comunes",
                "Purchases for the commercial premises, and their share of shared costs")
VAT_NOT_CREDITED = [
    ("planta_iva", "Planta eléctrica, un activo fijo", "Power generator, a fixed asset"),
    ("direct_excluded_iva", "Compras de la vivienda, cuyo arriendo está excluido del IVA",
     "Purchases for the housing, whose rent is excluded from VAT"),
    ("hotel_iva", "Hotel de las vacaciones del gerente", "The manager’s vacation hotel"),
    ("fumigacion_iva", "Fumigación facturada a otra sociedad del grupo", "Fumigation invoiced to another group company"),
    ("common_not_taken", "Parte de los gastos comunes que corresponde a la vivienda", "The housing’s share of shared costs"),
    ("restaurant_ic", "Impuesto al consumo del restaurante, registrado como IVA", "Restaurant consumption tax, recorded as VAT"),
]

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


def public_share() -> float:
    """docs/taxonomia.md: "A matching dev set of roughly N% of that size stays public." """
    m = re.search(r"dev set of roughly (\d+)\s*%", TAXONOMY.read_text(encoding="utf-8"))
    if not m:
        raise SystemExit("docs/taxonomia.md: the public dev-set share («roughly N%») was not found")
    return int(m.group(1)) / 100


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


def round_logs() -> dict[int, Path]:
    """reviews/adversarial/*-pilot-rN.md by round number, numbered 1..N with none missing."""
    logs = {}
    for p in sorted(REVIEWS.rglob("*.md")):
        if not re.search(r"pilot-r\d+", p.name):
            continue
        m = re.fullmatch(r"\d{4}-\d{2}-\d{2}-pilot-r(\d+)\.md", p.name)
        if not m or p.parent != REVIEWS:
            raise SystemExit(f"{p.relative_to(ROOT)}: a pilot round log must be reviews/adversarial/YYYY-MM-DD-pilot-rN.md")
        if int(m.group(1)) in logs:
            raise SystemExit(f"two logs for pilot round {m.group(1)}")
        logs[int(m.group(1))] = p
    if sorted(logs) != list(range(1, len(logs) + 1)):
        raise SystemExit(f"pilot round logs are not numbered 1..{len(logs)}: {sorted(logs)}")
    return logs


def round_marks() -> list[tuple[int, str, bool]]:
    """(round, date from the log's file name, clean) for every pilot review round.

    Clean: every "Verdict: N blockers, M majors" line of the log says 0 and 0. A log with such a line
    and a non-zero count is not clean. A log with no such line is not clean, and it must list a blocker
    or major in a findings table (a row "| id | blocker |" or "| id | major |"); the newest log must
    have a verdict line."""
    logs = round_logs()
    out = []
    for k, p in sorted(logs.items()):
        date = re.match(r"(\d{4}-\d{2}-\d{2})-", p.name)
        if not date:
            raise SystemExit(f"{p.relative_to(ROOT)}: the file name does not start with a date")
        text = p.read_text(encoding="utf-8")
        found = re.findall(r"Verdict: (\d+) blockers?, (\d+) majors?", text)
        in_table = bool(re.search(r"^\|\s*[^|]+\|\s*\**(blocker|major)\**\s*\|", text, re.M | re.I))
        if k == len(logs) and not found:
            raise SystemExit(f"{p.relative_to(ROOT)}: the newest round log has no «Verdict: N blockers, M majors» line")
        if found:
            clean = all(b == "0" and m == "0" for b, m in found)
            if clean and in_table:
                raise SystemExit(f"{p.relative_to(ROOT)}: the verdict says 0 blockers and 0 majors, but a findings table "
                                 "lists a blocker or major; the page counts a serious finding as found, even if fixed")
        else:
            if not in_table:
                raise SystemExit(f"{p.relative_to(ROOT)}: no verdict line and no blocker or major in a findings table; "
                                 "the page cannot say whether the round had serious findings")
            clean = False
        if out and date.group(1) < out[-1][1]:
            raise SystemExit(f"{p.relative_to(ROOT)}: round {k} is dated before round {k - 1}")
        out.append((k, date.group(1), clean))
    return out


def review_rounds() -> tuple[int, int]:
    """(number of pilot review rounds, first round of the trailing run with no blocker and no major)."""
    marks = round_marks()
    n = len(marks)
    first_clean = n + 1
    while first_clean > 1 and marks[first_clean - 2][2]:
        first_clean -= 1
    return n, first_clean


def vat_reference() -> dict:
    """compute() of the VAT case's reference computation, the file its metadata names."""
    rel = load(VAT)[1]["reference_computation"]
    spec = importlib.util.spec_from_file_location("tabco_site_vat_reference", ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    if sys.flags.optimize:
        raise SystemExit("run charts.py without -O: the reference computation checks itself with assert")
    before, sys.dont_write_bytecode = sys.dont_write_bytecode, True  # leave no __pycache__ in authoring/
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = before
    r = mod.compute()
    if r["to_pay"] - r["auxiliary_to_pay"] != r["to_reclassify"]:
        raise SystemExit("compute(): the gap between the two amounts due is no longer the VAT to reclassify; "
                         "rewrite «Un error de … millones» and the Fig. 6 high row")
    if 2 * r["to_reclassify"] <= r["registered_iva"]:
        raise SystemExit("compute(): most of the recorded VAT is now credited; rewrite the Fig. 7 title «La mayor parte …»")
    return r


def num_es(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def num_en(n: int) -> str:
    return f"{n:,}"


def millions(n: int) -> tuple[str, str]:
    m = str((Decimal(n) / 1_000_000).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
    return m.replace(".", ","), m


def vat_parts() -> tuple[dict, list[tuple[str, str, str, int]]]:
    """The reference figures and the not-credited parts of Fig. 7, largest first; they must add up."""
    r = vat_reference()
    parts = [(k, es, en, r[k]) for k, es, en in VAT_NOT_CREDITED]
    if r[VAT_CREDITED[0]] + sum(v for *_, v in parts) != r["registered_iva"]:
        raise SystemExit("Fig. 7: the parts of the recorded VAT no longer add up to registered_iva; update VAT_NOT_CREDITED")
    return r, sorted(parts, key=lambda x: -x[3])


def category_counts(task: str) -> Counter:
    meta = load(task)[1]
    got = Counter(v["category"] for v in meta["criteria_meta"].values())
    unknown = set(got) - {c[0] for c in CATEGORIES}
    if unknown:
        raise SystemExit(f"{task}: criterion type(s) {sorted(unknown)} have no label in CATEGORIES")
    return got


def top_category(task: str) -> tuple[str, int]:
    """The most frequent criterion type of a case; a tie fails, because the copy names one type."""
    got = category_counts(task)
    best = max(got.values())
    tops = [c for c, k in got.items() if k == best]
    if len(tops) != 1:
        raise SystemExit(f"{task}: types {tops} tie as the most frequent; rewrite «En el cierre pesan …»")
    return tops[0], best


def gen_todo_o_nada() -> str:
    n = len(load(CLOSE)[0]["criteria"])
    return f'<span class="cuadros grande" style="--n:{n}" aria-hidden="true">{squares(n, n - 1)}</span>'



def gen_tipos() -> str:
    n1, n2 = len(load(CLOSE)[0]["criteria"]), len(load(VAT)[0]["criteria"])
    c1, c2 = category_counts(CLOSE), category_counts(VAT)
    order = [c[0] for c in CATEGORIES]
    cats = sorted((c for c in CATEGORIES if c1[c[0]] + c2[c[0]]), key=lambda c: (-(c1[c[0]] + c2[c[0]]), order.index(c[0])))

    def cell(k: int, who_es: str, who_en: str) -> str:
        cls = "t-celda cero" if k == 0 else "t-celda"
        return (f'<span class="{cls}" role="cell"><span class="t-quien">{bi(who_es, who_en)}</span>'
                f'<span class="t-cuadros" aria-hidden="true">{"<i></i>" * k}</span><span class="t-n cifra">{k}</span></span>')

    out = ['<div class="tipos" role="table" aria-label="Criterios por tipo y caso" data-aria-en="Criteria by type and case">',
           f'<div class="t-fila titulos" role="row"><span role="columnheader">{bi("Tipo de criterio", "Criterion type")}</span>'
           f'<span role="columnheader">{bi(f"Cierre mensual · {cifra(n1)}", f"Month-end close · {cifra(n1)}")}</span>'
           f'<span role="columnheader">{bi(f"Declaración de IVA · {cifra(n2)}", f"VAT return · {cifra(n2)}")}</span></div>']
    for slug, es, en, _ in cats:
        out.append(f'<div class="t-fila" role="row"><span class="t-tipo" role="rowheader">{bi(es, en)}</span>'
                   + cell(c1[slug], "Cierre mensual", "Month-end close") + cell(c2[slug], "Declaración de IVA", "VAT return") + "</div>")
    out.append("</div>")
    out.append(f'<p class="anota">{bi(f"{cifra(n1 + n2)} criterios: {cifra(n1)} del cierre mensual y {cifra(n2)} de la declaración de IVA.", f"{cifra(n1 + n2)} criteria: {cifra(n1)} in the month-end close and {cifra(n2)} in the VAT return.")}</p>')
    return "\n".join(out)


def gen_iva() -> str:
    r, parts = vat_parts()
    total = r["registered_iva"]

    def row(es: str, en: str, v: int, top: bool) -> str:
        cls = ' class="destacada"' if top else ""
        return (f'<li{cls}><span class="etiqueta">{bi(es, en)}</span><span class="pista" aria-hidden="true">'
                f'<span class="barra" style="--v:{v / total:.4f}"></span></span>'
                f'<span class="valor"><span class="cifra">{bi(num_es(v), num_en(v))}</span></span></li>')

    out = [f'<p class="barras-titulo">{bi("Se descuenta en esta declaración", "Credited in this return")}</p>',
           '<ul class="barras">', row(VAT_CREDITED[1], VAT_CREDITED[2], r[VAT_CREDITED[0]], True), "</ul>",
           f'<p class="barras-titulo">{bi("No se descuenta en esta declaración", "Not credited in this return")}</p>',
           '<ul class="barras">'] + [row(es, en, v, False) for _, es, en, v in parts] + ["</ul>"]
    # The amount due nets the credit note in this period: T2 C-002, flagged for an expert (the Fig. 6 row says so).
    if not load(VAT)[1]["criteria_meta"]["C-002"].get("needs_expert_confirmation"):
        raise SystemExit("T2 C-002 is no longer flagged: drop «un punto por confirmar» from the Fig. 7 line")
    pay, cred, rest = r["to_pay_line_rounded"], r[VAT_CREDITED[0]], r["to_reclassify"]
    out.append('<p class="anota">' + bi(
        f'De COP&nbsp;{cifra(num_es(total))} registrados, se descuentan COP&nbsp;{cifra(num_es(cred))} y no se descuentan '
        f'COP&nbsp;{cifra(num_es(rest))}. Saldo a pagar en el formulario, con los renglones aproximados a miles: '
        f'COP&nbsp;{cifra(num_es(pay))}. Resta en este bimestre la nota crédito que anula una factura de agosto, '
        f'un punto por confirmar con un experto (<a href="#fig-6">Figura&nbsp;{cifra(6)}</a>).',
        f'Of COP&nbsp;{cifra(num_en(total))} recorded, COP&nbsp;{cifra(num_en(cred))} is credited and '
        f'COP&nbsp;{cifra(num_en(rest))} is not. Amount due on the form, with lines rounded to thousands: '
        f'COP&nbsp;{cifra(num_en(pay))}. It deducts in this period the credit note that cancels an August invoice, '
        f'a point to be confirmed by an expert (<a href="#fig-6">Figure&nbsp;{cifra(6)}</a>).') + "</p>")
    return "\n".join(out)


def gen_rondas() -> str:
    marks = round_marks()
    out = [f'<ol class="rondas" style="--n:{len(marks)}">']
    for k, date, clean in marks:
        _, mth, d = (int(x) for x in date.split("-"))
        es_m, en_m = MONTHS[mth]
        state = bi("Sin hallazgos graves", "No serious findings") if clean else bi("Con hallazgos graves", "Serious findings")
        cls = ' class="limpia"' if clean else ""
        out.append(f'<li{cls}><span class="r-n">{bi(f"Ronda {cifra(k)}", f"Round {cifra(k)}")}</span>'
                   f'<span class="r-marca" aria-hidden="true"></span><span class="r-estado">{state}</span>'
                   f'<span class="detalle">{bi(f"{cifra(d)} {es_m}", f"{en_m} {cifra(d)}")}</span></li>')
    out.append("</ol>")
    return "\n".join(out)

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
    """Snippets the hand-typed copy must contain, ES and EN. A snippet listed k times must occur k times or more."""
    ids = sorted(tid for tid, _ in public_list())
    if ids != sorted((CLOSE, VAT)):
        raise SystemExit(f"public cases {ids}: the copy describes exactly the close and the VAT case; write new copy")
    if any(st != "draft" for v in public_tasks().values() for st in v):
        raise SystemExit("a public case is no longer a draft: the copy (hero line, Lo principal, Fig. 1, Qué, roadmap) "
                         "calls the cases drafts written with AI and not yet validated; write new copy, then update typed_copy()")
    t1, m1, docs1 = load(CLOSE)
    t2, m2, docs2 = load(VAT)
    n1, n2 = len(t1["criteria"]), len(t2["criteria"])
    for task, t in ((CLOSE, t1), (VAT, t2)):
        kinds = sorted(d.rsplit(".", 1)[-1] for d in t["deliverables"])
        if kinds != ["docx", "xlsx"]:
            raise SystemExit(f"{task}: deliverables {t['deliverables']}; Fig. 2 says «Un Excel y un Word»")
    p1, p2 = problems(CLOSE, m1), problems(VAT, m2)
    areas = areas_from_taxonomy()
    na, total = len(areas), sum(t for _, _, t in areas)
    public = round(public_share() * total)
    pilots = sum(len(v) for v in public_tasks().values())
    rounds, clean_from = review_rounds()
    clean = rounds - clean_from + 1
    if clean < 2:
        raise SystemExit("the last review rounds are no longer clean: rewrite «las … últimas, sin hallazgos graves»")
    hrs = [m1["estimated_associate_hours"], m2["estimated_associate_hours"]]
    if not all(isinstance(h, int) for h in hrs):
        raise SystemExit(f"estimated_associate_hours {hrs}: the page shows whole hours; a decimal needs a comma in ES")
    lo, hi = min(hrs), max(hrs)
    if lo == hi:
        raise SystemExit(f"both cases are estimated at {lo} h: rewrite «unas … a … horas»")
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
    declared = set(CONFIRM_ROWS[VAT].values()) | OFF_ROW_FLAGS[VAT]
    if set(flags2) != declared:
        new_f, gone = sorted(set(flags2) - declared), sorted(declared - set(flags2))
        raise SystemExit(f"{VAT}: flagged criteria {sorted(flags2)}, declared {sorted(declared)}. "
                         + (f"Newly flagged {new_f}: decide whether its row needs «por confirmar» (CONFIRM_ROWS) or the "
                            "doubt is on a point the list does not state (OFF_ROW_FLAGS). " if new_f else "")
                         + (f"No longer flagged {gone}: remove it from CONFIRM_ROWS or OFF_ROW_FLAGS and its mark. " if gone else ""))
    rows2 = len(CONFIRM_ROWS[VAT])
    if rows2 < 2 or len(flags2) - rows2 < 2:
        raise SystemExit("the flagged-criteria sentence («Las dos filas … en los otros dos criterios») assumes at least "
                         "two rows and two other criteria; rewrite it")
    uvt = re.search(r"(\d{2,3}\.\d{3}) UVT", json.dumps(m2["volatile_facts"], ensure_ascii=False))
    if not uvt:
        raise SystemExit(f"{VAT}: the art. 600 threshold in UVT is no longer in volatile_facts")
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    version = re.search(r'^version = "(\d+\.\d+)\.\d+"', pyproject, re.M).group(1)
    labcore = re.search(r"lab_core-(\d+\.\d+\.\d+)-py3", pyproject).group(1)
    roadmap = re.search(r"^\| v0\.5 \| ~(\d+) validated tasks across (\d+) areas", (ROOT / "README.md").read_text(encoding="utf-8"), re.M)
    if not roadmap:
        raise SystemExit("README.md: the v0.5 roadmap row («~N validated tasks across M areas») changed shape")
    v05, v05_areas = int(roadmap.group(1)), int(roadmap.group(2))
    P_es, P_en = word(pilots, "es"), word(pilots, "en")
    F_es, F_en = word(len(flags2), "es").capitalize(), word(len(flags2), "en").capitalize()
    R_es, R_en = word(rounds, "es").capitalize(), word(rounds, "en").capitalize()
    C_es, C_en = word(clean, "es"), word(clean, "en")
    label = {c[0]: c[3] for c in CATEGORIES}
    (k1, c1), (k2, c2) = top_category(CLOSE), top_category(VAT)
    r = vat_reference()
    planta = r["planta_iva"]
    mill_es, mill_en = millions(r["to_reclassify"])
    ratio_es = r["ratio_pct"]
    ratio_en = ratio_es.replace(",", ".")
    return [
        # Lo principal
        f'Hoy hay {P_es} casos en borrador, escritos con IA', f'Today there are {P_en} draft cases, written with AI',
        f'Los {P_es} casos tienen {cifra(n1 + n2)} criterios: {cifra(n1)} del cierre mensual y {cifra(n2)} de la declaración de IVA. '
        f'Un cierre que cumple {cifra(n1 - 1)} de {cifra(n1)} no aprueba.',
        f'The {P_en} cases have {cifra(n1 + n2)} criteria: {cifra(n1)} in the month-end close and {cifra(n2)} in the VAT return. '
        f'A close that meets {cifra(n1 - 1)} of {cifra(n1)} fails.',
        f'En el cierre predominan {label[k1][0]} ({cifra(c1)} de {cifra(n1)} criterios); en el IVA, {label[k2][0]} ({cifra(c2)} de {cifra(n2)}).',
        f'In the close, the most common type is {label[k1][1]} ({cifra(c1)} of {cifra(n1)} criteria); in the VAT return, it is {label[k2][1]} ({cifra(c2)} of {cifra(n2)}).',
        f'Un error de {cifra(mill_es)} millones de pesos.', f'A {cifra(mill_en)} million peso mistake.',
        # rounds: Lo principal and the title of Fig. 8
        *[f'{R_es} rondas de revisión; las {C_es} últimas, sin hallazgos graves'] * 2,
        *[f'{R_en} review rounds; the last {C_en} with no serious findings'] * 2,
        f'En las rondas {cifra(clean_from)} a {cifra(rounds)} encontraron', f'In rounds {cifra(clean_from)} to {cifra(rounds)} they found',
        *[f'Versión <span class="cifra">{version}</span>, diciembre de'] * 2, *[f'Version <span class="cifra">{version}</span>, December'] * 2,
        *[f'lab-core <span class="cifra">{labcore}</span>'] * 2,
        'Un Excel y un Word.', 'An Excel file and a Word file.',
        f'Unos {cifra(v05)} casos validados en {cifra(v05_areas)} áreas,', f'About {cifra(v05)} validated cases in {cifra(v05_areas)} areas,',
        bi(f'{cifra("~" + str(v05))} casos', f'{cifra("~" + str(v05))} cases'),
        f'Por ejemplo, {cifra(uvt.group(1))} UVT de ingresos brutos', f'{cifra(uvt.group(1).replace(".", ","))} UVT',
        # 1. Por qué: Qué, Fig. 1, hours
        f'Hoy hay {P_es} casos,', f'Today there are {P_en} cases,',
        f'unos {cifra(total)} casos validados en {cifra(na)} áreas contables y tributarias, que serán privados',
        f'about {cifra(total)} validated cases across {cifra(na)} accounting and tax areas, kept private',
        f'y unos {cifra(public)} públicos para practicar.', f'plus about {cifra(public)} public ones to practice on.',
        bi(f'{cifra(pilots)} casos piloto', f'{cifra(pilots)} pilot cases'),
        bi(f'{cifra(n1 + n2)}, escritos con IA y sin validar todavía', f'{cifra(n1 + n2)}, written with AI and not yet validated'),
        f'unas {cifra(lo)} a {cifra(hi)} horas de trabajo', f'about {cifra(lo)} to {cifra(hi)} hours of work',
        # 2. Cómo funciona: Fig. 2, the request card, Fig. 3, Fig. 4
        f'Una instrucción de {cifra(words)} palabras.', f'A {cifra(words)}-word instruction.',
        f'{cifra(len(docs1))} documentos ficticios.', f'{cifra(len(docs1))} fictitious documents.',
        f'revisan {cifra(n1)} criterios; aprueba solo si cumple todos.', f'check {cifra(n1)} criteria; it passes only if it meets them all.',
        f'Los {cifra(len(docs1))} documentos: ', f'The {cifra(len(docs1))} documents: ',
        f'la política contable y {word(emails, "es")} correos.', f'the accounting policy and {word(emails, "en")} emails.',
        f'Cumple {cifra(n1 - 1)} de {cifra(n1)} criterios', f'It meets {cifra(n1 - 1)} of {cifra(n1)} criteria',
        bi(f'Qué revisan los {cifra(n1 + n2)} criterios', f'What the {cifra(n1 + n2)} criteria check'),
        # 3. Los casos: Fig. 5, Fig. 6 and its rows
        bi(f'{cifra(p1)} problemas por resolver en {cifra(len(docs1))} documentos, más partidas normales y trampas',
           f'{cifra(p1)} problems to solve in {cifra(len(docs1))} documents, plus routine items and traps'),
        f'<span class="es">{word(situations, "es").capitalize()} situaciones que parecen errores y no lo son',
        f'<span class="en">{word(situations, "en").capitalize()} situations that look like errors and are not',
        f'{cifra(n2)} criterios. Personas', f'{cifra(n2)} criteria. People',
        bi(f'{cifra(p2)} problemas en {cifra(len(docs2))} documentos', f'{cifra(p2)} problems in {cifra(len(docs2))} documents'),
        f'su IVA, COP&nbsp;{cifra(num_es(planta))}, no se descuenta', f'its VAT, COP&nbsp;{cifra(num_en(planta))}, cannot be credited',
        f'el saldo a pagar queda {cifra(mill_es)} millones de pesos por debajo de lo que se debe',
        f'leaves the amount due {cifra(mill_en)} million pesos short',
        f'con una proporción de {cifra(ratio_es)}&nbsp;% en el bimestre', f'at {cifra(ratio_en)}% for the period',
        # flagged criteria (VAT only) and the rows that depend on them
        f'<span class="es">{F_es} de los criterios detrás de esta lista esperan la confirmación de un experto. '
        f'Las {word(rows2, "es")} filas marcadas «por confirmar» dependen de esos puntos; '
        f'en los otros {word(len(flags2) - rows2, "es")} criterios',
        f'<span class="en">{F_en} of the criteria behind this list await an expert’s confirmation. '
        f'The {word(rows2, "en")} rows marked “to be confirmed” rest on those points; '
        f'in the other {word(len(flags2) - rows2, "en")} criteria',
        bi(f'Ningún contador ha revisado todavía los casos. {F_es} criterios del caso de IVA ya están marcados para su confirmación.',
           f'No accountant has reviewed the cases yet. {F_en} criteria in the VAT case are already flagged for confirmation.'),
        # 5. Hoja de ruta
        bi(f'Formato, herramientas, metodología y {P_es} casos piloto en borrador.', f'Format, tooling, methodology and {P_en} draft pilot cases.'),
        bi(f'{cifra(pilots)} casos', f'{cifra(pilots)} cases'),
        bi(f'{cifra(pilots)} casos validados', f'{cifra(pilots)} validated cases'),
        f'<span class="es">Los {P_es} casos validados por dos expertos cada uno',
        f'<span class="en">{"Both" if pilots == 2 else "All " + P_en} cases validated by two experts each',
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
                      "needs new copy (Lo principal, Qué, Fig. 1, sections 3.1 and 3.2), not new numbers")
    statuses = [st for v in public_tasks().values() for st in v]
    copy = page.split("<!-- gen:areas -->")[0]
    if any(st != "draft" for st in statuses) and any(w in copy for w in ("en borrador", "Casos en borrador", "sin validar")):
        errors.append("a public case is no longer a draft, but the copy still calls the cases drafts or not validated "
                      "(header line, Lo principal, Fig. 1, v0.1)")
    # The quoted requests.
    quotes = re.findall(r'<blockquote>\s*<p class="es">(.*?)</p>', page, re.S)
    for task, q in zip((CLOSE, VAT), quotes):
        want = text_of(load(task)[0]["instructions"].replace("`", ""))
        if text_of(q).strip("«»") != want:
            errors.append(f"{task}: the quoted request differs from task.json instructions")
    if len(quotes) != 2:
        errors.append(f"expected 2 quoted requests, found {len(quotes)}")
    pairs = re.findall(r'<blockquote>\s*<p class="es">(.*?)</p>\s*<p class="en">(.*?)</p>', page, re.S)
    for task, (es, en) in zip((CLOSE, VAT), pairs):
        if re.findall(r"<code>(.*?)</code>", es) != re.findall(r"<code>(.*?)</code>", en):
            errors.append(f"{task}: the EN quoted request names other files than the ES one")
    if len(pairs) != 2:
        errors.append(f"expected 2 quoted requests with an EN translation, found {len(pairs)}")
    # The issue rows: severity dots and document chips.
    blocks = page.split('<ul class="filetes problemas">')[1:]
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
        tail = [i for i in ROWS[task] if i in ROUTINE[task] or issues[i]["severity"] == "ninguna"]
        head_rows = [i for i in ROWS[task] if i not in tail]
        if ROWS[task][len(head_rows):] != tail:
            errors.append(f"{task}: routine and trap rows must come last")
        dots = [DOTS[issues[i]["severity"]] for i in head_rows]
        if dots != sorted(dots, reverse=True):
            errors.append(f"{task}: the rows no longer run from most to least severe ({dots}); reorder ROWS and the page")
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
    for name, fn in (("todo-o-nada", gen_todo_o_nada), ("tipos", gen_tipos), ("iva", gen_iva),
                     ("rondas", gen_rondas), ("areas", gen_areas)):
        pat = re.compile(rf"(<!-- gen:{name} -->\n).*?(<!-- /gen:{name} -->)", re.S)
        if not pat.search(new):
            raise SystemExit(f"marker gen:{name} not found in {PAGE}")
        new = pat.sub(lambda m: m.group(1) + fn() + "\n" + m.group(2), new)
    errors = []
    if check_only and new != page:
        errors.append("a generated block is stale; run python3 site/charts.py")
    errors += structural_errors(new)
    try:
        wanted = Counter(typed_copy())
    except SystemExit as e:
        errors.append(str(e))
        wanted = Counter()
    # Count where a reader sees text: not in comments (gen markers kept) or attribute values other than class, href, lang.
    seen = re.sub(r"<!--(?!\s*/?gen:).*?-->", "", new, flags=re.S)
    seen = re.sub(r"""\s(?!(?:class|href|lang)=)[\w:-]+=(?:"[^"]*"|'[^']*')""", "", seen)
    errors += [f"missing: {s}" if k == 1 else f"expected {k} times, found {seen.count(s)}: {s}"
               for s, k in wanted.items() if seen.count(s) < k]
    if errors:
        raise SystemExit("site/index.html: the typed copy no longer matches the data:\n  " + "\n  ".join(errors))
    if check_only:
        print("site/index.html: generated blocks and typed copy match the data")
    else:
        PAGE.write_text(new, encoding="utf-8")
        print(f"updated {PAGE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
