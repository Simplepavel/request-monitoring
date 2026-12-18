TICKET_FORM_FIELDS = (
    "title",
    "dormitory_id",
    "block_number",
    "room_letter",
    "location_description",
    "position_id",
    "description",
)


def validate_ticket_form(values, dormitories, positions):
    errors = {}

    if values["dormitory_id"] not in {str(item["id"]) for item in dormitories}:
        errors["dormitory_id"] = "Выберите общежитие из списка"

    if values["position_id"] not in {str(item["id"]) for item in positions}:
        errors["position_id"] = "Выберите специальность исполнителя"

    block_text = values["block_number"]
    if not block_text.isascii() or not block_text.isdigit():
        errors["block_number"] = "Введите номер блока, например 305"
    else:
        try:
            block_number = int(block_text)
        except ValueError:
            errors["block_number"] = "Слишком большой номер блока"
        else:
            #первая часть - этаж, последние две цифры - блок от 01 до 99
            if block_number < 101 or block_number % 100 == 0:
                errors["block_number"] = "Укажите этаж и блок от 01 до 99, например 305"
            elif block_number > 2_147_483_647:
                errors["block_number"] = "Слишком большой номер блока"

    if values["room_letter"] not in ("", "а", "б"):
        errors["room_letter"] = "Выберите А, Б или «Не указана»"

    if len(values["title"]) > 255:
        errors["title"] = "Название должно содержать не более 255 символов"

    if len(values["location_description"]) > 255:
        errors["location_description"] = "Уточнение должно содержать не более 255 символов"

    if not values["description"]:
        errors["description"] = "Опишите, что произошло"
    elif len(values["description"]) > 5000:
        errors["description"] = "Описание должно содержать не более 5000 символов"
    return errors

def ticket_payload(values):
    payload = {name: values[name] for name in TICKET_FORM_FIELDS}
    for name in ("dormitory_id", "block_number", "position_id"):
        payload[name] = int(payload[name])
    return payload
