"""Синтетический расчёт экономики подготовки заявки. Python 3.10+, без сети.

Все суммы и времена задаёт пользователь; встроенных текущих цен моделей нет.
break_even_volume означает первый целый объём со строго положительным эффектом,
поэтому точное равенство дохода и расходов остаётся No-go.
"""

from __future__ import annotations

import argparse
import json
import math
from fractions import Fraction


NOTICE = (
    "СИНТЕТИЧЕСКИЙ РАСЧЁТ: учебный сценарий, а не измерение реальной экономии. "
    "Сравнение предполагает сопоставимое качество результата."
)


def _number(name: str, value: float, *, positive: bool = False) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name}: нужно конечное число.")
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite:
        raise ValueError(f"{name}: нужно конечное число, без NaN и бесконечности.")
    if value < 0 or (positive and value == 0):
        limit = "больше нуля" if positive else "не меньше нуля"
        raise ValueError(f"{name}: значение должно быть {limit}.")
    # Десятичные входы считаем точно: 0,1 * 3 - 0,3 не должно давать Go.
    return Fraction(str(value))


def _finite_float(value: Fraction) -> float:
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError("Величины слишком велики для представления результата.") from exc
    if not math.isfinite(result):
        raise ValueError("Величины слишком велики для представления результата.")
    return result


def compare_costs(
    *,
    manual_minutes: float = 60,
    validation_minutes: float = 10,
    hourly_rate: float = 600,
    ai_cost: float = 20,
    monthly_fixed: float = 1000,
    volume: int = 100,
    quality_validated: bool = False,
) -> dict:
    """Сравнить ручную подготовку и работу с системой на одинаковом результате.

    Денежная единица для всех сумм должна быть одной и той же. Времена заданы
    в минутах, ставка — за час, volume — число заявок за месяц. Отрицательные
    значения, NaN и бесконечность недопустимы; ставка должна быть положительной,
    объём — целым неотрицательным числом.

    break_even_volume — минимальный целый объём, при котором marginal_saving *
    volume > monthly_fixed. При неположительной разнице возвращается None.
    Положительный эффект без подтверждения качества даёт условный Go-кандидат.
    Флаг quality_validated обозначает подтверждение пользователя, а не аудит.
    """
    manual = _number("manual_minutes", manual_minutes)
    validation = _number("validation_minutes", validation_minutes)
    rate = _number("hourly_rate", hourly_rate, positive=True)
    ai = _number("ai_cost", ai_cost)
    fixed = _number("monthly_fixed", monthly_fixed)
    if isinstance(volume, bool) or not isinstance(volume, int) or volume < 0:
        raise ValueError("volume: нужно целое число заявок за месяц не меньше нуля.")
    if not isinstance(quality_validated, bool):
        raise ValueError("quality_validated: нужно логическое значение True или False.")

    manual_cost = manual * rate / 60
    assisted_cost = validation * rate / 60 + ai
    saving = manual_cost - assisted_cost
    monthly_saving = saving * volume - fixed
    # При равенстве monthly_saving == 0 решение No-go; нужен следующий unit.
    break_even = fixed // saving + 1 if saving > 0 else None
    economic_candidate = monthly_saving > 0
    if not economic_candidate:
        decision = "No-go"
    elif quality_validated:
        decision = "Go"
    else:
        decision = "Условный Go-кандидат"

    return {
        "inputs": {
            "manual_minutes": _finite_float(manual),
            "validation_minutes": _finite_float(validation),
            "hourly_rate": _finite_float(rate),
            "ai_cost": _finite_float(ai),
            "monthly_fixed": _finite_float(fixed),
            "volume": volume,
        },
        "manual_per_unit": _finite_float(manual_cost),
        "assisted_per_unit": _finite_float(assisted_cost),
        "marginal_saving": _finite_float(saving),
        "monthly_net_saving": _finite_float(monthly_saving),
        "break_even_volume": break_even,
        "economic_go_candidate": economic_candidate,
        "quality_validated": quality_validated,
        "comparable_quality_assumed": True,
        "decision": decision,
    }


