from flask import abort, g

import api_client
from auth_session import check_api_access
from catalogs import positive_id


def read_people(response):
    check_api_access(response)
    if response is None or response.status_code != 200:
        abort(502)
    try:
        people = response.json()
    except ValueError:
        abort(502)
    if not isinstance(people, list):
        abort(502)
    for person in people:
        if not isinstance(person, dict) or not positive_id(person.get("user_id")):
            abort(502)
        if not all(isinstance(person.get(k), str) for k in ("first_name", "last_name", "middle_name", "email")):
            abort(502)
    return people


def search_registered_users(query):
    people = read_people(api_client.search_admin_users(g.access_token, query))
    for user in people:
        roles = user.get("roles")
        if not isinstance(roles, list) or not all(isinstance(role, str) for role in roles):
            abort(502)
        dormitory = user.get("admin_dormitory")
        if dormitory is not None and (
            not isinstance(dormitory, dict)
            or not positive_id(dormitory.get("id"))
            or not positive_id(dormitory.get("number"))
        ):
            abort(502)
    return people
