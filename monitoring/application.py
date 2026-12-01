"""Compose historical availability analysis with preventive-maintenance planning."""
from .core import analyze
from .planning import plan


def build_report(data):
    report = analyze(data)
    if "planning" in data:
        report["maintenance_plan"] = plan(data, report)
    return report
