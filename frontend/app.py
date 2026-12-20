import os
import secrets
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import Flask, abort, flash, g, get_flashed_messages, redirect, render_template, request, url_for

import api_client
from admin_executors import admin_executors
from api_client import login_user, read_access_token, register_user
from auth_session import check_api_access, check_session, clear_session, start_session
from catalogs import POSITION_LABELS, catalog_options, positive_id as _positive_id
from error_pages import error_pages
from form_validation import TICKET_FORM_FIELDS, ticket_payload, validate_ticket_form
from super_admin import super_admin

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("FLASK_COOKIE_SECURE") == "1",
)
app.before_request(check_session)
app.register_blueprint(admin_executors)
app.register_blueprint(super_admin)
app.register_blueprint(error_pages)

USER_ROLE_LABELS = {
    "resident": "Житель",
    "executor": "Исполнитель",
    "admin": "Администратор",
    "super_admin": "Суперадминистратор",
}

TICKET_STATUS_LABELS = {
    "pending_review": "Ожидает принятия",
    "in_progress": "В работе",
    "awaiting_confirmation": "Ожидает подтверждения",
    "completed": "Завершена",
    "rejected_by_executor": "Отклонена исполнителем",
    "rejected_by_customer": "Возвращена на доработку",
    "cancelled": "Отменена",
}

FINAL_TICKET_STATUSES = ("completed", "cancelled")

TICKET_FILTERS = {
    "all": "Все",
    "active": "Активные",
    "completed": "Завершенные",
    "cancelled": "Отмененные",
}

ASSIGNED_TICKET_FILTERS = {
    "all": "Все",
    "in_progress": "В работе",
    "awaiting_confirmation": "Ожидают подтверждения",
    "rejected_by_customer": "На доработку",
}

TICKET_HISTORY_LABELS = {
    "pending_review": "Заявка ожидает принятия.",
    "in_progress": "Заявка принята в работу.",
    "awaiting_confirmation": "Исполнитель завершил работу.",
    "completed": "Заявка завершена.",
    "rejected_by_executor": "Заявка отклонена исполнителем.",
    "rejected_by_customer": "Заявка возвращена на доработку.",
    "cancelled": "Житель отменил заявку.",
}

TICKET_PRIORITIES = {
    1: ("critical", "Критический"),
    2: ("high", "Высокий"),
    3: ("normal", "Обычный"),
    4: ("low", "Низкий"),
}

@app.template_filter("ticket_priority")
def ticket_priority(ticket):
    state = ticket.get("priority_state")
    priority = ticket.get("priority")
    if state in ("pending", "processing", "unavailable"):
        if ticket.get("is_final"):
            return "unknown", "Не определен"
        return "pending", "Определяется"
    return TICKET_PRIORITIES.get(
        priority, ("unknown", "Не указан")
    )

@app.template_filter("ticket_date")
def ticket_date(value):
    return datetime.fromisoformat(value).strftime("%d.%m.%Y")


@app.template_filter("ticket_datetime")
def ticket_datetime(value):
    return datetime.fromisoformat(value).strftime("%d.%m.%Y, %H:%M")


@app.after_request
def prevent_private_page_caching(response):
    if request.endpoint not in ("static", "health"):
        response.cache_control.no_store = True
    return response


@app.route("/", methods=["GET", "POST"])
def login():
    email = ""
    login_error = None
    invalid_credentials = False
    registration_success = "success" in get_flashed_messages(
        category_filter=["registration"])
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        if not email or not password:
            login_error = "Введите почту и пароль"
        else:
            response = login_user({"email": email, "password": password})
            if response is None:
                login_error = "Сервер временно недоступен. Попробуйте позже"
            elif response.status_code == 401:
                login_error = "Неверная почта или пароль"
                invalid_credentials = True
            elif response.status_code == 400:
                login_error = "Проверьте почту и пароль"
            elif response.status_code == 200:
                token = read_access_token(response)
                if token:
                    start_session(token)
                    return redirect(url_for("my_tickets"), code=303)
                login_error = "Не удалось получить данные для входа. Попробуйте снова"
            else:
                login_error = "Не удалось войти. Попробуйте позже"
    else:
        messages = get_flashed_messages(category_filter=["auth"])
        if messages:
            login_error = messages[0]
        elif request.args.get("state") == "error":
            login_error = "Неверная почта или пароль"
            invalid_credentials = True

    return render_template(
        "login.html",
        email=email,
        login_error=login_error,
        invalid_credentials=invalid_credentials,
        registration_success=registration_success and not login_error,
    )


