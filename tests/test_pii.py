import pytest

from tabco.pii import load_denylist, nit_check_digit, scan_text, wrong_nit_check_digits


def kinds(text, denylist=None):
    return sorted({f.kind for f in scan_text(text, denylist or [])})


def test_fictitious_identifiers_pass():
    ok = "C.C. 00.000.311 — NIT 900.000.417-2 — Tel. +57 601 000 0412 — cuenta de ahorros No. 000-0000-12"
    assert kinds(ok) == []


def test_real_looking_identifiers_fail():
    assert kinds("identificada con C.C. 52.784.913 de Bogotá") == ["identifier_not_fictitious"]
    assert kinds("NIT 860.034.594-1") == ["identifier_not_fictitious"]
    assert kinds("celular 315 482 7719") == ["identifier_not_fictitious"]


def test_email_domains():
    assert kinds("escribir a mduarte@duartevelez.example") == []
    assert kinds("o a legal@example.com") == []
    assert kinds("o a juan@empresa.com.co") == ["email_domain_not_reserved"]


def test_denylist_word_boundaries():
    assert kinds("crédito con Bancolombia S.A.", ["Bancolombia"]) == ["denylisted_organization"]
    assert kinds("Banco del Páramo S.A.", ["Bancolombia"]) == []


def test_common_colombian_phrasings_are_scanned():
    # Each of these escaped the scanner before: the keyword was followed by
    # "No.", "número", "N.°" or a trailing period.
    real = [
        "C.C. No. 79.123.456 de Bogotá",
        "NIT. 830.123.456-7",
        "identificada con cédula de ciudadanía número 52.123.456",
        "cédula de ciudadanía No. 1.020.345.678",
        "NIT N.° 830.123.456-7",
        "Nro. de cuenta: cuenta corriente Nro. 123-456789-01",
        "radicado número 11001-31-05-012",
    ]
    for text in real:
        assert kinds(text) == ["identifier_not_fictitious"], text
    fictitious = [
        "C.C. No. 00.000.311 de Bogotá",
        "NIT. 900.000.417-2",
        "cédula de ciudadanía número 00.000.371",
    ]
    for text in fictitious:
        assert kinds(text) == [], text


def test_numbers_without_an_identifier_keyword_are_not_flagged():
    assert kinds("Acta No. 14 del 15 de marzo de 2023; COP 22.000.000.000") == []


# ── adversarial-review regressions ─────────────────────────────────

REAL_LOOKING = [
    "Tel: (601) 345 6789", "PBX: 601 345 6789", "Teléfonos: 601 345 6789 / 315 123 4567",
    "RUT 900.123.456-1", "identificación 79.123.456", "documento de identidad 79.123.456",
    "cédula de extranjería 1.234.567", "número de identificación tributaria 900.123.456-1",
    "Pasaporte AB123456", "Tel: 315–123–4567", "NIT 900,123,456-1", "C.C. N.o 79.123.456",
    "Cuenta Bancolombia 123-456789-01", "Teléfono | 3151234567", "C.C. | 79.123.456",
    "contacto: 315 123 4567", "llamar al 315 123 4567",
    "proceso radicado bajo el número 11001310300120241234500",
]


@pytest.mark.parametrize("text", REAL_LOOKING)
def test_real_looking_identifiers_are_flagged(text):
    assert "identifier_not_fictitious" in kinds(text), text


def test_fictitious_block_does_not_mask_a_neighbouring_real_number():
    # The 0000 block belongs to the first number; the second one is real.
    assert kinds("Tel: 601 345 0000 315 123 4567") == ["identifier_not_fictitious"]
    assert kinds("Teléfonos: 601 345 0000 / 315 123 4567") == ["identifier_not_fictitious"]
    assert kinds("C.C. 00.000.311 y 79.123.456") == ["identifier_not_fictitious"]


@pytest.mark.parametrize("text", [
    "cuenta 2.345.678 de pesos", "Tel. 2024 - 2025", "Resolución No. 15 de 2026",
    "Ley 1258 de 2008, art. 13", "COP 315.123.4567", "Tel: +57 601 000 0412",
    "celular 300 000 0123", "radicado 11001-31-05-000-2026-00000-00",
    "C.C. No. 00.000.311 de Bogotá", "Pasaporte AB000012",
])
def test_known_false_positive_traps_stay_clean(text):
    assert kinds(text) == [], text


# ── adversarial review, round 2 ────────────────────────────────────

@pytest.mark.parametrize("text", [
    "Contacto: 3151234567.", "Llame al 315 123 4567, por favor", "(315) 123 4567", "315.123.4567",
    "teléfono (+57) 601 3456789", "C.C. 79'123.456",
    "cuenta de ahorros de Davivienda No. 4567-1234-5678",
])
def test_round2_escapes_are_flagged(text):
    assert "identifier_not_fictitious" in kinds(text), text


