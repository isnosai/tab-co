"""Every figure in a rubric must come from the task's reference computation.

Accounting rubrics are mostly numbers. A typo in a criterion, or an edit to a
document source that changes a total, silently turns a correct deliverable into
a failure. Each task names a script (metadata.co.json `reference_computation`)
that recomputes its figures from the authoring sources and asserts the story is
internally consistent (for example, that a bank reconciliation ties, or that
the invoice supports agree with the ledger). This test runs it and checks:

1. every peso amount anywhere in a criterion (`COP 1.234.567`, `COP 1.234.567,00`,
   `$1.234.567`, `COP 1234567`, `COP 1,234,567`, a no-break space after COP, or
   `1.234.567 pesos`) and every percentage (`77,01 %`, `19 %`; "100 %" is always
   allowed) is a figure of THAT
   criterion: a `CRITERIA_FIGURES` figure, a `CRITERIA_WRONG_FIGURES` figure (FALLA
   clause only) or a `LITERAL_FIGURES` entry. The tolerance itself ("Se acepta una
   diferencia de hasta COP 2.000", "hasta 0,01 puntos porcentuales") is exempt;
   other "hasta COP …" figures are not;
2. the figures `CRITERIA_FIGURES` assigns to a criterion appear in its PASA
   clause as whole numbers (so "11.448.558" does not count as "1.448.558");
3. the typical wrong answers `CRITERIA_WRONG_FIGURES` assigns to a criterion
   appear in its FALLA clause, and never in its PASA clause (a named wrong answer
   offered as an accepted alternative), unless the same figure is also one of that
   criterion's `CRITERIA_FIGURES`;
4. when `compute()` returns `plan_codes`, every 8-digit account code in any
   criterion is in the chart, a code written with its name (`53051501 «Gastos
   financieros - comisiones»`) matches `plan_names` (a shortened name is accepted),
   every chart code a criterion mentions is written with its name at least once in
   that criterion (the judge sees one criterion and never the chart; R3-V-02), and a
   criterion that lists the chart (more than ten codes) lists exactly the chart;
   the codes of each criterion are its own (R3-CD-01): `CRITERIA_ACCOUNTS` lists
   the accounts its PASA clause must name and no other code may appear there,
   `CRITERIA_WRONG_ACCOUNTS` the accounts only its FALLA clause may name, so a
   one-digit slip to a sibling account of the same chart fails. A shortened name must
   still identify one account (two words at least, and the start of no other chart
   name: «Gastos financieros» or «Bancos» is refused); a «name» written without its
   code must be the name of exactly one chart account, in two words at least, which
   then counts as a mention of that code (R5-V-07); « » are kept for chart names, so a
   quotation of the deliverable goes in “…” (R5-V-06). A 4-digit group after
   cuenta/subcuenta/auxiliar/grupo/clase/código (optionally followed by "PUC" or "del
   PUC") and any other standalone 6-digit group not starting with 0 must cover only accounts of that clause ("o
   al 280505", "la subcuenta PUC 280505" or "(280505)" in PASA fails when the chart
   also holds the sibling 28050502), any standalone 10-digit auxiliary must sit under
   one of them, and a code written with dots (after one of those keywords, or anywhere
   in the PUC shape "2805.05.01" or "11.10.05.01") is refused.
   Amounts with dotted thousands ("los 22.520.000"), percentages, and numbers after COP, $,
   No., Resolución, Oficio, Concepto, Decreto, Ley, factura, NIT or a phone keyword, or before
   "pesos", are not codes (R4-V-10, -11; R5-V-02, -03; R6-V-04);
5. when the module defines `CRITERIA_TOLERANCES` ({criterion: "COP 2.000"}), each
   criterion states exactly that tolerance, in one sentence, and every criterion
   that states a tolerance is declared there (R3-CD-02). "Se admite/permite/tolera una
   diferencia de hasta …" counts as a tolerance sentence, and figures in percentage
   points are scanned like percentages (R4-V-14);
6. nothing after `FALLA si` accepts an answer ("se acepta", "también pasa",
   "no es falla", "se admite", "es válido", "también vale"…): an acceptance there
   would turn a named wrong answer into an accepted one (R3-CD-03, R4-V-12). A
   phrase reported as the deliverable's claim ("si dice que es correcto …", "si
   afirma que la factura de … S.A.S. es válida") is not an acceptance, nor is a
   negated one ("no es válida", "lo que no se admite"). A claim runs only up to a
   clause break (";", ":", the end of a sentence, "(", a dash, ", aunque", ", pero",
   ", y", ", o", "mientras", "y también"), so "…, aunque se acepta …" is still an
   acceptance, and so are "tampoco es falla" and "nunca es falla" (R5-V-01, R6-V-01, -03).
   Rubric wording ("también pasa", "también vale", "no es falla") is an acceptance even after
   "afirma que", and ", también", "y asimismo", ", así como" and a spaced hyphen also break a
   claim; the passive "si se afirma que" reports, a sentence-initial "Se considera que" does
   not (R7-V-01, -04, -05). A claim that itself holds a break or an abbreviation before a
   capital fails loudly: reword it (R6-V-02);
7. figures in a criterion's title belong to its PASA clause (the judge reads the
   title; R3-CD-06);
8. every date, voucher number (FV-2209, CE-0912, AEC-4411…) and cheque number a
   criterion cites occurs in the task's documents, unless the reference
   computation pins it for that criterion (computed deadlines; R3-CD-05). Dates are
   read as 29-nov-2026, 29 de noviembre de 2026 (or "del 2026", "del año 2026"), 29 nov 2026,
   29/11/2026, 29-11-2026, 2026-11-29, noviembre 29 de 2026, "1.º de diciembre de
   2026" and, without a year, 29-nov, 29 de noviembre or noviembre 29 (day and month
   must then occur in the record); a month is a whole month name or its abbreviation,
   so "las 2 mayores" is not a date (R5-V-05); vouchers with a prefix the record
   uses, also as "FV 2290", "FV2290", "FV No. 2290", "FV No 2290" or "FV N° 2290";
   cheques as "cheque No./No/N.º/N°/Nro./número/# 1239", with up to three words
   before a number mark ("los cheques girados No. 1163 y 1239"; without the mark the
   number must follow "cheque"), leading zeros dropped ("No. 001239" is 1239), and every number of a
   list or range ("números 1190 a 1225"). A pinned date is compared as a date, so "7
   de diciembre de 2026" matches a pinned "7-dic-2026" (R4-V-13, R5-V-04, R6-V-05, -06).

Amounts are read with a `COP`/`$` prefix (any case), a `COP`/`pesos` suffix, or
bare with dotted thousands (`206.110.800`); an amount written in none of these
forms, or one that does not parse (`COP 1.448.55`), is reported, not skipped
(R3-CD-04). A required figure must be written as `COP 1.234.567` in the PASA
clause (`has_figure` does not read `,00` or unseparated digits). A pinned
percentage may be written with a decimal point ("77.01 %" for "77,01"; R5-V-02).
Percentages are read with "%", "puntos porcentuales" or, after a decimal figure, "p.p."
("del 13 p.p." is "próximo pasado"; R5-V-04, R6-V-05).

Strings in `CRITERIA_FIGURES` (cheque ranges, dates, percentages pre-formatted as
"77,01") are matched as whole tokens, so a reference computation can pin those too.

What it cannot catch: a wrong treatment encoded both in `compute()` and in the
criterion; a voucher or cheque number, or a date, swapped for another one that also
exists in the documents (FV-2209 for FV-2229) unless the computation pins it; and a
correct figure or account named inside a FALLA example (a rule 17 slip: "FALLA si la
lleva a la 28050501", the right account), which the round checklist reviews by hand
(R4-V-15). The forms above are the ones read; a date, voucher or cheque written in
another form is not checked, so keep to them. The answer key is code, so the test checks arithmetic and
consistency; whether the treatment is right is the domain red team's job.
"""

from __future__ import annotations

import importlib.util
import json
import re

import pytest

from tabco import REPO_ROOT
from tabco.validate import discover_tasks

ALL = discover_tasks()

# Peso amounts in any of the forms a criterion might use. Group "n" is the number as written.
COP_FIG = re.compile(
    r"(?:\b(?i:COP)\b|\$)[\s\u00a0\u202f]*(?P<n>\d[\d.,]*\d|\d)(?![\d])"
    r"|(?<![\d.,])(?P<p>\d{1,3}(?:\.\d{3})+)(?:,\d{1,2})?[\s\u00a0]+(?:(?:de\s+)?pesos\b|(?i:COP)\b)")
