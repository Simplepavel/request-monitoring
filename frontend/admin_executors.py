"""Экраны управления исполнителями на демонстрационных данных."""

from datetime import datetime
from zoneinfo import ZoneInfo

from flask import Blueprint, flash, get_flashed_messages, redirect, render_template, request, url_for

from demo_data import DEMO_ADMIN, DEMO_POSITIONS, DEMO_REGISTERED_USERS
from executor_preview import (
    load_executor_preview, load_executor_profiles,
    save_executor_preview, save_executor_profiles,
)

admin_executors = Blueprint("admin_executors", __name__, url_prefix="/admin/executors")
EXECUTOR_FILTERS = {"all": "Все", "active": "Активные", "inactive": "Отключенные"}


def _positive_id(value):
    try:
        number = int(value)
    except (ValueError, TypeError):
        return None
    return number if 0 < number <= 9223372036854775807 else None


def _render_index(action_error="", response_status=200):
    selected_filter = request.args.get("filter", "all")
    if selected_filter not in EXECUTOR_FILTERS:
        selected_filter = "all"
    preview_state = "empty" if request.args.get("state") == "empty" else None
    profiles = [profile for profile in load_executor_profiles()
                if profile["dormitory_id"] == DEMO_ADMIN["dormitory_id"]]
    profiles.sort(key=lambda item: (item["position_name"], item["last_name"], item["first_name"], item["user_id"]))
    if preview_state:
        profiles = []
    has_executors = bool(profiles)
    if selected_filter != "all":
        profiles = [profile for profile in profiles if profile["is_active"] == (selected_filter == "active")]
    return render_template(
        "admin_executors.html",
        executors=profiles, has_executors=has_executors,
        selected_filter=selected_filter, executor_filters=EXECUTOR_FILTERS,
        preview_state=preview_state, admin=DEMO_ADMIN,
        position_labels={item["name"]: item["label"] for item in DEMO_POSITIONS},
        action_notice=" ".join(get_flashed_messages(category_filter=["admin-executors"])),
        action_error=action_error,
    ), response_status


@admin_executors.get("")
def index():
    return _render_index()


def _search_users(query, profiles):
    matches = []
    for source in DEMO_REGISTERED_USERS:
        if not source["account_active"]:
            continue
        full_name = " ".join(source[name] for name in ("last_name", "first_name", "middle_name") if source[name])
        if query.casefold() not in full_name.casefold() and query.casefold() not in source["email"].casefold():
            continue
        profile = next((item for item in profiles if item["user_id"] == source["user_id"]), None)
        roles = set(source["roles"]) - {"executor"}
        if profile and profile["is_active"]:
            roles.add("executor")
        matches.append({
            **{name: source[name] for name in ("user_id", "last_name", "first_name", "middle_name", "email")},
            "roles": sorted(roles),
        })
    matches.sort(key=lambda item: (item["last_name"], item["first_name"], item["user_id"]))
    return matches[:20]


