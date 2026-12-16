import os
import secrets
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import Flask, abort, flash, g, get_flashed_messages, redirect, render_template, request, url_for

from admin_executors import admin_executors
from admin_preview import current_admin_profile
from api_client import login_user, read_access_token, register_user
from auth_session import check_session, clear_session, start_session
from demo_data import (
    DEMO_ADMIN_TICKETS,
    DEMO_AWAITING_CONFIRMATION_EVENTS,
    DEMO_CURRENT_USER,
    DEMO_DORMITORIES,
    DEMO_EXECUTOR,
    DEMO_POSITIONS,
    DEMO_REJECTED_BY_EXECUTOR_EVENTS,
    DEMO_TICKET_ASSIGNEES,
    DEMO_TICKET_FORM,
    DEMO_TICKET_HISTORY,
    DEMO_TICKETS,
)
from executor_preview import (
    EXECUTOR_TRANSITIONS,
    can_executor_act,
    current_executor_profile,
    load_executor_preview,
    save_executor_preview,
)
from error_pages import error_pages
from form_validation import TICKET_FORM_FIELDS, validate_ticket_form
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
}

TICKET_FILTERS = {
    "all": "Все",
    "active": "Активные",
    "completed": "Завершенные",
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
}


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
    registration_success = "success" in get_flashed_messages(category_filter=["registration"])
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


@app.route("/register", methods=["GET","POST"])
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


def _admin_filter_values():
    selected_status = request.args.get("status", "all")
    if selected_status not in TICKET_STATUS_LABELS:
        selected_status = "all"
    selected_position = request.args.get("position", "all")
    if selected_position not in {position["name"] for position in DEMO_POSITIONS}:
        selected_position = "all"
    return selected_status, selected_position


def _admin_demo_tickets():
    admin = current_admin_profile()
    # Отражаем действия из кабинета исполнителя в этой же демонстрационной сессии.
    tickets = [ticket.copy() for ticket in DEMO_ADMIN_TICKETS]
    fields = (
        "id", "dormitory_number", "block_number", "room_letter", "location_description",
        "position_name", "title", "description", "status", "created_at",
    )
    for record in load_executor_preview().values():
        source = record["ticket"]
        own_ticket = source["id"] == 12
        tickets.append({
            **{name: source[name] for name in fields},
            "author_name": (
                f"{DEMO_CURRENT_USER['last_name']} {DEMO_CURRENT_USER['first_name']}"
                if own_ticket else "Новикова Мария"
            ),
            "author_email": DEMO_CURRENT_USER["email"] if own_ticket else "maria.novikova@example.com",
            "assignee_name": source["assignee_name"],
            "assignee_email": DEMO_CURRENT_USER["email"] if source["assignee_id"] else "",
        })
    tickets = [ticket for ticket in tickets if admin and ticket["dormitory_number"] == admin["dormitory_number"]]
    tickets.sort(key=lambda ticket: (datetime.fromisoformat(ticket["created_at"]), ticket["id"]), reverse=True)
    return tickets


@app.get("/admin/tickets")
def admin_tickets():
    admin = current_admin_profile()
    if admin is None:
        abort(403)
    selected_status, selected_position = _admin_filter_values()
    preview_state = "empty" if request.args.get("state") == "empty" else None
    tickets = [] if preview_state else _admin_demo_tickets()
    has_tickets = bool(tickets)
    if selected_status != "all":
        tickets = [ticket for ticket in tickets if ticket["status"] == selected_status]
    if selected_position != "all":
        tickets = [ticket for ticket in tickets if ticket["position_name"] == selected_position]
    return render_template(
        "admin_tickets.html",
        tickets=tickets,
        has_tickets=has_tickets,
        dormitory_number=admin["dormitory_number"],
        selected_status=selected_status,
        selected_position=selected_position,
        preview_state=preview_state,
        status_labels=TICKET_STATUS_LABELS,
        positions=DEMO_POSITIONS,
        position_labels={position["name"]: position["label"] for position in DEMO_POSITIONS},
    )


