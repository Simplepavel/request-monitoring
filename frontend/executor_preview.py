"""Временное состояние кабинета исполнителя до подключения Go API."""

from copy import deepcopy
from secrets import token_urlsafe

from flask import current_app, session

from demo_data import (
    DEMO_ASSIGNED_TICKETS,
    DEMO_AVAILABLE_TICKETS,
    DEMO_DORMITORIES,
    DEMO_EXECUTOR,
    DEMO_EXECUTOR_ASSIGNMENTS,
    DEMO_EXECUTOR_HISTORY,
    DEMO_POSITIONS,
    DEMO_REGISTERED_USERS,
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
    current_app.extensions.setdefault("executor_previews", {})[_preview_id()] = deepcopy(records)


def _preview_id():
    preview_id = session.get("executor_preview_id")
    if not preview_id:
        preview_id = token_urlsafe(24)
        session["executor_preview_id"] = preview_id
    return preview_id


def load_executor_profiles():
    previews = current_app.extensions.setdefault("executor_profile_previews", {})
    saved = previews.get(session.get("executor_preview_id"))
    if saved is not None:
        return deepcopy(saved)
    profiles = []
    for assignment in DEMO_EXECUTOR_ASSIGNMENTS:
        user = next(user for user in DEMO_REGISTERED_USERS if user["user_id"] == assignment["user_id"])
        dormitory = next(item for item in DEMO_DORMITORIES if item["id"] == assignment["dormitory_id"])
        position = next(item for item in DEMO_POSITIONS if item["id"] == assignment["position_id"])
        profiles.append({
            **{name: user[name] for name in ("user_id", "last_name", "first_name", "middle_name", "phone", "email", "account_active")},
            **assignment,
            "dormitory_number": dormitory["number"],
            "position_name": position["name"],
        })
    return profiles


def save_executor_profiles(profiles):
    current_app.extensions.setdefault("executor_profile_previews", {})[_preview_id()] = deepcopy(profiles)


def current_executor_profile():
    return next((profile for profile in load_executor_profiles()
                 if profile["user_id"] == DEMO_EXECUTOR["user_id"]), None)


def can_executor_act(ticket, action):
    profile = current_executor_profile()
    if not profile or not profile["is_active"] or not profile["account_active"]:
        return False
    transition = EXECUTOR_TRANSITIONS.get(action)
    if not transition or ticket["status"] != transition[0]:
        return False
    if (ticket["dormitory_number"] != profile["dormitory_number"]
            or ticket["position_name"] != profile["position_name"]):
        return False
    if action == "accept":
        return ticket["assignee_id"] is None
    return ticket["assignee_id"] == DEMO_EXECUTOR["user_id"]
