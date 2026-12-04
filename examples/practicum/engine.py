"""Детерминированные операции учебного набора. Без сети и сторонних библиотек.

Поиск использует пересечение слов и конечный словарь форм, а не семантический
RAG. Проверки ответов подтверждают структуру и ссылки; они не оценивают освоение
метода и не заменяют содержательную обратную связь наставника.
"""
import re

_METHODS = {"any": None, "interviews": "интервью", "survey": "опрос", "analytics": "анализ"}
_STOPWORDS = set("и в во на по для к с со от до о об а но или из у за это как что ли the a of and for to".split())
_GROUPS = {
    "интервью": "интервью интервьюирование interviews interview",
    "опрос": "опрос опроса опросы опросов опросу survey surveys",
    "анализ": "анализ анализа анализу анализом аналитика аналитики analytics analysis",
    "потребность": "потребность потребности потребностей потребностям потребностями потребностях",
    "житель": "житель жители жителей жителям жителями жителях",
    "участник": "участник участника участники участников участникам участниками участниках",
    "программа": "программа программы программу программ программам программами программе",
    "исследование": "исследование исследования исследований исследованию исследованием",
    "посещение": "посещение посещения посещений посещениях посещениями",
    "студент": "студент студента студенты студентов студентам студентами студентах",
    "адаптация": "адаптация адаптации адаптацию адаптацией",
    "иностранный": "иностранный иностранные иностранных иностранным иностранными иностранного",
}
_FORMS = {word: canonical for canonical, words in _GROUPS.items() for word in words.split()}
_EVIDENCE = re.compile(r"^\[([A-Za-z0-9][A-Za-z0-9_-]*)\] (.+)$", re.DOTALL)
_COMPANY_RISKS = {"low", "high", "unknown"}
_RISKS = {"low", "medium", "high"}


def _tokens(text):
    words = re.findall(r"[a-zа-я0-9]+", text.casefold().replace("ё", "е"))
    return {_FORMS.get(word, word) for word in words if word not in _STOPWORDS}


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _facts(items):
    """Только заданные ID и тексты; новые основания не сочиняются."""
    return {
        item["id"]: item["text"]
        for item in items
        if isinstance(item, dict) and _text(item.get("id")) and _text(item.get("text"))
    }


def _evidence_lines(profile):
    return [f"[{key}] {value}" for key, value in _facts(profile.get("evidence", [])).items()]


def search_profiles(profiles, query, method="any"):
    """Слова запроса ищутся в competencies/methods/evidence.

    score — число общих нормализованных слов, затем порядок определяется ID.
    Возвращаются исходные строки evidence с их ID, без перефразирования.
    Фильтр метода сам по себе не создаёт лексического совпадения.
    """
    if not isinstance(method, str) or method not in _METHODS:
        raise ValueError("Метод должен быть any, interviews, survey или analytics.")
    if not isinstance(query, str):
        raise ValueError("Запрос должен быть строкой.")
    query_words = _tokens(query)
    if not query_words:
        return []
    results = []
    for profile in profiles:
        methods = profile.get("methods", [])
        if method != "any" and _METHODS[method] not in _tokens(" ".join(methods)):
            continue
        evidence = _evidence_lines(profile)
        fields = list(profile.get("competencies", [])) + list(methods)
        fields += list(_facts(profile.get("evidence", [])).values())
        score = len(query_words & _tokens(" ".join(fields)))
        if score:
            results.append({"id": profile["id"], "name": profile["name"],
                            "score": score, "evidence": evidence})
    return sorted(results, key=lambda item: (-item["score"], item["id"]))


def _overall(company, task):
    if company == "high" or task == "high":
        return "high"
    if company in {"unknown", "medium"} or task == "medium":
        return "medium"
    return "low"


def derive_risk(case):
    """Применяет правила только к явно заданным условиям учебной фикстуры."""
    organizations = {"verified": "low", "no_information": "unknown", "not_found": "high"}
    access = {"open": "low", "provided": "low", "no_permission": "high"}
    organization = case.get("organization_status")
    task_data = case.get("task_data_status")
    if (not isinstance(organization, str) or organization not in organizations
            or not isinstance(task_data, str) or task_data not in access):
        raise ValueError("В учебном случае неизвестный статус организации или доступа к данным.")
    company, task = organizations[organization], access[task_data]
    reasons = [f"[{key}] {text}" for key, text in _facts(case.get("facts", [])).items()]
    return {"company_risk": company, "task_risk": task,
            "overall": _overall(company, task), "reasons": reasons}


def _required(answer, names, errors):
    for name in names:
        if not _text(answer.get(name)):
            errors.append(f"Поле {name}: нужна непустая строка.")


def _references(answer, allowed, errors, minimum=1):
    values = answer.get("evidence_ids")
    if not isinstance(values, list) or len(values) < minimum:
        errors.append(f"evidence_ids: нужно не менее {minimum} ссылок на факты.")
        return []
    if any(not isinstance(value, str) or value not in allowed for value in values):
        errors.append("evidence_ids содержит отсутствующее или недопустимое основание.")
    if all(isinstance(value, str) for value in values) and len(set(values)) != len(values):
        errors.append("В evidence_ids нужны разные основания, без повторов.")
    return values