@app.get("/admin/tickets/<int:ticket_id>")
def admin_ticket_detail(ticket_id):
    ticket = next((ticket for ticket in _admin_demo_tickets() if ticket["id"] == ticket_id), None)
    if ticket is None:
        abort(404)
    selected_status, selected_position = _admin_filter_values()
    preview_state = "empty" if request.args.get("state") == "empty" else None
    return render_template(
        "admin_ticket_detail.html",
        ticket=ticket,
        back_url=url_for("admin_tickets", status=selected_status, position=selected_position, state=preview_state),
        position_label=next(
            (position["label"] for position in DEMO_POSITIONS if position["name"] == ticket["position_name"]),
            "Не указана",
        ),
        status_label=TICKET_STATUS_LABELS.get(ticket["status"], "Неизвестный статус"),
        action_notice="",
        action_error="",
    )


@app.get("/tickets/my")
def my_tickets():
    selected_filter = request.args.get("filter", "all")
    if selected_filter not in TICKET_FILTERS:
        selected_filter = "all"

    preview_state = "empty" if request.args.get("state") == "empty" else None
    tickets = [] if preview_state else DEMO_TICKETS
    has_tickets = bool(tickets)

    # В текущей схеме только completed является конечным статусом.
    if selected_filter == "active":
        tickets = [ticket for ticket in tickets if ticket["status"] != "completed"]
    elif selected_filter == "completed":
        tickets = [ticket for ticket in tickets if ticket["status"] == "completed"]

    return render_template(
        "my_tickets.html",
        tickets=tickets,
        has_tickets=has_tickets,
        selected_filter=selected_filter,
        ticket_filters=TICKET_FILTERS,
        status_labels=TICKET_STATUS_LABELS,
        preview_state=preview_state,
    )


@app.get("/executor/tickets/available")
def available_tickets():
    preview_state = "empty" if request.args.get("state") == "empty" else None
    # В API очередь уже ограничена общежитием и специальностью исполнителя.
    tickets = [record["ticket"] for record in load_executor_preview().values()
               if can_executor_act(record["ticket"], "accept")]
    tickets.sort(key=lambda ticket: datetime.fromisoformat(ticket["created_at"]))
    return render_template("available_tickets.html", tickets=[] if preview_state else tickets)


@app.get("/executor/tickets/assigned")
def assigned_tickets():
    selected_filter = request.args.get("filter", "all")
    if selected_filter not in ASSIGNED_TICKET_FILTERS:
        selected_filter = "all"

    preview_state = "empty" if request.args.get("state") == "empty" else None
    # GET /tickets/assigned возвращает только текущие заявки этого исполнителя.
    tickets = [record["ticket"] for record in load_executor_preview().values()
               if record["ticket"]["assignee_id"] == DEMO_EXECUTOR["user_id"]
               and record["ticket"]["status"] in ASSIGNED_TICKET_FILTERS]
    tickets.sort(key=lambda ticket: datetime.fromisoformat(ticket["created_at"]))
    profile = current_executor_profile()
    if preview_state or not profile or not profile["is_active"] or not profile["account_active"]:
        tickets = []
    has_tickets = bool(tickets)
    if selected_filter != "all":
        tickets = [ticket for ticket in tickets if ticket["status"] == selected_filter]

    return render_template(
        "assigned_tickets.html",
        tickets=tickets,
        has_tickets=has_tickets,
        selected_filter=selected_filter,
        ticket_filters=ASSIGNED_TICKET_FILTERS,
        status_labels=TICKET_STATUS_LABELS,
        preview_state=preview_state,
    )


