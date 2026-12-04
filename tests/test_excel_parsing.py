"""
Метки "С1 "/"С2 "/"С3 " — заказчик иногда добавляет их прямо в название
группы в исходном файле (пометка для себя, какой группе в какой сектор
идти), из-за чего supervisor в файле перестаёт совпадать с
user_profiles.supervisor_names и SECTOR_2_SUPERVISORS/SECTOR_3_SUPERVISORS
— реальный сбой на проде (период 9-3: 428 строк, ни один supervisor не
совпал ни с одной известной группой). SECTOR_LABEL_PREFIX_RE срезает
такую метку сразу при разборе строки "ГРУППА: ...".
"""
import io

import pandas as pd

from app.services.excel_parsing import parse_weekly_rating_excel
from app.services.group_naming import SECTOR_2_SUPERVISORS, SECTOR_3_SUPERVISORS

FIO = "ФИО"
STATUS = "Статус (уровень)"
BONUS075 = "0.75% за офор."
BONUS2 = "2% за дост."
C1_SUM = "Первый контакт: сумма"
C1_CHECK = "Первый контакт: ср.чек"
C1_CONV = "Первый контакт: конверсия, %"
C1_PC = "Первый контакт: сумма с контакта"
LK_SUM = "ЛК: сумма"
LK_CHECK = "ЛК: ср.чек"
LK_CONV = "ЛК: конверсия, %"
LK_PC = "ЛК: сумма с контакта"
RADIO_SUM = "Радио + ТВ: сумма"
RADIO_CHECK = "Радио + ТВ: ср.чек"
RADIO_CONV = "Радио + ТВ: конверсия, %"
RADIO_PC = "Радио + ТВ: сумма с контакта"
INET_SUM = "Интернет: сумма"
INET_CHECK = "Интернет: ср.чек"
INET_CONV = "Интернет: конверсия, %"
INET_PC = "Интернет: сумма с контакта"
TIME_PC = "Время/контакт без звонка, мин"
ERRORS_PCT = "Ошибок, %"


def _row(fio):
    return {
        FIO: fio, STATUS: "", BONUS075: 0, BONUS2: 0,
        C1_SUM: 1000, C1_CHECK: 100, C1_CONV: 20, C1_PC: 100,
        LK_SUM: 500, LK_CHECK: 100, LK_CONV: 10, LK_PC: 50,
        RADIO_SUM: 1000, RADIO_CHECK: 100, RADIO_CONV: 10, RADIO_PC: 200,
        INET_SUM: 0, INET_CHECK: 0, INET_CONV: 0, INET_PC: 0,
        TIME_PC: 20, ERRORS_PCT: 1,
    }


def _group_row(label: str) -> dict:
    return {FIO: f"ГРУППА: {label}"}


def _build_excel_bytes(rows: list[dict]) -> bytes:
    df = pd.DataFrame(rows)
    buf = io.BytesIO()
    df.to_excel(buf, index=False)
    return buf.getvalue()


def test_sector_label_prefix_is_stripped_from_group_name():
    raw = _build_excel_bytes([
        _group_row("С2 Супервайзер - Болотов Дмитрий Александрович"),
        _row("Сотрудник Первый"),
    ])
    employees = parse_weekly_rating_excel(raw)
    assert employees[0]["supervisor"] == "Супервайзер - Болотов Дмитрий Александрович"


def test_sector_label_prefix_stripped_with_no_space_after_dash():
    # Реальный вариант из файла: "Супервайзер-Иванушко ..." (без пробела
    # перед дефисом) — метка всё равно срезается.
    raw = _build_excel_bytes([
        _group_row("С1 Супервайзер-Иванушко Виталий Александрович"),
        _row("Сотрудник Первый"),
    ])
    employees = parse_weekly_rating_excel(raw)
    assert employees[0]["supervisor"] == "Супервайзер-Иванушко Виталий Александрович"


def test_sector_label_prefix_stripped_with_dot_dash():
    # Реальный вариант: "Супервайзер.- Клюйко ..."
    raw = _build_excel_bytes([
        _group_row("С1 Супервайзер.- Клюйко Анатолий Анатольевич"),
        _row("Сотрудник Первый"),
    ])
    employees = parse_weekly_rating_excel(raw)
    assert employees[0]["supervisor"] == "Супервайзер.- Клюйко Анатолий Анатольевич"


def test_group_name_without_sector_label_is_unaffected():
    raw = _build_excel_bytes([
        _group_row("Супервайзер - Иванов И.И."),
        _row("Сотрудник Первый"),
    ])
    employees = parse_weekly_rating_excel(raw)
    assert employees[0]["supervisor"] == "Супервайзер - Иванов И.И."


def test_sector_label_prefix_stripped_for_region_uk_group():
    raw = _build_excel_bytes([
        _group_row("С1 операторы без супервизора"),
        {FIO: "ЗДР Тестов Т. Т.", STATUS: "", BONUS075: 0, BONUS2: 0,
         C1_SUM: 1000, C1_CHECK: 100, C1_CONV: 20, C1_PC: 100,
         LK_SUM: 500, LK_CHECK: 100, LK_CONV: 10, LK_PC: 50,
         RADIO_SUM: 1000, RADIO_CHECK: 100, RADIO_CONV: 10, RADIO_PC: 200,
         INET_SUM: 0, INET_CHECK: 0, INET_CONV: 0, INET_PC: 0,
         TIME_PC: 20, ERRORS_PCT: 1},
    ])
    employees = parse_weekly_rating_excel(raw)
    assert employees[0]["supervisor"] == "операторы без супервизора"
    assert employees[0]["is_region_uk"] is True