@admin_executors.route("/new", methods=["GET", "POST"])
def assign():
    profiles = load_executor_profiles()
    query = (request.form.get("q", "") if request.method == "POST" else request.args.get("q", "")).strip()
    search_requested = request.method == "POST" or "q" in request.args
    search_error = ""
    search_results = []
    if query or (search_requested and request.method == "GET"):
        if not 2 <= len(query) <= 100:
            search_error = "Введите от 2 до 100 символов для поиска"
        else:
            search_results = _search_users(query, profiles)
    errors = {}
    action_error = ""
    selected_user = request.form.get("user_id", "")
    selected_position = request.form.get("position_id", "")
    response_status = 400 if search_error else 200
    if request.method == "POST":
        user_id = _positive_id(selected_user)
        position_id = _positive_id(selected_position)
        user = next((item for item in DEMO_REGISTERED_USERS
                     if item["user_id"] == user_id and item["account_active"]), None)
        position = next((item for item in DEMO_POSITIONS if item["id"] == position_id), None)
        if user and not any(item["user_id"] == user_id for item in search_results):
            search_results.extend(item for item in _search_users(user["email"], profiles)
                                  if item["user_id"] == user_id)
        if user_id:
            selected_user = str(user_id)
        if position_id:
            selected_position = str(position_id)
        dormitory_id = _positive_id(request.form.get("dormitory_id"))
        if not dormitory_id:
            action_error, response_status = "Укажите корректное общежитие", 400
        elif dormitory_id != DEMO_ADMIN["dormitory_id"]:
            action_error, response_status = "Назначать исполнителей можно в своем общежитии", 403
        elif any(item["user_id"] == user_id for item in profiles):
            errors["user_id"] = "Пользователь уже назначен исполнителем. Найдите его в списке исполнителей."
            response_status = 409
        else:
            if not user:
                errors["user_id"] = "Выберите зарегистрированного пользователя"
            if not position:
                errors["position_id"] = "Выберите специальность"
            if errors or search_error:
                response_status = 400
            else:
                profiles.append({
                    **{name: user[name] for name in ("user_id", "last_name", "first_name", "middle_name", "phone", "email", "account_active")},
                    "dormitory_id": DEMO_ADMIN["dormitory_id"],
                    "dormitory_number": DEMO_ADMIN["dormitory_number"],
                    "position_id": position["id"], "position_name": position["name"], "is_active": True,
                })
                save_executor_profiles(profiles)
                flash("Пользователь назначен исполнителем.", "admin-executors")
                return redirect(url_for("admin_executors.index"), code=303)
    assigned_ids = {item["user_id"] for item in profiles}
    candidates = [{**item, "already_executor": item["user_id"] in assigned_ids or "executor" in item["roles"]}
                  for item in search_results]
    return render_template(
        "admin_executor_assign.html",
        query=query, search_requested=search_requested, search_error=search_error,
        candidates=candidates, errors=errors, action_error=action_error,
        selected_user=selected_user, selected_position=selected_position,
        can_assign=any(not item["already_executor"] for item in candidates),
        positions=DEMO_POSITIONS, admin=DEMO_ADMIN,
    ), response_status


@admin_executors.post("/<int:user_id>/<action>")
def set_active(user_id, action):
    if action not in ("activate", "deactivate"):
        return _render_index("Неизвестное действие", 400)
    if _positive_id(request.form.get("user_id")) != user_id or user_id <= 0:
        return _render_index("Некорректный пользователь", 400)
    dormitory_id = _positive_id(request.form.get("dormitory_id"))
    if not dormitory_id:
        return _render_index("Укажите корректное общежитие", 400)
    if dormitory_id != DEMO_ADMIN["dormitory_id"]:
        return _render_index("Управлять исполнителями можно в своем общежитии", 403)
    profiles = load_executor_profiles()
    profile = next((item for item in profiles if item["user_id"] == user_id
                    and item["dormitory_id"] == DEMO_ADMIN["dormitory_id"]), None)
    target_active = action == "activate"
    if not profile or profile["is_active"] == target_active:
        return _render_index("Исполнитель не найден или его статус уже изменился", 409 if target_active else 404)
    if not target_active:
        records = load_executor_preview()
        changed_at = datetime.now(ZoneInfo("Europe/Moscow")).isoformat(timespec="seconds")
        for record in records.values():
            ticket = record["ticket"]
            if ticket["assignee_id"] != user_id or ticket["status"] not in ("in_progress", "rejected_by_customer"):
                continue
            record["history"].append({
                "from_status": ticket["status"], "to_status": "pending_review",
                "changed_by": None, "comment": "", "changed_at": changed_at,
            })
            ticket.update(status="pending_review", assignee_id=None, assignee_name="", finished_at=None)
        save_executor_preview(records)
    profile["is_active"] = target_active
    save_executor_profiles(profiles)
    flash("Исполнитель включен." if target_active else "Исполнитель отключен.", "admin-executors")
    selected_filter = request.args.get("filter", "all")
    if selected_filter not in EXECUTOR_FILTERS:
        selected_filter = "all"
    return redirect(url_for("admin_executors.index", filter=selected_filter), code=303)