@app.route("/executor/tickets/<int:ticket_id>", methods=["GET", "POST"])
def executor_ticket_detail(ticket_id):
    records = load_executor_preview()
    record = records.get(ticket_id)
    if record is None:
        abort(404)
    ticket, history = record["ticket"], record["history"]
    if not (can_executor_act(ticket, "accept")
            or ticket["assignee_id"] == DEMO_EXECUTOR["user_id"]):
        abort(404)

    section = request.args.get("section")
    if section not in ("available", "assigned"):
        section = "available" if ticket["status"] == "pending_review" else "assigned"
    selected_filter = request.args.get("filter", "all")
    if selected_filter not in ASSIGNED_TICKET_FILTERS:
        selected_filter = "all"
    navigation = {"ticket_id": ticket_id, "section": section, "filter": selected_filter}
    action_error = ""
    reject_error = ""
    reject_comment = ""
    response_status = 200

    if request.method == "POST":
        request.max_content_length = 1 << 20
        action = request.form.get("action", "")
        reject_comment = request.form.get("comment", "").strip()
        if action not in EXECUTOR_TRANSITIONS:
            action_error, response_status = "Неизвестное действие с заявкой", 400
        elif action == "reject" and not reject_comment:
            if can_executor_act(ticket, "reject"):
                reject_error = "Укажите причину отклонения"
            else:
                action_error = "Укажите причину отклонения"
            response_status = 400
        elif not can_executor_act(ticket, action):
            action_error, response_status = "Это действие сейчас недоступно для заявки", 409
        else:
            changed_at = datetime.now(ZoneInfo("Europe/Moscow")).isoformat(timespec="seconds")
            target_status = EXECUTOR_TRANSITIONS[action][1]
            history.append({
                "from_status": ticket["status"], "to_status": target_status,
                "changed_by": DEMO_EXECUTOR["user_id"],
                "comment": reject_comment if action == "reject" else "",
                "changed_at": changed_at,
            })
            ticket["status"] = target_status
            ticket["finished_at"] = changed_at if action == "complete" else None
            if action == "accept":
                ticket.update(assignee_id=DEMO_EXECUTOR["user_id"], assignee_name=DEMO_EXECUTOR["name"])
                navigation.update(section="assigned", filter="all")
            save_executor_preview(records)
            notices = {
                "accept": "Заявка принята в работу.",
                "complete": "Работа завершена. Заявка ожидает подтверждения жителя.",
                "reject": "Заявка отклонена. Причина передана жителю.",
                "resume": "Работа по заявке возобновлена.",
            }
            flash(notices[action], f"executor-ticket-{ticket_id}")
            return redirect(url_for("executor_ticket_detail", **navigation), code=303)

    position_label = next(
        (position["label"] for position in DEMO_POSITIONS if position["name"] == ticket["position_name"]),
        "Не указана",
    )
    return render_template(
        "executor_ticket_detail.html",
        ticket=ticket,
        executor=DEMO_EXECUTOR,
        executor_section=section,
        back_label="Доступные заявки" if section == "available" else "Принятые заявки",
        back_url=(url_for("available_tickets") if section == "available"
                  else url_for("assigned_tickets", filter=selected_filter)),
        detail_url=url_for("executor_ticket_detail", **navigation),
        position_label=position_label,
        status_label=TICKET_STATUS_LABELS.get(ticket["status"], "Неизвестный статус"),
        history=history,
        history_labels=TICKET_HISTORY_LABELS,
        history_actor_names={DEMO_EXECUTOR["user_id"]: DEMO_EXECUTOR["name"]},
        rejection_reason=_rejection_reason(history) if ticket["status"] == "rejected_by_executor" else "",
        rework_comment=next(
            (event["comment"] for event in reversed(history)
             if event["to_status"] == "rejected_by_customer" and event["comment"]), "",
        ),
        edit_url=None,
        action_notice=" ".join(get_flashed_messages(category_filter=[f"executor-ticket-{ticket_id}"])),
        action_error=action_error,
        reject_error=reject_error,
        reject_comment=reject_comment,
    ), response_status


