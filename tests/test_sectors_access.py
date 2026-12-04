"""
Руководители Секторов 2 и 3 (аккаунты Бочиус Е.М. / Сорокин Н.) — по
прямому запросу заказчика получают просмотр (НЕ запись) Ведомости ЗП,
ограниченный только группами своего сектора. См.
auth.py::CurrentUser.is_sector2_head/is_sector3_head и
routers/payroll.py::_restrict_to_sector/_sector_supervisors_for.

Отдельно (см. блок ниже) — group_naming.restrict_to_sector_pair: та же
пара руководителей видит СТАТИСТИКУ друг друга (Дашборды + "Моя
группа" через routers/dashboards.py и routers/ratings.py::
get_ratings_by_upload), но НЕ Ведомость ЗП — эти два механизма
независимы, урезание Ведомости ЗП выше не тронуто.
"""
from app.auth import CurrentUser
from app.routers.payroll import _restrict_to_sector, _sector_supervisors_for
from app.services.group_naming import (
    SECTOR_2_AND_3_SUPERVISORS,
    SECTOR_2_SUPERVISORS,
    SECTOR_3_SUPERVISORS,
    restrict_to_sector_pair,
)

SECTOR2_LIST = sorted(SECTOR_2_SUPERVISORS)
SECTOR3_LIST = sorted(SECTOR_3_SUPERVISORS)


def _user(role, supervisor_names):
    return CurrentUser(
        access_token="t", user_id="u", email="e@e.com",
        role=role, supervisor_names=supervisor_names, display_name="Test",
    )


def test_is_sector2_head_true_for_exact_match():
    user = _user("supervisor", list(SECTOR2_LIST))
    assert user.is_sector2_head is True


def test_is_sector2_head_true_regardless_of_order():
    user = _user("supervisor", list(reversed(SECTOR2_LIST)))
    assert user.is_sector2_head is True


def test_is_sector2_head_false_for_admin_even_with_matching_names():
    # Роль важна: admin/manager уже видят всё без ограничений, is_sector2_head
    # тут не должен неожиданно ЗАУЗИТЬ им доступ где-то ещё в коде.
    user = _user("admin", list(SECTOR2_LIST))
    assert user.is_sector2_head is False


def test_is_sector2_head_false_for_normal_supervisor():
    user = _user("supervisor", ["Супервайзер - Иванов И.И."])
    assert user.is_sector2_head is False


def test_is_sector2_head_false_for_partial_sector2_match():
    # Только 1 из 4 групп сектора — НЕ считается руководителем сектора
    # (это была бы обычная группа внутри сектора, не весь сектор).
    user = _user("supervisor", [SECTOR2_LIST[0]])
    assert user.is_sector2_head is False


def test_is_sector2_head_false_for_sector2_plus_extra_group():
    # 4 группы сектора + ещё одна ЛИШНЯЯ — тоже не считается: точное
    # совпадение множества, не "содержит сектор 2".
    user = _user("supervisor", list(SECTOR2_LIST) + ["Супервайзер - Иванов И.И."])
    assert user.is_sector2_head is False


def test_is_sector2_head_false_for_none_supervisor_names():
    user = _user("supervisor", None)
    assert user.is_sector2_head is False


def test_is_sector3_head_true_for_exact_match():
    user = _user("supervisor", list(SECTOR3_LIST))
    assert user.is_sector3_head is True


def test_is_sector3_head_false_for_sector2_head():
    # Руководитель Сектора 2 — не руководитель Сектора 3, и наоборот.
    user = _user("supervisor", list(SECTOR2_LIST))
    assert user.is_sector3_head is False
    user2 = _user("supervisor", list(SECTOR3_LIST))
    assert user2.is_sector2_head is False


def test_is_sector3_head_false_for_partial_match():
    user = _user("supervisor", [SECTOR3_LIST[0]])
    assert user.is_sector3_head is False


def test_sector_supervisors_for_picks_right_set():
    assert _sector_supervisors_for(_user("supervisor", list(SECTOR2_LIST))) == SECTOR_2_SUPERVISORS
    assert _sector_supervisors_for(_user("supervisor", list(SECTOR3_LIST))) == SECTOR_3_SUPERVISORS
    assert _sector_supervisors_for(_user("supervisor", ["Супервайзер - Иванов И.И."])) is None
    assert _sector_supervisors_for(_user("admin", None)) is None


