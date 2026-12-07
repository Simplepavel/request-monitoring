from datetime import datetime

from flask import Flask, abort, render_template, request, url_for

from demo_data import (
    DEMO_DORMITORIES,
    DEMO_POSITIONS,
    DEMO_TICKET_ASSIGNEES,
    DEMO_TICKET_FORM,
    DEMO_TICKET_HISTORY,
    DEMO_TICKETS,
)
from form_validation import TICKET_FORM_FIELDS, validate_ticket_form

app = Flask(__name__)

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

TICKET_HISTORY_LABELS = {
    "pending_review": "Заявка ожидает принятия.",
    "in_progress": "Заявка принята в работу.",
    "awaiting_confirmation": "Работа выполнена, ожидается подтверждение жителя.",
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


@app.get("/")
def login():
    preview_state = request.args.get("state")
    return render_template(
        "login.html",
        login_error=preview_state == "error",
        registration_success=preview_state == "success",
    )


@app.get("/register")
def register():
    return render_template(
        "register.html",
        email_exists=request.args.get("state") == "email-exists",
    )


@app.get("/health")
def health():
    return {"status": "ok", "service": "request-monitoring-frontend"}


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
        values=values,
        errors=errors,
        form_checked=form_checked,
        dormitories=DEMO_DORMITORIES,
        positions=DEMO_POSITIONS,
    ), 400 if errors else 200


@app.get("/tickets/<int:ticket_id>")
def ticket_detail(ticket_id):
    source = next(
        (ticket for ticket in DEMO_TICKETS if ticket["id"] == ticket_id),
        None,
    )
    if source is None:
        abort(404)

    ticket = {**source, **DEMO_TICKET_ASSIGNEES[ticket_id]}
    position_label = next(
        (position["label"] for position in DEMO_POSITIONS if position["name"] == ticket["position_name"]),
        "Не указана",
    )
    selected_filter = request.args.get("filter", "all")
    if selected_filter not in TICKET_FILTERS:
        selected_filter = "all"

    return render_template(
        "ticket_detail.html",
        ticket=ticket,
        position_label=position_label,
        status_label=TICKET_STATUS_LABELS.get(ticket["status"], "Неизвестный статус"),
        history=DEMO_TICKET_HISTORY.get(ticket_id, []),
        history_labels=TICKET_HISTORY_LABELS,
        back_url=url_for("my_tickets", filter=selected_filter),
    )