@app.route("/register", methods=["GET", "POST"])
def register():
    email_exists = False
    phone_error = None
    error_message = None
    if request.method == "POST":
        last_name = request.form.get("last_name")
        first_name = request.form.get("first_name")
        middle_name = request.form.get("middle_name")
        phone = request.form.get("phone")
        email = request.form.get("email")
        password = request.form.get("password")
        payload = {
            "last_name": last_name,
            "first_name": first_name,
            "middle_name": middle_name,
            "phone": phone,
            "email": email,
            "password": password
        }
        response = register_user(payload)

        if response is None:
            error_message = "Сервер временно недоступен. Попробуйте позже"

        if response is not None and response.status_code == 500:
            error_message = "Не удалось зарегистрироваться. Попробуйте позже"

        if response is not None and response.status_code == 201:
            flash("success", "registration")
            return redirect(url_for("login"), code=303)

        if response is not None and response.status_code == 409:
            email_exists = True

        if response is not None and response.status_code == 400:
            error_message = "Проверьте введенные данные"
            try:
                data = response.json()
            except ValueError:
                data = {}

            message = data.get("error") if isinstance(data, dict) else None
            if isinstance(message, str) and message.strip():
                error_message = message.strip()

            if error_message == "Введите номер в формате +79991234567":
                phone_error = error_message
                error_message = None

    return render_template(
        "register.html",
        email_exists=email_exists,
        phone_error=phone_error,
        error_message=error_message,
    )


@app.get("/health")
def health():
    return {"status": "ok", "service": "request-monitoring-frontend"}


@app.get("/profile")
def profile():
    user = g.user
    full_name = " ".join(
        user[name] for name in ("last_name", "first_name", "middle_name") if user.get(name)
    )
    return render_template(
        "profile.html",
        user=user,
        full_name=full_name,
        role_labels=USER_ROLE_LABELS,
    )


@app.post("/logout")
def logout():
    clear_session()
    return redirect(url_for("login"), code=303)


def _admin_filter_values(positions):
    selected_status = request.args.get("status", "all")
    if selected_status not in TICKET_STATUS_LABELS:
        selected_status = "all"
    selected_position = request.args.get("position", "all")
    if selected_position not in positions:
        selected_position = "all"
    return selected_status, selected_position


def _admin_ticket_list():
    tickets = _ticket_data(api_client.get_admin_tickets(g.access_token))
    if not isinstance(tickets, list):
        abort(502)
    for ticket in tickets:
        _prepare_ticket(ticket)
        _check_ticket_fields(ticket)
        for field in ("author_phone", "assignee_phone"):
            if ticket.get(field) is None:
                ticket[field] = ""
        contacts = ("author_name", "author_email", "author_phone",
                    "assignee_name", "assignee_email", "assignee_phone")
        if not all(isinstance(ticket.get(key), str) for key in contacts):
            abort(502)
    return [ticket for ticket in tickets if ticket["dormitory_number"] == g.admin_dormitory["number"]]


@app.get("/admin/tickets")
def admin_tickets():
    tickets = _admin_ticket_list()
    positions = {item["name"]: item["label"]
                 for item in catalog_options(api_client.get_positions(), "name")}
    for ticket in tickets:
        name = ticket["position_name"]
        positions.setdefault(name, POSITION_LABELS.get(name, name))
    selected_status, selected_position = _admin_filter_values(positions)
    filtered = [
        ticket for ticket in tickets
        if (selected_status == "all" or ticket["status"] == selected_status)
        and (selected_position == "all" or ticket["position_name"] == selected_position)
    ]
    return render_template(
        "admin_tickets.html", tickets=filtered, has_tickets=bool(tickets),
        selected_status=selected_status, selected_position=selected_position,
        status_labels=TICKET_STATUS_LABELS, position_labels=positions,
    )


def _save_ticket_priority(ticket_id, priority):
    if priority not in TICKET_PRIORITIES:
        return "Выберите приоритет заявки."

    response = api_client.set_ticket_priority(g.access_token, ticket_id, priority)
    check_api_access(response)
    if response is None:
        return "Сервер не ответил. Обновите заявку и проверьте приоритет."
    if response.status_code == 204:
        return ""
    if response.status_code == 400:
        return "Сервер отклонил выбранный приоритет."
    if response.status_code == 409:
        abort(409)
    return "Не удалось сохранить приоритет. Попробуйте еще раз позже."


