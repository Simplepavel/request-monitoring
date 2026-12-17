from urllib.parse import quote, urlencode

from flask import Blueprint, abort, render_template, request, url_for

error_pages = Blueprint("error_pages", __name__)


def _return_destination():
    path = request.path
    if path.startswith("/super-admin/"):
        return "super_admin.assign_admin", "К назначению администратора"
    if path.startswith("/admin/executors"):
        return "admin_executors.index", "К исполнителям"
    if path.startswith("/admin/"):
        return "admin_tickets", "К заявкам общежития"
    if path.startswith("/executor/"):
        if path.startswith("/executor/tickets/available") or request.args.get("section") == "available":
            return "available_tickets", "К доступным заявкам"
        return "assigned_tickets", "К принятым заявкам"
    if path.startswith("/tickets/"):
        return "my_tickets", "Мои заявки"
    if path in ("/", "/register"):
        return "login", "Ко входу"
    return "profile", "В профиль"


def _render_error(status_code):
    endpoint, return_label = _return_destination()
    retry_url = None
    if status_code == 403:
        endpoint, return_label = "profile", "В профиль"
    if status_code in (500, 502, 503) and request.method in ("GET", "HEAD"):
        retry_url = quote("/" + request.path.lstrip("/"), safe="/")
        query = urlencode(list(request.args.items(multi=True)))
        if query:
            retry_url += "?" + query
    return render_template(
        "error.html", error_code=status_code,
        return_url=url_for(endpoint), return_label=return_label,
        retry_url=retry_url,
    ), status_code


@error_pages.app_errorhandler(403)
@error_pages.app_errorhandler(409)
@error_pages.app_errorhandler(502)
@error_pages.app_errorhandler(503)
def access_error(error):
    return _render_error(error.code)

@error_pages.app_errorhandler(404)
def page_not_found(error):
    return _render_error(404)

@error_pages.app_errorhandler(500)
def server_error(error):
    return _render_error(500)

@error_pages.get("/errors/<int:status_code>")
def preview_error(status_code):
    abort(status_code if status_code in (404, 500) else 404)