@pytest.mark.parametrize("text", [
    "Cuenta: 110505", "Cuenta: 2205 Proveedores nacionales", "Factura 3001234567",
    "Orden de compra 320 123 4567", "cuenta No. 2.345.678 de pesos", "valor COP 3.456.789.123",
    "radicado el 12-03-2024 a las 10", "matrícula de 2024", "total 3456789123",
])
def test_round2_false_positives_stay_clean(text):
    assert kinds(text) == [], text


def test_every_real_number_in_a_list_is_reported():
    found = sorted(f.value for f in scan_text("Tel 601 000 1234, 601 345 6789, 601 222 3333", []))
    assert found == ["601 000 1234", "601 222 3333", "601 345 6789"]


@pytest.mark.parametrize("text", [
    "Teléfono fijo: 601 345 6789", "Teléfono Oficina: 601 345 6789",
    "Cédula del representante legal: 79.123.456", "NIT de la sociedad: 900.123.456-1",
    "Tarjeta profesional del apoderado: 123.456", "Cuenta Bancolombia: 123-456789-01",
    "cuenta corriente Banco de Bogotá No. 123-45678-9",
])
def test_round3_described_keywords_are_flagged(text):
    assert "identifier_not_fictitious" in kinds(text), text


@pytest.mark.parametrize("text", [
    "Cuenta: 250505001", "Cuenta de cobro No. 1234567", "NIT de la sociedad compradora: ver anexo 3",
    "Teléfono de la oficina principal: ver directorio 2026",
])
def test_round3_false_positive_traps(text):
    assert kinds(text) == [], text


@pytest.mark.parametrize("text,flag", [
    ("Teléfono fijo 601 345 6789", False), ("NIT de la sociedad 900.123.456-1", False),   # known gap
    ("Identificación del riesgo 2026-123456", False), ("Teléfono Rojo 2024-123456", False),
    ("cuenta de cobro 2024-03-15", False), ("la cédula de ciudadanía expedida en 1995, folio 123", False),
    ("C.C. Ley 1258 de 2008 artículo 123456", False), ("teléfono de la empresa durante 2024 y 2025", False),
])
def test_described_keyword_without_marker(text, flag):
    assert ("identifier_not_fictitious" in kinds(text)) is flag, text


@pytest.mark.parametrize("text,flag", [
    ("NIT Fondo Cordillera 131400", False), ("cuenta Corriente Uno 1.234.567,89 COP", False),
    ("Radicado SIC 24-123456", True), ("NIT 830123456-7", True), ("NIT 83012345", False),
])
def test_round3_probe_cases(text, flag):
    assert ("identifier_not_fictitious" in kinds(text)) is flag, text


@pytest.mark.parametrize("nit,dv", [("900.000.731", 0), ("900.000.388", 7), ("900.000.526", 7),
                                    ("900.000.140", 8), ("800.197.268", 4), ("900.000.955", 3)])
def test_nit_check_digit_matches_dian_algorithm(nit, dv):
    assert nit_check_digit(nit) == dv


def test_wrong_nit_check_digit_is_reported_and_right_one_is_not():
    assert wrong_nit_check_digits("NIT 900.000.731-0 y NIT 900.000.388-7") == []
    (f,) = wrong_nit_check_digits("Proveedor NIT 900.000.113-1, factura 22")
    assert f.kind == "nit_check_digit" and "expected -9" in f.value


def test_dates_amounts_and_phones_are_not_read_as_nits():
    text = "Fecha 2026-11-30, valor COP 1.284.500, tel. +57 601 000 0412, cuenta 230-000017-04"
    assert wrong_nit_check_digits(text) == []


# ── TAB-CO round 1 (code red team): bank-account abbreviations and the denylist ──

@pytest.mark.parametrize("text", [
    "cta. cte. No. 230-123417-04",
    "Cta. corriente 230-123417-04",
    "cta. ahorros 455-123445-90",
    "cta. de ahorros 455-123445-90",
    "Banco Tunjuelo S.A. cta. cte. 230-123417-04",
    "cta 230-123417-04",
])
def test_abbreviated_bank_accounts_are_scanned(text):
    assert kinds(text) == ["identifier_not_fictitious"], text


@pytest.mark.parametrize("text", [
    "cta. cte. 230-000017-04",                 # synthetic block
    "cta. ahorros 455-000045-90",
    "la cta. 13050501 del plan de cuentas",    # PUC code, 8 digits
    "Cta 110505",
    "acta 230-123417-04",                       # not the abbreviation
    "venta directa 230-123417-04",
])
def test_abbreviated_bank_account_traps_stay_clean(text):
    assert kinds(text) == [], text