@app.route("/admin/tickets/<int:ticket_id>", methods=["GET", "POST"])
def admin_ticket_detail(ticket_id):
    if not 0 < ticket_id <= 2**63 - 1:
        abort(404)
    ticket = next((item for item in _admin_ticket_list()
                  if item["id"] == ticket_id), None)
    if ticket is None:
        abort(404)
    position = ticket["position_name"]
    selected_status, selected_position = _admin_filter_values({position})
    action_error = ""
    selected_priority = ticket["priority"]
    priority_error = ""
    if request.method == "POST":
        if ticket["is_final"]:
            abort(409)
        action = request.form.get("action")
        if action == "priority":
            selected_priority = request.form.get("priority", type=int)
            priority_error = _save_ticket_priority(ticket_id, selected_priority)
            if not priority_error:
                flash("Приоритет заявки обновлен.",
                      f"admin-ticket-{ticket_id}")
                return redirect(url_for("admin_ticket_detail", ticket_id=ticket_id, status=selected_status, position=selected_position), code=303)
        elif action == "assignee":
            try:
                executor_id = int(request.form.get("executor_id", ""))
            except ValueError:
                executor_id = 0
            response = api_client.reassign_ticket(
                g.access_token, ticket_id, executor_id)
            check_api_access(response)
            if response is not None and response.status_code == 204:
                flash("Исполнитель заявки изменен.",
                      f"admin-ticket-{ticket_id}")
                return redirect(url_for("admin_ticket_detail", ticket_id=ticket_id, status=selected_status, position=selected_position), code=303)
            action_error = "Не удалось переназначить заявку. Проверьте активного исполнителя той же специальности и общежития."
        else:
            action_error = "Неизвестное действие."

    eligible_executors = []
    can_reassign = bool(ticket["assignee_name"]) and ticket["status"] in (
        "in_progress", "awaiting_confirmation", "rejected_by_customer"
    )
    if can_reassign:
        executors = _ticket_data(api_client.get_admin_executors(g.access_token))
        if not isinstance(executors, list):
            abort(502)
        eligible_executors = [item for item in executors if item.get("is_active") is True
                              and item.get("dormitory_number") == ticket["dormitory_number"]
                              and item.get("position_name") == ticket["position_name"]]
    history = _ticket_history(ticket_id)
    return render_template(
        "admin_ticket_detail.html", ticket=ticket,
        back_url=url_for("admin_tickets", status=selected_status,
                         position=selected_position),
        position_label=POSITION_LABELS.get(position, position),
        status_label=TICKET_STATUS_LABELS.get(
            ticket["status"], "Неизвестный статус"),
        history=history,
        history_labels=TICKET_HISTORY_LABELS,
        history_actor_names={},
        action_notice=" ".join(get_flashed_messages(
            category_filter=[f"admin-ticket-{ticket_id}"])),
        action_error=action_error,
        priorities=TICKET_PRIORITIES,
        selected_priority=selected_priority,
        priority_error=priority_error,
        can_reassign=can_reassign,
        eligible_executors=eligible_executors,
    )


def _selected_filter():
    value = request.args.get("filter", "all")
    return value if value in TICKET_FILTERS else "all"


def _read_json(response):
    if response is None:
        return None
    try:
        return response.json()
    except ValueError:
        return None


def _ticket_data(response):
    check_api_access(response)
    if response is None or response.status_code != 200:
        abort(502)
    return _read_json(response)


@app.template_filter("local_time")
def _local_time(value):
    try:
        date = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        abort(502)
    if date.tzinfo is None:
        abort(502)
    return date.astimezone(ZoneInfo("Europe/Moscow")).isoformat()


def _prepare_ticket(ticket):
    if not isinstance(ticket, dict) or not _positive_id(ticket.get("id")):
        abort(502)
    if not all(_positive_id(ticket.get(key)) for key in ("dormitory_number", "block_number")):
        abort(502)
    if not all(isinstance(ticket.get(key), str) for key in ("title", "status")):
        abort(502)
    ticket["is_final"] = ticket["status"] in FINAL_TICKET_STATUSES
    ticket.setdefault("priority", 3)
    ticket.setdefault("priority_state", "classified")
    if not isinstance(ticket["priority_state"], str):
        abort(502)
    if type(ticket["priority"]) is not int:
        ticket["priority"] = None
    ticket["created_at"] = _local_time(ticket.get("created_at"))


