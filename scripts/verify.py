"""Воспроизводимый запуск и протокол без внешних сервисов."""
import json
from pathlib import Path
import platform
import sqlite3
import subprocess
import sys

root=Path(__file__).resolve().parents[1]
out=root/'evidence'
out.mkdir(exist_ok=True)
commands=[
 [sys.executable,'--version'],
 [sys.executable,'-m','unittest','discover','-s','tests','-v'],
 [sys.executable,'-m','monitoring','--input','data/demo.json'],
]
lines=[f'OS: {platform.system()} {platform.release()}\nPython: {platform.python_version()}\n']
for command in commands:
 r=subprocess.run(command,cwd=root,text=True,capture_output=True)
 lines.append('$ '+' '.join(command)+'\n'+r.stdout+r.stderr+f'Exit code: {r.returncode}\n')
 if r.returncode: raise SystemExit(r.returncode)
(out/'verification.txt').write_text('\n'.join(lines),encoding='utf-8')
db=sqlite3.connect(root/'results/monitoring.sqlite3')
db.execute('PRAGMA foreign_keys=ON')
sql=(root/'sql/demo.sql').read_text(encoding='utf-8')
lines=[]
for statement in sql.split(';'):
 if statement.strip():
  cursor=db.execute(statement)
  lines.append(statement.strip()+';\n'+str(cursor.fetchall())+'\n')
(out/'sql_results.txt').write_text('\n'.join(lines),encoding='utf-8')
with sqlite3.connect(root/'results/backup.sqlite3') as destination: db.backup(destination)
restore=sqlite3.connect(root/'results/backup.sqlite3')
ok=restore.execute('PRAGMA integrity_check').fetchone()[0]
rows=restore.execute('SELECT COUNT(*) FROM service_check').fetchone()[0]
assert ok=='ok' and rows==3
tasks=restore.execute('SELECT COUNT(*) FROM maintenance_task').fetchone()[0]
assert tasks==3
(out/'restore.txt').write_text(f'Backup API SQLite: integrity_check={ok}; service_check rows={rows}; maintenance_task rows={tasks}\n',encoding='utf-8')
print('Проверки завершены; протоколы: evidence/')
