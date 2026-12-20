import os
import re
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

import api_client as api
from app import app


def login(email):
    response = api.login_user({"email": email, "password": "TestPassword23"})
    if response is None or response.status_code != 200:
        raise RuntimeError(f"Не удалось войти как {email}")
    return response.json()["access_token"]


class TicketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.getenv("TEST_DATABASE") != "tickets_test" or api.API_BASE_URL != "http://go-api:8080":
            raise RuntimeError("Используйте sh tests/run.sh для запуска с отдельной БД")

        for _ in range(30):
            response = api.get_health()
            if response is not None and response.status_code == 200:
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("Go API не запустился")

        cls.admin = login("admin@example.test")
        dorms = {d["number"]: d["id"] for d in api.get_dormitories().json()}
        positions = {p["name"]: p["id"] for p in api.get_positions().json()}
        cls.dorm = dorms[23]
        cls.other_dorm = dorms[10]
        cls.plumber = positions["plumber"]
        cls.ticket = {
            "dormitory_id": cls.dorm, "block_number": 1005,
            "position_id": cls.plumber, "description": "Течёт труба под раковиной",
        }

        users = {}
        for i, name in enumerate(["resident", "first", "second"], start=2):
            email = f"{name}@example.test"
            user = {
                "last_name": "Иванов", "first_name": "Иван", "phone": f"+7000000000{i}",
                "email": email, "password": "TestPassword23",
            }
            response = api.register_user(user)
            if response.status_code != 201:
                raise RuntimeError(f"Ошибка регистрации {email}: {response.text}")
            user_id = response.json()["id"]
            if name != "resident":
                response = api.assign_executor(cls.admin, user_id, cls.dorm, cls.plumber)
                if response.status_code != 204:
                    raise RuntimeError(f"Ошибка назначения сантехника: {response.text}")
            users[name] = login(email)

        cls.resident = users["resident"]
        cls.first = users["first"]
        cls.second = users["second"]

    def create(self, author, key):
        response = api.create_ticket(author, self.ticket, key)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    def test_login(self):
        profile = api.get_current_user(self.resident).json()
        self.assertEqual(profile["roles"], ["resident"])
        self.assertEqual(profile["email"], "resident@example.test")
        wrong = api.login_user({"email": profile["email"], "password": "WrongPassword"})
        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(api.get_my_tickets(None).status_code, 401)

    def test_web_form(self):
        client = app.test_client()
        response = client.post("/", data={"email": "resident@example.test", "password": "TestPassword23"})
        self.assertEqual(response.status_code, 303)
        page = client.get("/tickets/new").get_data(as_text=True)
        key = re.search(r'name="idempotency_key" value="([^"]+)"', page)
        self.assertIsNotNone(key, "В форме пропал ключ отправки")
        form = dict(self.ticket, title="Замена крана", idempotency_key=key.group(1))
        response = client.post("/tickets/new", data=form)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.location, "/tickets/my")
        page = client.get(response.location)
        self.assertEqual(page.status_code, 200)
        self.assertIn("Замена крана", page.get_data(as_text=True))

    def test_repeat_request(self):
        key = "test-repeat-request"
        ticket_id = self.create(self.resident, key)
        self.assertEqual(self.create(self.resident, key), ticket_id)
        changed = dict(self.ticket, block_number=904)
        self.assertEqual(api.create_ticket(self.resident, changed, key).status_code, 409)
        self.assertEqual(api.get_ticket(self.resident, ticket_id).json()["block_number"], 1005)
        history = api.get_ticket_history(self.resident, ticket_id).json()
        self.assertEqual([event["to_status"] for event in history], ["pending_review"])

    def test_edit_and_cancel(self):
        ticket_id = self.create(self.resident, "test-edit-and-cancel")
        changed = dict(self.ticket, block_number=904)
        self.assertEqual(api.edit_ticket(self.resident, ticket_id, changed).status_code, 204)
        self.assertEqual(api.get_ticket(self.resident, ticket_id).json()["block_number"], 904)
        self.assertEqual(api.cancel_ticket(self.resident, ticket_id).status_code, 204)
        self.assertEqual(api.get_ticket(self.resident, ticket_id).json()["status"], "cancelled")
        self.assertEqual(api.accept_ticket(self.first, ticket_id).status_code, 409)

    def test_own_ticket(self):
        ticket_id = self.create(self.first, "test-own-ticket-01")
        available = api.get_available_tickets(self.first).json()
        self.assertNotIn(ticket_id, [item["id"] for item in available])
        self.assertEqual(api.accept_ticket(self.first, ticket_id).status_code, 409)
        self.assertEqual(api.accept_ticket(self.second, ticket_id).status_code, 204)

    def test_reject_and_resubmit(self):
        ticket_id = self.create(self.resident, "test-reject-and-resubmit")
        self.assertEqual(api.reject_ticket(self.first, ticket_id, "Уточните блок").status_code, 204)
        ticket = api.get_ticket(self.resident, ticket_id).json()
        self.assertEqual(ticket["status"], "rejected_by_executor")
        changed = dict(self.ticket, block_number=304)
        self.assertEqual(api.resubmit_ticket(self.resident, ticket_id, changed).status_code, 204)
        ticket = api.get_ticket(self.resident, ticket_id).json()
        self.assertEqual((ticket["status"], ticket["block_number"]), ("pending_review", 304))
        self.assertIsNone(ticket["assignee_id"])

    def test_two_executors(self):
        ticket_id = self.create(self.resident, "test-two-executors")
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(api.accept_ticket, self.first, ticket_id)
            second = pool.submit(api.accept_ticket, self.second, ticket_id)
            codes = [first.result().status_code, second.result().status_code]
        self.assertCountEqual(codes, [204, 409])
        winner = self.first if codes[0] == 204 else self.second
        winner_id = api.get_current_user(winner).json()["user_id"]
        self.assertEqual(api.get_ticket(self.resident, ticket_id).json()["assignee_id"], winner_id)
        history = api.get_ticket_history(self.resident, ticket_id).json()
        self.assertEqual([event["to_status"] for event in history], ["pending_review", "in_progress"])

    def test_return_and_confirm(self):
        ticket_id = self.create(self.resident, "test-return-and-confirm")
        self.assertEqual(api.accept_ticket(self.first, ticket_id).status_code, 204)
        self.assertEqual(api.complete_ticket(self.first, ticket_id).status_code, 204)
        self.assertEqual(api.return_ticket(self.resident, ticket_id, "  ").status_code, 400)
        self.assertEqual(api.return_ticket(self.resident, ticket_id, "Ещё течёт").status_code, 204)
        self.assertEqual(api.resume_ticket(self.first, ticket_id).status_code, 204)
        self.assertEqual(api.complete_ticket(self.first, ticket_id).status_code, 204)
        self.assertEqual(api.confirm_ticket(self.resident, ticket_id).status_code, 204)
        history = api.get_ticket_history(self.resident, ticket_id).json()
        self.assertEqual([event["to_status"] for event in history], [
            "pending_review", "in_progress", "awaiting_confirmation", "rejected_by_customer",
            "in_progress", "awaiting_confirmation", "completed",
        ])
        self.assertEqual(history[3]["comment"], "Ещё течёт")

    def test_ticket_without_title_or_room(self):
        ticket_id = self.create(self.first, "test-optional-fields")
        self.assertEqual(api.get_ticket(self.resident, ticket_id).status_code, 404)
        self.assertEqual(api.get_ticket_history(self.resident, ticket_id).status_code, 404)
        response = api.get_admin_tickets(self.admin)
        self.assertEqual(response.status_code, 200)
        ticket = next(item for item in response.json() if item["id"] == ticket_id)
        self.assertEqual((ticket["title"], ticket["room_letter"]), ("", ""))

    def test_admin_permissions(self):
        self.assertEqual(api.get_admin_tickets(self.resident).status_code, 403)
        user_id = api.get_current_user(self.resident).json()["user_id"]
        response = api.assign_executor(self.admin, user_id, self.other_dorm, self.plumber)
        self.assertEqual(response.status_code, 403)

    def test_priority_without_classifier(self):
        ticket_id = self.create(self.resident, "test-priority-without-classifier")
        # Фоновый обработчик проверяет очередь раз в три секунды.
        for _ in range(40):
            ticket = api.get_ticket(self.resident, ticket_id).json()
            if ticket["priority_state"] == "unavailable":
                break
            time.sleep(0.25)
        self.assertEqual(ticket["priority_state"], "unavailable")
        self.assertEqual(ticket["priority"], 3)
        self.assertEqual(ticket["status"], "pending_review")
        self.assertEqual(api.set_ticket_priority(self.resident, ticket_id, 1).status_code, 403)
        self.assertEqual(api.set_ticket_priority(self.admin, ticket_id, 1).status_code, 204)
        ticket = api.get_ticket(self.resident, ticket_id).json()
        self.assertEqual((ticket["priority"], ticket["priority_state"]), (1, "manual"))