@app.get("/tickets/my")
def my_tickets():
    selected_filter = _selected_filter()
    tickets = _ticket_data(api_client.get_my_tickets(g.access_token))
    if not isinstance(tickets, list):
        abort(502)
    for ticket in tickets:
        _prepare_ticket(ticket)

    has_tickets = bool(tickets)
    if selected_filter == "active":
        tickets = [ticket for ticket in tickets if not ticket["is_final"]]
    elif selected_filter == "completed":
        tickets = [
            ticket for ticket in tickets if ticket["status"] == "completed"]
    elif selected_filter == "cancelled":
        tickets = [
            ticket for ticket in tickets if ticket["status"] == "cancelled"]

    return render_template(
        "my_tickets.html",
        tickets=tickets,
        has_tickets=has_tickets,
        selected_filter=selected_filter,
        ticket_filters=TICKET_FILTERS,
        status_labels=TICKET_STATUS_LABELS,
    )


def _executor_filter():
    value = request.args.get("filter", "all")
    return value if value in ASSIGNED_TICKET_FILTERS else "all"


def _executor_tickets(*, available):
    if available:
        response = api_client.get_available_tickets(g.access_token)
    else:
        response = api_client.get_assigned_tickets(g.access_token)

    tickets = _ticket_data(response)
    if not isinstance(tickets, list):
        abort(502)
    for ticket in tickets:
        if not isinstance(ticket, dict):
            abort(502)
        if available:
            ticket["status"] = "pending_review"
        _prepare_ticket(ticket)
        _check_ticket_fields(ticket)
    return tickets


@app.get("/executor/tickets/available")
def available_tickets():
    tickets = _executor_tickets(available=True)
    return render_template("available_tickets.html", tickets=tickets)


@app.get("/executor/tickets/assigned")
def assigned_tickets():
    selected_filter = _executor_filter()
    tickets = _executor_tickets(available=False)
    has_tickets = bool(tickets)
    if selected_filter != "all":
        tickets = [ticket for ticket in tickets if ticket["status"]
                   == selected_filter]

    return render_template(
        "assigned_tickets.html",
        tickets=tickets,
        has_tickets=has_tickets,
        selected_filter=selected_filter,
        ticket_filters=ASSIGNED_TICKET_FILTERS,
        status_labels=TICKET_STATUS_LABELS,
    )


def _executor_ticket(ticket_id):
    ticket = _ticket_details(ticket_id)
    if ticket["assignee_id"] == g.user["user_id"]:
        if ticket["status"] == "pending_review" or not isinstance(ticket.get("assignee_name"), str):
            abort(502)
        return ticket
    if ticket["assignee_id"] is not None or ticket["status"] != "pending_review":
        abort(404)
    if ticket["author_id"] == g.user["user_id"] or {"admin", "super_admin"}.intersection(g.user["roles"]):
        if not any(item["id"] == ticket_id for item in _executor_tickets(available=True)):
            abort(404)
    return ticket


EXECUTOR_ACTIONS = {
    "accept": ("pending_review", "Заявка принята в работу."),
    "complete": ("in_progress", "Работа завершена. Ожидаем подтверждения жителя."),
    "reject": ("in_progress", "Заявка отклонена. Причина передана жителю."),
    "resume": ("rejected_by_customer", "Работа по заявке возобновлена."),
}


