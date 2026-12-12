"""Форма назначения администратора до подключения POST /admin/admins."""

from flask import Blueprint, flash, get_flashed_messages, redirect, render_template, request, url_for

from admin_preview import load_admin_assignments, positive_id, save_admin_assignments, search_registered_users
from demo_data import DEMO_CURRENT_USER, DEMO_DORMITORIES, DEMO_REGISTERED_USERS

super_admin = Blueprint("super_admin", __name__, url_prefix="/super-admin")


@super_admin.route("/admins/new", methods=["GET", "POST"])
def assign_admin():
    preview_state = request.args.get("state") if request.method == "GET" else None
    access_denied = (not DEMO_CURRENT_USER["account_active"]
                     or "super_admin" not in DEMO_CURRENT_USER["roles"]
                     or preview_state == "forbidden")
    query = (request.form.get("q", "") if request.method == "POST" else request.args.get("q", "")).strip()
    search_requested = request.method == "POST" or "q" in request.args
    search_error = ""
    candidates = []
    errors = {}
    selected_user = request.form.get("user_id", "")
    selected_dormitory = request.form.get("dormitory_id", "")
    action_error = ""
    action_notice = " ".join(get_flashed_messages(category_filter=["super-admin"]))
    response_status = 403 if access_denied else 200

    if not access_denied:
        if query or (search_requested and request.method == "GET"):
            if not 2 <= len(query) <= 100:
                search_error = "Введите от 2 до 100 символов для поиска"
                response_status = 400
            else:
                candidates = search_registered_users(query)

        if request.method == "POST":
            user_id = positive_id(selected_user)
            dormitory_id = positive_id(selected_dormitory)
            user = next((item for item in DEMO_REGISTERED_USERS
                         if item["user_id"] == user_id and item["account_active"]), None)
            dormitory = next((item for item in DEMO_DORMITORIES if item["id"] == dormitory_id), None)
            if user_id:
                selected_user = str(user_id)
            if dormitory_id:
                selected_dormitory = str(dormitory_id)
            if user and not any(item["user_id"] == user_id for item in candidates):
                selected = [item for item in search_registered_users(user["email"]) if item["user_id"] == user_id]
                candidates = candidates[:19] + selected
            if not user:
                errors["user_id"] = "Выберите зарегистрированного пользователя"
            if not dormitory:
                errors["dormitory_id"] = "Выберите общежитие из списка"
            if errors or search_error:
                response_status = 400
            else:
                # В Go назначение делает upsert: один профиль администратора на пользователя.
                assignments = [item for item in load_admin_assignments() if item["user_id"] != user_id]
                assignments.append({"user_id": user_id, "dormitory_id": dormitory_id, "is_active": True})
                save_admin_assignments(assignments)
                full_name = " ".join(user[name] for name in ("last_name", "first_name", "middle_name") if user[name])
                flash(f"{full_name} — назначение администратором общежития №{dormitory['number']} сохранено.", "super-admin")
                return redirect(url_for("super_admin.assign_admin", q=query or user["email"]), code=303)

        if preview_state == "error":
            action_error = "Не удалось назначить администратора. Попробуйте еще раз позже."
            response_status = 500

    return render_template(
        "super_admin_assign.html",
        access_denied=access_denied, query=query,
        search_requested=search_requested, search_error=search_error,
        candidates=candidates, errors=errors,
        selected_user=selected_user, selected_dormitory=selected_dormitory,
        dormitories=DEMO_DORMITORIES, action_error=action_error, action_notice=action_notice,
    ), response_status
