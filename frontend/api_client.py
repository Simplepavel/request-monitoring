import os
import re
from urllib.parse import urlencode

import requests

API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8080").rstrip("/")


def _get(endpoint, token=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        return requests.get(
            f"{API_BASE_URL}{endpoint}", headers=headers, timeout=5, allow_redirects=False
        )
    except requests.exceptions.RequestException:
        return None

def _post(endpoint, payload, token=None, timeout=5, extra_headers=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    headers.update(extra_headers or {})
    try:
        return requests.post(
            f"{API_BASE_URL}{endpoint}", json=payload, headers=headers,
            timeout=timeout, allow_redirects=False,
        )
    except requests.exceptions.RequestException:
        return None

def get_health():
    return _get("/health")

def get_dormitories():
    return _get("/dormitories")

def get_positions():
    return _get("/positions")

def register_user(payload):
    return _post("/auth/register", payload)

def login_user(payload):
    return _post("/auth/login", payload)


def read_access_token(response):
    try:
        data = response.json()
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get("token_type") != "Bearer":
        return None
    token = data.get("access_token")
    if isinstance(token, str) and re.fullmatch(r"[\w-]+\.[\w-]+\.[\w-]+", token, re.ASCII):
        return token
    return None


def get_current_user(token):
    return _get("/auth/me", token)

def create_ticket(token, payload, idempotency_key):
    return _post("/tickets", payload, token, extra_headers={"Idempotency-Key": idempotency_key})

def edit_ticket(token, ticket_id, payload):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        return requests.put(
            f"{API_BASE_URL}/tickets/{ticket_id}", json=payload, headers=headers,
            timeout=5, allow_redirects=False,
        )
    except requests.exceptions.RequestException:
        return None

def cancel_ticket(token, ticket_id):
    return _post(f"/tickets/{ticket_id}/cancel", None, token)

def get_my_tickets(token):
    return _get("/tickets/my", token)

def get_ticket(token, ticket_id):
    return _get(f"/tickets/{ticket_id}", token)

def get_ticket_history(token, ticket_id):
    return _get(f"/tickets/{ticket_id}/history", token)

def confirm_ticket(token, ticket_id):
    return _post(f"/tickets/{ticket_id}/confirm", None, token)

def return_ticket(token, ticket_id, comment):
    return _post(f"/tickets/{ticket_id}/return", {"comment": comment}, token)

def resubmit_ticket(token, ticket_id, payload):
    return _post(f"/tickets/{ticket_id}/resubmit", payload, token)

def get_available_tickets(token):
    return _get("/tickets/available", token)

def get_assigned_tickets(token):
    return _get("/tickets/assigned", token)

def accept_ticket(token, ticket_id):
    return _post(f"/tickets/{ticket_id}/accept", None, token)

def complete_ticket(token, ticket_id):
    return _post(f"/tickets/{ticket_id}/complete", None, token)

def reject_ticket(token, ticket_id, comment):
    return _post(f"/tickets/{ticket_id}/reject", {"comment": comment}, token)

def resume_ticket(token, ticket_id):
    return _post(f"/tickets/{ticket_id}/resume", None, token)

def get_admin_tickets(token):
    return _get("/admin/tickets", token)

def _patch(endpoint, payload, token):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        return requests.patch(
            f"{API_BASE_URL}{endpoint}", json=payload, headers=headers,
            timeout=5, allow_redirects=False,
        )
    except requests.exceptions.RequestException:
        return None

def set_ticket_priority(token, ticket_id, priority):
    return _patch(f"/admin/tickets/{ticket_id}/priority", {"priority": priority}, token)

def reassign_ticket(token, ticket_id, executor_id):
    return _patch(f"/admin/tickets/{ticket_id}/assignee", {"executor_id": executor_id}, token)

def get_admin_executors(token):
    return _get("/admin/executors", token)

def _get_by_dormitory(endpoint, token, dormitory_id):
    if dormitory_id is not None:
        endpoint += "?" + urlencode({"dormitory_id": dormitory_id})
    return _get(endpoint, token)

def get_admins(token, dormitory_id=None):
    return _get_by_dormitory("/admin/admins", token, dormitory_id)

def get_admin_history(token, dormitory_id=None):
    return _get_by_dormitory("/admin/admins/history", token, dormitory_id)

def search_admin_users(token, query):
    return _get("/admin/users?" + urlencode({"q": query}), token)

def assign_executor(token, user_id, dormitory_id, position_id, *, position_only=False):
    payload = {
        "user_id": user_id, "dormitory_id": dormitory_id, "position_id": position_id,
    }
    if position_only:
        payload["position_only"] = True
    return _post("/admin/executors", payload, token)

def set_executor_active(token, user_id, dormitory_id, *, active):
    endpoint = "/admin/executors/activate" if active else "/admin/executors/deactivate"
    return _post(endpoint, {"user_id": user_id, "dormitory_id": dormitory_id}, token)

def assign_admin(token, user_id, dormitory_id):
    return _post("/admin/admins", {"user_id": user_id, "dormitory_id": dormitory_id}, token)

def deactivate_admin(token, user_id):
    return _post("/admin/admins/deactivate", {"user_id": user_id}, token)
