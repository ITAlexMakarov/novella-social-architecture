"""Проверки границ экономического решения, не цен реальных сервисов."""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "economics.py"
SPEC = importlib.util.spec_from_file_location("practicum_economics", SCRIPT)
economics = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(economics)


class EconomicsTests(unittest.TestCase):
    def test_default_costs_count_validation_ai_and_fixed_once(self):
        result = economics.compare_costs()
        self.assertEqual(result["manual_per_unit"], 600)
        self.assertEqual(result["assisted_per_unit"], 120)
        self.assertEqual(result["marginal_saving"], 480)
        self.assertEqual(result["monthly_net_saving"], 47000)
        self.assertEqual(result["break_even_volume"], 3)
        self.assertTrue(result["economic_go_candidate"])
        self.assertFalse(result["quality_validated"])
        self.assertEqual(result["decision"], "Условный Go-кандидат")
        self.assertEqual(economics.compare_costs(quality_validated=True)["decision"], "Go")

    def test_exact_equality_is_no_go_and_next_unit_is_positive(self):
        parameters = dict(manual_minutes=60, validation_minutes=0, hourly_rate=60,
                          ai_cost=0, monthly_fixed=120, quality_validated=True)
        result = economics.compare_costs(**parameters, volume=2)
        self.assertEqual(result["monthly_net_saving"], 0)
        self.assertEqual(result["decision"], "No-go")
        self.assertEqual(result["break_even_volume"], 3)
        self.assertGreater(economics.compare_costs(**parameters, volume=3)["monthly_net_saving"], 0)

    def test_decimal_equality_does_not_create_false_positive(self):
        result = economics.compare_costs(manual_minutes=6, validation_minutes=0,
                                        hourly_rate=1, ai_cost=0, monthly_fixed=0.3,
                                        volume=3, quality_validated=True)
        self.assertEqual(result["monthly_net_saving"], 0)
        self.assertEqual(result["break_even_volume"], 4)
        self.assertEqual(result["decision"], "No-go")

    def test_more_expensive_assisted_work_has_no_break_even(self):
        result = economics.compare_costs(manual_minutes=10, validation_minutes=20,
                                        hourly_rate=60, ai_cost=5, monthly_fixed=0,
                                        volume=1, quality_validated=True)
        self.assertEqual(result["marginal_saving"], -15)
        self.assertEqual(result["monthly_net_saving"], -15)
        self.assertIsNone(result["break_even_volume"])
        self.assertEqual(result["decision"], "No-go")

    def test_equal_variable_costs_never_become_strictly_profitable(self):
        result = economics.compare_costs(manual_minutes=10, validation_minutes=10,
                                        ai_cost=0, monthly_fixed=0, volume=1000)
        self.assertEqual(result["marginal_saving"], 0)
        self.assertIsNone(result["break_even_volume"])
        self.assertEqual(result["decision"], "No-go")

    def test_zero_volume_and_no_fixed_costs_still_need_one_unit(self):
        result = economics.compare_costs(monthly_fixed=0, volume=0)
        self.assertEqual(result["monthly_net_saving"], 0)
        self.assertEqual(result["break_even_volume"], 1)
        self.assertEqual(result["decision"], "No-go")

    def test_both_sensitivities_can_reverse_decision_without_changing_fixed(self):
        report = economics.build_report(manual_minutes=60, validation_minutes=20,
                                        hourly_rate=60, ai_cost=10, monthly_fixed=20,
                                        volume=1, quality_validated=True)
        self.assertEqual(report["baseline"]["decision"], "Go")
        ai = report["sensitivity"]["double_ai_cost"]
        validation = report["sensitivity"]["double_validation_minutes"]
        self.assertEqual(ai["monthly_net_saving"], 0)
        self.assertEqual(validation["monthly_net_saving"], -10)
        for result in (ai, validation):
            self.assertEqual(result["decision"], "No-go")
            self.assertEqual(result["inputs"]["monthly_fixed"], 20)
            self.assertEqual(result["inputs"]["volume"], 1)
        self.assertEqual(ai["inputs"]["validation_minutes"], 20)
        self.assertEqual(validation["inputs"]["ai_cost"], 10)

    def test_invalid_numeric_inputs_are_explained(self):
        fields = ("manual_minutes", "validation_minutes", "hourly_rate", "ai_cost", "monthly_fixed")
        for field in fields:
            for invalid in (-1, float("nan"), float("inf"), True, "10"):
                with self.subTest(field=field, value=invalid):
                    with self.assertRaisesRegex(ValueError, field):
                        economics.compare_costs(**{field: invalid})
        with self.assertRaisesRegex(ValueError, "hourly_rate"):
            economics.compare_costs(hourly_rate=0)
        for volume in (-1, 1.5, True, float("nan")):
            with self.subTest(volume=volume):
                with self.assertRaisesRegex(ValueError, "volume"):
                    economics.compare_costs(volume=volume)
        with self.assertRaisesRegex(ValueError, "quality_validated"):
            economics.compare_costs(quality_validated="yes")

    def test_cli_json_carries_synthetic_notice_and_user_quality_flag(self):
        process = subprocess.run([sys.executable, "-I", str(SCRIPT), "--json", "--quality-validated"],
                                 capture_output=True, text=True, encoding="utf-8", check=True)
        report = json.loads(process.stdout)
        self.assertEqual(report["calculation_type"], "synthetic")
        self.assertIn("СИНТЕТИЧЕСКИЙ РАСЧЁТ", report["notice"])
        self.assertEqual(report["baseline"]["decision"], "Go")
        self.assertTrue(report["baseline"]["quality_validated"])
        self.assertEqual(len(report["sensitivity"]), 2)

    def test_cli_rejects_nan_without_traceback(self):
        process = subprocess.run([sys.executable, "-I", str(SCRIPT), "--manual-minutes", "nan"],
                                 capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(process.returncode, 2)
        self.assertIn("manual_minutes", process.stderr)
        self.assertNotIn("Traceback", process.stderr)


if __name__ == "__main__":
    unittest.main()