def _executor_action(ticket):
    request.max_content_length = 1 << 20
    action = request.form.get("action", "")
    if action not in EXECUTOR_ACTIONS:
        return _render_executor_ticket(ticket, action_error="Неизвестное действие с заявкой", status=400)

    required_status, notice = EXECUTOR_ACTIONS[action]
    allowed_statuses = (
        "pending_review", "in_progress") if action == "reject" else (required_status,)
    if ticket["status"] not in allowed_statuses:
        abort(409)

    ticket_id = ticket["id"]
    if action == "reject":
        comment = request.form.get("comment", "").strip()
        if not comment:
            return _render_executor_ticket(ticket, reject_error="Укажите причину отклонения", status=400)
        response = api_client.reject_ticket(g.access_token, ticket_id, comment)
    elif action == "accept":
        response = api_client.accept_ticket(g.access_token, ticket_id)
    elif action == "complete":
        response = api_client.complete_ticket(g.access_token, ticket_id)
    else:
        response = api_client.resume_ticket(g.access_token, ticket_id)

    check_api_access(response)
    if response is None:
        abort(502)
    if response.status_code == 409:
        abort(409)
    if response.status_code == 400:
        if action == "reject":
            return _render_executor_ticket(
                ticket, reject_comment=comment, reject_error="Проверьте причину отклонения", status=400
            )
        return _render_executor_ticket(ticket, action_error="Сервер отклонил действие с заявкой", status=400)
    if response.status_code != 204:
        abort(502)

    flash(notice, f"executor-ticket-{ticket_id}")
    return redirect(url_for(
        "executor_ticket_detail", ticket_id=ticket_id, section="assigned",
        filter="all" if action == "accept" else _executor_filter(),
    ), code=303)


@app.route("/executor/tickets/<int:ticket_id>", methods=["GET", "POST"])
def executor_ticket_detail(ticket_id):
    ticket = _executor_ticket(ticket_id)
    if request.method == "POST":
        return _executor_action(ticket)
    return _render_executor_ticket(ticket)


def _render_executor_ticket(ticket, *, action_error="", reject_error="", reject_comment="", status=200):
    ticket_id = ticket["id"]
    assigned = ticket["assignee_id"] == g.user["user_id"]
    section = "assigned" if assigned else "available"
    selected_filter = _executor_filter()
    history = _ticket_history(ticket_id) if assigned else []
    position = ticket["position_name"]
    return render_template(
        "executor_ticket_detail.html",
        ticket=ticket,
        executor=g.user,
        executor_section=section,
        back_label="Принятые заявки" if assigned else "Доступные заявки",
        back_url=(url_for("assigned_tickets", filter=selected_filter) if assigned
                  else url_for("available_tickets")),
        detail_url=url_for("executor_ticket_detail", ticket_id=ticket_id,
                           section=section, filter=selected_filter),
        position_label=POSITION_LABELS.get(position, position),
        status_label=TICKET_STATUS_LABELS.get(
            ticket["status"], "Неизвестный статус"),
        history=history,
        history_labels=TICKET_HISTORY_LABELS,
        history_actor_names={
            g.user["user_id"]: ticket["assignee_name"]} if assigned else {},
        rejection_reason=_rejection_reason(
            history) if ticket["status"] == "rejected_by_executor" else "",
        rework_comment=next(
            (event["comment"] for event in reversed(history)
             if event["to_status"] == "rejected_by_customer" and event["comment"]), "",
        ),
        edit_url=None,
        action_notice=" ".join(get_flashed_messages(
            category_filter=[f"executor-ticket-{ticket_id}"])),
        action_error=action_error,
        reject_error=reject_error,
        reject_comment=reject_comment,
    ), status


def _check_ticket_fields(ticket):
    for key in ("position_name", "description", "room_letter", "location_description"):
        if not isinstance(ticket.get(key), str):
            abort(502)


def _ticket_details(ticket_id):
    if not 0 < ticket_id <= 2**63 - 1:
        abort(404)
    ticket = _ticket_data(api_client.get_ticket(g.access_token, ticket_id))
    _prepare_ticket(ticket)
    _check_ticket_fields(ticket)
    if not _positive_id(ticket.get("author_id")) or "assignee_id" not in ticket:
        abort(502)
    if ticket["assignee_id"] is not None and not _positive_id(ticket["assignee_id"]):
        abort(502)
    if ticket["id"] != ticket_id:
        abort(404)
    return ticket


def _resident_ticket(ticket_id):
    ticket = _ticket_details(ticket_id)
    if ticket["author_id"] != g.user["user_id"]:
        abort(404)
    return ticket


def _ticket_history(ticket_id):
    history = _ticket_data(
        api_client.get_ticket_history(g.access_token, ticket_id))
    if not isinstance(history, list):
        abort(502)
    for event in history:
        if not isinstance(event, dict) or not all(
            isinstance(event.get(key), str) for key in ("from_status", "to_status", "comment")
        ):
            abort(502)
        if event.get("changed_by") is not None and not _positive_id(event["changed_by"]):
            abort(502)
        event["changed_at"] = _local_time(event.get("changed_at"))
    return history