def _validate_formulation(answer, context):
    errors = []
    _required(answer, ("requester", "beneficiaries", "result"), errors)
    questions = answer.get("questions")
    allowed = _facts(context.get("case", {}).get("facts", []))
    if not isinstance(questions, list) or len(questions) < 3:
        errors.append("Нужны минимум три вопроса с основанием и условием возврата на уточнение.")
        return errors
    for number, question in enumerate(questions, 1):
        if not isinstance(question, dict):
            errors.append(f"Вопрос {number}: ожидается объект.")
            continue
        _required(question, ("question", "evidence_id", "return_if"), errors)
        ref = question.get("evidence_id")
        if not isinstance(ref, str) or ref not in allowed:
            errors.append(f"Вопрос {number}: evidence_id не относится к фактам заявки.")
    return errors


def _validate_routing(answer, context):
    errors = []
    _required(answer, ("first_search_id", "second_search_id", "selected_profile_id",
                       "explanation", "change_explanation", "limitation"), errors)
    searches = context.get("searches", [])
    selected = []
    for key in ("first_search_id", "second_search_id"):
        value = answer.get(key)
        found = [item for item in searches if isinstance(item, dict) and item.get("id") == value]
        if not _text(value) or len(found) != 1:
            errors.append(f"{key}: нужна ссылка на одну сохранённую выдачу.")
        else:
            selected.append(found[0])
    if len(selected) != 2:
        return errors
    first, second = selected
    if first["id"] == second["id"]:
        errors.append("Нужны две разные сохранённые выдачи.")
    if any(not _text(item.get("query")) or not isinstance(item.get("method"), str)
           or item["method"] not in _METHODS for item in selected):
        errors.append("В сохранённых поисках неверный запрос или метод.")
        return errors
    changes = (first["query"].strip() != second["query"].strip()) + (first["method"] != second["method"])
    if changes != 1:
        errors.append("Между двумя поисками должен измениться ровно один параметр: query или method.")
    profiles = {item["id"]: item for item in context.get("profiles", [])}
    profile_id = answer.get("selected_profile_id")
    if not isinstance(profile_id, str) or profile_id not in profiles:
        errors.append("Выбранного профиля нет в учебном наборе.")
        return errors
    returned = []
    for search in selected:
        results = search.get("results")
        if not isinstance(results, list):
            errors.append("Сохранённая выдача не содержит списка results.")
            continue
        returned.extend(item for item in results if isinstance(item, dict) and item.get("id") == profile_id)
    if not returned:
        errors.append("Выбранный профиль отсутствует в обеих сохранённых выдачах.")
    allowed = _facts(profiles[profile_id].get("evidence", []))
    refs = _references(answer, allowed, errors, minimum=2)
    actual_ids = set()
    for item in returned:
        for line in item.get("evidence", []):
            match = _EVIDENCE.fullmatch(line) if isinstance(line, str) else None
            if match and allowed.get(match[1]) == match[2]:
                actual_ids.add(match[1])
    if any(isinstance(ref, str) and ref not in actual_ids for ref in refs):
        errors.append("Основания должны принадлежать выбранному профилю и присутствовать в его сохранённой выдаче.")
    return errors


def _validate_risk(answer, context):
    errors = []
    _required(answer, ("case_id", "what_to_request", "from_whom", "deadline", "limitation"), errors)
    case_id = answer.get("case_id")
    cases = [item for item in context.get("risk_cases", [])
             if isinstance(item, dict) and item.get("id") == case_id]
    if not isinstance(case_id, str) or len(cases) != 1:
        errors.append("case_id: нужен один из учебных случаев риска.")
        return errors
    case = cases[0]
    try:
        expected = derive_risk(case)
    except ValueError as exc:
        return errors + [str(exc)]
    fixture = case.get("expected")
    if not isinstance(fixture, dict):
        errors.append("В учебном случае отсутствует expected; проверить данные урока.")
    for key in ("company_risk", "task_risk", "overall"):
        allowed = _COMPANY_RISKS if key == "company_risk" else _RISKS
        value = answer.get(key)
        if not isinstance(value, str) or value not in allowed:
            errors.append(f"{key}: недопустимый уровень.")
        elif value != expected[key]:
            errors.append(f"{key}: оценка не соответствует явно заданным условиям учебного случая.")
        if isinstance(fixture, dict) and fixture.get(key) != expected[key]:
            errors.append(f"Учебные данные {key}: expected противоречит правилам; проверить набор.")
    if (isinstance(answer.get("company_risk"), str) and answer["company_risk"] in _COMPANY_RISKS
            and isinstance(answer.get("task_risk"), str) and answer["task_risk"] in _RISKS
            and answer.get("overall") != _overall(answer["company_risk"], answer["task_risk"])):
        errors.append("Итоговая оценка не согласована с двумя осями; unknown даёт минимум medium.")
    _references(answer, _facts(case.get("facts", [])), errors)
    return errors


def validate_submission(step, answer, context):
    """Список ошибок формата/ссылок/правил фикстуры, а не оценка освоения."""
    if not isinstance(answer, dict):
        return ["Ответ должен быть JSON-объектом."]
    validators = {"formulation": _validate_formulation,
                  "routing": _validate_routing, "risk": _validate_risk}
    if step not in validators:
        return ["Неизвестный шаг урока."]
    return validators[step](answer, context)
