"""Unit tests for the expiration-date logic. They do not call AWS."""

from datetime import date

import pytest

import dates

TODAY = date(2026, 12, 7)


def find(*lines):
    return dates.find_expiration_date(list(lines), TODAY)


# ---------------------------------------------------------------- finding

@pytest.mark.parametrize("lines, expected", [
    (["CAD 15 ENE 27"], date(2027, 1, 15)),
    (["CAD", "15ENE27"], date(2027, 1, 15)),                 # keyword on the line above
    (["CAD 15-ENE-2027"], date(2027, 1, 15)),
    (["Vence: 15/01/2027"], date(2027, 1, 15)),
    (["EXP 15.01.27"], date(2027, 1, 15)),
    (["EXP 2027-01-15"], date(2027, 1, 15)),
    (["USE BY JAN 15, 2027"], date(2027, 1, 15)),
    (["Consumir preferentemente antes del 15 de enero de 2027"], date(2027, 1, 15)),
    (["EXP 01/25/2027"], date(2027, 1, 25)),                 # can only be month/day
])
def test_reads_common_formats(lines, expected):
    found = find(*lines)
    assert found["date"] == expected
    assert found["has_day"] is True
    assert found["labelled"] is True


@pytest.mark.parametrize("lines, expected", [
    (["BEST BEFORE 03/2027"], date(2027, 3, 31)),
    (["EXP 02/27"], date(2027, 2, 28)),
    (["CAD ENE 2027"], date(2027, 1, 31)),
])
def test_a_date_without_a_day_means_the_end_of_that_month(lines, expected):
    found = find(*lines)
    assert found["date"] == expected
    assert found["has_day"] is False


def test_prefers_the_expiration_date_over_the_manufacturing_date():
    found = find("YOGUR NATURAL 1 KG", "LOTE 4521", "ELAB 01 NOV 26 CAD 15 ENE 27")
    assert found["date"] == date(2027, 1, 15)


def test_a_manufacturing_date_alone_is_not_an_expiration_date():
    assert find("FAB 10/11/2026") is None


def test_without_keywords_the_latest_date_wins():
    found = find("10/11/2026", "15/01/2027")
    assert found["date"] == date(2027, 1, 15)
    assert found["labelled"] is False


@pytest.mark.parametrize("lines", [
    ["AGUA NATURAL 600 ML"],
    ["NET WT 12.30 OZ", "PRECIO $45.90"],     # prices and weights are not dates
    ["EXP 31/02/2027"],                       # 31 February does not exist
    ["EXP 15/01/1999"],                       # impossible year
    [],
])
def test_finds_nothing_when_there_is_no_valid_date(lines):
    assert find(*lines) is None


# Formats found by testing with 60 real product photos.

@pytest.mark.parametrize("lines, expected", [
    (["05 07 2027"], date(2027, 7, 5)),          # spaces instead of slashes
    (["D:20 10 2027"], date(2027, 10, 20)),
    (["2027 01 15"], date(2027, 1, 15)),
    (["2027.01.15 F1"], date(2027, 1, 15)),
    (["27.01.15"], date(2027, 1, 15)),           # year.month.day: 27 Jan 2015 is impossible
    (["15.01.27"], date(2027, 1, 15)),           # day.month.year stays the first choice
])
def test_formats_from_real_products(lines, expected):
    assert find(*lines)["date"] == expected


def test_a_date_never_continues_on_the_next_line():
    # "2026" + line break + "15/01" must not be read as one (invalid) date.
    assert find("LOT 2026", "15/01/2027")["date"] == date(2027, 1, 15)


def test_an_expiration_date_must_be_later_than_the_manufacturing_date():
    # The real expiration date was not read by the OCR. The unlabelled date
    # is earlier than the packing date, so it cannot be the expiration date.
    assert find("PO:24/01/2027 FE:0008048", "PACK DATE:26/07/2027 LOT : 480242") is None


@pytest.mark.parametrize("lines", [
    ["WHOLE NUTS", "PACKAGE", "suprême", "2027.02.19"],      # "package" is not "packed on"
    ["PRODUCTO LACTEO 15/01/2027"],                           # "producto" is not "production"
    ["ENVASE RECICLABLE 15/01/2027"],
])
def test_common_label_words_are_not_manufacturing_words(lines):
    assert find(*lines) is not None


@pytest.mark.parametrize("lines", [
    ["PROD:12/09/2026"],
    ["PRO 12 09 2026"],
    ["PACKED ON 12/09/2026"],
    ["FECHA DE PRODUCCIÓN 12/09/2026"],
    ["ENVASADO 12/09/2026"],
])
def test_manufacturing_dates_are_recognized(lines):
    assert find(*lines) is None


def test_certain_only_with_a_keyword_or_a_single_date():
    assert find("ELAB 01 NOV 26 CAD 15 ENE 27")["certain"] is True      # keyword
    assert find("15/01/2027")["certain"] is True                         # only date
    assert find("10/11/2026", "15/01/2027")["certain"] is False          # a guess


# ------------------------------------------------------- vision model answer

def test_rejects_the_manufacturing_date_from_the_model():
    lines = ["PACK DATE:26/07/2027"]
    assert dates.parse_model_answer("2027-07-26", TODAY, lines) is None
    assert dates.parse_model_answer("2027-12-26", TODAY, lines)["date"] == date(2027, 12, 26)



def test_accepts_a_full_date_from_the_model():
    found = dates.parse_model_answer("2027-01-15", TODAY)
    assert (found["date"], found["has_day"]) == (date(2027, 1, 15), True)


def test_accepts_a_month_from_the_model():
    found = dates.parse_model_answer("2027-03", TODAY)
    assert (found["date"], found["has_day"]) == (date(2027, 3, 31), False)


@pytest.mark.parametrize("answer", ["NONE", "", None, "2027-13-45", "2001-01-01", "tomorrow"])
def test_rejects_anything_else_from_the_model(answer):
    assert dates.parse_model_answer(answer, TODAY) is None


# --------------------------------------------------------------- sentences

@pytest.mark.parametrize("found, expected", [
    (date(2026, 12, 15), "This product expires in 8 days, on December 15, 2026."),
    (date(2026, 12, 8), "This product expires tomorrow."),
    (date(2026, 12, 7), "This product expires today."),
    (date(2026, 12, 6), "This product expired yesterday, on December 6, 2026. It is safer not to eat it."),
    (date(2026, 12, 1), "This product expired 6 days ago, on December 1, 2026. It is safer not to eat it."),
    (date(2027, 6, 7), "This product expires in about 6 months, on June 7, 2027."),
])
def test_english_sentences(found, expected):
    assert dates.build_sentence(found, True, TODAY, "en") == expected


@pytest.mark.parametrize("found, expected", [
    (date(2026, 12, 15), "Este producto caduca en 8 días, el 15 de diciembre de 2026."),
    (date(2026, 12, 8), "Este producto caduca mañana."),
    (date(2026, 12, 1), "Este producto caducó hace 6 días, el 1 de diciembre de 2026. Es más seguro no comerlo."),
])
def test_spanish_sentences(found, expected):
    assert dates.build_sentence(found, True, TODAY, "es") == expected


def test_month_only_dates_say_the_end_of_the_month():
    text = dates.build_sentence(date(2027, 3, 31), False, TODAY, "es")
    assert text == "Este producto caduca en aproximadamente 4 meses, a finales de marzo de 2027."


def test_an_uncertain_answer_adds_a_warning():
    text = dates.build_sentence(date(2026, 12, 15), True, TODAY, "en", sure=False)
    assert text.endswith("ask someone to confirm if you can.")
