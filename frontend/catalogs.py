POSITION_LABELS = {
    "plumber": "Сантехник",
    "electrician": "Электрик",
    "locksmith": "Слесарь",
}


def positive_id(value):
    return type(value) is int and 0 < value <= 2**63 - 1

def catalog_options(response, key):
    if response is None or response.status_code != 200:
        return []
    try:
        items = response.json()
    except ValueError:
        return []
    if not isinstance(items, list):
        return []
    for item in items:
        if not isinstance(item, dict) or not positive_id(item.get("id")):
            return []
        if key == "number" and not positive_id(item.get("number")):
            return []
        if key == "name":
            name = item.get("name")
            if not isinstance(name, str) or not name.strip():
                return []
            item["label"] = POSITION_LABELS.get(name, name)
    return items