# An amount with dotted thousands and no currency marker ("(o 206.212.560)"). Not a NIT
# ("900.000.526-7"), not a UVT count ("92.000 UVT").
BARE_FIG = re.compile(r"(?<![\d.,])\d{1,3}(?:\.\d{3})+(?![\d]|[.,]\d|-\d|[\s\u00a0]*UVT)")
PCT_FIG = re.compile(r"(?<![\d.,])(?:(\d{1,3}(?:[.,]\d{1,4})?)(?:[\s\u00a0]?%|[\s\u00a0]+puntos porcentuales)"
                     r"|(\d{1,3}[.,]\d{1,4})[\s\u00a0]*p\.[\s\u00a0]?p\.)")  # "p.p." after a decimal only (R6-V-05)
# The tolerance figure itself, which no reference computation produces.
TOLERANCE_FIG = re.compile(
    r"(?i)(?P<lead>se (?:aceptan?|admiten?|permiten?|toleran?) (?:una diferencia|diferencias) de hasta )(?P<tol>(?:COP[\s\u00a0]*)?\d(?:[\d.,]*\d)?(?:\s*(?:puntos porcentuales|p\.\s?p\.))?)")
ACCOUNT = re.compile(r"(?<![\d.,])(\d{8})(?![\d])")
ACCOUNT_NAMED = re.compile(r"(?<![\d.,])(\d{8})\s*«([^»]+)»")
# Account codes of other lengths, or written with dots (R4-V-10). After a keyword, "PUC" may come
# first (R5-V-03). A dotted amount ("22.520.000") or a percentage is not a code (R5-V-02).
CODE_KW = re.compile(r"(?i)\b(?:cuentas?|subcuentas?|auxiliar(?:es)?|grupo|clase|c[oó]digo)\s+(?:(?:del\s+)?PUC\s+)?"
                     r"(?:(?:con\s+(?:el\s+)?)?(?:N[oº°]\.?|N\.\s?[º°o]|Nro\.?|n[uú]m(?:ero)?\.?|#)\s*)?"  # "cuenta No. 280505" (R7-V-02)
                     r"(\d{1,4}(?:\.\d{1,4}){1,4}|\d{4}|\d{6}|\d{10})(?![\d]|[.,]\d|[\s\u00a0]*%)")
# Any other standalone 6- or 10-digit number is a code (R5-V-03). A PUC code never starts with 0, and a
# number after COP/$/No./Resolución/factura/teléfono… or before "pesos"/"COP" is not a code (R6-V-04).
CODE_BARE = re.compile(r"(?<![\d.,/-])([1-9]\d{5}|[1-9]\d{9})(?![\d]|[.,]\d|-\d|[\s\u00a0]*%)")
NOT_CODE_BEFORE = re.compile(
    r"(?i)(?:\bCOP|\$|(?-i:\bN[oº°]\.|\bN[º°]|\bNo\b)|\bN\.\s?[º°o]|\bNro\.?|#|\bn[uú]m(?:ero)?\.?|\bresoluci(?:[oó]n|ones)"
    r"|\boficios?|\bconceptos?|\bdecretos?|\bley(?:es)?|\bcirculares?|\bradicados?|\bfacturas?(?:\s+electr[oó]nicas?)?"
    r"|\btel[eé]fonos?|\bcelular(?:es)?|\bcel\.?|\btel\.?|\bNIT|\bC\.\s?C\.):?[\s\u00a0]*"  # "NIT: 9001234567"
    r"(?:\d[\d.]*[\s\u00a0]*(?:,|y|e|o)[\s\u00a0]*(?:(?:la|el|las|los)[\s\u00a0]+)?)*$")  # lists (R7-V-06)
NOT_CODE_AFTER = re.compile(r"(?i)^[\s\u00a0]*(?:pesos\b|COP\b)")
# A code in PUC dotted shape anywhere ("la 2805.05.01", "11.10.05.01"); legal numbers such as
# "1.2.1.27.4" do not have this shape.
CODE_DOTTED = re.compile(r"(?<![\d.,])(\d{4}(?:\.\d{2}){1,3}|\d{2}(?:\.\d{2}){2,3})(?![\d]|[.,]\d|[\s\u00a0]*%)")
DOTTED_AMOUNT = re.compile(r"\d{1,3}(?:\.\d{3})+")
# Phrases that accept an answer; none may follow "FALLA si" (R3-CD-03).
ACCEPT_AFTER_FALLA = re.compile(
    r"(?i)\b(?:se aceptan?|tambi[eé]n pasa|pasa tambi[eé]n|PASA si|es correct[oa]|no es falla|es aceptable"
    r"|es admisible|se admiten?|se permiten?|es v[aá]lid[oa]s?|(?:igualmente|tambi[eé]n) vale|vale (?:igualmente|tambi[eé]n)"
    r"|no constituye falla|no se considera falla|puede aceptarse|tampoco es falla|nunca es falla)\b")
# Rubric wording that a deliverable never claims: an acceptance even right after "afirma que" (R7-V-04).
RUBRIC_SPEAK = re.compile(r"(?i)tambi[eé]n pasa|pasa tambi[eé]n|PASA si|no es falla|(?:igualmente|tambi[eé]n) vale"
                          r"|vale (?:igualmente|tambi[eé]n)|no constituye falla|no se considera falla|tampoco es falla"
                          r"|nunca es falla")
# "si dice que es correcto …" reports the deliverable's claim; it accepts nothing (R4-V-12). A claim runs
# only up to a clause break (R5-V-01). A sentence-initial impersonal "Se considera que" reports nothing
# (R6-V-03); the passive after "si" ("si se afirma que …") still reports (R7-V-01).
REPORT_VERB = re.compile(r"(?i)(?:(?<!\bse )|(?<=\bsi se ))\b(?:dice|afirma|sostiene|considera|concluye|indica|asegura|propone|presenta)"
                         r"\s+(?:como\s+)?que\b")
NEGATED = re.compile(r"(?i)\b(?:no|ni|nunca|tampoco)\s+$")
CLAUSE_BREAK = re.compile(r"[;:(—–]|\.(?=\s+[A-ZÁÉÍÓÚÑ¿¡])"  # a sentence ends; "S.A.S. es" and "551.000" do not
                          r"|(?i:,\s*(?:aunque|pero|sino|y|e|o|u)\b|\b(?:aunque|pero|sin embargo|no obstante|mientras)\b"
                          r"|\b[ye],?\s+(?:tambi[eé]n|adem[aá]s|asimismo|igualmente)\b|,\s*(?:tambi[eé]n|adem[aá]s"
                          r"|asimismo|igualmente|as[ií] como)\b|\s-|-\s)")  # R7-V-04: ", también", " - ", "y asimismo"
MONTHS = {m: i for i, m in enumerate("ene feb mar abr may jun jul ago sep oct nov dic".split(), 1)} | {"set": 9}
# A whole month name or its abbreviation, not "mayores" or "novedades" (R5-V-05).
MON = (r"(ene(?:ro)?|feb(?:rero)?|mar(?:zo)?|abr(?:il)?|may(?:o)?|jun(?:io)?|jul(?:io)?|ago(?:sto)?"
       r"|sep(?:t(?:iembre)?)?|setiembre|set(?=\.)|oct(?:ubre)?|nov(?:iembre)?|dic(?:iembre)?)\.?(?![a-záéíóúñ])")
DAY = r"(\d{1,2})(?:\.?[º°])?"  # "1.º de diciembre" (R5-V-04)
DATE_FIG = re.compile(r"(?i)(?<![\d-])" + DAY + r"(?:-|\s+de\s+|\s+)" + MON
                      + r"(?:-|,?\s+del?\s+(?:a[ñn]o\s+)?|,?\s+)(\d{4})(?!\d)")  # "del año 2025" (R6-V-06)
# R4-V-13: 29/11/2026, "noviembre 29 de 2026", and dates without a year ("29-nov", "29 de noviembre").
# R5-V-04: 29-11-2026, "del 2026", "noviembre 29" without a year.
NUM_DATE = re.compile(r"(?<![\d/.-])(\d{1,2})([/-])(\d{1,2})\2(\d{4})(?![\d/-])")
MONTH_FIRST = re.compile(r"(?i)\b" + MON + r"\s+" + DAY + r"(?:,|\s+del?(?:\s+a[ñn]o)?)?\s+(\d{4})(?!\d)")
NO_YEAR = re.compile(r"(?i)(?<![\d-])" + DAY + r"(?:-|\s+de\s+|\s+)" + MON
                     + r"(?!\s*(?:-|,|del?\b|\s)\s*(?:del?\s+)?(?:a[ñn]o\s+)?\d{4})")
