import secrets
from threading import Lock
from time import monotonic

from flask import abort, current_app, flash, g, redirect, request, session, url_for

import api_client
from catalogs import POSITION_LABELS, positive_id

TOKEN_TTL = 30 * 60
_lock = Lock()


def _tokens():
    tokens = current_app.extensions.setdefault("auth_tokens", {})
    now = monotonic()
    while tokens:
        oldest = next(iter(tokens))
        if tokens[oldest][0] > now:
            break
        del tokens[oldest]
    return tokens


def clear_session():
    with _lock:
        _tokens().pop(session.get("auth_id"), None)
    preview_id = session.get("executor_preview_id")
    if preview_id:
        for key in ("executor_previews", "executor_profile_previews", "admin_assignment_previews"):
            current_app.extensions.get(key, {}).pop(preview_id, None)
    session.clear()


def start_session(token):
    clear_session()
    auth_id = secrets.token_urlsafe(32)
    with _lock:
        tokens = _tokens()
        tokens[auth_id] = (monotonic() + TOKEN_TTL, token)
    session["auth_id"] = auth_id


def _login_required(message="Сессия истекла. Войдите снова."):
    if "auth_id" in session:
        clear_session()
        flash(message, "auth")
    return redirect(url_for("login"), code=303)


def check_api_access(response):
    """Токен может истечь между проверкой /auth/me и запросом к заявкам."""
    if response is not None:
        if response.status_code == 401:
            abort(_login_required())
        if response.status_code in (403, 404):
            abort(response.status_code)


def _required_role():
    if request.blueprint == "super_admin":
        return "super_admin"
    if request.blueprint == "admin_executors" or request.endpoint in ("admin_tickets", "admin_ticket_detail"):
        return "admin"
    if request.endpoint in ("available_tickets", "assigned_tickets", "executor_ticket_detail"):
        return "executor"
    if request.endpoint in ("my_tickets", "new_ticket", "ticket_detail", "edit_ticket"):
        return "resident"
    return None


def _role_dormitory(user, role):
    if role not in user["roles"]:
        return None
    dormitory = user.get(f"{role}_dormitory")
    if dormitory is not None and (
        not isinstance(dormitory, dict)
        or not positive_id(dormitory.get("id"))
        or not positive_id(dormitory.get("number"))
    ):
        abort(503)
    return dormitory


def _executor_position_label(user):
    position = user.get("executor_position")
    if "executor" not in user["roles"] or position is None:
        return None
    if not isinstance(position, dict) or not positive_id(position.get("id")):
        abort(503)
    name = position.get("name")
    if not isinstance(name, str) or not name.strip():
        abort(503)
    return POSITION_LABELS.get(name, name)


def check_session():
    if request.method == "POST":
        origin = request.headers.get("Origin")
        if request.headers.get("Sec-Fetch-Site") == "cross-site" or (
            origin and origin != request.host_url.rstrip("/")
        ):
            abort(403)

    if request.endpoint in (None, "static", "health", "logout", "error_pages.preview_error"):
        return

    with _lock:
        entry = _tokens().get(session.get("auth_id"))

    if request.endpoint in ("login", "register"):
        if entry:
            return redirect(url_for("my_tickets"), code=303)
        if "auth_id" in session:
            clear_session()
        return

    if not entry:
        return _login_required()

    _, token = entry
    response = api_client.get_current_user(token)
    if response is None:
        abort(503)
    if response.status_code == 401:
        return _login_required()
    if response.status_code == 403:
        return _login_required("Доступ к аккаунту ограничен")
    if response.status_code != 200:
        abort(503)

    try:
        user = response.json()
    except ValueError:
        abort(503)
    if not isinstance(user, dict) or not isinstance(user.get("account_active"), bool):
        abort(503)
    if not user["account_active"]:
        return _login_required("Доступ к аккаунту ограничен")
    if type(user.get("user_id")) is not int or user["user_id"] <= 0:
        abort(503)
    fields = ("first_name", "last_name", "middle_name", "phone", "email")
    if not all(isinstance(user.get(field), str) for field in fields):
        abort(503)
    if not isinstance(user.get("roles"), list) or not all(isinstance(role, str) for role in user["roles"]):
        abort(503)

    role = _required_role()
    if role and role not in user["roles"]:
        abort(403)
    g.admin_dormitory = _role_dormitory(user, "admin")
    if role == "admin" and g.admin_dormitory is None:
        abort(403)
    g.executor_dormitory = _role_dormitory(user, "executor")
    g.executor_position_label = _executor_position_label(user)
    g.user = user
    g.access_token = token
