import re
import requests

API_BASE_URL = "http://127.0.0.1:8080"


def _get(endpoint, token=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        return requests.get(
            f"{API_BASE_URL}{endpoint}", headers=headers, timeout=5, allow_redirects=False
        )
    except requests.exceptions.RequestException:
        return None

def _post(endpoint, payload):
    try:
        return requests.post(
            f"{API_BASE_URL}{endpoint}", json=payload, timeout=5, allow_redirects=False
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