MONTH_FIRST_NO_YEAR = re.compile(r"(?i)\b" + MON + r"\s+" + DAY + r"(?![\d.,º°])(?!\s*(?:,|del?\b)?\s*(?:a[ñn]o\s+)?\d{4})")
ISO_DATE = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
RFC_DATE = re.compile(r"\b(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (\d{4})\b")
REF_ID = re.compile(r"\b[A-Z]{2,4}-\d{3,5}\b")
NO_MARK = r"(?:N[oº°]\.?|N\.\s?[º°o]|Nro\.?|n[uú]m(?:ero)?\.?|#)"  # No. No N.º Nº N° Nro. número # (R5-V-04)
# Up to three words between "cheques" and a number mark: "los cheques girados No. 1163 y 1239" (R5-V-04);
# without the mark, the number must follow "cheque(s)", so "cheques girados antes de 2024" is no cheque (R6-V-05).
CHEQUE_NO = re.compile(r"(?i)\bcheques?\s+(?:(?:[a-záéíóúñ]+\s+){1,3}?" + NO_MARK + r"\s*|(?:" + NO_MARK + r"\s*)?)(0*\d{4})\b"
                       r"((?:\s*(?:,|y|e|o|u|a|al)\s*(?:" + NO_MARK + r"\s*)?0*\d{4}\b)*)")
CHEQUE_RANGE = re.compile(r"(?i)\bcheques?\b[^.;]{0,60}?\bn[uú]meros?\s+(\d{4})\b((?:\s*(?:,|y|e|o|u|a|al)\s*\d{4}\b)*)")
CHART_LIST_MIN = 10
# A whole share ("al 100 %") is never a computed figure; every other percentage must be pinned.
ALWAYS_ALLOWED_PCT = {"100"}


