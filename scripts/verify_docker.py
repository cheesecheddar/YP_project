"""Run real Docker/Ansible/Nginx exercises and save their unedited output.

Run on the Mac in the project directory: python3 scripts/verify_docker.py
No successful results are recorded until the corresponding checks actually pass.
"""

from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence"
BASE = ["docker", "compose", "-f", "compose.yaml"]
LB = ["docker", "compose", "-f", "compose.lb.yaml"]


def main():
    EVIDENCE.mkdir(exist_ok=True)
    summary = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "passed": False,
        "checks": {},
        "phases": {},
        "assignment": json.loads((ROOT / "variant.json").read_text(encoding="utf-8")),
    }
    log = (EVIDENCE / "docker_practice.log").open("w", encoding="utf-8")
    stand_started = False
    api1_stopped = False

    def record(message):
        print(message, flush=True)
        log.write(message + "\n")
        log.flush()

    def run(command, timeout=900, include_stderr=False):
        record("$ " + shlex.join(map(str, command)))
        result = subprocess.run(
            list(map(str, command)), cwd=ROOT, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout,
        )
        if result.stdout:
            record(result.stdout.rstrip())
        if result.stderr:
            record(result.stderr.rstrip())
        record("exit_code=" + str(result.returncode))
        if result.returncode:
            raise RuntimeError("Command failed: " + shlex.join(map(str, command)))
        return result.stdout + result.stderr if include_stderr else result.stdout

    def ensure(condition, message):
        if not condition:
            raise RuntimeError(message)

    port = int(os.environ.get("FLEET_HTTP_PORT", "8088"))
    url = f"http://127.0.0.1:{port}"

    def request():
        with urlopen(url + "/api/report", timeout=8) as response:
            payload = json.load(response)
            status = response.status
            instance = response.headers.get("X-Instance-ID")
            upstream = response.headers.get("X-Upstream-Addr")
        ensure(status == 200, "Unexpected HTTP status")
        ensure(instance in ("api1", "api2"), "Missing or invalid replica identification")
        ensure(payload["instance_id"] == instance, "Header and JSON replica IDs differ")
        ensure(payload["report"] == expected_report, "A replica returned different monitoring results")
        return {"status": status, "instance": instance, "upstream": upstream}

    def collect(phase, count=6):
        rows = []
        record(f"\nHTTP phase={phase} requests={count}")
        for i in range(1, count + 1):
            row = request()
            rows.append(row)
            record(f"request={i:02d} status={row['status']} instance={row['instance']} upstream={row['upstream']}")
        counts = dict(sorted(Counter(row["instance"] for row in rows).items()))
        record("counts=" + json.dumps(counts, sort_keys=True))
        summary["phases"][phase] = {"requests": rows, "counts": counts}
        return counts

    try:
        record("Actual Docker practice run: " + summary["started_at"])
        run(["docker", "version"], timeout=30)
        run(BASE + ["config", "--quiet"], timeout=30)
        run(LB + ["config", "--quiet"], timeout=30)
        unit_output = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], timeout=120, include_stderr=True)
        match = re.search(r"Ran (\d+) tests?", unit_output)
        summary["unit_tests"] = int(match.group(1)) if match else None

        run(BASE + ["build", "analyzer"])
        analyzer_output = run(BASE + ["run", "--rm", "-T", "--no-deps", "analyzer"])
        (EVIDENCE / "docker_analyzer_output.txt").write_text(analyzer_output, encoding="utf-8")
        report_output = run(BASE + ["run", "--rm", "-T", "--no-deps", "analyzer", "cat", "/app/results/report.json"])
        expected_report = json.loads(report_output)
        (EVIDENCE / "docker_report.json").write_text(json.dumps(expected_report, ensure_ascii=False, indent=2), encoding="utf-8")
        sys.path.insert(0, str(ROOT))
        from monitoring.application import build_report
        native_report = build_report(json.loads((ROOT / "data/demo.json").read_text(encoding="utf-8")))
        ensure(expected_report == native_report, "Container and native calculations differ")
        summary["checks"]["docker_analyzer"] = True
        maintenance_plan = expected_report.get("maintenance_plan")
        ensure(maintenance_plan is not None, "Missing preventive-maintenance plan for the ИСППР variant")
        ensure(maintenance_plan["summary"]["counts"] == {"needs_data": 1, "proposed": 2}, "Unexpected reference maintenance decisions")
        ensure(maintenance_plan["summary"]["allocated_minutes"] == 150, "Unexpected allocated work duration")
        summary["checks"]["maintenance_planning"] = True
        summary["maintenance_plan"] = maintenance_plan
        environment = run(BASE + ["run", "--rm", "-T", "--no-deps", "analyzer", "python", "-c",
            "import json,os,platform; print(json.dumps(dict(os=platform.system(),architecture=platform.machine(),uid=os.getuid(),python=platform.python_version())))"])
        environment = json.loads(environment)
        ensure(environment["os"] == "Linux" and environment["uid"] == 10001, "Expected Linux and a non-root user")
        summary["container_environment"] = environment
        linux_commands = []
        for suffix in [["pwd"], ["ls", "-1", "data"]]:
            command = BASE + ["run", "--rm", "-T", "--no-deps", "analyzer"] + suffix
            output = run(command)
            linux_commands.append("$ " + shlex.join(command) + "\n" + output.rstrip())
        (EVIDENCE / "linux_practice.txt").write_text("\n".join(linux_commands)+"\n", encoding="utf-8")
        summary["checks"]["linux_commands"] = True

        # Generate the real Nginx configuration using Ansible in a Linux container.
        run(["docker", "build", "-f", "deploy/loadbalancing/Dockerfile.ansible", "-t", "fleet-monitor-ansible:practice", "."])
        ansible = [
            "docker", "run", "--rm", "--network", "none", "--read-only",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
            "--user", f"{os.getuid()}:{os.getgid()}", "--tmpfs", "/tmp:mode=1777",
            "--mount", f"type=bind,source={ROOT / 'deploy'},target=/work/deploy,readonly",
            "--mount", f"type=bind,source={EVIDENCE},target=/out",
            "fleet-monitor-ansible:practice", "ansible-playbook", "-i", "localhost,",
            "/work/deploy/loadbalancing/playbook.yml",
        ]
        run(ansible)
        second_output = run(ansible)
        ensure(re.search(r"changed=0\s+unreachable=0\s+failed=0", second_output) is not None,
               "The second Ansible run was not idempotent")
        generated = EVIDENCE / "nginx.ansible.conf"
        ensure(generated.is_file(), "Ansible did not generate the Nginx configuration")
        shutil.copyfile(generated, ROOT / "deploy/loadbalancing/nginx.conf")
        summary["checks"]["ansible_template_and_idempotence"] = True

        # Only this exercise's compose project is started/stopped.
        stand_started = True
        run(LB + ["up", "-d", "--wait", "--wait-timeout", "90"], timeout=300)
        run(LB + ["exec", "-T", "balancer", "nginx", "-t"], timeout=30)
        run(LB + ["ps"], timeout=30)
        deadline = time.monotonic() + 20
        while True:
            try:
                request()
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.5)
        counts = collect("both_available")
        ensure(counts == {"api1": 3, "api2": 3}, "Six sequential requests were not evenly distributed")
        summary["checks"]["round_robin"] = True

        run(LB + ["stop", "api1"], timeout=45)
        api1_stopped = True
        counts = collect("api1_stopped")
        ensure(counts == {"api2": 6}, "Requests did not fail over to api2")
        summary["checks"]["failover"] = True

        run(LB + ["start", "api1"], timeout=45)
        api1_stopped = False
        restored = set()
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and restored != {"api1", "api2"}:
            row = request()
            restored.add(row["instance"])
            record(f"recovery status={row['status']} instance={row['instance']}")
            if restored != {"api1", "api2"}:
                time.sleep(0.5)
        ensure(restored == {"api1", "api2"}, "Restored api1 did not return to the upstream group")
        summary["checks"]["recovery"] = True
        with urlopen(url + "/", timeout=8) as response:
            html = response.read()
            ensure(response.status == 200 and "Состояние парка серверов" in html.decode(), "Dashboard is unavailable")
        summary["checks"]["dashboard"] = True
        run(["docker", "image", "inspect", "fleet-monitor:practice", "nginx:1.28-alpine", "fleet-monitor-ansible:practice",
             "--format", "{{json .RepoTags}} id={{.Id}} digests={{json .RepoDigests}}"], timeout=30)
        summary["passed"] = True
        summary["url"] = url
        record("\nRESULT: PASS — Docker, Ansible, round-robin, failover and recovery checked.")
        record("Dashboard: " + url)
        record("The practice stand is left running. Stop it with: docker compose -f compose.lb.yaml down")
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
        summary["error"] = str(exc)
        record("\nRESULT: FAIL — " + str(exc))
        if stand_started:
            try:
                if api1_stopped:
                    run(LB + ["start", "api1"], timeout=45)
                run(LB + ["logs", "--no-color", "--tail", "60"], timeout=30)
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as cleanup_error:
                record("Diagnostic error: " + str(cleanup_error))
    finally:
        summary["finished_at"] = datetime.now(timezone.utc).isoformat()
        (EVIDENCE / "docker_practice_summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        log.close()
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
