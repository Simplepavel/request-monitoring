from datetime import datetime

from flask import Flask, render_template, request

from demo_data import DEMO_TICKETS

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


@app.template_filter("ticket_date")
def ticket_date(value):
    return datetime.fromisoformat(value).strftime("%d.%m.%Y")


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
