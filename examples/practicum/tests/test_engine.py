"""Проверки правил учебной фикстуры и защиты ссылок; без сети и записи файлов."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import derive_risk, search_profiles, validate_submission


PROFILES = [
    {"id": "P02", "name": "Аналитический", "competencies": ["потребности жителей"],
     "methods": ["analytics"], "evidence": [
         {"id": "P02-E01", "text": "Исследует потребности жителей."},
         {"id": "P02-E02", "text": "Метод — анализ данных."}]},
    {"id": "P01", "name": "Опросный", "competencies": ["потребности жителей"],
     "methods": ["interviews", "survey"], "evidence": [
         {"id": "P01-E01", "text": "Исследует потребности жителей."},
         {"id": "P01-E02", "text": "Методы — интервью и опрос."}]},
]


def risk_case(organization="verified", access="open"):
    company = {"verified": "low", "no_information": "unknown", "not_found": "high"}[organization]
    task = "high" if access == "no_permission" else "low"
    overall = "high" if "high" in (company, task) else "medium" if company == "unknown" else "low"
    return {"id": "R01", "organization_status": organization, "task_data_status": access,
            "expected": {"company_risk": company, "task_risk": task, "overall": overall},
            "facts": [{"id": "R01-F01", "text": "Статус организации задан условием."},
                      {"id": "R01-F02", "text": "Доступ к данным задан условием."}]}


class SearchTests(unittest.TestCase):
    def test_no_match_is_empty_even_with_method(self):
        self.assertEqual(search_profiles(PROFILES, "астрономия", "interviews"), [])
        self.assertEqual(search_profiles(PROFILES, "и для"), [])

    def test_method_filter_and_finite_word_forms(self):
        hits = search_profiles(PROFILES, "потребностей жителей", "interviews")
        self.assertEqual([item["id"] for item in hits], ["P01"])
        self.assertEqual(search_profiles(PROFILES, "АНАЛИТИКА", "analytics")[0]["id"], "P02")

    def test_deterministic_ties_and_real_evidence(self):
        before = copy.deepcopy(PROFILES)
        hits = search_profiles(PROFILES, "потребности жителей")
        self.assertEqual([item["id"] for item in hits], ["P01", "P02"])
        self.assertEqual(hits[0]["score"], 2)
        self.assertEqual(hits[0]["evidence"], ["[P01-E01] Исследует потребности жителей.",
                                              "[P01-E02] Методы — интервью и опрос."])
        self.assertEqual(PROFILES, before)

    def test_unknown_method_is_rejected(self):
        with self.assertRaises(ValueError):
            search_profiles(PROFILES, "жители", "mystery")


class RiskTests(unittest.TestCase):
    def test_unknown_is_not_low(self):
        result = derive_risk(risk_case("no_information", "provided"))
        self.assertEqual((result["company_risk"], result["overall"]), ("unknown", "medium"))
        self.assertIn("[R01-F01] Статус организации задан условием.", result["reasons"])

    def test_absent_company_and_missing_permission_are_high(self):
        self.assertEqual(derive_risk(risk_case("not_found"))["company_risk"], "high")
        self.assertEqual(derive_risk(risk_case(access="no_permission"))["task_risk"], "high")
        self.assertEqual(derive_risk(risk_case(access="no_permission"))["overall"], "high")

    def test_invalid_status_is_not_silently_treated_as_safe(self):
        case = risk_case()
        case["organization_status"] = "maybe"
        with self.assertRaises(ValueError):
            derive_risk(case)


class SubmissionTests(unittest.TestCase):
    def setUp(self):
        self.first = {"id": "S1", "query": "потребности жителей", "method": "any",
                      "results": search_profiles(PROFILES, "потребности жителей")}
        self.second = {"id": "S2", "query": "потребности жителей", "method": "interviews",
                       "results": search_profiles(PROFILES, "потребности жителей", "interviews")}
        self.case = {"id": "C01", "facts": [{"id": "F01", "text": "Есть запрос организации."}]}
        self.context = {"case": self.case, "profiles": PROFILES,
                        "searches": [self.first, self.second], "risk_cases": [risk_case()]}
        self.routing = {"first_search_id": "S1", "second_search_id": "S2", "selected_profile_id": "P01",
                        "evidence_ids": ["P01-E01", "P01-E02"], "explanation": "Основание в профиле.",
                        "change_explanation": "Изменён метод.", "limitation": "Профиль не подтверждает слот."}

    def test_formulation_needs_three_questions_and_real_fact(self):
        answer = {"requester": "Условная НКО", "beneficiaries": "Жители", "result": "Исследовательская записка",
                  "questions": [{"question": f"Вопрос {i}?", "evidence_id": "F01", "return_if": "Нет ответа."}
                                for i in range(3)]}
        self.assertEqual(validate_submission("formulation", answer, self.context), [])
        answer["questions"][0]["evidence_id"] = "INVENTED"
        self.assertTrue(validate_submission("formulation", answer, self.context))
        answer["questions"] = answer["questions"][:2]
        self.assertTrue(validate_submission("formulation", answer, self.context))

    def test_valid_routing_and_no_mutation(self):
        before = copy.deepcopy(self.context)
        self.assertEqual(validate_submission("routing", self.routing, self.context), [])
        self.assertEqual(self.context, before)

    def test_both_changed_or_neither_changed_are_rejected(self):
        self.second["query"] = "интервью"
        self.assertTrue(validate_submission("routing", self.routing, self.context))
        self.second.update(query=self.first["query"], method=self.first["method"])
        self.assertTrue(validate_submission("routing", self.routing, self.context))

    def test_same_search_or_unsaved_search_are_rejected(self):
        self.routing["second_search_id"] = "S1"
        self.assertTrue(validate_submission("routing", self.routing, self.context))
        self.routing["second_search_id"] = "MISSING"
        self.assertTrue(validate_submission("routing", self.routing, self.context))

    def test_evidence_must_belong_to_selected_profile_and_be_returned(self):
        self.routing["evidence_ids"] = ["P01-E01", "P02-E02"]
        self.assertTrue(validate_submission("routing", self.routing, self.context))
        self.routing["evidence_ids"] = ["P01-E01", "P01-E02"]
        for record in self.context["searches"]:
            for result in record["results"]:
                if result["id"] == "P01":
                    result["evidence"] = ["[P01-E01] Исследует потребности жителей.",
                                          "[P01-E02] ВЫДУМАННЫЙ ТЕКСТ"]
        self.assertTrue(validate_submission("routing", self.routing, self.context))

    def test_profile_existing_but_not_returned_is_rejected(self):
        for record in self.context["searches"]:
            record["results"] = []
        self.assertTrue(validate_submission("routing", self.routing, self.context))

    def test_query_only_change_is_valid(self):
        self.second.update(query="интервью", method="any", results=search_profiles(PROFILES, "интервью"))
        self.assertEqual(validate_submission("routing", self.routing, self.context), [])

    def test_risk_checks_fixture_and_references(self):
        case = risk_case("no_information")
        self.context["risk_cases"] = [case]
        answer = {"case_id": "R01", **case["expected"], "evidence_ids": ["R01-F01", "R01-F02"],
                  "what_to_request": "Подтверждение сведений.", "from_whom": "От организации.",
                  "deadline": "До старта.", "limitation": "Это учебное правило, не юридическая проверка."}
        self.assertEqual(validate_submission("risk", answer, self.context), [])
        answer.update(company_risk="low", overall="low")
        self.assertTrue(validate_submission("risk", answer, self.context))
        answer.update(case["expected"])
        answer["evidence_ids"] = ["OTHER-CASE-F01"]
        self.assertTrue(validate_submission("risk", answer, self.context))

    def test_inconsistent_expected_fixture_does_not_pass(self):
        case = risk_case()
        case["expected"]["overall"] = "high"
        self.context["risk_cases"] = [case]
        answer = {"case_id": "R01", "company_risk": "low", "task_risk": "low", "overall": "low",
                  "evidence_ids": ["R01-F01"], "what_to_request": "Уточнение.", "from_whom": "Заказчик.",
                  "deadline": "До старта.", "limitation": "Нет юридического заключения."}
        self.assertTrue(validate_submission("risk", answer, self.context))

    def test_malformed_answer_is_reported(self):
        self.assertTrue(validate_submission("risk", [], self.context))
        self.assertTrue(validate_submission("missing", {}, self.context))

    def test_risk_wrong_json_types_return_errors_instead_of_crashing(self):
        answer = {"case_id": "R01", "company_risk": [], "task_risk": {}, "overall": [],
                  "evidence_ids": [{}]}
        self.assertTrue(validate_submission("risk", answer, self.context))


if __name__ == "__main__":
    unittest.main()
