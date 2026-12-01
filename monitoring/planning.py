"""Explainable preventive-maintenance proposals; never executes maintenance."""

from collections import Counter
from datetime import timedelta

from .core import instant


def stamp(value):
    return value.isoformat().replace("+00:00", "Z")


def positive_integer(value, name):
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(name + " должен быть положительным целым числом")
    return value


def identifier(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(name + " должен быть непустой строкой")
    return value


def plan(data, analysis):
    config = data["planning"]
    as_of = instant(config["as_of"])
    horizon = instant(config["horizon_end"])
    if horizon <= as_of:
        raise ValueError("Горизонт планирования должен быть позже момента планирования")
    if as_of != instant(data["window"]["end"]):
        raise ValueError("Момент планирования должен совпадать с концом анализируемого снимка")

    technicians = [identifier(t, "Идентификатор исполнителя") for t in config["technicians"]]
    if not technicians or len(technicians) != len(set(technicians)):
        raise ValueError("Нужен непустой список уникальных исполнителей")
    technicians.sort()
    windows = []
    window_ids = set()
    for source in config["windows"]:
        wid = identifier(source["id"], "Идентификатор окна")
        start, end = instant(source["start"]), instant(source["end"])
        if wid in window_ids or not as_of <= start < end <= horizon:
            raise ValueError("Окна должны иметь уникальные ID и находиться внутри горизонта")
        window_ids.add(wid)
        windows.append({"id": wid, "start": start, "end": end})
    windows.sort(key=lambda w: (w["start"], w["id"]))
    if any(a["end"] > b["start"] for a, b in zip(windows, windows[1:])):
        raise ValueError("Окна обслуживания не должны пересекаться")

    servers = {s["id"]: s for s in data["servers"]}
    checks = {c["id"]: c for c in data["checks"]}
    results = {r["check_id"]: r for r in analysis["results"]}
    tasks = []
    seen = set()
    for policy in config["policies"]:
        sid = policy["server_id"]
        if sid not in servers or sid in seen:
            raise ValueError("Политика должна ссылаться на существующий узел без повторов")
        seen.add(sid)
        last = instant(policy["last_service_at"])
        if last > as_of:
            raise ValueError("Дата последнего обслуживания не может быть в будущем")
        interval = positive_integer(policy["interval_days"], "Периодичность")
        duration = positive_integer(policy["duration_minutes"], "Длительность")
        try:
            due = last + timedelta(days=interval)
            timedelta(minutes=duration)
        except OverflowError as exc:
            raise ValueError("Периодичность или длительность выходит за допустимые границы времени") from exc
        associated = [c for c in checks.values() if c["server_id"] == sid]
        metrics = [results[c["id"]] for c in associated]
        criticality = min((c["criticality"] for c in associated), default=3)
        # Compare each result with its own configured SLO, not a fleet average.
        violated = any(results[c["id"]]["availability_lower_pct"] is not None and
                       results[c["id"]]["availability_lower_pct"] < c["slo"] for c in associated)
        overdue = due < as_of
        reasons = ["Срок профилактики истёк" if overdue else "Срок профилактики входит в горизонт"]
        if violated:
            reasons.append("Историческая доступность одной из проверок ниже SLO")
        reasons.append(f"Критичность узла по проверкам: {criticality}")
        state = "candidate"
        if due > horizon:
            state = "outside_horizon"
            reasons = ["Срок следующей профилактики находится за горизонтом планирования"]
        elif any(r["state"] == "down" for r in metrics):
            state = "incident_review"
            reasons.append("Сначала требуется разбор активного отказа, а не автоматическое назначение профилактики")
        elif not metrics or any(r["state"] == "unknown" or r["availability_pct"] is None for r in metrics):
            state = "needs_data"
            reasons.append("Нужно уточнить состояние или полноту телеметрии перед назначением работ")
        tasks.append({
            "id": "pm:" + sid,
            "server_id": sid,
            "node_name": servers[sid]["name"],
            "last_service_at": stamp(last),
            "due_at": stamp(due),
            "duration_minutes": duration,
            "overdue_at_planning": overdue,
            "criticality": criticality,
            "slo_violation": violated,
            "status": state,
            "rank": None,
            "window_id": None,
            "technician_id": None,
            "proposed_start": None,
            "proposed_end": None,
            "deadline_missed": False,
            "requires_approval": True,
            "reasons": reasons,
        })

    def priority(task):
        return (not task["overdue_at_planning"], not task["slo_violation"],
                task["criticality"], instant(task["due_at"]), task["server_id"])

    candidates = sorted((t for t in tasks if t["status"] == "candidate"), key=priority)
    free = {(w["id"], t): w["start"] for w in windows for t in technicians}
    usage = Counter()
    for rank, task in enumerate(candidates, 1):
        task["rank"] = rank
        duration = timedelta(minutes=task["duration_minutes"])
        options = [(free[w["id"], t], t, w) for w in windows for t in technicians
                   if free[w["id"], t] + duration <= w["end"]]
        if not options:
            task["status"] = "no_capacity"
            task["reasons"].append("Ни одно оставшееся окно исполнителя не вмещает работу целиком")
            continue
        start, technician, window = min(options, key=lambda x: (x[0], x[1], x[2]["id"]))
        end = start + duration
        task.update(status="proposed", window_id=window["id"], technician_id=technician,
                    proposed_start=stamp(start), proposed_end=stamp(end),
                    deadline_missed=start > instant(task["due_at"]))
        free[window["id"], technician] = end
        usage[window["id"]] += task["duration_minutes"]
        task["reasons"].append("Выбрано самое раннее свободное окно в порядке рекомендованной очереди")
        if task["deadline_missed"]:
            task["reasons"].append("Предлагаемый старт позже регламентного срока; нужно решение администратора")
    tasks.sort(key=lambda t: (t["rank"] is None, t["rank"] or 0, t["server_id"]))
    capacity = sum((w["end"] - w["start"]).total_seconds() / 60 for w in windows) * len(technicians)
    used = sum(usage.values())
    counts = dict(sorted(Counter(t["status"] for t in tasks).items()))
    return {
        "as_of": stamp(as_of), "horizon_end": stamp(horizon),
        "method": "greedy_priority_then_earliest_fit",
        "priority_rule": "Просрочка → нарушение SLO → критичность → срок → ID узла",
        "requires_approval": True,
        "summary": {"total": len(tasks), "counts": counts,
                    "capacity_minutes": capacity, "allocated_minutes": used,
                    "utilization_pct": used / capacity * 100 if capacity else 0},
        "window_usage": [{"window_id": w["id"], "capacity_minutes": (w["end"]-w["start"]).total_seconds()/60*len(technicians),
                          "allocated_minutes": usage[w["id"]]} for w in windows],
        "tasks": tasks,
    }