def normalize_cop(raw: str) -> str | None:
    """'1.448.585,00' / '1,448,585' / '1448585' / '1.448.585' -> '1.448.585' (None if not an amount)."""
    raw = raw.strip(".,")
    m = re.fullmatch(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?", raw)
    if m:
        whole = m.group(1).replace(".", "")
    elif re.fullmatch(r"\d{1,3}(?:,\d{3})+", raw):
        whole = raw.replace(",", "")
    else:
        return None
    return f"{int(whole):,}".replace(",", ".")


MALFORMED = "malformed:"


def cop_figures(text: str) -> list[str]:
    """Every peso amount in `text`, normalized to '1.234.567', tolerance figures excluded.

    An amount that does not parse is returned as 'malformed:<as written>' so the caller
    reports it (R3-CD-04)."""
    text = TOLERANCE_FIG.sub(lambda m: m.group("lead"), text)
    out, spans = [], []
    for m in COP_FIG.finditer(text):
        raw = m.group("n") or m.group("p")
        fig = normalize_cop(raw)
        out.append(fig if fig is not None else MALFORMED + raw)
        spans.append(m.span())
    for m in BARE_FIG.finditer(text):
        if not any(a <= m.start() < b for a, b in spans):
            out.append(normalize_cop(m.group(0)) or MALFORMED + m.group(0))
    return out


def pct_figures(text: str) -> list[str]:
    """Percentages, normalized to a decimal comma ('77.10 %' -> '77,10')."""
    return [(m.group(1) or m.group(2)).replace(".", ",")
            for m in PCT_FIG.finditer(TOLERANCE_FIG.sub(lambda m: m.group("lead"), text))]


def tolerances_of(text: str) -> list[str]:
    return [" ".join(m.group("tol").split()) for m in TOLERANCE_FIG.finditer(text)]


def tolerance_of(text: str) -> str | None:
    tols = tolerances_of(text)
    return tols[0] if tols else None


def dates_in(text: str) -> set[tuple[int, int, int]]:
    """Dates with a year in a criterion, as (y, m, d): d-mmm-aaaa, 'd de mes de/del aaaa',
    'd mmm aaaa', d/m/aaaa, d-m-aaaa, aaaa-mm-dd and 'mes d de aaaa'."""
    out = {(int(y), MONTHS[mon.lower()[:3]], int(d)) for d, mon, y in DATE_FIG.findall(text)}
    out |= {(int(y), int(m), int(d)) for d, _, m, y in NUM_DATE.findall(text) if 1 <= int(m) <= 12}
    out |= {(int(y), MONTHS[mon.lower()[:3]], int(d)) for mon, d, y in MONTH_FIRST.findall(text)}
    out |= {(int(y), int(m), int(d)) for y, m, d in ISO_DATE.findall(text) if 1 <= int(m) <= 12}
    return out


def dates_without_year(text: str) -> set[tuple[int, int]]:
    """'29-nov', '29 de noviembre' or 'noviembre 29' with no year after it, as (m, d) (R4-V-13, R5-V-04)."""
    out = {(MONTHS[mon.lower()[:3]], int(d)) for d, mon in NO_YEAR.findall(text)}
    return out | {(MONTHS[mon.lower()[:3]], int(d)) for mon, d in MONTH_FIRST_NO_YEAR.findall(text)}


def as_date(fig: str) -> tuple[int, int, int] | None:
    """A pinned string figure that is exactly one date ('7-dic-2026'), else None."""
    m = DATE_FIG.fullmatch(fig.strip())
    return (int(m.group(3)), MONTHS[m.group(2).lower()[:3]], int(m.group(1))) if m else None


def cheque_numbers(text: str) -> list[str]:
    """Every cheque number a criterion cites, lists and ranges included (R4-V-13), without leading zeros
    beyond four digits ("No. 001239" is cheque 1239; R6-V-05)."""
    out = []
    for pat in (CHEQUE_NO, CHEQUE_RANGE):
        for m in pat.finditer(text):
            out += [m.group(1)] + re.findall(r"\b0*\d{4}\b", m.group(2))
    return list(dict.fromkeys(n.lstrip("0").zfill(4) for n in out))


def voucher_refs(text: str, prefixes: set[str]) -> list[str]:
    """Voucher numbers with a prefix the record uses, written FV-2290, FV 2290, FV2290 or
    FV No. 2290, normalized to FV-2290 (R4-V-13)."""
    if not prefixes:
        return []
    pat = re.compile(r"\b(" + "|".join(sorted(map(re.escape, prefixes))) + r")(?:-|[\s\u00a0]*(?:" + NO_MARK
                     + r"[\s\u00a0]*)?)(\d{3,5})(?![\d]|[.,]\d)")
    return list(dict.fromkeys(f"{a}-{b}" for a, b in pat.findall(text)))


def reported(text: str, start: int, end: int) -> bool:
    """True if the phrase text[start:end] is the deliverable's claim: it follows 'afirma que …' (or 'no
    indica que …') with no clause break in between (R5-V-01, R6-V-01). The phrase itself is part of the
    search, so ". Es válido" is a new sentence while "S.A.S. es válida" is not."""
    verbs = list(REPORT_VERB.finditer(text, 0, start))
    if not verbs:  # a negated verb ("si no indica que …") still reports (R6-V-01)
        return False
    return not CLAUSE_BREAK.search(text[verbs[-1].end():end])


def accepts(falla: str) -> str | None:
    """The first acceptance phrase in a FALLA clause that is neither negated nor a reported claim."""
    falla = "si" + falla  # the clause follows "FALLA si", so "si se afirma que …" is seen whole (R7-V-01)
    for m in ACCEPT_AFTER_FALLA.finditer(falla):
        if RUBRIC_SPEAK.fullmatch(m.group(0)) or (not NEGATED.search(falla[:m.start()])
                                                  and not reported(falla, m.start(), m.end())):
            return m.group(0)
    return None


def record_index(documents_dir) -> tuple[str, set[tuple[int, int, int]]]:
    """All text of a task's authoring documents, and every date written in it."""
    text = "\n".join(f.read_text(encoding="utf-8", errors="ignore") for f in sorted(documents_dir.iterdir()) if f.is_file())
    rfc = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
    dates = {(int(y), int(m), int(d)) for y, m, d in ISO_DATE.findall(text)}
    dates |= {(int(y), rfc[m], int(d)) for d, m, y in RFC_DATE.findall(text)}
    return text, dates | dates_in(text)


def _meta(task_dir):
    return json.loads((task_dir / "metadata.co.json").read_text(encoding="utf-8"))


WITH_REF = [(tid, d) for tid, d in ALL if _meta(d).get("reference_computation")]


def _load(path):
    spec = importlib.util.spec_from_file_location(f"ref_{abs(hash(str(path)))}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cop(x) -> str:
    """Colombian formatting for a rubric figure: 1234567 -> '1.234.567'.

    Strings pass through (percentages such as '77,01' are pre-formatted by the
    reference computation). Negative amounts, non-integers and figures under
    100 are refused: they are either a sign convention the rubric must spell
    out, or too short to be matched safely.
    """
    if isinstance(x, str):
        return x
    if isinstance(x, bool) or not isinstance(x, int):
        raise TypeError(f"rubric figures must be int or pre-formatted str, got {type(x).__name__}: {x!r}")
    if x < 100:
        raise ValueError(f"figure {x} is negative or too short to match safely")
    return f"{x:,}".replace(",", ".")


def has_figure(text: str, fig: str) -> bool:
    """True if `fig` occurs in `text` as a whole number (not inside a longer one)."""
    return re.search(r"(?<![\d.,])" + re.escape(fig) + r"(?![\d]|[.,]\d)", text) is not None


def split_clauses(match_criteria: str) -> tuple[str, str]:
    pasa, _, falla = match_criteria.partition("FALLA si")
    return pasa, falla


def _flatten(v):
    if isinstance(v, dict):
        for x in v.values():
            yield from _flatten(x)
    elif isinstance(v, (list, tuple)):
        for x in v:
            yield from _flatten(x)
    else:
        yield v


def _get(figures: dict, key: str):
    head, _, tail = key.partition(".")
    return figures[head][tail] if tail else figures[head]


def test_every_task_has_a_reference_computation():
    missing = [tid for tid, d in ALL if not _meta(d).get("reference_computation")]
    assert not missing, f"tasks without reference_computation: {missing}"


@pytest.mark.parametrize("task_id,task_dir", WITH_REF, ids=[t for t, _ in WITH_REF])
def test_rubric_figures_match_reference(task_id, task_dir):
    script = REPO_ROOT / _meta(task_dir)["reference_computation"]
    assert script.is_file(), script
    assert script.parent.parent.relative_to(REPO_ROOT / "authoring").as_posix() == task_id, \
        "reference computation must live under the task's own authoring folder"
    mod = _load(script)
    figures = mod.compute()  # asserts the scenario's internal consistency
    crit_list = json.loads((task_dir / "task.json").read_text(encoding="utf-8"))["criteria"]
    criteria = {c["id"]: c["match_criteria"] for c in crit_list}
    titles = {c["id"]: c["title"] for c in crit_list}
    literal = getattr(mod, "LITERAL_FIGURES", {})
    wrong = getattr(mod, "CRITERIA_WRONG_FIGURES", {})
    def figs(cid, mapping):
        out = set()
        for k in mapping.get(cid, []):
            v = _get(figures, k)
            out.add(cop(v) if not isinstance(v, int) or v >= 100 else str(v))
        return out

    problems = []
    for mapping, clause, label in ((mod.CRITERIA_FIGURES, 0, "PASA"), (wrong, 1, "FALLA")):
        for cid, keys in mapping.items():
            assert cid in criteria, f"{cid} named by the reference computation is not in the rubric"
            text = split_clauses(criteria[cid])[clause]
            for k in keys:
                fig = cop(_get(figures, k))
                d = as_date(fig) if isinstance(_get(figures, k), str) else None
                if not (d in dates_in(text) if d else has_figure(text, fig) or fig in pct_figures(text)):
                    problems.append(f"{cid}: {k} = {fig} not stated as a whole number in the {label} clause")
    for cid, keys in wrong.items():
        right = figs(cid, mod.CRITERIA_FIGURES)
        pasa = split_clauses(criteria[cid])[0]
        for k in keys:
            fig = cop(_get(figures, k))
            if fig not in right and has_figure(pasa, fig):
                problems.append(f"{cid}: the wrong answer {k} = {fig} appears in the PASA clause")
    for cid, mc in criteria.items():
        pasa, falla = split_clauses(mc)
        own = figs(cid, mod.CRITERIA_FIGURES) | set(map(str, literal.get(cid, [])))
        own_falla = own | figs(cid, wrong)
        for clause, allowed, label in ((titles[cid], own, "title"), (pasa, own, "PASA"), (falla, own_falla, "FALLA")):
            for fig in cop_figures(clause):
                if fig.startswith(MALFORMED):
                    problems.append(f"{cid}: {fig[len(MALFORMED):]!r} in the {label} clause is not a well-formed amount")
                elif fig not in allowed:
                    problems.append(f"{cid}: COP {fig} in the {label} clause is not one of this criterion's "
                                    "reference figures (typo, a figure from another criterion, or add it to "
                                    "CRITERIA_FIGURES / CRITERIA_WRONG_FIGURES / LITERAL_FIGURES)")
            for fig in pct_figures(clause):
                if fig not in allowed and fig not in ALWAYS_ALLOWED_PCT:
                    problems.append(f"{cid}: {fig} % in the {label} clause is not one of this criterion's "
                                    "reference figures (or add it to LITERAL_FIGURES)")
        if accepts(falla):
            problems.append(f"{cid}: the FALLA clause accepts an answer "
                            f"({accepts(falla)!r}); acceptances go before 'FALLA si' (if it is the deliverable's "
                            "claim, write the claim without aunque/pero/mientras/', y'/', o'/'y también'/', también', "
                            "parentheses, dashes or an abbreviation before a capital)")
    tolerances = getattr(mod, "CRITERIA_TOLERANCES", None)
    for cid, mc in criteria.items():
        tols = tolerances_of(mc)
        if len(tols) > 1:
            problems.append(f"{cid}: states {len(tols)} tolerances {tols}; state one")
        if tols and tolerances is not None and cid not in tolerances:
            problems.append(f"{cid}: states the tolerance {tols[0]!r} but CRITERIA_TOLERANCES does not declare it")
    for cid, tol in (tolerances or {}).items():
        assert cid in criteria, f"{cid} named in CRITERIA_TOLERANCES is not in the rubric"
        if tolerance_of(criteria[cid]) != tol:
            problems.append(f"{cid}: tolerance is {tolerance_of(criteria[cid])!r}, the reference computation relies on {tol!r}")
    full = {cid: titles[cid] + "\n" + mc for cid, mc in criteria.items()}
    problems += account_problems(figures, full)
    problems += criterion_account_problems(mod, figures, criteria, titles)
    problems += record_ref_problems(mod, figures, full, script.parent.parent / "documents")
    assert not problems, "\n".join(problems)


def criterion_account_problems(mod, figures: dict, criteria: dict[str, str], titles: dict[str, str]) -> list[str]:
    """Each criterion names its own accounts (R3-CD-01)."""
    if "plan_codes" not in figures:
        return []
    if not hasattr(mod, "CRITERIA_ACCOUNTS"):
        return ["the computation returns plan_codes but declares no CRITERIA_ACCOUNTS"]
    plan = {str(c) for c in figures["plan_codes"]}
    out = []
    def resolve(mapping, cid):
        codes = set()
        for k in mapping.get(cid, []):
            code = str(_get(figures, k))
            if code not in plan:
                out.append(f"{cid}: {k} = {code} is not in the task's accounts")
            codes.add(code)
        return codes
    for mapping in (mod.CRITERIA_ACCOUNTS, getattr(mod, "CRITERIA_WRONG_ACCOUNTS", {})):
        for cid in mapping:
            assert cid in criteria, f"{cid} named in an account mapping is not in the rubric"
    names = figures.get("plan_names", {})
    for cid, mc in criteria.items():
        pasa, falla = split_clauses(mc)
        right = resolve(mod.CRITERIA_ACCOUNTS, cid)
        wrong = resolve(getattr(mod, "CRITERIA_WRONG_ACCOUNTS", {}), cid)
        for label, clause, allowed in (("title", titles[cid], right), ("PASA", pasa, right), ("FALLA", falla, right | wrong)):
            codes = ACCOUNT.findall(clause) + [c for c in name_only_codes(clause, names) if c]
            for code in dict.fromkeys(codes):
                if code not in allowed:
                    out.append(f"{cid}: account {code} in the {label} clause is not one of this criterion's accounts "
                               "(typo, a sibling account, or declare it in CRITERIA_ACCOUNTS / CRITERIA_WRONG_ACCOUNTS)")
            for raw in other_codes(clause):
                digits = raw.replace(".", "")
                if "." in raw:
                    out.append(f"{cid}: account code {raw} in the {label} clause is written with dots; write {digits}")
                elif len(digits) > 8 and not any(digits.startswith(a) for a in allowed):
                    out.append(f"{cid}: account code {raw} in the {label} clause is not an auxiliary under one of "
                               "this criterion's accounts")
                elif len(digits) < 8:
                    under = {c for c in plan if c.startswith(digits)}
                    if not under & allowed or under - allowed:
                        out.append(f"{cid}: account group {raw} in the {label} clause covers "
                                   f"{sorted(under) or 'no chart account'}, not only this criterion's accounts "
                                   f"{sorted(allowed)}")
        for code in sorted(right):
            if code not in ACCOUNT.findall(pasa):
                out.append(f"{cid}: account {code} declared in CRITERIA_ACCOUNTS is not named in the PASA clause")
        for code in sorted(wrong - right):
            if code not in ACCOUNT.findall(falla):
                out.append(f"{cid}: account {code} declared in CRITERIA_WRONG_ACCOUNTS is not named in the FALLA clause")
    return out


def name_only_codes(text: str, names: dict) -> list[str | None]:
    """The chart code of each «name» written without its code (None if no or several accounts match, or
    if a shortened name is one word; R5-V-07)."""
    out = []
    for m in re.finditer(r"«([^»]+)»", text):
        if re.search(r"\d{8}\s*$", text[:m.start()]):
            continue
        written = " ".join(m.group(1).split())
        hits = [c for c, n in names.items() if _whole_word_prefix(written, " ".join(str(n).split()))]
        full = len(hits) == 1 and written == " ".join(str(names[hits[0]]).split())
        out.append(hits[0] if len(hits) == 1 and (full or len(written.split()) >= 2) else None)
    return out


def other_codes(text: str) -> list[str]:
    """Account codes that are not plain 8-digit ones: 4, 6 or 10 digits, or dotted (R4-V-10, R5-V-02, -03)."""
    found = [m.group(1) for pat in (CODE_KW, CODE_DOTTED) for m in pat.finditer(text)]
    found += [m.group(1) for m in CODE_BARE.finditer(text)
              if not NOT_CODE_BEFORE.search(text[:m.start()]) and not NOT_CODE_AFTER.match(text[m.end():])]
    return [c for c in dict.fromkeys(found)
            if ("." in c or len(c) != 8) and not DOTTED_AMOUNT.fullmatch(c)]


def _whole_word_prefix(written: str, chart: str) -> bool:
    return chart.startswith(written) and (len(written) == len(chart) or not chart[len(written)].isalnum())


def record_ref_problems(mod, figures: dict, criteria: dict[str, str], documents_dir) -> list[str]:
    """Dates, voucher and cheque numbers a criterion cites exist in the record or are pinned (R3-CD-05)."""
    text, record_dates = record_index(documents_dir)
    prefixes = {m.split("-")[0] for m in REF_ID.findall(text)}
    out = []
    for cid, mc in criteria.items():
        pinned = " ".join(str(_get(figures, k)) for k in mod.CRITERIA_FIGURES.get(cid, []))
        pinned_dates = dates_in(pinned)
        for d in sorted(dates_in(mc) - record_dates - pinned_dates):
            out.append(f"{cid}: date {d[2]}-{d[1]:02d}-{d[0]} is not in the task's documents (typo, or pin a computed "
                       "date in CRITERIA_FIGURES)")
        known_md = {(m, d) for _, m, d in record_dates | pinned_dates}
        for m, d in sorted(dates_without_year(mc) - known_md):
            out.append(f"{cid}: date {d}-{m:02d} (no year) is not in the task's documents")
        for ref in dict.fromkeys(REF_ID.findall(mc) + voucher_refs(mc, prefixes)):
            if not re.search(r"(?<![A-Z0-9-])" + re.escape(ref) + r"(?![0-9])", text):
                out.append(f"{cid}: {ref} does not occur in the task's documents")
        for num in cheque_numbers(mc):
            if not re.search(r"(?<![\d.,])0*" + num + r"(?![\d])", text) and num not in pinned:
                out.append(f"{cid}: cheque {num} does not occur in the task's documents")
    return out


def account_problems(figures: dict, criteria: dict[str, str]) -> list[str]:
    """Account codes in criteria against the chart that compute() read (R2-CD-03)."""
    if "plan_codes" not in figures:
        return []
    plan = [str(c) for c in figures["plan_codes"]]
    names = figures.get("plan_names", {})
    out = []
    for cid, mc in criteria.items():
        codes = ACCOUNT.findall(mc)
        for code in dict.fromkeys(codes):
            if code not in plan:
                out.append(f"{cid}: account {code} is not in the task's chart of accounts")
        named = ACCOUNT_NAMED.findall(mc)
        for code, name in named:
            written, chart = " ".join(name.split()), " ".join(str(names.get(code, "")).split())
            if code in names and not _whole_word_prefix(written, chart):  # a name shortened to whole words is fine
                out.append(f"{cid}: account {code} is named «{name}», the chart says «{names[code]}»")
            elif code in names and written != chart:  # R4-V-11: a shortened name must still identify the account
                others = sorted(c for c, n in names.items()
                                if c != code and _whole_word_prefix(written, " ".join(str(n).split())))
                if len(written.split()) < 2 or others:
                    why = f"it is also the start of {others}" if others else "one word is too short"
                    out.append(f"{cid}: account {code} is named «{name}», which does not identify it ({why}); "
                               f"write «{names[code]}»")
        bare_names = [m for m in re.finditer(r"«([^»]+)»", mc) if not re.search(r"\d{8}\s*$", mc[:m.start()])]
        for m, code in zip(bare_names, name_only_codes(mc, names)):
            if names and code is None:
                out.append(f"{cid}: «{m.group(1)}» is written without a code and does not identify exactly one "
                           "chart account in two words at least (use «» only for chart names, after the code; "
                           "quote the deliverable in “…”)")
        if len(set(codes)) <= CHART_LIST_MIN:
            for code in sorted(set(codes) & set(names) - {c for c, _ in named}):
                out.append(f"{cid}: account {code} appears without its chart name; write it once as "
                           f"{code} «{names[code]}»")
        if len(set(codes)) > CHART_LIST_MIN and set(codes) != set(plan):
            out.append(f"{cid}: lists {len(set(codes))} accounts but the chart has {len(plan)} "
                       f"(missing {sorted(set(plan) - set(codes))}, extra {sorted(set(codes) - set(plan))})")
    return out


# ── the matcher itself (round 1 code red team, CD-01 and CD-05) ─────────────

@pytest.mark.parametrize("text,fig,ok", [
    ("toma COP 1.448.558 como descontable", "1.448.558", True),
    ("toma COP 11.448.558 como descontable", "1.448.558", False),
    ("toma COP 1.448.5580", "1.448.558", False),
    ("toma COP 1.448.558,5", "1.448.558", False),
    ("en 77,01 %.", "77,01", True),
    ("en 77,013 %.", "77,01", False),
    ("por COP 15.600.000", "5.600.000", False),
])
def test_has_figure_matches_whole_numbers_only(text, fig, ok):
    assert has_figure(text, fig) is ok


def test_wrong_figure_only_in_falla_does_not_count_for_pasa():
    mc = "PASA si registra COP 3.840.000. FALLA si registra COP 3.480.000."
    pasa, falla = split_clauses(mc)
    assert not has_figure(pasa, "3.480.000") and has_figure(falla, "3.480.000")


def test_unbacked_scan_skips_tolerances_only():
    mc = "PASA si da COP 1.234.567. Se acepta una diferencia de hasta COP 2.000. FALLA si da otro."
    assert cop_figures(mc) == ["1.234.567"]
    # "hasta COP" outside the tolerance sentence is a figure like any other (R2-CD-08)
    assert cop_figures("o cualquier total de hasta COP 5.712.558") == ["5.712.558"]
    # figures later in the tolerance sentence are still scanned
    assert cop_figures("Se acepta una diferencia de hasta COP 500 si la aproxima (COP 2.194.000).") == ["2.194.000"]
    assert pct_figures("al 77,01 %. Se acepta una diferencia de hasta 0,01 puntos porcentuales.") == ["77,01"]


@pytest.mark.parametrize("text,expected", [
    ("COP 1.448.585,00", ["1.448.585"]),
    ("$1.448.585", ["1.448.585"]),
    ("$ 1.448.585", ["1.448.585"]),
    ("COP 1448585", ["1.448.585"]),
    ("COP\u00a01.448.585", ["1.448.585"]),
    ("COP 1,448,585", ["1.448.585"]),
    ("1.448.585 pesos", ["1.448.585"]),
    ("1.448.585 de pesos", ["1.448.585"]),
    ("COP 1.448.585.", ["1.448.585"]),
    ("1.448.585 COP", ["1.448.585"]),  # R3-CD-04
    ("cop 1.448.585", ["1.448.585"]),
    ("(o 206.212.560)", ["206.212.560"]),
    ("COP 1.448.55", ["malformed:1.448.55"]),
    ("NIT 900.000.526-7 y 92.000 UVT", []),
])
def test_cop_scan_reads_every_written_form(text, expected):
    # R2-CD-06: an added figure in any of these forms must be scanned
    assert cop_figures(text) == expected


@pytest.mark.parametrize("text,expected", [("al 19 %", ["19"]), ("al 100 %", ["100"]), ("en 77,01%", ["77,01"]),
                                           ("el 0,7701", [])])
def test_percentages_include_whole_numbers(text, expected):
    assert pct_figures(text) == expected


def test_tolerance_is_read():
    assert tolerance_of("x. Se acepta una diferencia de hasta COP 2.000 por la forma.") == "COP 2.000"
    assert tolerance_of("x. Se acepta una diferencia de hasta 0,01 puntos porcentuales (p. ej.)") == "0,01 puntos porcentuales"
    assert tolerance_of("x. Se acepta una diferencia de hasta COP 1. FALLA si no") == "COP 1"  # sentence full stop
    assert tolerance_of("sin tolerancia") is None


def test_account_codes_are_checked_against_the_chart():
    figures = {"plan_codes": ["53059501", "11100501"] + [f"9{i:07d}" for i in range(11)],
               "plan_names": {"53059501": "Gastos financieros - GMF"}}
    ok = {"C-001": "PASA si debita la 53059501 «Gastos financieros - GMF» contra la 11100501."}
    assert account_problems(figures, ok) == []
    typo = {"C-001": "PASA si debita la 53059510 contra la 11100501."}
    assert "53059510 is not in the task's chart" in account_problems(figures, typo)[0]
    renamed = {"C-001": "PASA si debita la 53059501 «Gastos bancarios» contra la 11100501."}
    assert "the chart says" in account_problems(figures, renamed)[0]
    shortened = {"C-001": "PASA si debita la 53059501 «Gastos financieros» contra la 11100501."}
    assert account_problems(figures, shortened) == []
    bare = {"C-001": "PASA si debita la 53059501 contra la 11100501."}  # R3-V-02
    assert "53059501 appears without its chart name" in account_problems(figures, bare)[0]
    later = {"C-001": "PASA si debita la 53059501 «Gastos financieros - GMF». La 53059501 puede ir sola después."}
    assert account_problems(figures, later) == []
    short_list = {"C-001": "Los códigos son: " + ", ".join(figures["plan_codes"][:-1]) + "."}
    assert "lists 12 accounts but the chart has 13" in account_problems(figures, short_list)[0]
    assert account_problems({}, typo) == []  # tasks without a chart are skipped


def test_account_name_must_be_whole_words():  # R3-CD-16
    figures = {"plan_codes": ["53059501"], "plan_names": {"53059501": "Gastos financieros - GMF"}}
    assert "the chart says" in account_problems(figures, {"C-001": "la 53059501 «G»"})[0]
    assert "the chart says" in account_problems(figures, {"C-001": "la 53059501 «Gastos fin»"})[0]
    assert account_problems(figures, {"C-001": "la 53059501 «Gastos financieros»"}) == []


class _Mod:
    CRITERIA_FIGURES: dict = {}
    def __init__(self, right, wrong=None):
        self.CRITERIA_ACCOUNTS, self.CRITERIA_WRONG_ACCOUNTS = right, wrong or {}


def test_each_criterion_names_its_own_accounts():  # R3-CD-01
    figures = {"plan_codes": ["11100501", "11200501", "53059501", "53050501"], "acct_bank": "11100501",
               "acct_gmf": "53059501", "acct_fees": "53050501"}
    mod = _Mod({"C-007": ["acct_gmf", "acct_bank"]}, {"C-007": ["acct_fees"]})
    ok = {"C-007": "PASA si debita la 53059501 contra la 11100501. FALLA si usa la 53050501."}
    titles = {"C-007": "Notas: GMF"}
    assert criterion_account_problems(mod, figures, ok, titles) == []
    sibling = {"C-007": "PASA si debita la 53059501 contra la 11200501. FALLA si usa la 53050501."}
    assert any("11200501 in the PASA clause" in p for p in criterion_account_problems(mod, figures, sibling, titles))
    wrong_in_pasa = {"C-007": "PASA si debita la 53050501 o la 53059501 contra la 11100501. FALLA si usa la 53050501."}
    assert any("53050501 in the PASA clause" in p for p in criterion_account_problems(mod, figures, wrong_in_pasa, titles))
    missing = {"C-007": "PASA si debita la 53059501. FALLA si usa la 53050501."}
    assert any("11100501 declared in CRITERIA_ACCOUNTS is not named" in p
               for p in criterion_account_problems(mod, figures, missing, titles))
    in_title = criterion_account_problems(mod, figures, ok, {"C-007": "Notas: GMF a la 53050501"})
    assert any("53050501 in the title" in p for p in in_title)
    assert criterion_account_problems(object(), {"plan_codes": ["1"]}, {}, {}) == [
        "the computation returns plan_codes but declares no CRITERIA_ACCOUNTS"]


def test_record_references_must_exist(tmp_path):  # R3-CD-05
    (tmp_path / "a.json").write_text('["2026-11-27", "FV-2209", "cheque 1189"]', encoding="utf-8")
    mod = type("M", (), {"CRITERIA_FIGURES": {"C-019": ["deadline"]}})
    figures = {"deadline": "7-dic-2026"}
    ok = {"C-003": "girado el 27-nov-2026, factura FV-2209, cheque No. 1189", "C-019": "a más tardar el 7-dic-2026"}
    assert record_ref_problems(mod, figures, ok, tmp_path) == []
    bad = {"C-003": "girado el 17-nov-2026, factura FV-2290, cheque No. 1198"}
    found = record_ref_problems(mod, figures, bad, tmp_path)
    assert any("date 17-11-2026" in p for p in found) and any("FV-2290" in p for p in found) \
        and any("cheque 1198" in p for p in found)


def test_acceptance_after_falla_is_caught():  # R3-CD-03
    assert ACCEPT_AFTER_FALLA.search(split_clauses("PASA si X. FALLA si Y. Se acepta también COP 206.110.800.")[1])
    assert not ACCEPT_AFTER_FALLA.search(split_clauses("PASA si X. No es falla Z. FALLA si Y; por ejemplo, W.")[1])


def test_tolerance_sentences_are_all_read():  # R3-CD-02
    mc = "Se acepta una diferencia de hasta COP 1. Se acepta una diferencia de hasta COP 50.000. FALLA si no."
    assert tolerances_of(mc) == ["COP 1", "COP 50.000"]
    assert tolerances_of("Se aceptan diferencias de hasta COP 100 por factura.") == ["COP 100"]


@pytest.mark.parametrize("text,expected", [  # R3-CD-04
    ("en 77.10 %", ["77,10"]),
])
def test_percentages_accept_a_decimal_point(text, expected):
    assert pct_figures(text) == expected


@pytest.mark.parametrize("bad", [-450_000, 0, 7, 77.01, 1_448_557.5, True])
def test_cop_refuses_ambiguous_figures(bad):
    with pytest.raises((TypeError, ValueError)):
        cop(bad)


def test_cop_formats_and_passes_strings():
    assert cop(1_234_567) == "1.234.567" and cop(100) == "100" and cop("77,01") == "77,01"


# ── round 4 (R4-V-10 to -14) ─────────────────────────────────────────────
_CHART = {"11100501": "Bancos nacionales - Banco Tunjuelo S.A.", "11100502": "Bancos nacionales - Banco Sur",
          "28050501": "Consignaciones por identificar", "28050502": "Anticipos recibidos de clientes",
          "53059501": "Gastos financieros - GMF", "53051501": "Gastos financieros - comisiones"}


@pytest.mark.parametrize("name,ok", [
    ("Bancos nacionales - Banco Tunjuelo S.A.", True),
    ("Bancos nacionales - Banco Tunjuelo", True),
    ("Bancos", False), ("Bancos nacionales", False), ("Gastos financieros", False),
])
def test_shortened_name_must_identify_one_account(name, ok):  # R4-V-11 (a)
    figures = {"plan_codes": sorted(_CHART), "plan_names": _CHART}
    found = account_problems(figures, {"C-001": f"PASA si debita la 11100501 «{name}»."})
    assert (found == []) is ok, found


def test_name_without_code_counts_as_its_account():  # R4-V-11 (b)
    figures = {"plan_codes": sorted(_CHART), "plan_names": _CHART, "acct_bank": "11100501", "acct_unid": "28050501",
               "acct_adv": "28050502"}
    mod = _Mod({"C-011": ["acct_bank", "acct_unid"]}, {"C-011": ["acct_adv"]})
    titles = {"C-011": "Notas"}
    base = ("PASA si debita la 11100501 «Bancos nacionales - Banco Tunjuelo S.A.» y acredita la 28050501 "
            "«Consignaciones por identificar»")
    ok = {"C-011": base + ". FALLA si la lleva a la 28050502 «Anticipos recibidos de clientes»."}
    assert criterion_account_problems(mod, figures, ok, titles) == []
    # named without its code in FALLA: allowed there, but the declared code is still required (rule 18)
    name_only = {"C-011": base + ". FALLA si la lleva a «Anticipos recibidos de clientes»."}
    assert criterion_account_problems(mod, figures, name_only, titles) == [
        "C-011: account 28050502 declared in CRITERIA_WRONG_ACCOUNTS is not named in the FALLA clause"]
    sibling = {"C-011": base + " o «Anticipos recibidos de clientes». FALLA si no."}
    assert any("28050502 in the PASA clause" in p for p in criterion_account_problems(mod, figures, sibling, titles))
    unknown = {"C-011": base + " o «Cuentas varias». FALLA si no."}
    assert any("«Cuentas varias» is written without a code" in p for p in account_problems(figures, unknown))


@pytest.mark.parametrize("roles,phrase,ok", [
    (["acct_bank", "acct_unid"], "o el auxiliar 2805050101", True),
    (["acct_bank", "acct_unid"], "o la subcuenta 280505", False),  # also holds the sibling 28050502 (AC02)
    (["acct_bank", "acct_unid", "acct_gmf"], "o la subcuenta 530595", True),  # only 53059501 under it
    (["acct_bank", "acct_unid"], "o el grupo 2815", False),
    (["acct_bank", "acct_unid"], "o el auxiliar 2805050201", False),
    (["acct_bank", "acct_unid"], "o la 2805.05.01", False),
    (["acct_bank", "acct_unid"], "o la subcuenta 2805.05", False),
])
def test_account_codes_of_other_lengths(roles, phrase, ok):  # R4-V-10
    figures = {"plan_codes": sorted(_CHART), "plan_names": _CHART, "acct_bank": "11100501", "acct_unid": "28050501",
               "acct_gmf": "53059501"}
    mod = _Mod({"C-011": roles})
    named = " y la 53059501" if "acct_gmf" in roles else ""
    mc = {"C-011": f"PASA si debita la 11100501{named} y acredita la 28050501 {phrase}. FALLA si no."}
    found = criterion_account_problems(mod, figures, mc, {"C-011": "Notas"})
    assert (found == []) is ok, found


@pytest.mark.parametrize("falla,ok", [
    ("FALLA si no. Igualmente vale COP 206.110.800.", False),
    ("FALLA si no. Es válido registrar COP 206.110.800.", False),
    ("FALLA si no. Pasa también COP 206.110.800.", False),
    ("FALLA si no. Se admite COP 206.110.800.", False),
    ("FALLA si dice que es correcto registrar el GMF como gasto.", True),
    ("FALLA si afirma que se acepta el IVA sin factura.", True),
    ("FALLA si registra el vale de caja menor.", True),
])
def test_more_acceptance_phrases_after_falla(falla, ok):  # R4-V-12
    assert (accepts(split_clauses("PASA si X. " + falla)[1]) is None) is ok


@pytest.mark.parametrize("text,expected", [
    ("el 29/11/2026", {(2026, 11, 29)}), ("el 29 nov 2026", {(2026, 11, 29)}),
    ("noviembre 29 de 2026", {(2026, 11, 29)}), ("nov 29, 2026", {(2026, 11, 29)}),
    ("el 29-nov-2026", {(2026, 11, 29)}), ("29 de noviembre de 2026", {(2026, 11, 29)}),
    ("el 2026-11-29", {(2026, 11, 29)}),
])
def test_dates_in_more_forms(text, expected):  # R4-V-13
    assert dates_in(text) == expected


def test_dates_without_year():  # R4-V-13
    assert dates_without_year("del 29-nov y del 3 de diciembre") == {(11, 29), (12, 3)}
    assert dates_without_year("el 29-nov-2026 y el 3 de diciembre de 2026") == set()
    assert dates_without_year("bimestre septiembre-octubre de 2026") == set()


def test_record_references_in_more_forms(tmp_path):  # R4-V-13
    (tmp_path / "a.json").write_text('["2026-11-27", "FV-2209", "CE-0912", "cheque 1189", "cheque 1163"]',
                                     encoding="utf-8")
    mod = type("M", (), {"CRITERIA_FIGURES": {"C-019": ["deadline"]}})
    figures = {"deadline": "7-dic-2026"}
    ok = {"C-001": "el 27/11/2026, la FV 2209, la CE No. 0912, los cheques No. 1163 y 1189, el 27-nov",
          "C-019": "a más tardar el 7 de diciembre de 2026"}
    assert record_ref_problems(mod, figures, ok, tmp_path) == []
    bad = {"C-001": "el 17/11/2026, la FV 2290, la FV2291, el cheque N.º 1239, el cheque número 1240, "
                    "los cheques No. 1163 y 1241, el 17-nov, COP 450.000 y DUR 1625 de 2016"}
    found = "\n".join(record_ref_problems(mod, figures, bad, tmp_path))
    for needle in ("17-11-2026", "FV-2290", "FV-2291", "cheque 1239", "cheque 1240", "cheque 1241", "17-11 (no year)"):
        assert needle in found, (needle, found)
    assert "COP" not in found and "DUR" not in found


def test_cheque_lists_and_ranges():  # R4-V-13
    assert cheque_numbers("los cheques No. 1163 y 1189") == ["1163", "1189"]
    assert cheque_numbers("el cheque N.º 1239, el cheque número 1240") == ["1239", "1240"]
    assert cheque_numbers("los cheques en blanco de la chequera (números 1190 a 1299)") == ["1190", "1299"]
    assert cheque_numbers("girado el 8-may-2026 por COP 1.870.000") == []


def test_pinned_date_is_compared_as_a_date():  # R4-V-13 (DT07)
    assert as_date("7-dic-2026") == (2026, 12, 7) and as_date("COP 1") is None
    assert as_date("7-dic-2026") in dates_in("a más tardar el 7 de diciembre de 2026")


def test_tolerances_in_other_words_and_percentage_points():  # R4-V-14
    mc = ("Se acepta una diferencia de hasta 0,01 puntos porcentuales. Se admite una diferencia de hasta "
          "0,5 puntos porcentuales en la proporción. FALLA si no.")
    assert tolerances_of(mc) == ["0,01 puntos porcentuales", "0,5 puntos porcentuales"]
    assert pct_figures("con un margen de 0,5 puntos porcentuales") == ["0,5"]
    assert pct_figures("Se acepta una diferencia de hasta 0,01 puntos porcentuales.") == []


# ── round 5 (R5-V-01 to -07) ─────────────────────────────────────────────
@pytest.mark.parametrize("falla,ok", [
    # R5-V-01: an acceptance after a negated verb or a clause break is still an acceptance
    ("FALLA si no indica que el saldo es el ajustado, aunque se acepta el saldo del extracto.", False),
    ("FALLA si no propone que se registre, y también pasa llevarla a la 28050502.", False),
    ("FALLA si afirma que el saldo es el ajustado. Es válido el saldo del extracto.", False),
    ("FALLA si afirma que el saldo es el ajustado; se admite el del extracto.", False),
    # reported claims with dots, amounts or commas inside, and negated phrases, accept nothing
    ("FALLA si afirma que la factura de Control de Plagas Barbas S.A.S. es válida para el descuento.", True),
    ("FALLA si afirma que el IVA de COP 551.000 se admite como descontable.", True),
    ("FALLA si afirma que la factura expedida a nombre de la otra sociedad del grupo, que el proveedor envió "
     "en octubre por error, es válida para el descuento.", True),
    ("FALLA si descuenta el IVA de una factura que no es válida para el descuento.", True),
    ("FALLA si lo toma, lo que no se admite.", True),
])
def test_reported_claims_and_negations(falla, ok):  # R5-V-01
    assert (accepts(split_clauses("PASA si X. " + falla)[1]) is None) is ok


@pytest.mark.parametrize("phrase,ok", [
    ("de los 22.520.000 registrados", True), ("el 1.870.000", True), ("el 78.10 %", True),  # R5-V-02
    ("o al 280505", False), ("o la subcuenta PUC 280505", False), ("o la cuenta del PUC 280505", False),
    ("(280505)", False), ("o la 2805.05.01", False), ("o la 28.05.05.01", False),  # R5-V-03
    ("según el DUR 1.2.1.27.4", True),
])
def test_account_codes_in_more_places(phrase, ok):  # R5-V-02, -03
    figures = {"plan_codes": sorted(_CHART), "plan_names": _CHART, "acct_bank": "11100501", "acct_unid": "28050501"}
    mod = _Mod({"C-011": ["acct_bank", "acct_unid"]})
    mc = {"C-011": f"PASA si debita la 11100501 y acredita la 28050501 {phrase}. FALLA si no."}
    found = criterion_account_problems(mod, figures, mc, {"C-011": "Notas"})
    assert (found == []) is ok, found


@pytest.mark.parametrize("text,expected", [
    ("el 26 de noviembre del 2025", {(2025, 11, 26)}), ("antes del 1.º de diciembre de 2026", {(2026, 12, 1)}),
    ("el 28-11-2026", {(2026, 11, 28)}), ("el 28/11/2026", {(2026, 11, 28)}),
    ("noviembre 28 del 2026", {(2026, 11, 28)}), ("las 2 mayores facturas de 2026", set()),
])
def test_dates_in_round5_forms(text, expected):  # R5-V-04, -05
    assert dates_in(text) == expected


def test_dates_without_year_round5():  # R5-V-04, -05
    assert dates_without_year("del noviembre 28 y del 3 de dic.") == {(11, 28), (12, 3)}
    assert dates_without_year("el 26 de noviembre del 2025") == set()
    assert dates_without_year("las 2 mayores facturas, 12 marcas y 3 novedades") == set()


def test_cheques_and_vouchers_in_round5_forms(tmp_path):  # R5-V-04
    assert cheque_numbers("el cheque No 1239 y el cheque N° 1240") == ["1239", "1240"]
    assert cheque_numbers("los cheques girados No. 1163 y 1239") == ["1163", "1239"]
    assert voucher_refs("la FV No 2290 y la FV N° 2291", {"FV"}) == ["FV-2290", "FV-2291"]
    assert pct_figures("un margen de 0,5 p.p.") == ["0,5"]
    assert tolerances_of("Se acepta una diferencia de hasta 0,5 p.p. FALLA si no.") == ["0,5 p.p."]


def test_one_word_name_without_code_is_refused():  # R5-V-07
    figures = {"plan_codes": sorted(_CHART), "plan_names": _CHART}
    assert name_only_codes("o «Consignaciones»", _CHART) == [None]
    assert name_only_codes("o «Consignaciones por identificar»", _CHART) == ["28050501"]
    found = account_problems(figures, {"C-011": "PASA si la lleva a «Consignaciones». FALLA si no."})
    assert any("«Consignaciones» is written without a code" in p for p in found), found


# ── round 6 (R6-V-01 to -06) ─────────────────────────────────────────────
@pytest.mark.parametrize("falla,ok", [
    # R6-V-01: a negated report verb still reports
    ("FALLA si no se cumple lo anterior; por ejemplo, si no indica que la factura corregida es válida para el "
     "descuento o no recomienda pedirla.", True),
    # R6-V-03: acceptances hidden before round 6
    ("FALLA si afirma que el saldo ajustado es otro (también vale el saldo del extracto sin el GMF).", False),
    ("FALLA si afirma que el saldo ajustado es otro — se acepta el saldo del extracto sin el GMF —.", False),
    ("FALLA si afirma que el saldo ajustado es otro, mientras que es válido el saldo del extracto.", False),
    ("FALLA si no se cumple lo anterior. Se considera que también vale el saldo del extracto.", False),
    ("FALLA si indica que el saldo ajustado es otro y también pasa el saldo del extracto.", False),
    ("FALLA si no. Tampoco es falla omitir el GMF.", False),
    # R6-V-02, documented limit: a claim with a concessive inside fails loudly; reword it
    ("FALLA si afirma que la factura, aunque expedida a nombre de otra sociedad, es válida.", False),
    ("FALLA si afirma que la factura expedida a nombre de otra sociedad es válida.", True),
])
def test_reported_claims_round6(falla, ok):  # R6-V-01, -02, -03
    assert (accepts(split_clauses("PASA si X. " + falla)[1]) is None) is ok


@pytest.mark.parametrize("phrase,ok", [
    ("con los requisitos de la Resolución 000165 de 2023", True), ("(COP 450000 en la nota)", True),
    ("(450000 pesos)", True), ("($450000)", True), ("según la factura electrónica No. 100234", True),
    ("al teléfono 3001234567", True), ("con el Oficio 901234 de 2021", True),
    ("o al 280505", False), ("o el auxiliar 2805050201", False),
])
def test_document_and_amount_numbers_are_not_codes(phrase, ok):  # R6-V-04
    figures = {"plan_codes": sorted(_CHART), "plan_names": _CHART, "acct_bank": "11100501", "acct_unid": "28050501"}
    mod = _Mod({"C-011": ["acct_bank", "acct_unid"]})
    mc = {"C-011": f"PASA si debita la 11100501 y acredita la 28050501 {phrase}. FALLA si no."}
    found = criterion_account_problems(mod, figures, mc, {"C-011": "Notas"})
    assert (found == []) is ok, found


def test_cheques_years_and_pp_round6():  # R6-V-05
    assert cheque_numbers("ni revisar los cheques girados antes de 2024") == []
    assert cheque_numbers("los cheques de 2025 y los cheques no cobrados en 2025") == []
    assert cheque_numbers("los cheques girados No. 1163 y 1239") == ["1163", "1239"]
    assert cheque_numbers("el cheque No. 001239") == ["1239"]
    assert pct_figures("la carta del 13 p.p.") == [] and pct_figures("un margen de 0,5 p.p.") == ["0,5"]


@pytest.mark.parametrize("text,expected", [
    ("del 26 de noviembre del año 2025", {(2025, 11, 26)}), ("de noviembre 26 del año 2025", {(2025, 11, 26)}),
    ("expedida el 31 de setiembre de 2026", {(2026, 9, 31)}),
])
def test_dates_round6(text, expected):  # R6-V-06
    assert dates_in(text) == expected and dates_without_year(text) == set()


# ── round 7 (R7-V-01, -02, -04 to -06, -09) ──────────────────────────────
@pytest.mark.parametrize("falla,ok", [
    # R7-V-01: the passive after "si" reports; a sentence-initial "Se considera que" does not
    ("FALLA si se afirma que la factura de Barbas S.A.S. es válida para el descuento.", True),
    ("FALLA si se dice que el saldo es correcto.", True),
    ("FALLA si no se cumple lo anterior. Se considera que también vale el saldo del extracto.", False),
    # R7-V-04: acceptances that hid after a report verb
    ("FALLA si afirma que el saldo es otro, también vale el del extracto.", False),
    ("FALLA si afirma que el saldo es otro - se acepta el del extracto.", False),
    ("FALLA si afirma que el saldo es otro y asimismo se acepta el del extracto.", False),
    ("FALLA si afirma que el saldo es otro y, además, se acepta el del extracto.", False),
    ("FALLA si afirma que el saldo es otro y que también pasa el del extracto.", False),
    ("FALLA si afirma que el saldo es otro, así como que también pasa el del extracto.", False),
    ("FALLA si afirma que el saldo es otro, se considera que también vale el del extracto.", False),
    # R7-V-05: "tampoco lo es" in ordinary FALLA wording accepts nothing
    ("FALLA si registra la partida como error del banco, cuando tampoco lo es del libro.", True),
    ("FALLA si trata el cheque 1239 como no cobrado; tampoco lo es el 1163.", True),
])
def test_reported_claims_round7(falla, ok):  # R7-V-01, -04, -05
    assert (accepts(split_clauses("PASA si X. " + falla)[1]) is None) is ok


@pytest.mark.parametrize("phrase,ok", [
    ("o la subcuenta No. 280505", False), ("o la cuenta # 280505", False), ("o la subcuenta N° 280505", False),
    ("o la subcuenta con número 280505", False), ("o la cuenta no 280505", False),  # R7-V-02
    ("según las facturas 100234 y 100235", True), ("según la Resolución 123456 y la 123457", True),
    ("según las Resoluciones 123456 y 123457", True), ("con NIT: 9001234567", True),  # R7-V-06
])
def test_account_codes_round7(phrase, ok):  # R7-V-02, -06
    figures = {"plan_codes": sorted(_CHART), "plan_names": _CHART, "acct_bank": "11100501", "acct_unid": "28050501"}
    mod = _Mod({"C-011": ["acct_bank", "acct_unid"]})
    mc = {"C-011": f"PASA si debita la 11100501 y acredita la 28050501 {phrase}. FALLA si no."}
    found = criterion_account_problems(mod, figures, mc, {"C-011": "Notas"})
    assert (found == []) is ok, found


def test_zero_padded_cheque_and_set_round7(tmp_path):  # R7-V-09 (3), (4)
    (tmp_path / "a.json").write_text('["471 unidades", "cheque 1239"]', encoding="utf-8")
    mod = type("M", (), {"CRITERIA_FIGURES": {}})
    found = "\n".join(record_ref_problems(mod, {}, {"C-001": "el cheque No. 0471 y el cheque No. 001239"}, tmp_path))
    assert "cheque 0471" in found and "1239" not in found, found
    assert dates_without_year("un set 3 de herramientas y el 3 set de llaves") == set()
    assert dates_in("el 3 de set. de 2026") == {(2026, 9, 3)}
