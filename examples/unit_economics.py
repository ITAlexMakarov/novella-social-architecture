"""Учебный сценарий, не замер реальной работы платформы. Только стандартная библиотека."""
import argparse
import json
from decimal import Decimal, InvalidOperation, ROUND_CEILING

def positive(value):
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise argparse.ArgumentTypeError("ожидается число")
    if not number.is_finite() or number < 0:
        raise argparse.ArgumentTypeError("ожидается неотрицательное конечное число")
    return number

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name, default in [("manual-hours", "3"), ("validation-hours", "0.3"),
                          ("hourly-rate", "1000"), ("ai-cost", "20"), ("monthly-support", "30000")]:
        parser.add_argument("--"+name, type=positive, default=Decimal(default))
    args = parser.parse_args()
    manual = args.manual_hours*args.hourly_rate
    assisted = args.validation_hours*args.hourly_rate+args.ai_cost
    saving = manual-assisted
    threshold = int((args.monthly_support/saving).to_integral_value(rounding=ROUND_CEILING)) if saving > 0 else None
    result = {"status": "учебный сценарий; не измерения Новеллы", "manual_cost": str(manual),
              "assisted_cost_before_support": str(assisted), "difference_per_result": str(saving),
              "ratio": str(manual/assisted) if assisted > 0 else None,
              "break_even_requests_per_month": threshold,
              "note": "Вывод зависит от сопоставимого качества, объёма и полноты затрат."}
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