def test_restrict_to_sector_filters_rows_by_supervisor():
    result = {
        "rows": [
            {"fio": "А", "supervisor": SECTOR2_LIST[0], "sum": 100},
            {"fio": "Б", "supervisor": "Супервайзер - Иванов И.И.", "sum": 200},
            {"fio": "В", "supervisor": SECTOR2_LIST[1], "sum": 300},
            {"fio": "Г", "supervisor": SECTOR3_LIST[0], "sum": 400},
        ],
        "month": 9, "year": 2026,
    }
    restricted_1 = _restrict_to_sector(dict(result), SECTOR_2_SUPERVISORS)
    assert {r["fio"] for r in restricted_1["rows"]} == {"А", "В"}
    assert restricted_1["month"] == 9  # остальные поля не трогаются
    assert restricted_1["year"] == 2026

    restricted_2 = _restrict_to_sector(dict(result), SECTOR_3_SUPERVISORS)
    assert {r["fio"] for r in restricted_2["rows"]} == {"Г"}


def test_sector_2_and_3_supervisors_is_the_union():
    assert SECTOR_2_AND_3_SUPERVISORS == SECTOR_2_SUPERVISORS | SECTOR_3_SUPERVISORS
    # Секторы не пересекаются — объединение строго больше любого из них.
    assert len(SECTOR_2_AND_3_SUPERVISORS) == len(SECTOR_2_SUPERVISORS) + len(SECTOR_3_SUPERVISORS)


def test_restrict_to_sector_pair_keeps_both_sectors_drops_everyone_else():
    rows = [
        {"fio": "А", "supervisor": SECTOR2_LIST[0]},
        {"fio": "Б", "supervisor": SECTOR3_LIST[0]},
        {"fio": "В", "supervisor": "Супервайзер - Иванов И.И."},
        {"fio": "Г", "supervisor": "Операторы без супервизора"},
    ]
    restricted = restrict_to_sector_pair(rows)
    assert {r["fio"] for r in restricted} == {"А", "Б"}


def test_restrict_to_sector_pair_empty_input():
    assert restrict_to_sector_pair([]) == []


def test_sector2_has_eight_groups_including_newly_added():
    # Оганесян/Никитина/Буряк добавлены в Сектор 2 позже; в файле их группы
    # называются БЕЗ дефиса после "Супервайзер".
    assert len(SECTOR_2_SUPERVISORS) == 8
    for name in (
        "Супервайзер Оганесян Каринэ Кароевна",
        "Супервайзер Никитина Елена Викторовна",
        "Супервайзер Буряк Юлия Ивановна",
        "Супервайзер Нестеренко Николай Анатольевич",
    ):
        assert name in SECTOR_2_SUPERVISORS
        assert name not in SECTOR_3_SUPERVISORS


def test_is_sector2_head_requires_all_groups():
    # Профиль руководителя сектора со старыми 4 группами больше не
    # считается руководителем — профиль нужно обновить на все 8.
    old_four = [s for s in SECTOR2_LIST if " - " in s]
    assert len(old_four) == 4
    assert _user("supervisor", old_four).is_sector2_head is False
    assert _user("supervisor", SECTOR2_LIST).is_sector2_head is True


def test_sector3_has_six_groups_including_newly_added():
    assert len(SECTOR_3_SUPERVISORS) == 6
    for name in (
        "Супервайзер Конакова Алиса Дмитриевна",
        "Супервайзер Ерохина Эльвира Евгеньевна",
        "Супервайзер - Григорьян Дарья Сергеевна",
    ):
        assert name in SECTOR_3_SUPERVISORS
        assert name not in SECTOR_2_SUPERVISORS


SECTOR3_BEFORE_GRIGORYAN = [s for s in SECTOR3_LIST if "Григорьян" not in s]


def test_is_sector3_head_requires_all_six_groups():
    old_three = [s for s in SECTOR3_LIST if " - " in s and "Григорьян" not in s]
    assert len(old_three) == 3
    assert _user("supervisor", old_three).is_sector3_head is False
    # Профиль руководителя со старыми 5 группами (до Григорьян) больше не
    # считается руководителем — профиль нужно обновить на все 6.
    assert len(SECTOR3_BEFORE_GRIGORYAN) == 5
    assert _user("supervisor", SECTOR3_BEFORE_GRIGORYAN).is_sector3_head is False
    assert _user("supervisor", SECTOR3_LIST).is_sector3_head is True
