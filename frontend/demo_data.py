"""Примеры для верстки без обращения к Go API."""

# При подключении API справочники будут загружаться из /dormitories и /positions.
DEMO_DORMITORIES = [
    {"id": 1, "number": 10},
    {"id": 2, "number": 12},
    {"id": 3, "number": 13},
    {"id": 4, "number": 14},
    {"id": 5, "number": 15},
    {"id": 6, "number": 16},
    {"id": 8, "number": 20},
    {"id": 7, "number": 21},
    {"id": 9, "number": 22},
    {"id": 10, "number": 23},
]

DEMO_POSITIONS = [
    {"id": 1, "name": "plumber", "label": "Сантехник"},
    {"id": 2, "name": "electrician", "label": "Электрик"},
    {"id": 3, "name": "locksmith", "label": "Слесарь"},
]

# Поля совпадают с GET /auth/me. У одного пользователя может быть несколько ролей.
DEMO_CURRENT_USER = {
    "user_id": 2,
    "last_name": "Петров",
    "first_name": "Иван",
    "middle_name": "",
    "phone": "+7 (900) 123-45-67",
    "email": "ivan.petrov@example.com",
    # Совмещаем роли только в примере, чтобы проверять все кабинеты.
    "roles": ["resident", "executor", "admin", "super_admin"],
    "account_active": True,
}

DEMO_EXECUTOR = {
    "user_id": DEMO_CURRENT_USER["user_id"],
    "name": f"{DEMO_CURRENT_USER['first_name']} {DEMO_CURRENT_USER['last_name']}",
    "dormitory_number": 10,
    "position_name": "electrician",
}

DEMO_ADMIN = {
    "user_id": DEMO_CURRENT_USER["user_id"],
    "dormitory_id": 1,
    "dormitory_number": 10,
}

# Зарегистрированные пользователи для поиска и назначения ролей.
DEMO_REGISTERED_USERS = [
    DEMO_CURRENT_USER.copy(),
    {"user_id": 1, "last_name": "Новикова", "first_name": "Мария", "middle_name": "",
     "phone": "+79001234561", "email": "maria.novikova@example.com",
     "roles": ["resident"], "account_active": True},
    {"user_id": 4, "last_name": "Волков", "first_name": "Сергей", "middle_name": "",
     "phone": "+79001234564", "email": "sergey.volkov@example.com",
     "roles": ["resident", "executor"], "account_active": True},
    {"user_id": 5, "last_name": "Сидорова", "first_name": "Анна", "middle_name": "",
     "phone": "+79001234565", "email": "anna.sidorova@example.com",
     "roles": ["resident"], "account_active": True},
    {"user_id": 6, "last_name": "Егоров", "first_name": "Андрей", "middle_name": "",
     "phone": "+79001234566", "email": "andrey.egorov@example.com",
     "roles": ["resident", "executor"], "account_active": True},
    {"user_id": 7, "last_name": "Соколов", "first_name": "Михаил", "middle_name": "",
     "phone": "+79001234567", "email": "mikhail.sokolov@example.com",
     "roles": ["resident", "executor"], "account_active": True},
    {"user_id": 8, "last_name": "Орлов", "first_name": "Павел", "middle_name": "",
     "phone": "+79001234568", "email": "pavel.orlov@example.com",
     "roles": ["resident", "executor"], "account_active": True},
]

DEMO_EXECUTOR_ASSIGNMENTS = [
    {"user_id": 2, "dormitory_id": 1, "position_id": 2, "is_active": True},
    {"user_id": 4, "dormitory_id": 5, "position_id": 2, "is_active": True},
    {"user_id": 6, "dormitory_id": 1, "position_id": 1, "is_active": False},
    {"user_id": 7, "dormitory_id": 1, "position_id": 3, "is_active": True},
    {"user_id": 8, "dormitory_id": 1, "position_id": 2, "is_active": True},
]

DEMO_ADMIN_ASSIGNMENTS = [
    {"user_id": DEMO_ADMIN["user_id"], "dormitory_id": DEMO_ADMIN["dormitory_id"], "is_active": True},
]