@app.route("/tickets/new", methods=["GET", "POST"])
def new_ticket():
    values = dict.fromkeys(TICKET_FORM_FIELDS, "")
    errors = {}
    form_checked = False

    if request.method == "POST":
        values = {name: request.form.get(name, "").strip() for name in TICKET_FORM_FIELDS}
        errors = validate_ticket_form(values, DEMO_DORMITORIES, DEMO_POSITIONS)
        # Пока проверяем только форму: заявки не сохраняются и не отправляются в API.
        form_checked = not errors
    elif request.args.get("state") == "filled":
        values.update(DEMO_TICKET_FORM)

    return render_template(
        "new_ticket.html",
        form_title="Создание заявки",
        form_action=url_for("new_ticket"),
        submit_label="Отправить заявку",
        cancel_url=url_for("my_tickets"),
        rejection_reason="",
        values=values,
        errors=errors,
        form_checked=form_checked,
        dormitories=DEMO_DORMITORIES,
        positions=DEMO_POSITIONS,
    ), 400 if errors else 200


def _get_demo_ticket(ticket_id):
    source = next(
        (ticket for ticket in DEMO_TICKETS if ticket["id"] == ticket_id),
        None,
    )
    if source is None:
        abort(404)

    ticket = {**source, **DEMO_TICKET_ASSIGNEES[ticket_id]}
    history = [event.copy() for event in DEMO_TICKET_HISTORY.get(ticket_id, [])]
    preview_state = None
    preview_events = {
        "awaiting-confirmation": DEMO_AWAITING_CONFIRMATION_EVENTS,
        "rejected-by-executor": DEMO_REJECTED_BY_EXECUTOR_EVENTS,
    }
    requested_state = request.args.get("state")
    event = preview_events.get(requested_state, {}).get(ticket_id)
    if event:
        preview_state = requested_state
        event = event.copy()
        history.append(event)
        ticket["status"] = event["to_status"]

    return ticket, history, preview_state


@app.route("/tickets/<int:ticket_id>", methods=["GET", "POST"])
def ticket_detail(ticket_id):
    ticket, history, preview_state = _get_demo_ticket(ticket_id)
    action_notice = ""
    action_error = ""
    return_error = ""
    return_comment = ""
    response_status = 200
    if request.method == "POST":
        action = request.form.get("action", "")
        return_comment = request.form.get("comment", "").strip()
        if action not in ("confirm", "return"):
            action_error = "Неизвестное действие с заявкой"
            response_status = 400
        elif ticket["status"] != "awaiting_confirmation":
            action_error = "Эта заявка сейчас не ожидает подтверждения"
            response_status = 409
        elif action == "return" and not return_comment:
            return_error = "Напишите, что нужно исправить"
            response_status = 400
        else:
            # Меняем только копию для просмотра результата. API и общие примеры не меняются.
            target_status = "completed" if action == "confirm" else "rejected_by_customer"
            history.append({
                "from_status": ticket["status"],
                "to_status": target_status,
                "changed_by": DEMO_CURRENT_USER["user_id"],
                "comment": return_comment if action == "return" else "",
                "changed_at": datetime.now(ZoneInfo("Europe/Moscow")).isoformat(timespec="seconds"),
            })
            ticket["status"] = target_status
            action_notice = (
                "Выполнение подтверждено."
                if action == "confirm"
                else "Заявка возвращена на доработку."
            )

    return _render_ticket_detail(
        ticket, history, preview_state,
        action_notice=action_notice,
        action_error=action_error,
        return_error=return_error,
        return_comment=return_comment,
        response_status=response_status,
    )


def _rejection_reason(history):
    return next(
        (event["comment"] for event in reversed(history)
         if event["to_status"] == "rejected_by_executor" and event["comment"]),
        "Причина отклонения недоступна.",
    )


