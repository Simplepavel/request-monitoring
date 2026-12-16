import requests

API_BASE_URL = "http://127.0.0.1:8080"


def _get(endpoint):
    try:
        response = requests.get(f"{API_BASE_URL}{endpoint}", timeout=5)
        return response
    except requests.exceptions.RequestException:
        return None

def _post(endpoint, payload):
    try:
        response = requests.post(f"{API_BASE_URL}{endpoint}", json=payload, timeout=5)
        return response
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