def test_surname_starting_with_c_and_digit_like_pattern_is_not_mistaken():
    # Название группы, не начинающееся с "Супервайзер"/"Супервизор"/
    # "операторы" после цифры — метка не срезается (защита от ложного
    # срабатывания, хотя реальных фамилий вида "С2 ..." не встречалось).
    raw = _build_excel_bytes([
        _group_row("С2 Иванов И.И."),
        _row("Сотрудник Первый"),
    ])
    employees = parse_weekly_rating_excel(raw)
    assert employees[0]["supervisor"] == "С2 Иванов И.И."


def test_sector_tag_is_stripped_from_employee_fio():
    # С 02.10 метка стоит в самом ФИО — иначе человек "теряется" между
    # неделями (коэффициент прошлой недели берётся по умолчанию).
    raw = _build_excel_bytes([
        _group_row("Супервайзер - Владыкин Сергей Александрович"),
        _row("ЗДР С2 Алиева Ш. А."),
    ])
    employees = parse_weekly_rating_excel(raw)
    assert employees[0]["fio"] == "ЗДР Алиева Ш. А."


def test_fio_without_tag_and_initial_s_are_unaffected():
    raw = _build_excel_bytes([
        _group_row("Супервайзер - Иванов И.И."),
        _row("ЗДР Сидоров С. С."),
    ])
    employees = parse_weekly_rating_excel(raw)
    assert employees[0]["fio"] == "ЗДР Сидоров С. С."


def test_sector_label_stripped_and_typo_fixed_for_erokhina_group():
    # Реальная группа из файла: метка "С3" + опечатка "Супервазйер".
    raw = _build_excel_bytes([
        _group_row("С3 Супервазйер Ерохина Эльвира Евгеньевна"),
        _row("Сотрудник Первый"),
    ])
    employees = parse_weekly_rating_excel(raw)
    assert employees[0]["supervisor"] == "Супервайзер Ерохина Эльвира Евгеньевна"


LATIN_C = "C"     # латинская C
CYRILLIC_S = "С"   # кириллическая С — выглядят одинаково


def test_sector_label_with_latin_c_is_stripped_and_group_lands_in_sector3():
    # Реальный случай (файлы с 2026-11-30): "C3 Супервайзер - Григорьян ..." с
    # ЛАТИНСКОЙ C — раньше метка не срезалась, группа оставалась с префиксом
    # и не попадала в Сектор №3.
    for letter in (LATIN_C, CYRILLIC_S):
        raw = _build_excel_bytes([
            _group_row(f"{letter}3 Супервайзер - Григорьян Дарья Сергеевна"),
            _row("Сотрудник Первый"),
        ])
        supervisor = parse_weekly_rating_excel(raw)[0]["supervisor"]
        assert supervisor == "Супервайзер - Григорьян Дарья Сергеевна"
        assert supervisor in SECTOR_3_SUPERVISORS
        assert supervisor not in SECTOR_2_SUPERVISORS


def test_sector_label_strip_does_not_touch_other_names():
    # Метка срезается только перед "Супер..."/"операторы"; "Сервисная супервайзер"
    # и обычные имена на латинскую/кириллическую C не реагируют.
    for name in ("С1 Сервисная супервайзер Ковтун Елизавета Юрьевна", "Супервайзер - Иванов И.И.", "Мышов Сергей"):
        raw = _build_excel_bytes([_group_row(name), _row("Сотрудник Первый")])
        assert parse_weekly_rating_excel(raw)[0]["supervisor"] == name


def test_typo_fixed_even_without_sector_label():
    # Если заказчик уберёт метку, но опечатка останется (или наоборот) —
    # название группы всё равно одно и то же.
    raw = _build_excel_bytes([
        _group_row("Супервазйер Ерохина Эльвира Евгеньевна"),
        _row("Сотрудник Первый"),
    ])
    employees = parse_weekly_rating_excel(raw)
    assert employees[0]["supervisor"] == "Супервайзер Ерохина Эльвира Евгеньевна"


def test_both_channels_are_parsed_separately_and_ch_follows_group_channel():
    row = _row("Сотрудник Первый")
    row.update({INET_SUM: 700, INET_CHECK: 70, INET_CONV: 15, INET_PC: 300})
    raw = _build_excel_bytes([_group_row("Супервайзер - Тестов Тест Тестович"), row])

    as_radio = parse_weekly_rating_excel(raw, {"Супервайзер - Тестов Тест Тестович": "radio"})[0]
    assert (as_radio["radio_sum"], as_radio["radio_per_contact"]) == (1000, 200)
    assert (as_radio["inet_sum"], as_radio["inet_per_contact"], as_radio["inet_conv"]) == (700, 300, 15)
    assert as_radio["channel"] == "radio" and as_radio["ch_sum"] == 1000 and as_radio["ch_per_contact"] == 200

    as_inet = parse_weekly_rating_excel(raw, {"Супервайзер - Тестов Тест Тестович": "inet"})[0]
    # оба канала те же — меняется только единый ch_* (канал группы)
    assert (as_inet["radio_sum"], as_inet["inet_sum"]) == (1000, 700)
    assert as_inet["channel"] == "inet" and as_inet["ch_sum"] == 700 and as_inet["ch_per_contact"] == 300
