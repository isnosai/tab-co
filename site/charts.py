#!/usr/bin/env python3
"""Fill the generated blocks of site/index.html from the repository's own data,
and check the copy typed by hand against the same data.

Every number drawn or checked by this script comes from:
  - docs/taxonomia.md        (areas and their v1.0 targets: the "Areas" table)
  - tasks/**/task.json       (criteria and instructions per task)
  - tasks/**/metadata.co.json and documents/  (status, issues, hours, documents)
  - reviews/adversarial/*-pilot-r*.md         (number of review rounds)

Usage, from the repository root:
  python3 site/charts.py           rewrite the <!-- gen:NAME --> blocks, then check the typed copy
  python3 site/charts.py --check   change nothing; fail if a block is stale or the typed copy is wrong

What the check covers (and nothing else): every place, in ES and EN, where the page types a count of
criteria, documents, problems, words, hours, review rounds, public cases, areas, the v1.0 target and
the ~30 % public share; that the public cases are all drafts while the copy calls them drafts; that
both quoted requests equal their task's instructions; and the severity and document chips of every
issue row of both cases. COP amounts, percentages, article numbers and the round 3 scores are typed
by hand and are not checked. A count typed in a new place is not checked until it is added below.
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
# Chip label (ES) -> start of the document's file name.
CHIPS = {
    "Extracto del banco": "extracto-banco-", "Auxiliar de bancos": "auxiliar-cuenta-",
    "Conciliación de octubre": "conciliacion-bancaria-octubre-", "Control de chequera": "control-chequera-",
    "Relación de pagos": "relacion-pagos-", "Cartera por cliente": "cartera-por-cliente-",
    "Correo de cartera": "correo-cartera-", "Plan de cuentas": "plan-de-cuentas-",
    "Política contable": "politica-contable-",
    "Libro de compras": "libro-compras-", "Libro de ventas": "libro-ventas-",
    "Soportes de facturas": "soportes-facturas-", "Inmuebles y su uso": "inmuebles-y-uso-",
    "Certificados de retenciones": "certificados-retenciones-",
    "Correo del gerente general": "correo-gerente-general-", "Correo del gerente financiero": "correo-gerente-financiero-",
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


def public_tasks() -> dict[str, list[str]]:
    """Statuses of the public tasks per area slug, retired tasks left out.

    Finds task.json at any depth, like the validator; fails on a task outside <area>/<task>/<scenario>/
    or in an area that is not in the taxonomy."""
    slugs = {s for s, _, _ in areas_from_taxonomy()}
    out: dict[str, list[str]] = {}
    for p in sorted(TASKS.rglob("task.json")):
        parts = p.relative_to(TASKS).parts
        if len(parts) != 4:
            raise SystemExit(f"{p.relative_to(ROOT)}: expected tasks/<area>/<task>/<scenario>/task.json")
        if parts[0] not in slugs:
            raise SystemExit(f"{p.relative_to(ROOT)}: area {parts[0]!r} is not in the docs/taxonomia.md Areas table")
        status = json.loads((p.parent / "metadata.co.json").read_text(encoding="utf-8"))["status"]
        if status != "retired":
            out.setdefault(parts[0], []).append(status)
    return out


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
    rounds = len(list(REVIEWS.glob("*-pilot-r*.md")))
    clean_from = 4  # rounds 4 to the last had no blocker or major (reviews/adversarial); recheck when a round is added
    clean = rounds - clean_from + 1
    hours = "–".join(str(h) for h in sorted({m1["estimated_associate_hours"], m2["estimated_associate_hours"]}))
    words = len(t1["instructions"].split())
    P_es, P_en = word(pilots, "es"), word(pilots, "en")
    return [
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
           f'Toward about {cifra(total)} validated cases, across {cifra(na)} accounting and tax areas.'),
        f'<span class="es">Unos {cifra(total)} casos validados en {cifra(na)} áreas, privados',
        f'<span class="en">About {cifra(total)} validated cases across {cifra(na)} areas, kept private',
        bi(f'{cifra("~" + str(total))} casos', f'{cifra("~" + str(total))} cases'),
    ]


def text_of(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", fragment))).strip()


def structural_errors(page: str) -> list[str]:
    errors = []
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
        for iid, row in zip(ROWS[task], rows):
            dots = row.split('<span class="d"', 1)[1].split("</span>", 1)[0].count('class="on"')
            if dots != DOTS[issues[iid]["severity"]]:
                errors.append(f"{task} {iid}: {dots} dots, severity {issues[iid]['severity']}")
            labels = re.findall(r'<span class="doc"><span class="es">([^<]+)</span>', row)
            unknown = [l for l in labels if l not in CHIPS]
            if unknown:
                errors.append(f"{task} {iid}: unknown chip label(s) {unknown}; add them to CHIPS")
                continue
            shown = []
            for label in labels:
                hits = [d for d in docs if d.startswith(CHIPS[label])]
                shown.append(hits[0] if len(hits) == 1 else f"?{label} ({len(hits)} files)")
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
