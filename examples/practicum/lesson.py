"""Учебный харнес: порядок шагов, свидетельства, журнал и возобновление.

Python 3.10+, только стандартная библиотека. Сеть и рабочая Новелла не вызываются.
"""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile

from engine import derive_risk, search_profiles, validate_submission

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DATA = HERE / "data"
DEFAULT_WORKSPACE = ROOT / "practice" / "zayavka-v-universitet"
STEPS = ("formulation", "routing", "risk")
TITLES = {"formulation": "Постановка", "routing": "Адресат", "risk": "Риск и следующее действие"}
TEMPLATES = {
    "formulation": {"requester": "", "beneficiaries": "", "result": "", "questions": [
        {"question": "", "evidence_id": "", "return_if": ""} for _ in range(3)]},
    "routing": {"first_search_id": "", "second_search_id": "", "selected_profile_id": "",
        "evidence_ids": [], "explanation": "", "change_explanation": "", "limitation": ""},
    "risk": {"case_id": "", "company_risk": "", "task_risk": "", "overall": "",
        "evidence_ids": [], "what_to_request": "", "from_whom": "", "deadline": "", "limitation": ""},
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def fingerprints():
    files = sorted(DATA.glob("*.json"))
    if {p.name for p in files} != {"case.json", "profiles.json", "risk_cases.json"}:
        raise ValueError("Не найден полный учебный набор data/*.json.")
    return {**{f"data/{p.name}": sha(p) for p in files}, "engine.py": sha(HERE / "engine.py")}


def journal(workspace, event, **fields):
    with (workspace / "journal.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({"at": now(), "event": event, **fields}, ensure_ascii=False) + "\n")


def load_state(workspace):
    state_path = workspace / "state.json"
    if not state_path.is_file():
        raise ValueError("Сначала запустите команду start.")
    state = read_json(state_path)
    if state.get("version") != 1 or state.get("fingerprints") != fingerprints():
        raise ValueError("Версия учебных данных или проверок изменилась. Сохраните работу и начните в новой папке с --workspace.")
    if read_json(workspace / 'sources' / 'risk-cases-for-reader.json') != reader_risk_cases():
        raise ValueError("Учебные условия риска в рабочей папке изменены; используйте исходную копию или новую --workspace.")
    completed = state.get("completed", [])
    if [entry.get("step") for entry in completed] != list(STEPS[:len(completed)]) or len(completed) > 3:
        raise ValueError("Нарушен порядок шагов в состоянии урока.")
    for entry in completed:
        path = workspace / "answers" / (entry["step"] + ".json")
        if not path.is_file() or sha(path) != entry["answer_sha256"]:
            raise ValueError("Изменён ответ уже пройденного шага. Для нового варианта используйте новую --workspace; предыдущий отчёт больше не подтверждает текущий ответ.")
    return state


def load_context(workspace):
    searches = []
    for path in sorted((workspace / "sources").glob("search-*.json")):
        saved = read_json(path)
        expected = search_profiles(read_json(DATA / "profiles.json"), saved["query"], saved["method"])
        if saved["results"] != expected or saved["dataset_sha256"] != sha(DATA / "profiles.json"):
            raise ValueError("Сохранённая выдача не совпадает с воспроизводимым поиском: " + path.name)
        searches.append(saved)
    return {"case": read_json(DATA / "case.json"), "profiles": read_json(DATA / "profiles.json"),
        "risk_cases": read_json(DATA / "risk_cases.json"), "searches": searches}


def show_status(workspace, state):
    done = len(state["completed"])
    print(f"Структурно проверено шагов: {done}/3. Рабочая папка: {workspace}")
    if done < 3:
        step = STEPS[done]
        print(f"Следующий шаг: {TITLES[step]}. Прочитайте {HERE / 'cards' / (step + '.md')}")
        print(f"Заполните {workspace / 'answers' / (step + '.json')}, сохраните файл и запустите check.")
    else:
        print("Учебный маршрут технически завершён. Проверьте объяснения по критериям карточек самостоятельно или с наставником.")


def prepare_assignments(workspace):
    """Подготовить отдельные ответы к главе, сохраняя базовый маршрут и предыдущую работу."""
    load_state(workspace)
    destination = workspace / "answers" / "assignments.md"
    if not destination.exists():
        template = HERE / "templates" / "assignments.md"
        destination.write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
        journal(workspace, "assignments_prepared", template_sha256=sha(template))
    print(f"Задания главы: {HERE / 'assignments.md'}")
    print(f"Ваши ответы: {destination}")
    print("Эти задания разбираются по критериям; программа не выставляет им оценку и не меняет три базовых шага.")
    return 0


def start(workspace):
    if (workspace / "state.json").exists():
        show_status(workspace, load_state(workspace))
        return 0
    if workspace.exists() and any(workspace.iterdir()):
        raise ValueError("Папка не пуста и не содержит состояния урока. Укажите другую --workspace; существующие файлы сохранены.")
    workspace.mkdir(parents=True, exist_ok=True)
    for name, template in TEMPLATES.items():
        write_json(workspace / "answers" / (name + ".json"), template)
    write_json(workspace / "sources" / "risk-cases-for-reader.json", reader_risk_cases())
    state = {"version": 1, "started_at": now(), "fingerprints": fingerprints(), "completed": []}
    write_json(workspace / "state.json", state)
    journal(workspace, "started", data=state["fingerprints"])
    prepare_assignments(workspace)
    print("Начинаем практикум. Все организации, заявки и профили в data/ — условные учебные данные.")
    print(f"Исходная заявка: {DATA / 'case.json'}. Не заполняйте неизвестное догадкой.")
    show_status(workspace, state)
    return 0


def search(workspace, query, method):
    state = load_state(workspace)
    if not state["completed"]:
        raise ValueError("Сначала завершите шаг «Постановка» командой check.")
    if not query.strip():
        raise ValueError("Запрос не должен быть пустым.")
    context = load_context(workspace)
    number = len(context["searches"]) + 1
    record = {"id": f"search-{number:03}", "at": now(), "query": query, "method": method,
        "dataset_sha256": sha(DATA / "profiles.json"), "results": search_profiles(context["profiles"], query, method)}
    path = workspace / "sources" / (record["id"] + ".json")
    if path.exists():
        raise ValueError("Конфликт номера поиска; сохранённые выдачи не перезаписываются.")
    write_json(path, record)
    journal(workspace, "searched", search_id=record["id"], result_sha256=sha(path))
    print(json.dumps(record, ensure_ascii=False, indent=2))
    print("Это лексическое извлечение из учебных профилей, не проверка готовности офиса принять проект.")
    return 0


def check(workspace):
    state = load_state(workspace)
    done = len(state["completed"])
    if done == 3:
        return report(workspace)
    step = STEPS[done]
    answer_path = workspace / "answers" / (step + ".json")
    answer = read_json(answer_path)
    errors = validate_submission(step, answer, load_context(workspace))
    journal(workspace, "checked", step=step, answer_sha256=sha(answer_path), answer=answer, errors=errors)
    if errors:
        print("Шаг требует доработки:")
        for error in errors:
            print("- " + error)
        print("Программа проверяет формальные условия. Смысл ответа сверяйте с карточкой шага.")
        return 2
    state["completed"].append({"step": step, "checked_at": now(), "answer_sha256": sha(answer_path),
        "status": "structure_checked"})
    write_json(workspace / "state.json", state)
    print(f"{TITLES[step]}: структурные условия выполнены. Это не автоматическое подтверждение понимания.")
    show_status(workspace, state)
    if len(state["completed"]) == 3:
        report(workspace)
    return 0


def report(workspace):
    state = load_state(workspace)
    context = load_context(workspace)
    # Re-run checks: neither edited saved search results nor a stale pass is accepted.
    answers = {}
    for entry in state["completed"]:
        step = entry["step"]
        answer = read_json(workspace / "answers" / (step + ".json"))
        errors = validate_submission(step, answer, context)
        if errors:
            raise ValueError("Результат повторной проверки изменился: " + "; ".join(errors))
        answers[step] = answer
    done = len(answers)
    payload = {"generated_at": now(), "status": "technical_route_complete" if done == 3 else "in_progress",
        "completed_steps": done, "total_steps": 3, "meaning_validated": False,
        "notice": "Условные учебные данные. Программа не подтверждает освоение темы, реальную благонадёжность или готовность проекта.",
        "data_fingerprints": state["fingerprints"], "answers": answers,
        "attempts": [record for record in (json.loads(line) for line in
            (workspace / "journal.jsonl").read_text(encoding="utf-8").splitlines()) if record["event"] == "checked"],
        "searches": context["searches"], "checks": state["completed"]}
    assignment_file = workspace / "answers" / "assignments.md"
    payload["additional_assignments"] = {"status": "not_automatically_assessed", "present": assignment_file.is_file()}
    if assignment_file.is_file():
        payload["additional_assignments"].update({"path": "answers/assignments.md",
            "sha256": sha(assignment_file), "text": assignment_file.read_text(encoding="utf-8-sig")})
    write_json(workspace / "reports" / "report.json", payload)
    lines = ["# Отчёт учебного практикума", "", f"Структурно проверено: {done}/3.", "",
        payload["notice"], "", "## Что сохранено", "",
        "- Ответы читателя — `../answers/`.", "- Выдачи с исходными запросами и паспортом набора — `../sources/`.",
        "- Даты, попытки и контрольные суммы — `../journal.jsonl`.", "- Полный отчёт — `report.json`.", "",
        "## Задания главы", "",
        "Расширенные ответы — `../answers/assignments.md`, если файл подготовлен командой assignments.",
        "Их текущий текст включён в report.json; автоматическая оценка этим заданиям не выставляется.", "",
        "## Содержательная самопроверка", "",
        "- Объясните, почему выбранные вопросы снимают неопределённость постановки.",
        "- Покажите строки профиля, подтверждающие рекомендацию, и ограничение вывода.",
        "- Объясните риск, неизвестность и конкретное следующее действие.",
        "- При необходимости передайте ответы наставнику для обсуждения.", "",
        "Итог программы — проверенная структура свидетельств, а не сертификат компетентности.", ""]
    path = workspace / "reports" / "report.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    journal(workspace, "report_created", completed=done, report_sha256=sha(workspace / "reports" / "report.json"))
    print(f"Отчёт: {path}")
    return 0


def reference_answers(context, searches):
    """Открытые демонстрационные ответы для прогона, не самостоятельная работа ученика."""
    case = context["case"]
    formulation = {"requester": case["requester"], "beneficiaries": case["beneficiaries"],
        "result": "Обоснованная постановка исследования потребностей и ограничений адаптации.",
        "questions": [{"question": f"Какие сведения подтверждают ограничение из {fact['id']}?",
            "evidence_id": fact["id"], "return_if": "Если подтверждение или согласованное условие отсутствует, уточнить постановку."}
            for fact in (case["facts"][3:6] if len(case["facts"]) >= 6 else case["facts"][:3])]}
    common = sorted({r["id"] for r in searches[0]["results"]} & {r["id"] for r in searches[1]["results"]})
    candidates = [r for r in searches[0]["results"] if len(r["evidence"]) >= 2]
    selected = next((r for r in candidates if r["id"] in common), candidates[0])
    evidence_ids = [e.split("]", 1)[0].lstrip("[") if isinstance(e, str) else e["id"] for e in selected["evidence"][:2]]
    routing = {"first_search_id": searches[0]["id"], "second_search_id": searches[1]["id"],
        "selected_profile_id": selected["id"], "evidence_ids": evidence_ids,
        "explanation": "В приведённых строках профиля указаны методы изучения потребностей участников.",
        "change_explanation": "Изменён фильтр метода при сохранении запроса; сравниваем найденные профили и основания.",
        "limitation": "Совпадение компетенций не подтверждает актуальность профиля, согласие или ресурсы офиса."}
    risk_case = context["risk_cases"][1]
    assessment = derive_risk(risk_case)
    risk = {"case_id": risk_case["id"], **{k: assessment[k] for k in ("company_risk", "task_risk", "overall")},
        "evidence_ids": [f["id"] for f in risk_case["facts"]],
        "what_to_request": "Подтверждение сведений об организации и условий предоставления данных.",
        "from_whom": "У представителя учебной организации-заявителя.", "deadline": "До передачи задания студенческой команде.",
        "limitation": "Оценка следует из заданных учебных фактов и не является юридической проверкой."}
    return {"formulation": formulation, "routing": routing, "risk": risk}


def demo():
    print("ДЕМОНСТРАЦИЯ: программа использует готовые иллюстративные ответы. Это не прохождение читателем.")
    with tempfile.TemporaryDirectory(prefix="novella-demo-") as temporary:
        workspace = Path(temporary)
        with redirect_stdout(io.StringIO()):
            start(workspace)
            context = load_context(workspace)
            # The same query and exactly one changed parameter.
            searches = [{"id": f"search-{i:03}", "query": "исследование потребностей", "method": method,
                "results": search_profiles(context["profiles"], "исследование потребностей", method)}
                for i, method in enumerate(("any", "interviews"), 1)]
            answers = reference_answers(context, searches)
            write_json(workspace / "answers" / "formulation.json", answers["formulation"])
            if check(workspace) != 0:
                raise ValueError("Демонстрационная постановка не прошла проверку.")
            search(workspace, "исследование потребностей", "any")
            search(workspace, "исследование потребностей", "interviews")
            for step in ("routing", "risk"):
                write_json(workspace / "answers" / (step + ".json"), answers[step])
                if check(workspace) != 0:
                    raise ValueError("Демонстрационный шаг не прошёл проверку: " + step)
        result = read_json(workspace / "reports" / "report.json")
        print(json.dumps({"status": result["status"], "steps": result["completed_steps"],
            "meaning_validated": result["meaning_validated"], "student_workspace_changed": False}, ensure_ascii=False, indent=2))
    print("Демонстрационная временная папка удалена; ответы читателя не создавались и не менялись.")
    return 0


def reader_risk_cases():
    """Копия условий без ключа: ключ открыт в репозитории, но не нужен до попытки."""
    return [{key: case[key] for key in ("id", "title", "description", "facts")}
        for case in read_json(DATA / "risk_cases.json")]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Практикум: постановка → адресат → риск. Python 3.10+, без зависимостей.")
    parser.add_argument("command", choices=("start", "status", "search", "check", "report", "assignments", "demo", "doctor"))
    parser.add_argument("--workspace", type=Path, default=DEFAULT_WORKSPACE, help="Отдельная папка ответов; для нового прохождения выберите новую папку.")
    parser.add_argument("--query", default="")
    parser.add_argument("--method", choices=("any", "interviews", "survey", "analytics"), default="any")
    args = parser.parse_args(argv)
    workspace = args.workspace.resolve()
    # A workspace must never overlap the lesson's source files or its parents.
    if workspace == HERE or workspace in HERE.parents or HERE in workspace.parents:
        parser.error("Рабочая папка должна находиться вне examples/practicum.")
    try:
        if args.command == "doctor":
            fingerprints()
            print(f"Python {sys.version.split()[0]}; учебный набор найден. Внешние сервисы не требуются.")
            print("Начало: python examples/practicum/lesson.py start")
            return 0
        if args.command == "start":
            return start(workspace)
        if args.command == "demo":
            return demo()
        if args.command == "search":
            return search(workspace, args.query, args.method)
        if args.command == "check":
            return check(workspace)
        if args.command == "report":
            return report(workspace)
        if args.command == "assignments":
            return prepare_assignments(workspace)
        show_status(workspace, load_state(workspace))
        return 0
    except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
        print("Ошибка: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
