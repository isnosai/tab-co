"""Synthetic-data guardrails.

TAB-CO documents must be fully synthetic (see docs/methodology.md, "Synthetic
data policy"). These checks make that policy enforceable in CI:

1. Identifiers. Any number introduced as a cédula, NIT, tarjeta profesional,
   phone, account, matrícula, radicado or similar must contain the block
   "0000" once separators are removed (e.g. NIT 900.000.012-3,
   C.C. 00.000.451, +57 601 000 0412). Real Colombian identifiers in those
   formats essentially never contain that block, so a match is a strong signal
   of a fictitious value, and a miss is flagged for a human to look at.
2. E-mail domains must be reserved for documentation (RFC 2606 / RFC 6761):
   *.example, *.test, example.com/.net/.org.
3. A denylist of real organizations that must never appear as parties.
   Public authorities (SIC, DIAN, Ministerio del Trabajo, courts) are allowed:
   they are the law, not parties. Names that are also ordinary Spanish words are
   matched only in capitals or as written (see _DENY_MODES), so the brand "CLARO" or
   "Alegra" is caught and "claro que sí" or "me alegra" is not.

Known gaps (safety net, not a guarantee): a surname that is also a denylisted firm
("Juan Cuatrecasas") is flagged (choose another surname); "cuenta" followed by a bare
10-digit number ("cuenta 1110050101") is read as a bank account even when it is a
PUC auxiliary code (write the code with 8 digits or after "código"/"auxiliar", or put
the 0000 block in it); a card number is read after "tarjeta …" or, without a keyword,
only in four groups of four digits that pass the Luhn check; IBANs (not used in Colombia)
are not scanned. Entries matched only in capitals or as written (`upper:`/`case:`) still hit
ordinary capitalised text: "VERDE CLARO", "PARTIDAS A COMPENSAR", "PROTECCIÓN DE DATOS",
"DIFERENCIA POSITIVA", "Barrio El Porvenir", a sentence that starts "Alegra saber…", the undotted
address "AV VILLAS DE GRANADA" (write the heading in mixed case, or reword; the dotted "AV. VILLAS
DE GRANADA" is read as an address, see _NOT_BEFORE). Between the words of a denylisted name a dot or
a comma is a separator only where the entry itself has one ("Claro S.A.", "Banco AV. Villas",
"BCO. DE BOGOTA" through the "BCO" alias), and a comma also before the entry's abbreviation
("Protección, S.A."), so "los seguros. Bolívar y Quindío" is not "Seguros Bolívar". An acronym in
dotted letters ("E.P.S. Compensar", "A.R.L. Positiva") matches only where the denylist lists that
form ("A.V. Villas").
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

# Keywords that introduce an identifier, by class. Longer alternatives first
# (alternation is leftmost-first: "cédula de extranjería" before "cédula").
_PHONE_KW = (r"tel(?:[ée]fonos?)?\.?|cel(?:ular(?:es)?)?\.?|m[óo]vil(?:es)?|pbx|fax|whats[ae]pp|contacto|"
             r"ll[aá]m(?:e|ar|enos) al|comun[ií](?:quese|carse) al")
# "N.I.T." and "R.U.T." with or without the final dot ("N.I.T: 830…", "R.U.T 830…"), also with the
# number right after the dot ("N.I.T.830123456-4"; R6-V-07); a dot that starts another abbreviation
# ("n.i.t.a.") does not count (R5-V-09).
_DOTTED_NIT = r"(?:n\.\s?i\.\s?t|r\.\s?u\.\s?t)(?:\.(?![^\W\d_])|(?![\w.]))"
_PERSON_KW = (
    r"n[uú]mero de identificaci[óo]n tributaria|c[ée]dula de extranjer[íi]a|c[ée]dula(?: de ciudadan[íi]a)?|"
    r"documento de identidad|doc\.? de identidad|tarjeta de identidad|tarjeta profesional|"
    rf"identificaci[óo]n(?: tributaria)?|pasaporte|nuip|nit|rut|{_DOTTED_NIT}|"
    r"c\.?\s?c\.?|c\.\s?e\.|t\.?\s?p\.?|t\.\s?i\."
)
# "cta.", "cta. cte.", "cta. corriente", "cta. ahorros", "cta. de ahorros": the abbreviations bank
# statements and ERPs use (and the authoring guide recommends).
_RECORD_KW = (r"cuenta(?: de ahorros| corriente| bancaria)?|"
              r"cta\.?(?:\s?(?:cte|corriente|de ahorros|ahorros)\b\.?)?|"
              r"matr[íi]cula(?: mercantil)?|radicado")
# Payment cards ("tarjeta de crédito No. 4111 1111 1111 1111"); after _PERSON_KW, so "tarjeta
# profesional" and "tarjeta de identidad" keep their class.
_CARD_KW = r"tarjeta(?: de cr[ée]dito| cr[ée]dito| d[ée]bito| de d[ée]bito| prepago)?"
ID_KEYWORDS = f"{_PHONE_KW}|{_PERSON_KW}|{_RECORD_KW}|{_CARD_KW}"

# What may sit between the keyword and the number in Colombian practice:
# "NIT. 900…", "C.C. No. 00.000.311", "cédula de ciudadanía número …", "N.° …",
# "N.o", "Nro. …", ":", "#", "|" (table cells), "(" and up to two capitalised
# words such as a bank name ("cuenta Bancolombia 123…"). Every alternative
# consumes at least one non-space character and whitespace is matched once,
# after each token.
# Possessive quantifiers (*+, {0,2}+; Python >= 3.11) never give back what they
# matched: "No." could otherwise be read as a separator or as a capitalised
# word, and that ambiguity made "NIT No. No. No. …" quadratic.
ID_SEPARATORS = (r"(?:(?:[:#|]|n[o°º]\.?|n\.\s?[°ºo]\.?|n[uú]mero|n[uú]m\.|nro\.?|(?:de|del|en|el|la)\b)\s*)*+"
                 r"(?:(?-i:[A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñ]+)\s+){0,2}+"
                 r"(?:(?:[:#|]|n[o°º]\.?|n[uú]mero)\s*)*+")
# The number: optional passport-style letter prefix, an opening "(", "+" or
# "(+57)", then digits with Colombian separators (dots, commas, apostrophes as
# millions separator, hyphens, en/em dashes, spaces, parentheses).
_NUMBER = r"(?-i:[A-Z]{1,3}-?)?[(+]{0,3}\d[\d.,'’\-–—\s()]{4,40}\d"
ID_PATTERN = re.compile(
    rf"(?i)\b(?P<kw>{ID_KEYWORDS})\.?\s*(?P<sep>{ID_SEPARATORS})(?P<num>{_NUMBER})"
)
# Bank-product wordings without "cuenta": "Ahorros No. 230-…", "Corriente: …", "Producto No. …".
# The explicit marker is required, so "ahorros 2026" or "producto 12" in prose are never read.
ACCOUNT_MARKED_PATTERN = re.compile(
    r"(?i)\b(?P<kw>ahorros|corriente|producto)\s*(?P<sep>(?:n[o°º]\.?|n[uú]mero|nro\.?|:|#)\s*)"
    rf"(?P<num>{_NUMBER})"
)
# A keyword followed by a short description and then an explicit marker:
# "Teléfono fijo: …", "NIT de la sociedad: …", "Cédula del representante legal: …",
# "cuenta corriente Banco de Bogotá No. …". Up to five words of any case; the marker
# is required. Without it ("Teléfono fijo 601 …") the description is indistinguishable
# from prose such as "Identificación del riesgo 2026-123456", so that form is a known,
# documented gap rather than a source of false positives.
_MARK = r"(?::|#|n[o°º]\.?|n\.\s?[°ºo]\.?|n[uú]mero|nro\.?)"
DESCRIBED_PATTERN = re.compile(
    rf"(?i)\b(?P<kw>{ID_KEYWORDS})(?!\w)(?P<words>(?:[\s,]+(?!{_MARK}\s*[(+\d])[^\W\d_][\w.]*){{1,5}}?)"
    rf"\s*(?P<sep>{_MARK})\s*(?P<num>{_NUMBER})"
)
# Further numbers listed after the first one: "601 345 6789 / 315 …", "… y …", "…, …".
_MORE = re.compile(rf"(?i)\s*(?:/|,|;|\by\b|\bo\b)\s*(?P<num>{_NUMBER})")
# Inside one capture, these split it into separate numbers.
_SPLIT = re.compile(r"\s*/\s*|,\s+|;\s*|\s{2,}")
# Shapes that are identifiers with or without a keyword: a Colombian mobile
# number (3xx xxx xxxx, optionally +57) and a 23-digit judicial radicado.
# Keyword-free mobiles must look like phone numbers (separated 3-3-4 groups, or a
# +57 prefix): a bare 10-digit run is as likely an amount in pesos (3.456.789.123
# written without dots) and is left to the keyword rules. A trailing sentence
# period or comma is allowed; a decimal continuation is not.
_BARE_MOBILE = re.compile(
    r"(?<!\d)(?<!\d[.,])(?:(?:\(?\+?57\)?[\s.-]?)?\(?3\d{2}\)?[\s.-]\d{3}[\s.-]\d{4}|\+57[\s.-]?3\d{9})"
    r"(?!\d|[.,]\d)")
# Words after which a phone-shaped number is a document or money figure, not a phone.
_NOT_A_PHONE_BEFORE = re.compile(
    r"(?i)(?:factura|orden(?: de compra)?|pedido|referencia|ref\.|c[óo]digo|consecutivo|contrato|proceso|"
    r"expediente|acta|resoluci[óo]n|decreto|ley|valor|total|cop|\$|nit|cuenta|radicado)\W{0,6}$")
_BARE_RADICADO = re.compile(r"(?<![\d-])\d{5}-?\d{2}-?\d{2}-?\d{3}-?\d{4}-?\d{5}-?\d{2}(?![\d-])")
_YEAR_RANGE = re.compile(r"^(?:19|20)\d{2}\s*[-–—]\s*(?:19|20)\d{2}$")
# Money with cents ("1.234.567,89") and year-prefixed case numbers ("2024-123456") are
# not phone numbers or personal IDs.
_MONEY = re.compile(r"^\d{1,3}(?:\.\d{3})+,\d{1,2}$")
_YEAR_PREFIXED = re.compile(r"^(?:19|20)\d{2}-\d{3,}$")
# A NIT/RUT has 9 digits plus a check digit; shorter figures after "NIT" are something else.
_NIT_KW = re.compile(r"(?i)nit|rut|n\.\s?i\.\s?t|r\.\s?u\.\s?t|n[uú]mero de identificaci[óo]n tributaria")
_DATE = re.compile(r"^(?:\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{4}[-/.]\d{1,2}[-/.]\d{1,2})$")
# "cuenta" (and "cta.") also names PUC accounting codes (1-8 digits: "Cuenta: 110505"); bank
# account numbers are longer. Any "cta." form counts as typed: the abbreviation is not used for amounts.
_MIN_DIGITS = {"cuenta": 9, "cuenta_untyped": 10}
_HYPHENATED = re.compile(r"^\d+\s?[-–]\s?\d+(?:\s?[-–]\s?\d+)*$")
_AMOUNT = re.compile(r"^\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?$")
_EXPLICIT_SEP = re.compile(r"[:#|]|(?i:\bn[o°º.]|\bn[uú]m|\bnro)|[A-ZÁÉÍÓÚÑ]")
# Longest plausible single identifier per class (digits). Longer means two
# numbers run together, where a 0000 block in one can mask a real other one.
_MAX_DIGITS = {"phone": 12, "person": 11, "card": 19}
# A card number without a keyword: four groups of four digits (the last group 1-7) that pass the
# Luhn check; with "tarjeta …" before it, any 13-19 digit number is read (ID_PATTERN, class "card").
_BARE_CARD = re.compile(r"(?<![\d.,-])\d{4}([ -])\d{4}\1\d{4}\1\d{1,7}(?![\d.,-])")


def _luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch) * (2 if i % 2 else 1)
        total += d - 9 if d > 9 else d
    return total % 10 == 0

# The lookbehind starts a match only at the beginning of a token; without it a long
# run of local-part characters with no "@" was rescanned from every position.
EMAIL_PATTERN = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
RESERVED_EMAIL_DOMAINS = re.compile(r"(?i)(^|\.)(example|test|invalid)$|^example\.(com|net|org)$")

DENYLIST_PATH = Path(__file__).with_name("data") / "denylist.txt"


@dataclass(frozen=True)
class Finding:
    kind: str
    value: str
    context: str


def load_denylist(path: Path = DENYLIST_PATH) -> list[str]:
    if not path.exists():
        return []
    names = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            names.append(line)
    return names


def _kw_class(kw: str) -> str:
    k = kw.lower()
    if re.fullmatch(_PHONE_KW, k):
        return "phone"
    if re.fullmatch(_RECORD_KW, k):
        return "record"
    if re.fullmatch(_CARD_KW, k):
        return "card"
    return "person"


# An amount, not an account: right after a currency marker ("cuenta corriente: COP 199.540.800",
# "$ 455.123.789"), or in a balance phrase ("saldo en libros de la cuenta corriente 183.788.150").
# Only dotted amounts (_AMOUNT) are skipped this way; "saldo cuenta 230-123417-04" is still read.
_MONEY_BEFORE = re.compile(r"(?i)(?:\bcop|\$|\bpesos)\s*$")
_BALANCE_BEFORE = re.compile(r"(?i)\b(?:saldos?|valor(?:es)?|montos?|total(?:es)?)\b")
# "cuenta de cobro No. 2026-001234" (a collection document), "cuenta por pagar No. …": not a bank account.
_NOT_AN_ACCOUNT_AFTER = re.compile(r"(?i)\s+(?:de\s+cobro|por\s+(?:cobrar|pagar))\b")
# An explicit number marker ("No.", "N°", "#", "número", "Nro.") between the keyword and the number:
# "saldo cuenta corriente No. 230.123.417" names the account, never an amount, so the balance and
# currency skips above do not apply.
_NUMBER_MARK = re.compile(r"(?i)#|\bn[o°º](?!\w)|\bn\.\s?[°ºo](?!\w)|\bn[uú]m(?:ero\b|\.)|\bnro\b")


def _check_number(raw: str, cls: str, kw: str, sep: str, words: str = "", amount_context: bool = False) -> list[str]:
    """Every offending number in `raw` (empty when all are fictitious). `amount_context`: the
    number follows a currency marker or sits in a balance phrase, so a dotted amount is skipped."""
    # A bare "cuenta" with no marker (":", "No.", a bank name) may introduce an amount
    # ("cuenta 2.345.678 de pesos", "cuenta de 2.345.678"): such chunks are skipped below
    # only when they look like amounts. Hyphenated numbers ("230-123417-04") are never amounts.
    is_cuenta = kw.lower().startswith(("cuenta", "cta")) or kw.lower() in ("ahorros", "corriente", "producto")
    bare_cuenta = kw.lower() == "cuenta" and not (_EXPLICIT_SEP.search(sep) or words.strip())
    # "Cuenta: 250505001" with no account type, bank or "No." is usually a PUC code; "#" is a number
    # marker like "No." (PUC codes have 8 or 10 digits, never 9).
    typed = kw.lower() != "cuenta" or bool(words.strip()) or bool(re.search(r"[A-Za-zÁÉÍÓÚÑáéíóúñ#]", sep)) \
        or _HYPHENATED.match(raw.strip()) is not None
    min_digits = (_MIN_DIGITS["cuenta"] if typed else _MIN_DIGITS["cuenta_untyped"]) if is_cuenta else 6
    bad: list[str] = []
    for chunk in _SPLIT.split(raw.strip()):
        chunk = chunk.strip()
        if not chunk or _YEAR_RANGE.match(chunk) or _DATE.match(chunk) or _MONEY.match(chunk):
            continue
        if cls == "phone" and _YEAR_PREFIXED.match(chunk):
            continue
        digits = re.sub(r"\D", "", chunk)
        if bare_cuenta and not _HYPHENATED.match(chunk) and (_AMOUNT.match(chunk) or len(digits) < 9):
            continue
        if amount_context and _AMOUNT.match(chunk):
            continue
        if len(digits) < (9 if _NIT_KW.fullmatch(kw.strip(". ")) else min_digits):
            continue
        if "0000" not in digits:
            bad.append(chunk)
        elif len(digits) > _MAX_DIGITS.get(cls, 99):
            bad.append(chunk)  # numbers run together: a 0000 block could be masking a real one
    return bad


def scan_text(text: str, denylist: list[str] | None = None) -> list[Finding]:
    findings: list[Finding] = []
    seen: set[tuple[int, str]] = set()
    for pat in (ID_PATTERN, DESCRIBED_PATTERN, ACCOUNT_MARKED_PATTERN):
        for m in pat.finditer(text):
            kw = m.group("kw")
            cls = _kw_class(kw)
            is_account = cls == "record" and kw.lower().startswith(("cuenta", "cta")) \
                or kw.lower() in ("ahorros", "corriente", "producto")
            if is_account and _NOT_AN_ACCOUNT_AFTER.match(text, m.end("kw")):
                continue
            marked = _NUMBER_MARK.search(m.group("sep") or "") is not None
            balance = is_account and not marked \
                and _BALANCE_BEFORE.search(text[max(0, m.start() - 40):m.start()]) is not None
            words = m.groupdict().get("words") or ""
            numbers = [(m.start("num"), m.group("num"))]
            pos = m.end()
            while (more := _MORE.match(text, pos, min(len(text), pos + 80))) is not None:
                numbers.append((more.start("num"), more.group("num")))
                pos = more.end()
            for at, raw in numbers:
                money = balance or (not marked and _MONEY_BEFORE.search(text[max(0, at - 8):at]) is not None)
                for bad in _check_number(raw, cls, kw, m.group("sep") or "", words, amount_context=money):
                    if (at, bad) not in seen:
                        seen.add((at, bad))
                        findings.append(Finding("identifier_not_fictitious", bad, _ctx(text, m.start())))
    flagged = {f.value for f in findings}
    for m in _BARE_CARD.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        if 13 <= len(digits) <= 19 and _luhn_ok(digits) and "0000" not in digits \
                and not any(m.group(0) in v or v in m.group(0) for v in flagged):
            findings.append(Finding("identifier_not_fictitious", m.group(0), _ctx(text, m.start())))
    flagged = {f.value for f in findings}
    for pat in (_BARE_MOBILE, _BARE_RADICADO):
        for m in pat.finditer(text):
            if pat is _BARE_MOBILE and _NOT_A_PHONE_BEFORE.search(text[max(0, m.start() - 40):m.start()]):
                continue
            if "0000" not in re.sub(r"\D", "", m.group(0)) and m.group(0) not in flagged:
                findings.append(Finding("identifier_not_fictitious", m.group(0), _ctx(text, m.start())))
    for m in EMAIL_PATTERN.finditer(text):
        domain = m.group(1).lower().rstrip(".")
        if not RESERVED_EMAIL_DOMAINS.search(domain):
            findings.append(Finding("email_domain_not_reserved", m.group(0), _ctx(text, m.start())))
    folded, index = _fold_with_map(text)
    cased, cased_index = _fold_with_map(text, lower=False)
    denied_at = set()  # one finding per position: "AV. VILLAS" matches two cased entries (R7-V-07)
    for entry in denylist if denylist is not None else load_denylist():
        mode, name = _deny_mode(entry)
        if mode is None:
            idx, at = _name_find(folded, name), index
        else:
            idx, at = _cased_name_find(cased, name, upper_only=mode == "upper",
                                       not_before=_NOT_BEFORE.get(entry)), cased_index
        if idx >= 0 and at[idx] not in denied_at:
            denied_at.add(at[idx])
            findings.append(Finding("denylisted_organization", name, _ctx(text, at[idx])))
    return findings


_NIT_WEIGHTS = (3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71)
# Dotted NIT with its check digit after a hyphen, an en dash or an em dash: "900.000.731-0",
# "900.000.731 – 0", "900.000.731—0".
# A sentence period or comma may follow ("… NIT 900.000.526-7."); a decimal continuation may not.
# A comma right before another NIT is a list separator, not a decimal comma: in
# "900.000.388-9,900.000.731-0" both check digits are tested (R5-V-09); "…-2,5" is still a decimal.
_DV_END = r"(?!\d|\.\d|,(?!\d{1,3}\.\d{3}|\d{9}(?!\d))\d)"
NIT_WITH_DV = re.compile(rf"(?<![\d.])(\d{{1,3}}(?:\.\d{{3}}){{2,3}})\s?[-–—]\s?(\d){_DV_END}")
# After a NIT/RUT keyword ("NIT", "N.I.T.", "N.I.T", "RUT", "R.U.T."), also the undotted, comma-grouped,
# space-separated and "DV" forms: "NIT 900000388-8", "NIT: 900000388 - 8", "NIT 900.000.388 8",
# "NIT 900,000,388-8", "NIT 900000388 DV 8". A check digit in a separate cell ("…: 900000388: 8")
# is not read.
NIT_KW_WITH_DV = re.compile(
    rf"(?i)(?:\b(?:nit|rut)\b|(?<!\w){_DOTTED_NIT})\.?\s*(?:[:#]|n[o°º]\.?)?\s*(?<![\d.,])"
    r"(\d{9}|\d{3}\.\d{3}\.\d{3}|\d{3},\d{3},\d{3})"
    rf"(?:\s?[-–—\s]\s?|\s*,?\s*(?:dv|d\.\s?v\.)\s*[:.]?\s*)(\d){_DV_END}")


def nit_check_digit(nit: str) -> int:
    """DIAN check digit (dígito de verificación) of a NIT, given its digits without the DV."""
    digits = re.sub(r"\D", "", nit)
    total = sum(int(d) * w for d, w in zip(reversed(digits), _NIT_WEIGHTS))
    r = total % 11
    return r if r < 2 else 11 - r


def wrong_nit_check_digits(text: str) -> list[Finding]:
    """NITs written with a check digit ('900.000.731-0') whose digit is not the DIAN one.

    Synthetic NITs must look real: an agent that verifies check digits would otherwise doubt
    the documents for a reason the task did not plant.
    """
    out, seen = [], set()
    for pat in (NIT_WITH_DV, NIT_KW_WITH_DV):
        for m in pat.finditer(text):
            if m.start(1) in seen:
                continue
            seen.add(m.start(1))
            expected = nit_check_digit(m.group(1))
            if int(m.group(2)) != expected:
                out.append(Finding("nit_check_digit", f"{m.group(0)} (expected -{expected})", _ctx(text, m.start())))
    return out


def _word_find(haystack: str, needle: str) -> int:
    m = re.search(rf"(?<![\w]){re.escape(needle)}(?![\w])", haystack)
    return m.start() if m else -1


def _fold(s: str) -> str:
    """Lower case without accents: 'Almacenes Éxito' -> 'almacenes exito'."""
    return _fold_with_map(s)[0]


def _fold_with_map(text: str, lower: bool = True) -> tuple[str, list[int]]:
    """Accent-stripped (and, by default, lower-case) text, and for each of its characters the
    index in `text`."""
    out, index = [], []
    for i, ch in enumerate(text):
        for f in unicodedata.normalize("NFKD", ch):
            if not unicodedata.combining(f):
                for g in (f.lower() if lower else f):
                    out.append(g)
                    index.append(i)
    return "".join(out), index


# Between the words of a denylisted name, any run of spaces, hyphens or slashes, or "&" / "y" /
# "and", is the same separator: "Ernst & Young" = "ERNST AND YOUNG", "Gómez-Pinzón" = "GOMEZ PINZON".
# A dot or a comma separates two words only where the entry itself has one there ("Claro S.A.",
# "Banco AV. Villas"); otherwise "los seguros. Bolívar y Quindío" would read as "Seguros Bolívar"
# (R4-V-24). A comma may also come before a legal form the entry writes with a dot, as in
# "Protección, S.A." (before round 4 any comma separated the words of a name; R5-V-08), but not before
# other abbreviations: "Diríjase al banco, Av. Villas de Granada" is not "Banco AV. Villas" (R6-V-08).
_NAME_SEP = r"(?:[\s\-–—/]+|\s*&\s*|\s+(?:y|and)\s+)+"
# First word of a legal form written with dots: S.A., S.A.S., Cía., Ltda., E.S.P.
_LEGAL_FORM_START = {"s", "cia", "ltda", "e"}


# Bank-statement abbreviations of a word of a denylisted name ("BCO DE OCCIDENTE", "BCO. DE BOGOTA").
_NAME_ALIASES = {"banco": r"(?:banco|bco\.?)"}
# Words a statement often drops ("BANCO BOGOTA" for Banco de Bogotá); never the first word.
_NAME_OPTIONAL = {"de", "del"}
# Denylist entries that are also ordinary Spanish words ("me alegra", "claro que sí", "el
# porvenir", "compensar saldos") carry a mode prefix in denylist.txt:
#   case:Name   matched as written (capitals included) or in capitals: "Alegra", "ALEGRA", not "alegra"
#   upper:NAME  matched only in capitals, as bank statements and PILA reports print it: "CLARO"
# Both ignore accents, and their words are separated only by spaces, hyphens, "/" or "&"/"y"/"and"
# (no dots unless the entry has one, so the address "Av. Villas de Granada" is not "case:AV. Villas":
# that entry is matched as written, "AV", or in capitals).
_DENY_MODES = ("case", "upper")
_CASED_SEP = r"(?:[\s\-–—/]+|\s*&\s*|\s+(?:y|Y|and|AND)\s+)+"


def _deny_mode(entry: str) -> tuple[str | None, str]:
    mode, sep, name = entry.partition(":")
    return (mode, name.strip()) if sep and mode in _DENY_MODES else (None, entry)


def _name_parts(name: str) -> tuple[list[str], list[frozenset[str]], bool]:
    """The words of a denylist entry ("&", "y", "and" dropped); for each word after the first, the
    punctuation ("." and/or ",") the entry has before it; and whether the entry ends with a dot."""
    words, puncts, gap, first = [], [], "", True
    for tok in re.findall(r"[^\W_]+|[\W_]+", name):
        if not re.match(r"[^\W_]", tok) or tok.lower() in ("y", "and"):
            gap += tok
            continue
        if not first:
            puncts.append(frozenset(c for c in ".," if c in gap))
        words.append(tok)
        gap, first = "", False
    return words, puncts, "." in gap and bool(words)


def _join(parts: list[str], puncts: list[frozenset[str]], trailing: bool, sep: str,
          optional: set[str] = frozenset(), aliased: set[int] = frozenset()) -> str:
    """The entry's words joined by `sep`, or by the dot or comma the entry has between them. A comma
    may also come before a legal form the entry writes with a dot, when no dot comes before it ("S.A.",
    "S.A.S.", "Cía.", "Ltda.", "E.S.P."): "Protección, S.A.", "Claro, S.A." (R5-V-08, R6-V-08)."""
    rx = parts[0]
    for i in range(1, len(parts)):
        here = set(puncts[i - 1])
        dot_after = ("." in puncts[i]) if i < len(puncts) else trailing
        if dot_after and "." not in here and parts[i].replace("\\", "").lower() in _LEGAL_FORM_START:
            here.add(",")
        gap = "(?:" + "".join(rf"{re.escape(c)}\s*|" for c in sorted(here)) + sep + ")"
        if i - 1 in aliased:          # "bco." already took its dot: "BCO.DE OCCIDENTE"
            gap = rf"(?:{gap}|(?<=\.))"
        w = parts[i]
        rx += f"(?:{gap}{w})?" if w in optional else gap + w
    return rx + (r"\.?" if trailing else "")


def _name_find(folded_text: str, name: str) -> int:
    words, puncts, trailing = _name_parts(_fold(name))
    if not words:
        return -1
    parts = [_NAME_ALIASES.get(w, re.escape(w)) for w in words]
    optional = {re.escape(w) for w in words[1:] if w in _NAME_OPTIONAL}
    aliased = {i for i, w in enumerate(words) if w in _NAME_ALIASES}
    rx = _join(parts, puncts, trailing, _NAME_SEP, optional, aliased)
    m = re.search(r"(?<!\w)" + rx + r"(?!\w)", folded_text)
    return m.start() if m else -1


# "AV." is also the abbreviation of "avenida": in "AV. VILLAS DE GRANADA 10-20" it starts an address
# (the neighbourhood Villas de Granada), not the bank's name. A match of these entries is not reported
# when "de"/"del", a capitalised word and, on the same line within a few words, a street number follow
# it ("# 10-20", "No. 12", "10-20"). "AV. Villas de Chapinero por COP 3.480.000", "ABONO ACH AV. VILLAS DE
# PANIFICADORA DUITAMA" and "AV. VILLAS DE 50 MILLONES" are still the bank (R5-V-08, R6-V-08; the
# address is a round 3 test case).
_ADDRESS_AFTER = re.compile(
    r"\s+(?:de|De|DE|del|Del|DEL)\s+[A-Z][^\n]{0,30}?"
    r"(?:#\s*\d|\b(?:No|NO|N°|Nº)\.?\s*\d|(?<![\d-])\d{1,3}[A-Za-z]?\s?-\s?\d{1,3}(?![\d-]))")
_NOT_BEFORE = {"case:AV. Villas": _ADDRESS_AFTER, "case:Av. Villas": _ADDRESS_AFTER}  # "Pago PSE a Av. Villas" (R6-V-08)


def _cased_name_find(cased_text: str, name: str, *, upper_only: bool, not_before: re.Pattern | None = None) -> int:
    """Index of `name` in accent-stripped, case-preserving text: as written or in capitals
    (`upper_only`: in capitals only). A match that `not_before` matches right after is skipped."""
    words, puncts, trailing = _name_parts(_fold_with_map(name, lower=False)[0])
    if not words:
        return -1
    forms = {tuple(w.upper() for w in words)} | (set() if upper_only else {tuple(words)})
    rx = "|".join(_join([re.escape(w) for w in f], puncts, trailing, _CASED_SEP) for f in sorted(forms))
    for m in re.finditer(rf"(?<!\w)(?:{rx})(?!\w)", cased_text):
        if not_before is None or not not_before.match(cased_text, m.end()):
            return m.start()
    return -1


def _ctx(text: str, pos: int, width: int = 50) -> str:
    return text[max(0, pos - width): pos + width].replace("\n", " ")
