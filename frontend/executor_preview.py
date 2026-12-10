"""Временное состояние кабинета исполнителя до подключения Go API."""

from copy import deepcopy
from secrets import token_urlsafe

from flask import current_app, session

from demo_data import (
    DEMO_ASSIGNED_TICKETS,
    DEMO_AVAILABLE_TICKETS,
    DEMO_EXECUTOR,
    DEMO_EXECUTOR_HISTORY,
    DEMO_TICKET_HISTORY,
)

EXECUTOR_TRANSITIONS = {
    "accept": ("pending_review", "in_progress"),
    "complete": ("in_progress", "awaiting_confirmation"),
    "reject": ("in_progress", "rejected_by_executor"),
    "resume": ("rejected_by_customer", "in_progress"),
}


def load_executor_preview():
    # В cookie хранится только случайный ключ. Тексты и история остаются в памяти.
    previews = current_app.extensions.setdefault("executor_previews", {})
    saved = previews.get(session.get("executor_preview_id"))
    if saved is not None:
        return deepcopy(saved)

    records = {}
    for source in DEMO_AVAILABLE_TICKETS:
        ticket = {
            **source, "status": "pending_review", "assignee_id": None,
            "assignee_name": "", "finished_at": None,
        }
        records[ticket["id"]] = {
            "ticket": ticket,
            "history": [{
                "from_status": "", "to_status": "pending_review", "changed_by": 1,
                "comment": "", "changed_at": ticket["created_at"],
            }],
        }

    for source in DEMO_ASSIGNED_TICKETS:
        history = deepcopy(DEMO_EXECUTOR_HISTORY.get(source["id"], DEMO_TICKET_HISTORY.get(source["id"], [])))
        ticket = {
            **source, "assignee_id": DEMO_EXECUTOR["user_id"],
            "assignee_name": DEMO_EXECUTOR["name"],
            "finished_at": next(
                (event["changed_at"] for event in reversed(history)
                 if event["to_status"] == "awaiting_confirmation"), None,
            ) if source["status"] == "awaiting_confirmation" else None,
        }
        records[ticket["id"]] = {"ticket": ticket, "history": history}
    return records


def save_executor_preview(records):
    preview_id = session.get("executor_preview_id")
    if not preview_id:
        preview_id = token_urlsafe(24)
        session["executor_preview_id"] = preview_id
    current_app.extensions.setdefault("executor_previews", {})[preview_id] = deepcopy(records)


def can_executor_act(ticket, action):
    transition = EXECUTOR_TRANSITIONS.get(action)
    if not transition or ticket["status"] != transition[0]:
        return False
    if (ticket["dormitory_number"] != DEMO_EXECUTOR["dormitory_number"]
            or ticket["position_name"] != DEMO_EXECUTOR["position_name"]):
        return False
    if action == "accept":
        return ticket["assignee_id"] is None
    return ticket["assignee_id"] == DEMO_EXECUTOR["user_id"]
