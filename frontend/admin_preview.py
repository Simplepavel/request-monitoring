"""Временные назначения администраторов и общий поиск пользователей."""

from copy import deepcopy
from secrets import token_urlsafe

from flask import current_app, session

from demo_data import DEMO_ADMIN_ASSIGNMENTS, DEMO_CURRENT_USER, DEMO_DORMITORIES, DEMO_REGISTERED_USERS
from executor_preview import load_executor_profiles


def positive_id(value):
    try:
        number = int(value)
    except (ValueError, TypeError):
        return None
    return number if 0 < number <= 9223372036854775807 else None


def load_admin_assignments():
    previews = current_app.extensions.setdefault("admin_assignment_previews", {})
    return deepcopy(previews.get(session.get("executor_preview_id"), DEMO_ADMIN_ASSIGNMENTS))


def save_admin_assignments(assignments):
    preview_id = session.get("executor_preview_id")
    if not preview_id:
        preview_id = token_urlsafe(24)
        session["executor_preview_id"] = preview_id
    current_app.extensions.setdefault("admin_assignment_previews", {})[preview_id] = deepcopy(assignments)


def current_admin_profile():
    assignment = next((item for item in load_admin_assignments()
                       if item["user_id"] == DEMO_CURRENT_USER["user_id"] and item["is_active"]), None)
    if assignment is None:
        return None
    dormitory = next(item for item in DEMO_DORMITORIES if item["id"] == assignment["dormitory_id"])
    return {**assignment, "dormitory_number": dormitory["number"]}


def search_registered_users(query):
    executor_profiles = {item["user_id"]: item for item in load_executor_profiles()}
    admin_profiles = {item["user_id"]: item for item in load_admin_assignments()}
    matches = []
    for source in DEMO_REGISTERED_USERS:
        if not source["account_active"]:
            continue
        full_name = " ".join(source[name] for name in ("last_name", "first_name", "middle_name") if source[name])
        if query.casefold() not in full_name.casefold() and query.casefold() not in source["email"].casefold():
            continue
        roles = set(source["roles"]) - {"executor", "admin"}
        for role, profiles in (("executor", executor_profiles), ("admin", admin_profiles)):
            if source["user_id"] in profiles and profiles[source["user_id"]]["is_active"]:
                roles.add(role)
        matches.append({
            **{name: source[name] for name in ("user_id", "last_name", "first_name", "middle_name", "email")},
            "roles": sorted(roles),
        })
    matches.sort(key=lambda item: (item["last_name"], item["first_name"], item["user_id"]))
    return matches[:20]