def build_report(
    *,
    manual_minutes: float = 60,
    validation_minutes: float = 10,
    hourly_rate: float = 600,
    ai_cost: float = 20,
    monthly_fixed: float = 1000,
    volume: int = 100,
    quality_validated: bool = False,
) -> dict:
    """Вернуть базовый расчёт и два отдельных сценария чувствительности."""
    inputs = {
        "manual_minutes": manual_minutes,
        "validation_minutes": validation_minutes,
        "hourly_rate": hourly_rate,
        "ai_cost": ai_cost,
        "monthly_fixed": monthly_fixed,
        "volume": volume,
        "quality_validated": quality_validated,
    }
    baseline = compare_costs(**inputs)
    return {
        "calculation_type": "synthetic",
        "notice": NOTICE,
        "assumptions": [
            "Сравнивается одинаковый по качеству результат подготовки заявки.",
            "Все денежные величины заданы в одной валюте; ставка — за час.",
            "Объём и постоянные расходы относятся к одному месяцу.",
            "Постоянные расходы вычитаются один раз из месячной разницы.",
            "Go возможен только при строго положительной месячной разнице.",
            "Без подтверждения качества положительный расчёт остаётся условным.",
            "Подтверждение качества задаёт пользователь; программа его не проверяет.",
            "Расчёт не измеряет внедрение, последствия ошибок и социальный эффект.",
            "Высвобождение времени не означает фактического сокращения расходов.",
        ],
        "break_even_definition": (
            "Первый целый объём со строго положительной месячной экономией; "
            "точное равенство расходов и эффекта остаётся No-go."
        ),
        "baseline": baseline,
        "sensitivity": {
            "double_ai_cost": compare_costs(**{**inputs, "ai_cost": ai_cost * 2}),
            "double_validation_minutes": compare_costs(
                **{**inputs, "validation_minutes": validation_minutes * 2}
            ),
        },
    }


def _print_scenario(title: str, result: dict) -> None:
    print(f"\n{title}")
    for label, key in (
        ("Ручная подготовка одной заявки", "manual_per_unit"),
        ("Система и валидация одной заявки", "assisted_per_unit"),
        ("Разница на заявку до постоянных расходов", "marginal_saving"),
        ("Месячная разница после постоянных расходов", "monthly_net_saving"),
    ):
        print(f"  {label}: {result[key]:.2f}")
    threshold = result["break_even_volume"]
    threshold_text = str(threshold) if threshold is not None else "недостижим при этих затратах"
    print(f"  Первый объём со строго положительной разницей: {threshold_text}")
    print(f"  Решение по расчёту: {result['decision']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=NOTICE)
    parser.add_argument("--manual-minutes", type=float, default=60, help="Минут ручной подготовки; учебное значение 60.")
    parser.add_argument("--validation-minutes", type=float, default=10, help="Минут валидации; учебное значение 10.")
    parser.add_argument("--hourly-rate", type=float, default=600, help="Стоимость часа; учебное значение 600.")
    parser.add_argument("--ai-cost", type=float, default=20, help="Переменные расходы контура на заявку; учебное значение 20.")
    parser.add_argument("--monthly-fixed", type=float, default=1000, help="Постоянные расходы за месяц; учебное значение 1000.")
    parser.add_argument("--volume", type=int, default=100, help="Заявок за месяц; учебное значение 100.")
    parser.add_argument("--quality-validated", action="store_true", help="Пользователь подтвердил сопоставимость качества результатов.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Вывести машиночитаемый JSON.")
    args = parser.parse_args(argv)
    parameters = vars(args).copy()
    as_json = parameters.pop("as_json")
    try:
        report = build_report(**parameters)
    except ValueError as exc:
        parser.error(str(exc))

    if as_json:
        print(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2))
        return 0

    print(report["notice"])
    print("\nВходные допущения:")
    for label, key in (
        ("Ручная подготовка, минут", "manual_minutes"),
        ("Валидация, минут", "validation_minutes"),
        ("Стоимость часа", "hourly_rate"),
        ("Расходы контура на заявку", "ai_cost"),
        ("Постоянные расходы за месяц", "monthly_fixed"),
        ("Заявок за месяц", "volume"),
    ):
        print(f"  {label}: {report['baseline']['inputs'][key]:g}")
    quality = "подтверждена пользователем" if args.quality_validated else "не подтверждена"
    print(f"  Сопоставимость качества: {quality}")
    _print_scenario("Базовый сценарий", report["baseline"])
    _print_scenario("Чувствительность: расходы контура × 2", report["sensitivity"]["double_ai_cost"])
    _print_scenario("Чувствительность: время валидации × 2", report["sensitivity"]["double_validation_minutes"])
    print(f"\nПорог: {report['break_even_definition']}")
    print("\nОграничения и допущения:")
    for assumption in report["assumptions"]:
        print(f"  - {assumption}")
    return 0


if __name__ == "__main__":
    import sys

    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
