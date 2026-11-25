"""Интервальная модель: полуоткрытые интервалы [start, end), время UTC."""
from datetime import datetime, timezone
import math


def instant(value):
    if not isinstance(value, str):
        raise ValueError("Метка времени должна быть строкой ISO 8601")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Некорректная метка времени: " + value) from exc
    if result.tzinfo is None:
        raise ValueError("Укажите часовой пояс в метке времени")
    return result.astimezone(timezone.utc)


def merge(intervals):
    result = []
    for start, end in sorted(intervals):
        if result and start <= result[-1][1]:
            result[-1] = (result[-1][0], max(end, result[-1][1]))
        else:
            result.append((start, end))
    return result


def subtract(intervals, exclusions):
    result = []
    for start, end in merge(intervals):
        pieces = [(start, end)]
        for left, right in merge(exclusions):
            next_pieces = []
            for a, b in pieces:
                if right <= a or left >= b:
                    next_pieces.append((a, b))
                else:
                    if a < left:
                        next_pieces.append((a, left))
                    if right < b:
                        next_pieces.append((right, b))
            pieces = next_pieces
        result.extend(pieces)
    return result


def duration(intervals):
    return sum((end - start).total_seconds() for start, end in intervals)


def clipped(records, window_start, window_end):
    result = []
    for row in records:
        start = instant(row["start"])
        end = instant(row["end"]) if row.get("end") is not None else window_end
        if end <= start:
            raise ValueError("Конец интервала должен быть позже начала")
        left, right = max(start, window_start), min(end, window_end)
        if left < right:
            result.append((left, right))
    return merge(result)


def number(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(name + ": ожидается число")
    if not math.isfinite(value) or not low <= value <= high:
        raise ValueError(name + ": значение вне допустимого диапазона")
    return float(value)


def validate(data):
    start, end = instant(data["window"]["start"]), instant(data["window"]["end"])
    if end <= start:
        raise ValueError("Отчётный период должен иметь положительную длительность")
    if not isinstance(data["servers"], list) or not data["servers"]:
        raise ValueError("Список серверов пуст")
    server_ids = [row["id"] for row in data["servers"]]
    if len(set(server_ids)) != len(server_ids):
        raise ValueError("Повтор идентификатора сервера")
    ids = []
    for check in data["checks"]:
        ids.append(check["id"])
        if check["server_id"] not in server_ids:
            raise ValueError("Проверка ссылается на неизвестный сервер")
        number(check["slo"], "SLO", 0, 100)
        if check["criticality"] not in (1, 2, 3):
            raise ValueError("Критичность должна быть 1, 2 или 3")
        for kind in ("outages", "maintenance", "unknown"):
            clipped(check.get(kind, []), start, end)
        for sample in check.get("observations", []):
            at = instant(sample["at"])
            if not start <= at < end:
                raise ValueError("Измерение вне отчётного периода")
            if sample["status"] not in ("up", "down", "unknown"):
                raise ValueError("Неизвестное состояние проверки")
            for field in ("cpu_pct", "memory_pct"):
                number(sample[field], field, 0, 100)
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Проверки отсутствуют или их идентификаторы повторяются")
    return start, end


def analyze(data):
    start, end = validate(data)
    seconds = (end - start).total_seconds()
    output = []
    for check in data["checks"]:
        planned = clipped(check.get("maintenance", []), start, end)
        downtime = clipped(check.get("outages", []), start, end)
        unknown = clipped(check.get("unknown", []), start, end)
        effective = seconds - duration(planned)
        down = duration(subtract(downtime, planned))
        # Подтверждённый отказ имеет приоритет над отсутствием телеметрии.
        missing = duration(subtract(subtract(unknown, planned), downtime))
        lower = 100 * (effective - down - missing) / effective if effective else None
        upper = 100 * (effective - down) / effective if effective else None
        availability = upper if not missing else None
        budget = effective * (1 - check["slo"] / 100)
        samples = check.get("observations", [])
        latest = max(samples, key=lambda row: instant(row["at"])) if samples else None
        fresh = latest is not None and (end - instant(latest["at"])).total_seconds() <= 300
        state = latest["status"] if fresh else "unknown"
        reasons = []
        if state == "down": reasons.append("Последняя свежая проверка: отказ")
        if state == "unknown": reasons.append("Нет свежего подтверждения состояния")
        if effective and lower < check["slo"]:
            reasons.append("Нижняя оценка доступности ниже SLO")
        if latest and fresh and max(latest["cpu_pct"], latest["memory_pct"]) >= 90:
            reasons.append("Загрузка CPU или памяти достигла 90 %")
        if effective == 0:
            priority = "N/A"
            reasons = ["Весь период исключён плановым обслуживанием"]
        elif state == "down" and check["criticality"] == 1:
            priority = "P1"
        elif reasons:
            priority = "P2"
        else:
            priority = "P3"
            reasons = ["Свежая проверка успешна, нарушений не выявлено"]
        output.append({"check_id": check["id"], "server_id": check["server_id"],
                       "name": check["name"], "slo_pct": check["slo"],
                       "period_minutes": seconds / 60,
                       "maintenance_minutes": duration(planned) / 60,
                       "effective_minutes": effective / 60,
                       "raw_downtime_minutes": duration(downtime) / 60,
                       "downtime_minutes": down / 60, "unknown_minutes": missing / 60,
                       "availability_pct": availability,
                       "availability_lower_pct": lower, "availability_upper_pct": upper,
                       "budget_minutes": budget / 60,
                       "excess_minutes": max(0, down - budget) / 60,
                       "state": state, "priority": priority, "reasons": reasons})
    output.sort(key=lambda row: ({"P1": 0, "P2": 1, "P3": 2, "N/A": 3}[row["priority"]], row["check_id"]))
    return {"window": data["window"], "time_basis": "UTC", "results": output}
