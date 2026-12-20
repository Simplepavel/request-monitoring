from flask import Blueprint, abort, flash, g, get_flashed_messages, redirect, render_template, request, url_for

import api_client
from admin_users import read_people, search_registered_users
from auth_session import check_api_access
from catalogs import catalog_options, positive_id

super_admin = Blueprint("super_admin", __name__, url_prefix="/super-admin")


def _dormitories():
    dormitories = catalog_options(api_client.get_dormitories(), "number")
    if not dormitories:
        abort(502)
    return dormitories


def _dormitory_filter():
    dormitories = _dormitories()
    selected_id = request.args.get("dormitory_id", "")
    selected = next((d for d in dormitories if str(d["id"]) == selected_id), None)
    if (selected_id and not selected) or len(request.args.getlist("dormitory_id")) > 1:
        abort(redirect(url_for(request.endpoint)))
    return dormitories, selected


@super_admin.get("/admins")
def index():
    dormitories, selected = _dormitory_filter()
    dormitory_id = selected["id"] if selected else None
    admins = read_people(api_client.get_admins(g.access_token, dormitory_id))
    for admin in admins:
        if not isinstance(admin.get("phone", ""), str):
            abort(502)
        if not positive_id(admin.get("dormitory_id")) or not positive_id(admin.get("dormitory_number")):
            abort(502)
        if selected and admin["dormitory_id"] != dormitory_id:
            abort(502)

    return render_template(
        "super_admin_admins.html", admins=admins, dormitories=dormitories, selected_dormitory=selected,
    )


@super_admin.get("/admins/history")
def history():
    dormitories, selected = _dormitory_filter()
    response = api_client.get_admin_history(g.access_token, selected["id"] if selected else None)
    check_api_access(response)
    if response is None or response.status_code != 200:
        abort(502)
    try:
        events = response.json()
    except ValueError:
        abort(502)
    if not isinstance(events, list):
        abort(502)
    for event in events:
        if not isinstance(event, dict) or not all(
            isinstance(event.get(field), str)
            for field in ("admin_name", "admin_email", "manager_name", "manager_email", "changed_at")
        ):
            abort(502)
        previous = event.get("previous_dormitory_number")
        current = event.get("new_dormitory_number")
        if previous == current or any(n is not None and not positive_id(n) for n in (previous, current)):
            abort(502)
        if selected and selected["number"] not in (previous, current):
            abort(502)
    return render_template(
        "super_admin_history.html", events=events, dormitories=dormitories, selected_dormitory=selected,
    )


def _assign_admin(candidates, dormitories, errors):
    user = next((u for u in candidates if str(u["user_id"]) == request.form.get("user_id")), None)
    dormitory = next((d for d in dormitories if str(d["id"]) == request.form.get("dormitory_id")), None)
    if not user:
        errors["user_id"] = "Выберите пользователя из результатов поиска"
    if not dormitory:
        errors["dormitory_id"] = "Выберите общежитие из списка"
    if errors:
        return 400, ""

    response = api_client.assign_admin(g.access_token, user["user_id"], dormitory["id"])
    check_api_access(response)
    if response is None or response.status_code != 204:
        if response is not None and response.status_code in (400, 409):
            return response.status_code, "Назначение не сохранено. Проверьте пользователя и общежитие."
        return 502, "Не удалось подтвердить назначение. Перед повторной отправкой проверьте, за каким общежитием закреплен пользователь."

    full_name = " ".join(user[key] for key in ("last_name", "first_name", "middle_name") if user[key])
    flash(f"{full_name} — назначение администратором общежития №{dormitory['number']} сохранено.", "super-admin")
    return 204, ""


def _deactivate_admin(candidates):
    user = next((u for u in candidates if str(u["user_id"]) == request.form.get("user_id")), None)
    if not user or "admin" not in user["roles"]:
        return 409, "У пользователя нет активной роли администратора."
    response = api_client.deactivate_admin(g.access_token, user["user_id"])
    check_api_access(response)
    if response is None or response.status_code != 204:
        if response is not None and response.status_code == 409:
            return 409, "Роль администратора уже отключена или не найдена."
        return 502, "Не удалось подтвердить снятие роли администратора."
    full_name = " ".join(user[key] for key in ("last_name", "first_name", "middle_name") if user[key])
    flash(f"Роль администратора снята: {full_name}.", "super-admin")
    return 204, ""


@super_admin.route("/admins/new", methods=["GET", "POST"])
def assign_admin():
    submitting = request.method == "POST"
    query = (request.form if submitting else request.args).get("q", "").strip()
    search_requested = submitting or "q" in request.args
    candidates, dormitories = [], []
    errors = {}
    search_error = action_error = ""
    status = 200

    if search_requested:
        if not 2 <= len(query) <= 100:
            search_error = "Введите от 2 до 100 символов для поиска"
            status = 400
        else:
            candidates = search_registered_users(query)
            if candidates:
                dormitories = _dormitories()
                if submitting:
                    if request.form.get("action") == "deactivate":
                        status, action_error = _deactivate_admin(candidates)
                    else:
                        status, action_error = _assign_admin(candidates, dormitories, errors)
                    if status == 204:
                        return redirect(url_for("super_admin.assign_admin", q=query), code=303)
            elif submitting:
                search_error = "Пользователь больше не найден. Повторите поиск."
                status = 400

    return render_template(
        "super_admin_assign.html", query=query, search_requested=search_requested,
        search_error=search_error, candidates=candidates, errors=errors,
        selected_user=request.form.get("user_id", ""), selected_dormitory=request.form.get("dormitory_id", ""),
        dormitories=dormitories, action_error=action_error,
        action_notice=" ".join(get_flashed_messages(category_filter=["super-admin"])),
    ), status