def _denylist_sections():
    from tabco.pii import DENYLIST_PATH
    sections, current = {}, None
    for line in DENYLIST_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("# ") and not line.startswith("# Real") and line[2:3].isupper() and "," not in line:
            current = line[2:]
            sections[current] = []
        elif line and not line.startswith("#") and current:
            sections[current].append(line)
    return sections


def test_denylist_has_every_category_the_docs_promise():
    # docs/methodology.md §5 and the authoring guide: banks, large companies, audit and
    # accounting firms, accounting-software vendors, law firms.
    sections = _denylist_sections()
    for want in ("Banks", "Large corporates", "Audit and accounting firms", "Accounting software", "Law firms"):
        hit = [k for k in sections if k.startswith(want)]
        assert hit and all(sections[k] for k in hit), (want, sorted(sections))


@pytest.mark.parametrize("text", [
    "La revisoría fiscal la ejerce Deloitte & Touche S.A.S.",
    "Auditado por KPMG S.A.S.",
    "Exportado desde Siigo Nube",
    "Transferencia a Nequi",
    "Banco Caja Social, cuenta de ahorros",
])
def test_real_firms_banks_and_software_are_denylisted(text):
    from tabco.pii import load_denylist
    assert "denylisted_organization" in kinds(text, load_denylist()), text


# ── round 2 code red team (R2-CD-04, 05, 09, 18) ────────────────────────────

@pytest.mark.parametrize("text", [
    "TRANSF ACH BANCO DE BOGOTA",                 # statement style: upper case, no accents
    "PAGO A ALMACENES EXITO S.A.",
    "Gomez-Pinzon Abogados",
    "GOMEZ PINZON ABOGADOS",
    "Envío por Interrapidisimo",
    "EMPRESAS PUBLICAS DE MEDELLIN E.S.P.",
    "ITAU COLOMBIA",
    "auditoría de ERNST AND YOUNG",
    "auditoría de Ernst y Young",
    "BBVA", "Banco Colpatria", "Banco Itaú", "GNB Sudameris", "Banco Santander", "Citibank",
    "SAP", "QuickBooks", "Odoo", "Moore Colombia", "Amézquita & Cía", "Amezquita y Cia",
])
def test_denylist_matches_accentless_and_statement_style_names(text):
    assert kinds(text, load_denylist()) == ["denylisted_organization"]


@pytest.mark.parametrize("text", [
    "Bucaramanga, Santander",                      # a department, not the bank
    "Norte de Santander",
    "Luisa Amézquita Rojas, auxiliar",             # a surname, not the audit firm
    "cuenta 53059501 y 11100501",
    "Banco del Páramo S.A.",
])
def test_denylist_short_forms_do_not_hit_places_or_surnames(text):
    assert "denylisted_organization" not in kinds(text, load_denylist())


@pytest.mark.parametrize("text", [
    "Número de cuenta 230-123417-04",
    "consignar en la cuenta 230-123417-04 del Banco Tunjuelo",
    "Ahorros No. 230-123417-04",
    "Producto No. 230-123417-04",
    "Corriente: 230-123417-04",
])
def test_common_account_wordings_are_scanned(text):
    assert kinds(text) == ["identifier_not_fictitious"]


@pytest.mark.parametrize("text", [
    "la cuenta 2.345.678 de pesos",               # an amount after bare "cuenta"
    "cuenta de 2.345.678",
    "se registra en la cuenta 28050501",          # a PUC code
    "consignar en la cuenta 455-000082-11",        # fictitious (0000 block)
    "Ahorros 2026 no aplica",                      # no marker
    "Producto No. 12",                             # too short to be an account
])
def test_account_wording_traps_stay_clean(text):
    assert kinds(text) == []


@pytest.mark.parametrize("text", ["NIT 900000388-8", "NIT 900.000.388 8", "NIT: 900000388 - 8",
                                  "NIT 900.000.388–8", "RUT 900000388-8"])
def test_wrong_check_digit_in_undotted_and_dash_variants(text):
    assert len(wrong_nit_check_digits(text)) == 1


@pytest.mark.parametrize("text", ["NIT 900000388-7", "NIT 900.000.388 7", "NIT 900.000.388–7",
                                  "ABONO ACH ORIG NIT 900000388", "Tel. 601 000 0412 - 3"])
def test_right_or_absent_check_digit_is_not_reported(text):
    assert wrong_nit_check_digits(text) == []


# ── round 3 code red team (R3-CD-11, -12, -19) ──────────────────────────────

