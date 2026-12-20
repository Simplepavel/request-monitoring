from flask import Blueprint, abort, flash, g, get_flashed_messages, redirect, render_template, request, url_for

import api_client
from admin_users import read_people, search_registered_users
from auth_session import check_api_access
from catalogs import POSITION_LABELS, catalog_options, positive_id

admin_executors = Blueprint("admin_executors", __name__, url_prefix="/admin/executors")
EXECUTOR_FILTERS = {"all": "Все", "active": "Активные", "inactive": "Отключенные"}


def _selected_filter():
    value = request.args.get("filter", "all")
    return value if value in EXECUTOR_FILTERS else "all"


def _executors():
    profiles = read_people(api_client.get_admin_executors(g.access_token))
    for profile in profiles:
        if not all(positive_id(profile.get(k)) for k in ("dormitory_id", "dormitory_number", "position_id")):
            abort(502)
        if not all(isinstance(profile.get(k), str) for k in ("position_name", "phone")):
            abort(502)
        if not all(isinstance(profile.get(k), bool) for k in ("is_active", "account_active")):
            abort(502)
    return [profile for profile in profiles
            if profile["dormitory_id"] == g.admin_dormitory["id"]
            and profile["dormitory_number"] == g.admin_dormitory["number"]]


def _render_index(profiles, action_error="", response_status=200, *, positions=None):
    selected_filter = _selected_filter()
    has_executors = bool(profiles)
    if selected_filter != "all":
        profiles = [p for p in profiles if p["is_active"] == (selected_filter == "active")]
    if any(p["account_active"] for p in profiles):
        if positions is None:
            positions = catalog_options(api_client.get_positions(), "name")
        if not positions and not action_error:
            action_error = "Не удалось загрузить специальности. Обновите страницу."
    return render_template(
        "admin_executors.html", executors=profiles, has_executors=has_executors,
        selected_filter=selected_filter, executor_filters=EXECUTOR_FILTERS,
        position_labels=POSITION_LABELS, positions=positions or [],
        action_notice=" ".join(get_flashed_messages(category_filter=["admin-executors"])),
        action_error=action_error,
    ), response_status


@admin_executors.get("")
def index():
    return _render_index(_executors())


def _candidates(query, profiles):
    people = search_registered_users(query)
    local_profiles = {p["user_id"]: p for p in profiles}
    for user in people:
        profile = local_profiles.get(user["user_id"])
        user["assignment_error"] = ""
        user["inactive_here"] = profile is not None and not profile["is_active"]
        if profile and profile["is_active"]:
            user["assignment_error"] = "Пользователь уже работает исполнителем в вашем общежитии."
        elif "executor" in user["roles"]:
            user["assignment_error"] = "Пользователь уже работает исполнителем в другом общежитии."
    return people


def _assignment_conflict(response):
    try:
        data = response.json()
    except ValueError:
        data = None
    message = data.get("error") if isinstance(data, dict) else None
    if isinstance(message, str) and message.strip():
        return message.strip()
    return "Не удалось изменить назначение. Обновите список исполнителей."


def _assign(candidates, positions, errors):
    user = next((u for u in candidates if str(u["user_id"]) == request.form.get("user_id")), None)
    if not user:
        errors["user_id"] = "Выберите пользователя из результатов поиска"
    elif user["assignment_error"]:
        errors["user_id"] = user["assignment_error"]
    dormitory = g.admin_dormitory
    position = next((p for p in positions if str(p["id"]) == request.form.get("position_id")), None)
    if request.form.get("dormitory_id") != str(dormitory["id"]):
        errors["dormitory_id"] = "Общежитие изменилось. Проверьте назначение."
    if not position:
        errors["position_id"] = "Выберите специальность"
    if errors:
        return 409 if user and user["assignment_error"] else 400

    response = api_client.assign_executor(g.access_token, user["user_id"], dormitory["id"], position["id"])
    if response is not None and response.status_code == 403:
        errors["dormitory_id"] = "Нет прав на назначение в этом общежитии."
        return 403
    check_api_access(response)
    if response is None:
        abort(502)
    if response.status_code == 409:
        errors["user_id"] = _assignment_conflict(response)
        return 409
    if response.status_code == 400:
        errors["user_id"] = "Некорректные данные назначения. Обновите страницу и повторите поиск."
        return 400
    if response.status_code != 204:
        abort(502)
    return 204


@admin_executors.route("/new", methods=["GET", "POST"])
def assign():
    submitting = request.method == "POST"
    query = (request.form if submitting else request.args).get("q", "").strip()
    search_requested = submitting or "q" in request.args
    candidates, positions = [], []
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
                positions = catalog_options(api_client.get_positions(), "name")
                if not positions:
                    abort(502)
            if submitting:
                if not candidates:
                    search_error = "Пользователь больше не найден. Повторите поиск."
                    status = 400
                else:
                    status = _assign(candidates, positions, errors)
                    if status == 204:
                        flash("Пользователь назначен исполнителем.", "admin-executors")
                        return redirect(url_for("admin_executors.index"), code=303)
    return render_template(
        "admin_executor_assign.html", query=query, search_requested=search_requested,
        search_error=search_error, candidates=candidates, errors=errors,
        selected_user=request.form.get("user_id", ""), selected_position=request.form.get("position_id", ""),
        can_assign=any(not item["assignment_error"] for item in candidates),
        positions=positions,
    ), status


@admin_executors.post("/<int:user_id>/position")
def change_position(user_id):
    profiles = _executors()
    profile = next((p for p in profiles if p["user_id"] == user_id), None)
    if not profile:
        return _render_index(profiles, "Исполнитель не найден в вашем списке.", 404)
    if not profile["account_active"]:
        return _render_index(profiles, "Учетная запись исполнителя отключена.", 409)

    positions = catalog_options(api_client.get_positions(), "name")
    if not positions:
        return _render_index(profiles, response_status=502, positions=positions)
    position = next((p for p in positions if str(p["id"]) == request.form.get("position_id")), None)
    if not position or position["id"] == profile["position_id"]:
        return _render_index(profiles, "Выберите другую специальность.", 400, positions=positions)

    response = api_client.assign_executor(
        g.access_token, user_id, profile["dormitory_id"], position["id"], position_only=True
    )
    check_api_access(response)
    status = response.status_code if response is not None else 502
    if status == 204:
        flash(f"Специальность изменена на «{position['label']}».", "admin-executors")
        return redirect(url_for("admin_executors.index", filter=_selected_filter()), code=303)
    if status == 409:
        message = _assignment_conflict(response)
    elif status == 400:
        message = "Проверьте выбранную специальность."
    else:
        status = 502
        message = "Не удалось подтвердить смену специальности. Обновите страницу и проверьте данные исполнителя."
    return _render_index(profiles, message, status, positions=positions)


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
        return _render_index(profiles, "Проверьте статус исполнителя и его учетной записи", 409)

    response = api_client.set_executor_active(g.access_token, user_id, profile["dormitory_id"], active=active)
    if response is not None and response.status_code in (400, 404, 409):
        return _render_index(_executors(), "Изменить статус не удалось. Проверьте список.", response.status_code)
    check_api_access(response)
    if response is None or response.status_code != 204:
        abort(502)
    flash("Исполнитель включен." if active else "Исполнитель отключен.", "admin-executors")
    return redirect(url_for("admin_executors.index", filter=_selected_filter()), code=303)
