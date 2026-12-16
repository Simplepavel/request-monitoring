import os
import secrets
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import Flask, abort, flash, g, get_flashed_messages, redirect, render_template, request, url_for

import api_client
from admin_executors import admin_executors
from admin_preview import current_admin_profile
from api_client import login_user, read_access_token, register_user
from auth_session import check_api_access, check_session, clear_session, start_session
from demo_data import (
    DEMO_ADMIN_TICKETS,
    DEMO_CURRENT_USER,
    DEMO_EXECUTOR,
    DEMO_POSITIONS,
)
from executor_preview import (
    EXECUTOR_TRANSITIONS,
    can_executor_act,
    current_executor_profile,
    load_executor_preview,
    save_executor_preview,
)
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


POSITION_LABELS = {
    "plumber": "Сантехник",
    "electrician": "Электрик",
    "locksmith": "Слесарь",
}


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


def _positive_id(value):
    return type(value) is int and value > 0


def _ticket_data(response):
    check_api_access(response)
    if response is None or response.status_code != 200:
        abort(502)
    return _read_json(response)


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
    )


@app.get("/executor/tickets/available")
def available_tickets():
    preview_state = "empty" if request.args.get("state") == "empty" else None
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


def _resident_ticket(ticket_id):
    if not 0 < ticket_id <= 2**63 - 1:
        abort(404)
    ticket = _ticket_data(api_client.get_ticket(g.access_token, ticket_id))
    _prepare_ticket(ticket)
    if not _positive_id(ticket.get("author_id")):
        abort(502)
    if ticket.get("assignee_id") is not None and not _positive_id(ticket["assignee_id"]):
        abort(502)
    if ticket["id"] != ticket_id or ticket["author_id"] != g.user["user_id"]:
        abort(404)
    for key in ("position_name", "description", "room_letter", "location_description"):
        if not isinstance(ticket.get(key), str):
            abort(502)
    return ticket


def _ticket_history(ticket_id):
    history = _ticket_data(api_client.get_ticket_history(g.access_token, ticket_id))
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


def _options(response, key):
    if response is None or response.status_code != 200:
        return []
    items = _read_json(response)
    if not isinstance(items, list):
        return []
    for item in items:
        if not isinstance(item, dict) or not _positive_id(item.get("id")):
            return []
        if key == "number" and not _positive_id(item.get("number")):
            return []
        if key == "name":
            name = item.get("name")
            if not isinstance(name, str) or not name.strip():
                return []
            item["label"] = POSITION_LABELS.get(name, name)
    return items


def _form_values(ticket, dormitories, positions):
    if request.method == "POST":
        return {name: request.form.get(name, "").strip() for name in TICKET_FORM_FIELDS}
    if ticket is None:
        return dict.fromkeys(TICKET_FORM_FIELDS, "")
    values = {name: str(ticket.get(name) or "") for name in TICKET_FORM_FIELDS}
    values["dormitory_id"] = next(
        (str(d["id"]) for d in dormitories if d["number"] == ticket["dormitory_number"]), ""
    )
    values["position_id"] = next(
        (str(p["id"]) for p in positions if p["name"] == ticket["position_name"]), ""
    )
    return values


def _submission_error(response, *, calculates_priority=False):
    if response is None:
        return "Ответ не получен. Перед повторной отправкой проверьте «Мои заявки».", 502
    if response.status_code == 400:
        return "Сервер отклонил данные. Проверьте поля заявки.", 400
    if response.status_code == 409:
        return "Статус заявки изменился. Откройте её заново.", 409
    if calculates_priority and response.status_code == 503:
        return "Не удалось определить приоритет заявки. Попробуйте позже.", 503
    return "Не удалось подтвердить отправку. Проверьте «Мои заявки».", 502


def _ticket_form(ticket=None, rejection_reason=""):
    editing = ticket is not None
    ticket_id = ticket["id"] if editing else None
    if editing:
        navigation = {"ticket_id": ticket_id, "filter": _selected_filter()}
        cancel_url = url_for("ticket_detail", **navigation)
        form_action = url_for("edit_ticket", **navigation)
    else:
        cancel_url = url_for("my_tickets")
        form_action = url_for("new_ticket")

    dormitories = _options(api_client.get_dormitories(), "number")
    positions = _options(api_client.get_positions(), "name")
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
            if editing:
                response = api_client.resubmit_ticket(g.access_token, ticket_id, payload)
            else:
                response = api_client.create_ticket(g.access_token, payload)
            check_api_access(response)
            if response is not None and response.status_code == (204 if editing else 201):
                if editing:
                    flash("Заявка отправлена повторно и ожидает принятия.", f"ticket_action_{ticket_id}")
                    return redirect(cancel_url, code=303)
                created = _read_json(response)
                number = created.get("id") if isinstance(created, dict) else None
                label = f"Заявка №{number}" if _positive_id(number) else "Заявка"
                flash(f"{label} создана и ожидает принятия.", "ticket_created")
                return redirect(url_for("my_tickets"), code=303)
            form_error, status = _submission_error(response, calculates_priority=True)

    return render_template(
        "new_ticket.html",
        form_title=f"Редактирование заявки №{ticket_id}" if editing else "Создание заявки",
        form_action=form_action,
        submit_label="Отправить повторно" if editing else "Отправить заявку",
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
    if ticket["status"] != "rejected_by_executor":
        return _render_ticket_detail(
            ticket, action_error="Повторно отправить можно только отклонённую заявку.",
            response_status=409,
        )
    return _ticket_form(ticket, _rejection_reason(_ticket_history(ticket_id)))


@app.route("/tickets/<int:ticket_id>", methods=["GET", "POST"])
def ticket_detail(ticket_id):
    ticket = _resident_ticket(ticket_id)
    if request.method != "POST":
        return _render_ticket_detail(ticket)

    action = request.form.get("action", "")
    comment = request.form.get("comment", "").strip()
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
    rejected = ticket["status"] == "rejected_by_executor"
    actor_names = {}
    if ticket.get("assignee_id") and ticket.get("assignee_name"):
        actor_names[ticket["assignee_id"]] = ticket["assignee_name"]

    return render_template(
        "ticket_detail.html",
        ticket=ticket,
        position_label=POSITION_LABELS.get(ticket["position_name"], ticket["position_name"]),
        status_label=TICKET_STATUS_LABELS.get(ticket["status"], "Неизвестный статус"),
        history=history,
        history_labels=TICKET_HISTORY_LABELS,
        history_actor_names=actor_names,
        back_url=url_for("my_tickets", filter=selected_filter),
        detail_url=url_for("ticket_detail", **navigation),
        edit_url=url_for("edit_ticket", **navigation) if rejected else None,
        rejection_reason=_rejection_reason(history) if rejected else "",
        action_notice=" ".join(get_flashed_messages(category_filter=[f"ticket_action_{ticket['id']}"])),
        action_error=action_error,
        return_error=return_error,
        return_comment=return_comment,
    ), response_status