def _rejection_reason(history):
    return next(
        (event["comment"] for event in reversed(history)
         if event["to_status"] == "rejected_by_executor" and event["comment"]),
        "Причина отклонения недоступна.",
    )


def _form_values(ticket, dormitories, positions):
    if request.method == "POST":
        return {name: request.form.get(name, "").strip() for name in TICKET_FORM_FIELDS}
    if ticket is None:
        return dict.fromkeys(TICKET_FORM_FIELDS, "")
    values = {name: str(ticket.get(name) or "") for name in TICKET_FORM_FIELDS}
    values["dormitory_id"] = next(
        (str(d["id"]) for d in dormitories if d["number"]
         == ticket["dormitory_number"]), ""
    )
    values["position_id"] = next(
        (str(p["id"])
         for p in positions if p["name"] == ticket["position_name"]), ""
    )
    return values


def _submission_error(response, *, calculates_priority=False):
    if response is None:
        return "Ответ не получен. Перед повторной отправкой проверьте «Мои заявки».", 502
    if response.status_code == 400:
        return "Сервер отклонил данные. Проверьте поля заявки.", 400
    if response.status_code == 409:
        return "Статус заявки изменился. Откройте ее заново.", 409
    if calculates_priority and response.status_code == 503:
        return "Не удалось определить приоритет заявки. Попробуйте позже.", 503
    return "Не удалось подтвердить отправку. Проверьте «Мои заявки».", 502


def _ticket_form(ticket=None, rejection_reason=""):
    editing = ticket is not None
    editing_pending = editing and ticket["status"] == "pending_review"
    ticket_id = ticket["id"] if editing else None
    if editing:
        navigation = {"ticket_id": ticket_id, "filter": _selected_filter()}
        cancel_url = url_for("ticket_detail", **navigation)
        form_action = url_for("edit_ticket", **navigation)
    else:
        cancel_url = url_for("my_tickets")
        form_action = url_for("new_ticket")

    dormitories = catalog_options(api_client.get_dormitories(), "number")
    positions = catalog_options(api_client.get_positions(), "name")
    values = _form_values(ticket, dormitories, positions)
    errors = {}
    form_error = ""
    status = 200
    if not dormitories or not positions:
        form_error = "Не удалось загрузить список общежитий или специальностей. Заявка не отправлена."
        status = 502
    elif request.method == "POST" and "reload_options" not in request.form:
        errors = validate_ticket_form(values, dormitories, positions)
        if errors:
            status = 400
        else:
            payload = ticket_payload(values)
            if editing_pending:
                response = api_client.edit_ticket(
                    g.access_token, ticket_id, payload)
            elif editing:
                response = api_client.resubmit_ticket(
                    g.access_token, ticket_id, payload)
            else:
                submission_key = request.form.get("idempotency_key", "")
                if not submission_key:
                    submission_key = secrets.token_urlsafe(24)
                response = api_client.create_ticket(
                    g.access_token, payload, submission_key)
            check_api_access(response)
            if response is not None and response.status_code == (204 if editing else 201):
                if editing:
                    notice = "Изменения сохранены." if editing_pending else "Заявка отправлена повторно и ожидает принятия."
                    flash(notice, f"ticket_action_{ticket_id}")
                    return redirect(cancel_url, code=303)
                created = _read_json(response)
                number = created.get("id") if isinstance(
                    created, dict) else None
                label = f"Заявка №{number}" if _positive_id(
                    number) else "Заявка"
                flash(f"{label} создана и ожидает принятия.", "ticket_created")
                return redirect(url_for("my_tickets"), code=303)
            form_error, status = _submission_error(
                response, calculates_priority=True)

    submission_key = request.form.get(
        "idempotency_key", "") if request.method == "POST" else ""
    if not submission_key and not editing:
        submission_key = secrets.token_urlsafe(24)

    return render_template(
        "new_ticket.html",
        form_title=f"Редактирование заявки №{ticket_id}" if editing else "Создание заявки",
        form_action=form_action,
        idempotency_key=submission_key,
        submit_label=(
            "Сохранить изменения" if editing_pending else "Отправить повторно") if editing else "Отправить заявку",
        cancel_url=cancel_url,
        rejection_reason=rejection_reason,
        edit_url=None,
        values=values,
        errors=errors,
        form_error=form_error,
        dormitories=dormitories,
        positions=positions,
    ), status


