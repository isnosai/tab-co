#!/usr/bin/env python3
"""Fill the generated blocks of site/index.html from the repository's own data,
and check the figures typed by hand against the same data.

Every number drawn or checked by this script comes from:
  - docs/taxonomia.md        (areas and their v1.0 targets: the "Areas" table)
  - tasks/*/*/*/task.json    (criteria and instructions per task)
  - tasks/*/*/*/metadata.co.json and documents/  (status, issues, hours, documents)
  - reviews/adversarial/*-pilot-r*.md            (number of review rounds)

Usage, from the repository root:
  python3 site/charts.py           rewrite the <!-- gen:NAME --> blocks, then check the typed figures
  python3 site/charts.py --check   change nothing; fail if a block is stale or a typed figure is wrong
Standard library only.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "site" / "index.html"
TAXONOMY = ROOT / "docs" / "taxonomia.md"
TASKS = ROOT / "tasks"
REVIEWS = ROOT / "reviews" / "adversarial"

# The two cases the page describes.
CLOSE = "financial-close/conciliar-bancos-y-ajustar-cierre-mensual/escenario-01"
VAT = "tax/liquidar-iva-bimestral-con-prorrateo/escenario-01"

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


def squares(n: int, ok: int) -> str:
    return "<i></i>" * ok + '<i class="f"></i>' * (n - ok)


def load(task: str) -> tuple[dict, dict, int]:
    d = TASKS / task
    t = json.loads((d / "task.json").read_text(encoding="utf-8"))
    m = json.loads((d / "metadata.co.json").read_text(encoding="utf-8"))
    docs = sum(1 for p in (d / "documents").iterdir() if not p.name.startswith("."))
    return t, m, docs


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
    """Public tasks per area slug, with their status. Fails on a task whose area is not in the taxonomy."""
    slugs = {s for s, _, _ in areas_from_taxonomy()}
    out: dict[str, list[str]] = {}
    for p in sorted(TASKS.glob("*/*/*/task.json")):
        area = p.relative_to(TASKS).parts[0]
        if area not in slugs:
            raise SystemExit(f"{p.relative_to(ROOT)}: area {area!r} is not in the docs/taxonomia.md Areas table")
        meta = json.loads((p.parent / "metadata.co.json").read_text(encoding="utf-8"))
        out.setdefault(area, []).append(meta["status"])
    return out


def gen_todo_o_nada() -> str:
    n = len(load(CLOSE)[0]["criteria"])
    return f'<span class="cuadros grande" style="--n:{n}" aria-hidden="true">{squares(n, n - 1)}</span>'


def pilot_tag(statuses: list[str]) -> str:
    """The public cases of an area. They are practice (dev) cases: they never count toward the private target."""
    if not statuses:
        return ""
    k = len(statuses)
    s = "s" if k > 1 else ""
    if all(st == "validated" for st in statuses):
        es, en = f"{cifra(k)} caso{s} público{s} validado{s}", f"{cifra(k)} validated public case{s}"
    else:
        es, en = f"{cifra(k)} caso{s} piloto público{s}, en borrador", f"{cifra(k)} public draft pilot case{s}"
    return f'<span class="piloto">{bi(es, en)}</span>'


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


def typed_figures() -> list[str]:
    """Snippets the hand-typed copy must contain, built from the data. A change in the data breaks one of them."""
    t1, m1, docs1 = load(CLOSE)
    t2, m2, docs2 = load(VAT)
    n1, n2 = len(t1["criteria"]), len(t2["criteria"])
    areas = areas_from_taxonomy()
    total = sum(t for _, _, t in areas)
    pilots = sum(len(v) for v in public_tasks().values())
    rounds = len(list(REVIEWS.glob("*-pilot-r*.md")))
    hours = sorted({m1["estimated_associate_hours"], m2["estimated_associate_hours"]})
    return [
        f'<span class="grande">{n1 + n2}</span>',
        f'{cifra(n1)} del cierre mensual y {cifra(n2)} de la declaración de IVA',
        f'{cifra(n1)} in the month-end close and {cifra(n2)} in the VAT return',
        f'{cifra(len(t1["instructions"].split()))} palabras',
        f'{cifra(docs1)} documentos</span>',
        f'{cifra(n1)} criterios</span>',
        f'con {cifra(len(m2["issues"]))} problemas en {cifra(docs2)} documentos',
        f'{cifra(n2)} criterios.',
        f'Cumple {cifra(n1 - 1)} de {cifra(n1)} criterios',
        f'De {cifra(pilots)} casos a unos {cifra(total)}, en {cifra(len(areas))} áreas',
        f'unos {cifra(total)} casos validados en {cifra(len(areas))} áreas',
        f'<span class="grande">{rounds}</span>',
        f'<span class="grande">{"–".join(str(h) for h in hours)}&nbsp;h</span>',
    ]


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
    missing = [s for s in typed_figures() if s not in new]
    if missing:
        raise SystemExit("site/index.html: typed figures no longer match the data; fix the copy around:\n  "
                         + "\n  ".join(missing))
    if check_only:
        print("site/index.html: generated blocks and typed figures match the data")
    else:
        PAGE.write_text(new, encoding="utf-8")
        print(f"updated {PAGE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