# Дополнительные примеры GET /admin/tickets для общежития №10.
DEMO_ADMIN_TICKETS = [
    {
        "id": 18, "dormitory_number": 10, "block_number": 308,
        "room_letter": "", "location_description": "Кухня",
        "position_name": "plumber", "title": "Протекает кран",
        "description": "Из-под крана течет вода", "status": "pending_review",
        "author_name": "Новикова Мария", "author_email": "maria.novikova@example.com",
        "assignee_name": "", "assignee_email": "",
        "created_at": "2026-12-08T13:00:00+03:00",
    },
    {
        "id": 19, "dormitory_number": 10, "block_number": 402,
        "room_letter": "а", "location_description": "Вход в комнату",
        "position_name": "locksmith", "title": "Сломана дверная ручка",
        "description": "Дверная ручка не поворачивается", "status": "completed",
        "author_name": "Новикова Мария", "author_email": "maria.novikova@example.com",
        "assignee_name": "Соколов Михаил", "assignee_email": "mikhail.sokolov@example.com",
        "created_at": "2026-12-08T14:00:00+03:00",
    },
    {
        "id": 20, "dormitory_number": 10, "block_number": 506,
        "room_letter": "б", "location_description": "Над столом",
        "position_name": "electrician", "title": "Поврежден кабель светильника",
        "description": "Светильник включается с перебоями", "status": "rejected_by_executor",
        "author_name": "Новикова Мария", "author_email": "maria.novikova@example.com",
        "assignee_name": "Орлов Павел", "assignee_email": "pavel.orlov@example.com",
        "created_at": "2026-12-09T09:00:00+03:00",
    },
]

# Пример ответа GET /tickets/available для электрика общежития №10.
# В очереди только свободные заявки pending_review, сначала самые старые.
DEMO_AVAILABLE_TICKETS = [
    {
        "id": 13,
        "dormitory_number": 10,
        "block_number": 405,
        "room_letter": "",
        "location_description": "Ванная",
        "position_name": "electrician",
        "title": "Не горит свет в ванной",
        "description": "При включении света лампа не загорается",
        "created_at": "2026-12-07T11:00:00+03:00",
    },
    {
        "id": 14,
        "dormitory_number": 10,
        "block_number": 307,
        "room_letter": "б",
        "location_description": "У входа в комнату",
        "position_name": "electrician",
        "title": "Искрит выключатель",
        "description": "При нажатии выключателя слышен треск",
        "created_at": "2026-12-07T12:10:00+03:00",
    },
    {
        "id": 15,
        "dormitory_number": 10,
        "block_number": 512,
        "room_letter": "",
        "location_description": "Коридор блока",
        "position_name": "electrician",
        "title": "Не работает освещение в коридоре",
        "description": "Не включаются потолочные светильники",
        "created_at": "2026-12-07T15:00:00+03:00",
    },
]

DEMO_TICKET_FORM = {
    "title": "Не работает розетка",
    "dormitory_id": "1",
    "block_number": "305",
    "room_letter": "а",
    "location_description": "Возле холодильника",
    "position_id": "2",
    "description": "Розетка искрит при подключении прибора",
}

# Названия полей совпадают с GET /tickets/my в Go API.
DEMO_TICKETS = [
    {
        "id": 12,
        "dormitory_number": 10,
        "block_number": 305,
        "room_letter": "а",
        "location_description": "Возле холодильника",
        "position_name": "electrician",
        "title": "Не работает розетка",
        "description": "Розетка искрит при подключении прибора",
        "status": "in_progress",
        "created_at": "2026-12-07T10:00:00+03:00",
    },
    {
        "id": 11,
        "dormitory_number": 15,
        "block_number": 605,
        "room_letter": "",
        "location_description": "На кухне",
        "position_name": "plumber",
        "title": "Протекает кран",
        "description": "Из закрытого крана постоянно капает вода",
        "status": "pending_review",
        "created_at": "2026-12-06T14:00:00+03:00",
    },
    {
        "id": 10,
        "dormitory_number": 15,
        "block_number": 611,
        "room_letter": "б",
        "location_description": "Над столом",
        "position_name": "electrician",
        "title": "Перегорела лампа",
        "description": "Не включается потолочный светильник",
        "status": "awaiting_confirmation",
        "created_at": "2026-12-01T09:00:00+03:00",
    },
    {
        "id": 9,
        "dormitory_number": 21,
        "block_number": 309,
        "room_letter": "",
        "location_description": "Вход в блок",
        "position_name": "locksmith",
        "title": "Сломана дверная ручка",
        "description": "Ручка входной двери не поворачивается",
        "status": "completed",
        "created_at": "2026-11-21T12:00:00+03:00",
    },
]

# Пример GET /tickets/assigned для Ивана Петрова, электрика общежития №10.
# API возвращает in_progress, awaiting_confirmation и rejected_by_customer,
# сначала самые старые заявки. Завершенные и отклоненные сюда не входят.
DEMO_ASSIGNED_TICKETS = [
    DEMO_TICKETS[0].copy(),
    {
        "id": 16,
        "dormitory_number": 10,
        "block_number": 208,
        "room_letter": "б",
        "location_description": "Над столом",
        "position_name": "electrician",
        "title": "Не работает светильник",
        "description": "Потолочный светильник не включается",
        "status": "awaiting_confirmation",
        "created_at": "2026-12-08T10:00:00+03:00",
    },
    {
        "id": 17,
        "dormitory_number": 10,
        "block_number": 604,
        "room_letter": "а",
        "location_description": "Возле письменного стола",
        "position_name": "electrician",
        "title": "Плохо закреплена розетка",
        "description": "Розетка выдвигается из стены вместе с вилкой",
        "status": "rejected_by_customer",
        "created_at": "2026-12-08T12:00:00+03:00",
    },
]