def _render_ticket_detail(
    ticket, history, preview_state,
    action_notice="", action_error="", return_error="", return_comment="",
    response_status=200,
):
    position_label = next(
        (position["label"] for position in DEMO_POSITIONS if position["name"] == ticket["position_name"]),
        "Не указана",
    )
    selected_filter = request.args.get("filter", "all")
    if selected_filter not in TICKET_FILTERS:
        selected_filter = "all"

    navigation = {
        "ticket_id": ticket["id"],
        "filter": selected_filter,
        "state": preview_state,
    }
    return render_template(
        "ticket_detail.html",
        ticket=ticket,
        position_label=position_label,
        status_label=TICKET_STATUS_LABELS.get(ticket["status"], "Неизвестный статус"),
        history=history,
        history_labels=TICKET_HISTORY_LABELS,
        history_actor_names={
            person["assignee_id"]: person["assignee_name"]
            for person in DEMO_TICKET_ASSIGNEES.values() if person["assignee_id"]
        },
        back_url=url_for("my_tickets", filter=selected_filter),
        detail_url=url_for("ticket_detail", **navigation),
        edit_url=(
            url_for("edit_ticket", **navigation)
            if ticket["status"] == "rejected_by_executor" else None
        ),
        rejection_reason=(
            _rejection_reason(history) if ticket["status"] == "rejected_by_executor" else ""
        ),
        action_notice=action_notice,
        action_error=action_error,
        return_error=return_error,
        return_comment=return_comment,
    ), response_status


@app.route("/tickets/<int:ticket_id>/edit", methods=["GET", "POST"])
def edit_ticket(ticket_id):
    ticket, history, preview_state = _get_demo_ticket(ticket_id)
    if ticket["status"] != "rejected_by_executor":
        return _render_ticket_detail(
            ticket, history, preview_state,
            action_error="Редактировать и отправить повторно можно только заявку, отклоненную исполнителем.",
            response_status=409,
        )

    selected_filter = request.args.get("filter", "all")
    if selected_filter not in TICKET_FILTERS:
        selected_filter = "all"
    navigation = {"ticket_id": ticket_id, "filter": selected_filter, "state": preview_state}
    values = {name: str(ticket.get(name) or "") for name in TICKET_FORM_FIELDS}
    values["dormitory_id"] = next(
        (str(item["id"]) for item in DEMO_DORMITORIES
         if item["number"] == ticket["dormitory_number"]), "",
    )
    values["position_id"] = next(
        (str(item["id"]) for item in DEMO_POSITIONS
         if item["name"] == ticket["position_name"]), "",
    )
    errors = {}
    if request.method == "POST":
        values = {name: request.form.get(name, "").strip() for name in TICKET_FORM_FIELDS}
        errors = validate_ticket_form(values, DEMO_DORMITORIES, DEMO_POSITIONS)
        if not errors:
            dormitory = next(item for item in DEMO_DORMITORIES if str(item["id"]) == values["dormitory_id"])
            position = next(item for item in DEMO_POSITIONS if str(item["id"]) == values["position_id"])
            ticket.update({
                "title": values["title"],
                "dormitory_number": dormitory["number"],
                "block_number": int(values["block_number"]),
                "room_letter": values["room_letter"],
                "location_description": values["location_description"],
                "position_name": position["name"],
                "description": values["description"],
                "status": "pending_review",
                "assignee_id": None,
                "assignee_name": "",
                "finished_at": None,
            })
            history.append({
                "from_status": "rejected_by_executor",
                "to_status": "pending_review",
                "changed_by": DEMO_CURRENT_USER["user_id"],
                "comment": "",
                "changed_at": datetime.now(ZoneInfo("Europe/Moscow")).isoformat(timespec="seconds"),
            })
            return _render_ticket_detail(
                ticket, history, preview_state,
                action_notice="Заявка отправлена повторно и ожидает принятия.",
            )

    return render_template(
        "new_ticket.html",
        form_title=f"Редактирование заявки №{ticket_id}",
        form_action=url_for("edit_ticket", **navigation),
        submit_label="Отправить повторно",
        cancel_url=url_for("ticket_detail", **navigation),
        rejection_reason=_rejection_reason(history),
        edit_url=None,
        values=values,
        errors=errors,
        form_checked=False,
        dormitories=DEMO_DORMITORIES,
        positions=DEMO_POSITIONS,
    ), 400 if errors else 200
