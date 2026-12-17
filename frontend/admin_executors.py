from flask import Blueprint, abort, flash, g, get_flashed_messages, redirect, render_template, request, url_for

import api_client
from auth_session import check_api_access
from catalogs import POSITION_LABELS, catalog_options, positive_id

admin_executors = Blueprint("admin_executors", __name__, url_prefix="/admin/executors")
EXECUTOR_FILTERS = {"all": "Все", "active": "Активные", "inactive": "Отключенные"}


def _selected_filter():
    value = request.args.get("filter", "all")
    return value if value in EXECUTOR_FILTERS else "all"


def _people(response):
    check_api_access(response)
    if response is None or response.status_code != 200:
        abort(502)
    try:
        people = response.json()
    except ValueError:
        abort(502)
    if not isinstance(people, list):
        abort(502)
    for person in people:
        if not isinstance(person, dict) or not positive_id(person.get("user_id")):
            abort(502)
        if not all(isinstance(person.get(k), str) for k in ("first_name", "last_name", "middle_name", "email")):
            abort(502)
    return people


def _executors():
    profiles = _people(api_client.get_admin_executors(g.access_token))
    for profile in profiles:
        if not all(positive_id(profile.get(k)) for k in ("dormitory_id", "dormitory_number", "position_id")):
            abort(502)
        if not all(isinstance(profile.get(k), str) for k in ("position_name", "phone")):
            abort(502)
        if not all(isinstance(profile.get(k), bool) for k in ("is_active", "account_active")):
            abort(502)
    return profiles


def _render_index(profiles, action_error="", response_status=200):
    selected_filter = _selected_filter()
    has_executors = bool(profiles)
    if selected_filter != "all":
        profiles = [p for p in profiles if p["is_active"] == (selected_filter == "active")]
    return render_template(
        "admin_executors.html", executors=profiles, has_executors=has_executors,
        selected_filter=selected_filter, executor_filters=EXECUTOR_FILTERS,
        position_labels=POSITION_LABELS,
        action_notice=" ".join(get_flashed_messages(category_filter=["admin-executors"])),
        action_error=action_error,
    ), response_status


@admin_executors.get("")
def index():
    return _render_index(_executors())


def _candidates(query, profiles):
    people = _people(api_client.search_admin_users(g.access_token, query))
    # Поиск возвращает только активные роли. Отключённые профили есть в списке.
    assigned = {p["user_id"] for p in profiles}
    for user in people:
        roles = user.get("roles")
        if not isinstance(roles, list) or not all(isinstance(role, str) for role in roles):
            abort(502)
        user["already_executor"] = user["user_id"] in assigned or "executor" in roles
    return people


def _dormitories(profiles):
    # /auth/me не содержит общежитие. У обычного администратора список
    # исполнителей ограничен его общежитием, но он может быть пустым.
    if profiles and "super_admin" not in g.user["roles"]:
        first = profiles[0]
        if any(p["dormitory_id"] != first["dormitory_id"] for p in profiles):
            abort(502)
        return [{"id": first["dormitory_id"], "number": first["dormitory_number"]}]
    return catalog_options(api_client.get_dormitories(), "number")


def _assign(candidates, dormitories, positions, errors):
    user = next((u for u in candidates if str(u["user_id"]) == request.form.get("user_id")), None)
    if not user:
        errors["user_id"] = "Выберите пользователя из результатов поиска"
    elif user["already_executor"]:
        errors["user_id"] = "Пользователь уже назначен исполнителем"
    dormitory = next((d for d in dormitories if str(d["id"]) == request.form.get("dormitory_id")), None)
    position = next((p for p in positions if str(p["id"]) == request.form.get("position_id")), None)
    if not dormitory:
        errors["dormitory_id"] = "Выберите своё общежитие"
    if not position:
        errors["position_id"] = "Выберите специальность"
    if errors:
        return 409 if user and user["already_executor"] else 400

    response = api_client.assign_executor(g.access_token, user["user_id"], dormitory["id"], position["id"])
    if response is not None and response.status_code == 403:
        errors["dormitory_id"] = "Нет прав на назначение в этом общежитии. Проверьте номер."
        return 403
    check_api_access(response)
    if response is None or response.status_code != 204:
        if response is not None and response.status_code in (400, 409):
            errors["user_id"] = "Назначение недоступно. Проверьте пользователя и специальность."
            return response.status_code
        abort(502)
    return 204


@admin_executors.route("/new", methods=["GET", "POST"])
def assign():
    submitting = request.method == "POST"
    query = (request.form if submitting else request.args).get("q", "").strip()
    search_requested = submitting or "q" in request.args
    candidates, dormitories, positions = [], [], []
    errors = {}
    search_error = ""
    status = 200
    if search_requested:
        if not 2 <= len(query) <= 100:
            search_error = "Введите от 2 до 100 символов для поиска"
            status = 400
        else:
            profiles = _executors()
            candidates = _candidates(query, profiles)
            if candidates:
                dormitories = _dormitories(profiles)
                positions = catalog_options(api_client.get_positions(), "name")
                if not dormitories or not positions:
                    abort(502)
            if submitting:
                if not candidates:
                    search_error = "Пользователь больше не найден. Повторите поиск."
                    status = 400
                else:
                    status = _assign(candidates, dormitories, positions, errors)
                    if status == 204:
                        flash("Пользователь назначен исполнителем.", "admin-executors")
                        return redirect(url_for("admin_executors.index"), code=303)
    return render_template(
        "admin_executor_assign.html", query=query, search_requested=search_requested,
        search_error=search_error, candidates=candidates, errors=errors,
        selected_user=request.form.get("user_id", ""), selected_position=request.form.get("position_id", ""),
        selected_dormitory=request.form.get("dormitory_id", ""),
        can_assign=any(not item["already_executor"] for item in candidates),
        positions=positions, dormitories=dormitories,
    ), status


@admin_executors.post("/<int:user_id>/<action>")
def set_active(user_id, action):
    profiles = _executors()
    if action not in ("activate", "deactivate") or request.form.get("user_id") != str(user_id):
        return _render_index(profiles, "Проверьте выбранного исполнителя и действие", 400)
    profile = next((p for p in profiles if p["user_id"] == user_id), None)
    if not profile:
        return _render_index(profiles, "Исполнитель не найден в вашем списке", 404)
    active = action == "activate"
    if not profile["account_active"] or profile["is_active"] == active:
        return _render_index(profiles, "Проверьте статус исполнителя и его учётной записи", 409)

    response = api_client.set_executor_active(g.access_token, user_id, profile["dormitory_id"], active=active)
    if response is not None and response.status_code in (400, 404, 409):
        return _render_index(_executors(), "Изменить статус не удалось. Проверьте список.", response.status_code)
    check_api_access(response)
    if response is None or response.status_code != 204:
        abort(502)
    flash("Исполнитель включен." if active else "Исполнитель отключен.", "admin-executors")
    return redirect(url_for("admin_executors.index", filter=_selected_filter()), code=303)