# Дополнительные поля GET /tickets/{id} для демонстрации экрана деталей.
DEMO_TICKET_ASSIGNEES = {
    12: {"assignee_id": 2, "assignee_name": "Иван Петров"},
    11: {"assignee_id": None, "assignee_name": ""},
    10: {"assignee_id": 4, "assignee_name": "Сергей Волков"},
    9: {"assignee_id": 3, "assignee_name": "Алексей Смирнов"},
}

# Поля событий совпадают с GET /tickets/{id}/history.
DEMO_TICKET_HISTORY = {
    12: [
        {"from_status": "", "to_status": "pending_review", "changed_by": DEMO_CURRENT_USER["user_id"],
         "comment": "", "changed_at": "2026-12-07T10:00:00+03:00"},
        {"from_status": "pending_review", "to_status": "in_progress", "changed_by": 2,
         "comment": "", "changed_at": "2026-12-07T10:20:00+03:00"},
    ],
    11: [
        {"from_status": "", "to_status": "pending_review", "changed_by": DEMO_CURRENT_USER["user_id"],
         "comment": "", "changed_at": "2026-12-06T14:00:00+03:00"},
    ],
    10: [
        {"from_status": "", "to_status": "pending_review", "changed_by": DEMO_CURRENT_USER["user_id"],
         "comment": "", "changed_at": "2026-12-01T09:00:00+03:00"},
        {"from_status": "pending_review", "to_status": "in_progress", "changed_by": 4,
         "comment": "", "changed_at": "2026-12-01T10:00:00+03:00"},
        {"from_status": "in_progress", "to_status": "awaiting_confirmation", "changed_by": 4,
         "comment": "", "changed_at": "2026-12-07T16:00:00+03:00"},
    ],
    9: [
        {"from_status": "", "to_status": "pending_review", "changed_by": DEMO_CURRENT_USER["user_id"],
         "comment": "", "changed_at": "2026-11-21T12:00:00+03:00"},
        {"from_status": "pending_review", "to_status": "in_progress", "changed_by": 3,
         "comment": "", "changed_at": "2026-11-21T13:00:00+03:00"},
        {"from_status": "in_progress", "to_status": "awaiting_confirmation", "changed_by": 3,
         "comment": "", "changed_at": "2026-11-21T15:00:00+03:00"},
        {"from_status": "awaiting_confirmation", "to_status": "completed", "changed_by": DEMO_CURRENT_USER["user_id"],
         "comment": "", "changed_at": "2026-11-21T16:00:00+03:00"},
    ],
}

# История дополнительных заявок из кабинета исполнителя.
DEMO_EXECUTOR_HISTORY = {
    16: [
        {"from_status": "", "to_status": "pending_review", "changed_by": 1,
         "comment": "", "changed_at": "2026-12-08T10:00:00+03:00"},
        {"from_status": "pending_review", "to_status": "in_progress", "changed_by": 2,
         "comment": "", "changed_at": "2026-12-08T10:30:00+03:00"},
        {"from_status": "in_progress", "to_status": "awaiting_confirmation", "changed_by": 2,
         "comment": "", "changed_at": "2026-12-09T14:00:00+03:00"},
    ],
    17: [
        {"from_status": "", "to_status": "pending_review", "changed_by": 1,
         "comment": "", "changed_at": "2026-12-08T12:00:00+03:00"},
        {"from_status": "pending_review", "to_status": "in_progress", "changed_by": 2,
         "comment": "", "changed_at": "2026-12-08T13:00:00+03:00"},
        {"from_status": "in_progress", "to_status": "awaiting_confirmation", "changed_by": 2,
         "comment": "", "changed_at": "2026-12-09T15:00:00+03:00"},
        {"from_status": "awaiting_confirmation", "to_status": "rejected_by_customer", "changed_by": 1,
         "comment": "Проблема сохраняется. Проверьте результат работы повторно.",
         "changed_at": "2026-12-09T17:00:00+03:00"},
    ],
}

# Отдельный вариант заявки №12 для макета «Ожидает подтверждения».
DEMO_AWAITING_CONFIRMATION_EVENTS = {
    12: {
        "from_status": "in_progress",
        "to_status": "awaiting_confirmation",
        "changed_by": 2,
        "comment": "",
        "changed_at": "2026-12-07T16:00:00+03:00",
    },
}

DEMO_REJECTED_BY_EXECUTOR_EVENTS = {
    12: {
        "from_status": "in_progress",
        "to_status": "rejected_by_executor",
        "changed_by": 2,
        "comment": "Недостаточно информации. Уточните описание проблемы и место ее возникновения.",
        "changed_at": "2026-12-07T12:30:00+03:00",
    },
}