@pytest.mark.parametrize("text", [
    "TRANSF ACH BCO DE BOGOTA", "ABONO BANCO BOGOTA", "PAGO BCO DE OCCIDENTE", "BCO POPULAR OF 123", "BCO AGRARIO",
    "TRANSF AVVILLAS", "SCOTIABANK", "BANCO GNB", "PAGO PSE EPM", "DEBITO AUTOMATICO CLARO", "MOVISTAR", "ETB",
    "APORTES PILA SURA", "ARL SURA", "EPS SURA", "COMPENSAR", "CAFAM", "COLSUBSIDIO", "PORVENIR", "COLFONDOS",
    "SEGUROS BOLIVAR", "ALLIANZ SEGUROS", "PAGO EFECTY", "CREDIBANCO", "REDEBAN", "BCOLOMBIA", "RappiPay",
    "Price Waterhouse Coopers", "Moore Assurance S.A.S.", "COOMEVA", "Siesa",
    "Exportado desde Alegra", "ALEGRA", "Fondo de Pensiones Porvenir", "Claro Colombia S.A.", "EPS Compensar",
    "Banco AV Villas", "AV Villas", "AV VILLAS",
])
def test_round3_missed_real_names_are_denylisted(text):
    assert kinds(text, load_denylist()) == ["denylisted_organization"], text


@pytest.mark.parametrize("text", [
    "Me alegra confirmarle que el pago quedó aplicado.", "Nos alegra informarle el cierre.",
    "Dirección: Av. Villas de Granada # 10-20, Bogotá", "AV. VILLAS DE GRANADA 10-20",
    "Claro, le envío la conciliación.", "Está claro que el GMF es gasto.", "claro que sí",
    "Compensar el saldo a favor con el impuesto a cargo.", "se debe compensar la diferencia",
    "el porvenir de la empresa", "El aval bancario del arrendatario vence en marzo.",
    "el banco popularizó el producto", "Éxito en el cierre de mes", "contigo", "subcuenta",
])
def test_round3_ordinary_spanish_is_not_denylisted(text):
    assert "denylisted_organization" not in kinds(text, load_denylist()), text


def test_cased_denylist_entries_are_written_without_their_prefix():
    (f,) = [f for f in scan_text("DEBITO AUTOMATICO CLARO", load_denylist()) if f.kind == "denylisted_organization"]
    assert f.value == "CLARO" and "CLARO" in f.context


@pytest.mark.parametrize("text", [
    "Saldo de la cuenta corriente: COP 199.540.800",
    "saldo en libros de la cuenta corriente 183.788.150",
    "Cuenta de ahorros COP 455.123.789 al cierre",
    "cuenta corriente $ 455.123.789",
    "Valor consignado en la cuenta de ahorros 455.123.789,50",
    "Cuenta de cobro No. 2026-001234 de Fletes Chicamocha",
    "cuenta por pagar No. 2026-001234",
    "auxiliar 1110050101 (bancos)",                        # the documented workarounds for a 10-digit
    "cuenta auxiliar 1110050101",                          # PUC auxiliary (methodology §5)
    "código 1110050101",
])
def test_round3_amounts_and_collection_documents_are_not_accounts(text):
    assert kinds(text) == [], text


@pytest.mark.parametrize("text", [
    "Saldo de la cuenta corriente 230-123417-04",          # hyphenated: always an account
    "saldo de la cuenta de ahorros No. 45512378915",       # not a dotted amount
    "cuenta corriente COP-230123417",                      # not an amount after the marker
    "cuenta 1110050101",                                   # documented limitation: read as an account
    "Tarjeta de crédito No. 4111 1111 1111 1111",
    "tarjeta débito 4111111111111111",
    "Pagado con 4111 1111 1111 1111",                      # grouped and Luhn-valid, no keyword
])
def test_round3_accounts_and_cards_are_still_flagged(text):
    assert kinds(text) == ["identifier_not_fictitious"], text


@pytest.mark.parametrize("text", [
    "Tarjeta de crédito No. 4000 0012 3456 7899",          # synthetic block
    "Referencia 1234 5678 9012 3456",                      # grouped but fails Luhn
    "tarjeta profesional 000.041-T",                       # keeps its own class
])
def test_round3_card_traps_stay_clean(text):
    assert kinds(text) == [], text


@pytest.mark.parametrize("text", ["N.I.T. 900000388-8", "NIT 900.000.388—8", "NIT 900,000,388-8",
                                  "NIT 900000388 DV 8", "NIT 900.000.388, DV: 8", "nit 900000388 d.v. 8"])
def test_round3_wrong_check_digit_in_more_forms(text):
    assert len(wrong_nit_check_digits(text)) == 1, text


@pytest.mark.parametrize("text", ["N.I.T. 900000388-7", "NIT 900.000.388—7", "NIT 900,000,388-7",
                                  "NIT 900000388 DV 7", "COP 900,000,388-8 de diferencia"])
def test_round3_right_check_digit_in_more_forms_is_not_reported(text):
    assert wrong_nit_check_digits(text) == [], text
