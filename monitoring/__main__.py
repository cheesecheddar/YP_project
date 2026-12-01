import argparse
import html
import json
from pathlib import Path
import sys
from .application import build_report
from .storage import save


def dashboard(report):
    esc = html.escape
    planning_html = ""
    plan = report.get("maintenance_plan")
    if plan:
        labels = {"proposed": "Предложено", "needs_data": "Уточнить данные", "incident_review": "Разобрать отказ",
                  "no_capacity": "Нет свободного окна", "outside_horizon": "За горизонтом"}
        tasks = []
        for task in plan["tasks"]:
            slot = (task["proposed_start"] + " — " + task["proposed_end"]) if task["proposed_start"] else "Не назначено"
            tasks.append("<tr><td>" + esc(task["server_id"]) + "<br><small>" + esc(task["node_name"]) + "</small></td>"
                         + "<td>" + str(task["rank"] or "—") + "</td><td>" + esc(task["due_at"]) + "</td>"
                         + "<td>" + str(task["duration_minutes"]) + " мин</td><td>" + esc(slot) + "</td>"
                         + "<td>" + esc(task["technician_id"] or "—") + "</td><td>" + labels[task["status"]] + "</td>"
                         + "<td>" + esc("; ".join(task["reasons"])) + "</td></tr>")
        summary = plan["summary"]
        planning_html = ("<h1>План профилактического обслуживания узлов</h1>"
            + "<p><strong>Проект плана — требуется подтверждение администратора.</strong> Работы автоматически не запускаются.</p>"
            + "<p>Горизонт: " + esc(plan["as_of"]) + " — " + esc(plan["horizon_end"]) + " (UTC).</p>"
            + f"<p>Предложено работ: {summary['counts'].get('proposed', 0)}; загрузка исполнителей: {summary['allocated_minutes']:g} из {summary['capacity_minutes']:g} мин ({summary['utilization_pct']:.1f} %).</p>"
            + "<p>" + esc(plan["priority_rule"]) + ". Алгоритм выбирает первое подходящее окно и не гарантирует глобально оптимальный график.</p>"
            + "<section><table><thead><tr><th>Узел</th><th>Очередь</th><th>Регламентный срок</th><th>Работа</th><th>Предлагаемое окно</th><th>Исполнитель</th><th>Статус</th><th>Обоснование</th></tr></thead><tbody>"
            + "".join(tasks) + "</tbody></table></section>")
    rows = []
    for r in report["results"]:
        a = r["availability_pct"]
        label = f"{a:.5f} %" if a is not None else (f"{r['availability_lower_pct']:.5f}–{r['availability_upper_pct']:.5f} %" if r['availability_lower_pct'] is not None else "Не определяется")
        rows.append(f"<tr><td>{esc(r['server_id'])}<br><small>{esc(r['name'])}</small></td>"
                    f"<td class='{r['priority'].replace('/', '')}'>{r['priority']}</td><td>{esc(r['state'])}</td>"
                    f"<td>{label}</td><td>{r['downtime_minutes']:.2f}</td><td>{r['unknown_minutes']:.2f}</td>"
                    f"<td>{esc('; '.join(r['reasons']))}</td></tr>")
    return """<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>План профилактического обслуживания узлов</title><style>
body{font:16px system-ui;margin:40px auto;max-width:1250px;padding:0 24px;color:#182b40;background:#f7f9fc}h1{font-size:32px}table{width:100%;border-collapse:collapse;background:white}th,td{padding:18px 12px;border-bottom:1px solid #d3dce7;text-align:left}th{background:#18344e;color:white}small{color:#53657c}.P1{color:#b12020;font-weight:bold}.P2{color:#946000;font-weight:bold}.P3{color:#16733c}footer{margin-top:22px;color:#53657c}section{overflow-x:auto}</style>
""" + planning_html + """<h2>Состояние парка серверов</h2><p>Основание для планирования • ИСППР, вариант 5 • """ + esc(report["window"]["start"]) + " — " + esc(report["window"]["end"]) + """ • UTC</p>
<p>Приоритет формируется по состоянию, свежести данных, SLO и загрузке ресурсов. Решение подтверждает администратор.</p>
<section><table><thead><tr><th>Сервер и проверка</th><th>Приоритет</th><th>Состояние</th><th>Доступность</th><th>Простой, мин</th><th>Нет данных, мин</th><th>Обоснование</th></tr></thead><tbody>""" + "".join(rows) + """</tbody></table></section>
<footer>Доступность рассчитана по объединению интервалов отказа с исключением согласованных окон обслуживания. Отсутствие данных показано диапазоном. Это исторический снимок, а не живая телеметрия.</footer></html>"""


def main(argv=None):
    p = argparse.ArgumentParser(description="Поддержка планирования профилактического обслуживания узлов")
    p.add_argument("--input", required=True)
    p.add_argument("--output", default="results/report.json")
    p.add_argument("--html", default="results/dashboard.html")
    p.add_argument("--db", default="results/monitoring.sqlite3")
    args = p.parse_args(argv)
    try:
        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
        report = build_report(data)
        save(args.db, data, report)
        for path, content in ((args.output,json.dumps(report,ensure_ascii=False,indent=2)),(args.html,dashboard(report))):
            Path(path).parent.mkdir(parents=True,exist_ok=True)
            Path(path).write_text(content,encoding="utf-8")
        if "maintenance_plan" in report:
            plan = report["maintenance_plan"]
            print(f"План профилактики: предложено={plan['summary']['counts'].get('proposed',0)}, загрузка={plan['summary']['utilization_pct']:.1f}%")
            for task in plan["tasks"]:
                print(f"{task['server_id']}: {task['status']}, start={task['proposed_start'] or '—'}, duration={task['duration_minutes']} мин")
        for r in report["results"]:
            value = f"{r['availability_pct']:.5f}%" if r['availability_pct'] is not None else "неопределённость"
            print(f"{r['check_id']}: {r['priority']}, A={value}, D={r['downtime_minutes']:.2f} мин")
        return 0
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print("Ошибка входных данных: " + str(exc),file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