@app.route("/tickets/new", methods=["GET", "POST"])
def new_ticket():
    return _ticket_form()


@app.route("/tickets/<int:ticket_id>/edit", methods=["GET", "POST"])
def edit_ticket(ticket_id):
    ticket = _resident_ticket(ticket_id)
    if ticket["status"] not in ("pending_review", "rejected_by_executor"):
        return _render_ticket_detail(
            ticket, action_error="Изменить можно только ожидающую принятия или отклоненную заявку.",
            response_status=409,
        )
    return _ticket_form(ticket, _rejection_reason(_ticket_history(ticket_id)) if ticket["status"] == "rejected_by_executor" else "")


@app.route("/tickets/<int:ticket_id>", methods=["GET", "POST"])
def ticket_detail(ticket_id):
    ticket = _resident_ticket(ticket_id)
    if request.method != "POST":
        return _render_ticket_detail(ticket)

    action = request.form.get("action", "")
    comment = request.form.get("comment", "").strip()
    if action == "cancel":
        if ticket["status"] != "pending_review":
            return _render_ticket_detail(ticket, action_error="Отменить можно только ожидающую принятия заявку.", response_status=409)
        response = api_client.cancel_ticket(g.access_token, ticket_id)
        check_api_access(response)
        if response is not None and response.status_code == 204:
            flash("Заявка отменена.", f"ticket_action_{ticket_id}")
            return redirect(url_for("ticket_detail", ticket_id=ticket_id, filter=_selected_filter()), code=303)
        message, status = _submission_error(response)
        if status == 409:
            ticket = _resident_ticket(ticket_id)
        return _render_ticket_detail(ticket, action_error=message, response_status=status)

    if action not in ("confirm", "return"):
        return _render_ticket_detail(ticket, action_error="Неизвестное действие", response_status=400)
    if ticket["status"] != "awaiting_confirmation":
        return _render_ticket_detail(
            ticket, action_error="Заявка сейчас не ожидает подтверждения.", response_status=409
        )
    if action == "return" and not comment:
        return _render_ticket_detail(ticket, return_error="Напишите, что нужно исправить", response_status=400)

    if action == "confirm":
        response = api_client.confirm_ticket(g.access_token, ticket_id)
        notice = "Выполнение подтверждено."
    else:
        response = api_client.return_ticket(g.access_token, ticket_id, comment)
        notice = "Заявка возвращена на доработку."
    check_api_access(response)
    if response is not None and response.status_code == 204:
        flash(notice, f"ticket_action_{ticket_id}")
        return redirect(url_for("ticket_detail", ticket_id=ticket_id, filter=_selected_filter()), code=303)

    message, status = _submission_error(response)
    if status == 409:
        ticket = _resident_ticket(ticket_id)
    return _render_ticket_detail(
        ticket, action_error=message, return_comment=comment, response_status=status,
    )


def _render_ticket_detail(ticket, action_error="", return_error="", return_comment="", response_status=200):
    history = _ticket_history(ticket["id"])
    selected_filter = _selected_filter()
    navigation = {"ticket_id": ticket["id"], "filter": selected_filter}
    can_edit = ticket["status"] in ("pending_review", "rejected_by_executor")
    can_cancel = ticket["status"] == "pending_review"
    actor_names = {}
    if ticket.get("assignee_id") and ticket.get("assignee_name"):
        actor_names[ticket["assignee_id"]] = ticket["assignee_name"]

    return render_template(
        "ticket_detail.html",
        ticket=ticket,
        position_label=POSITION_LABELS.get(
            ticket["position_name"], ticket["position_name"]),
        status_label=TICKET_STATUS_LABELS.get(
            ticket["status"], "Неизвестный статус"),
        history=history,
        history_labels=TICKET_HISTORY_LABELS,
        history_actor_names=actor_names,
        back_url=url_for("my_tickets", filter=selected_filter),
        detail_url=url_for("ticket_detail", **navigation),
        edit_url=url_for("edit_ticket", **navigation) if can_edit else None,
        can_cancel=can_cancel,
        rejection_reason=_rejection_reason(
            history) if ticket["status"] == "rejected_by_executor" else "",
        action_notice=" ".join(get_flashed_messages(
            category_filter=[f"ticket_action_{ticket['id']}"])),
        action_error=action_error,
        return_error=return_error,
        return_comment=return_comment,
    ), response_status
