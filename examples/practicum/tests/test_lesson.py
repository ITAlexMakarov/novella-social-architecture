"""Проверки последовательности, возобновления и происхождения свидетельств."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import lesson


class LessonWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.base = Path(self.temporary.name)
        self.workspace = self.base / "answers-run"

    def tearDown(self):
        self.temporary.cleanup()

    def run_cli(self, *command):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return lesson.main([*command, "--workspace", str(self.workspace)])

    def prepare_formulation(self):
        context = lesson.load_context(self.workspace)
        searches = [{"id": f"search-{i:03}", "query": "исследование потребностей", "method": method,
            "results": lesson.search_profiles(context["profiles"], "исследование потребностей", method)}
            for i, method in enumerate(("any", "interviews"), 1)]
        answers = lesson.reference_answers(context, searches)
        lesson.write_json(self.workspace / "answers" / "formulation.json", answers["formulation"])
        return answers

    def test_resume_does_not_overwrite_answers(self):
        self.assertEqual(self.run_cli("start"), 0)
        path = self.workspace / "answers" / "formulation.json"
        path.write_text('{"my_work":"keep"}', encoding="utf-8")
        self.assertEqual(self.run_cli("start"), 0)
        self.assertEqual(lesson.read_json(path), {"my_work": "keep"})

    def test_assignments_template_is_created_and_never_overwrites_reader_work(self):
        self.assertEqual(self.run_cli("start"), 0)
        path = self.workspace / "answers" / "assignments.md"
        self.assertTrue(path.is_file())
        path.write_text("Мой самостоятельный разбор", encoding="utf-8")
        self.assertEqual(self.run_cli("assignments"), 0)
        self.assertEqual(path.read_text(encoding="utf-8"), "Мой самостоятельный разбор")

    def test_additional_answers_are_preserved_without_claiming_assessment(self):
        self.run_cli("start")
        path = self.workspace / "answers" / "assignments.md"
        path.write_text("# Ответ\nМоё обоснование решения.", encoding="utf-8")
        self.assertEqual(self.run_cli("report"), 0)
        report = lesson.read_json(self.workspace / "reports" / "report.json")
        self.assertEqual(report["completed_steps"], 0)
        self.assertEqual(report["additional_assignments"]["status"], "not_automatically_assessed")
        self.assertEqual(report["additional_assignments"]["text"], path.read_text(encoding="utf-8"))
        self.assertEqual(report["additional_assignments"]["sha256"], lesson.sha(path))
        self.assertFalse(report["meaning_validated"])

    def test_old_workspace_without_supplement_remains_valid(self):
        self.run_cli("start")
        path = self.workspace / "answers" / "assignments.md"
        path.unlink()  # Simulate a workspace created before the new optional supplement.
        self.assertEqual(self.run_cli("status"), 0)
        self.assertEqual(self.run_cli("report"), 0)
        report = lesson.read_json(self.workspace / "reports" / "report.json")
        self.assertFalse(report["additional_assignments"]["present"])
        self.assertEqual(self.run_cli("assignments"), 0)
        self.assertTrue(path.is_file())

    def test_empty_answer_cannot_advance_and_search_is_blocked(self):
        self.assertEqual(self.run_cli("start"), 0)
        self.assertEqual(self.run_cli("check"), 2)
        self.assertEqual(self.run_cli("search", "--query", "потребности"), 2)
        self.assertEqual(lesson.load_state(self.workspace)["completed"], [])

    def test_original_attempt_is_preserved_after_revision(self):
        self.run_cli("start")
        original = lesson.read_json(self.workspace / "answers" / "formulation.json")
        self.assertEqual(self.run_cli("check"), 2)
        self.prepare_formulation()
        self.assertEqual(self.run_cli("check"), 0)
        self.assertEqual(self.run_cli("report"), 0)
        attempts = lesson.read_json(self.workspace / "reports" / "report.json")["attempts"]
        self.assertEqual(len(attempts), 2)
        self.assertEqual(attempts[0]["answer"], original)
        self.assertTrue(attempts[0]["errors"])
        self.assertFalse(attempts[1]["errors"])

    def test_complete_route_and_report_are_reproducible(self):
        self.assertEqual(self.run_cli("start"), 0)
        answers = self.prepare_formulation()
        self.assertEqual(self.run_cli("check"), 0)
        self.assertEqual(self.run_cli("search", "--query", "исследование потребностей"), 0)
        self.assertEqual(self.run_cli("search", "--query", "исследование потребностей", "--method", "interviews"), 0)
        for step in ("routing", "risk"):
            lesson.write_json(self.workspace / "answers" / (step + ".json"), answers[step])
            self.assertEqual(self.run_cli("check"), 0)
        self.assertEqual(self.run_cli("status"), 0)
        report = lesson.read_json(self.workspace / "reports" / "report.json")
        self.assertEqual(report["completed_steps"], 3)
        self.assertEqual(report["status"], "technical_route_complete")
        self.assertFalse(report["meaning_validated"])
        self.assertEqual(len(report["searches"]), 2)
        self.assertTrue((self.workspace / "journal.jsonl").is_file())

    def test_editing_checked_answer_invalidates_resume(self):
        self.run_cli("start")
        self.prepare_formulation()
        self.assertEqual(self.run_cli("check"), 0)
        path = self.workspace / "answers" / "formulation.json"
        answer = lesson.read_json(path)
        answer["result"] += " новый вариант"
        lesson.write_json(path, answer)
        self.assertEqual(self.run_cli("status"), 2)

    def test_fabricated_saved_search_is_rejected(self):
        self.run_cli("start")
        self.prepare_formulation()
        self.run_cli("check")
        self.run_cli("search", "--query", "потребности")
        path = self.workspace / "sources" / "search-001.json"
        result = lesson.read_json(path)
        result["results"] = []
        lesson.write_json(path, result)
        self.assertEqual(self.run_cli("report"), 2)

    def test_changed_dataset_invalidates_existing_run(self):
        copied = self.base / "dataset"
        shutil.copytree(lesson.DATA, copied)
        with patch.object(lesson, "DATA", copied):
            self.assertEqual(self.run_cli("start"), 0)
            path = copied / "case.json"
            path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            self.assertEqual(self.run_cli("status"), 2)

    def test_reader_risk_view_does_not_show_answer_key(self):
        self.run_cli("start")
        cases = lesson.read_json(self.workspace / "sources" / "risk-cases-for-reader.json")
        self.assertEqual(len(cases), 4)
        self.assertTrue(all(set(c) == {"id", "title", "description", "facts"} for c in cases))

    def test_demo_does_not_create_or_modify_student_workspace(self):
        self.assertFalse(self.workspace.exists())
        self.assertEqual(self.run_cli("demo"), 0)
        self.assertFalse(self.workspace.exists())


if __name__ == "__main__":
    unittest.main()
