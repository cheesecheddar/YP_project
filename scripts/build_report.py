"""Patch the preserved user report; keep the five title pages and Word package.

Requires lxml and Pillow, only for document generation. The app uses stdlib.
Run from anywhere. To retain later manual edits, archive a new reference first
and review/update the exact paragraph slots before changing REFERENCE.
"""
from copy import deepcopy
from io import BytesIO
import json
import re
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from lxml import etree as E
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / 'archive/ckss_variant5_before_correction/Горовко_с_титулами.docx'
OUTPUT = ROOT / 'Горовко_с_титулами.docx'
W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
NS = {'w': W, 'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
      'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
      'wp': 'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing'}
def q(name): return '{' + W + '}' + name
def el(name, **attrs):
    node = E.Element(q(name))
    for key, value in attrs.items(): node.set(q(key), str(value))
    return node
def text(node): return ''.join(node.itertext(q('t')))
def props(node, name):
    found = node.find(q(name))
    if found is None:
        found = el(name); node.insert(0, found)
    return found

def set_text(p, value):
    rp = p.find('w:r/w:rPr', NS)
    rp = deepcopy(rp) if rp is not None else None
    # Keep native paragraph properties and all bookmarks, including TOC anchors.
    for child in list(p):
        if child.tag not in (q('pPr'), q('bookmarkStart'), q('bookmarkEnd')): p.remove(child)
    run = el('r')
    if rp is not None: run.append(rp)
    for i, line in enumerate(str(value).split('\n')):
        if i: run.append(el('br'))
        t = el('t'); t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve'); t.text = line; run.append(t)
    p.append(run)

def strip_ids(node):
    for e in node.xpath('.//w:bookmarkStart | .//w:bookmarkEnd', namespaces=NS): e.getparent().remove(e)

with ZipFile(REFERENCE) as z: package = {i.filename: z.read(i.filename) for i in z.infolist()}
root = E.fromstring(package['word/document.xml']); body = root.find(q('body'))
original = list(body)
protected = [E.tostring(e) for e in original[:49]]
report_paragraphs = [e for e in original[49:] if e.tag == q('p')]
slots = {text(p): p for p in report_paragraphs}

def find(prefix):
    found = [p for t, p in slots.items() if t.startswith(prefix)]
    if len(found) != 1: raise ValueError(f'Expected one native paragraph slot: {prefix!r}; got {len(found)}')
    return found[0]

for prefix, replacement in json.loads((ROOT/'scripts/report_content.json').read_text()).items():
    set_text(find(prefix), replacement)

listing_template = deepcopy(original[152])
table_template = deepcopy(original[72])
caption_template = deepcopy(original[71])

def listing(caption, value):
    p = find(caption); target = p.getnext()
    if target.tag != q('tbl'): raise ValueError(caption + ' has no table')
    fresh = deepcopy(listing_template); strip_ids(fresh)
    lp = fresh.find('.//w:p', NS); set_text(lp, value)
    pp = props(lp, 'pPr')
    for name in ('spacing', 'ind', 'jc'):
        for e in pp.findall(q(name)): pp.remove(e)
    pp.extend([el('spacing', before=0, after=0, line=240, lineRule='auto'), el('ind', firstLine=0), el('jc', val='left')])
    for tr in fresh.findall(q('tr')): props(tr, 'trPr').append(el('cantSplit'))
    body.replace(target, fresh)


def table(headers, rows, widths):
    t = deepcopy(table_template); strip_ids(t)
    header = deepcopy(t.find(q('tr')))
    data = deepcopy(t.findall(q('tr'))[1])
    for tr in t.findall(q('tr')): t.remove(tr)
    grid = t.find(q('tblGrid'))
    for c in list(grid): grid.remove(c)
    for width in widths: grid.append(el('gridCol', w=width))
    for index, values in enumerate([headers] + rows):
        tr = deepcopy(header if index == 0 else data)
        trp = props(tr, 'trPr')
        for e in trp.findall(q('trHeight')): trp.remove(e)
        if trp.find(q('cantSplit')) is None: trp.append(el('cantSplit'))
        if index == 0 and trp.find(q('tblHeader')) is None: trp.append(el('tblHeader'))
        cell_model = deepcopy(tr.find(q('tc')))
        for c in tr.findall(q('tc')): tr.remove(c)
        for value, width in zip(values, widths):
            c = deepcopy(cell_model); cp = props(c,'tcPr')
            cp.find(q('tcW')).set(q('w'),str(width))
            for e in cp.findall(q('gridSpan')): cp.remove(e)
            # Restore complete borders even if using a split source table.
            borders = cp.find(q('tcBorders'))
            for edge in ('top','bottom','left','right'):
                e = borders.find(q(edge))
                if e is None: e = el(edge); borders.append(e)
                e.set(q('val'),'single'); e.set(q('sz'),'4'); e.set(q('color'),'000000')
            p = c.find(q('p'))
            for other in list(c):
                if other.tag not in (q('tcPr'), q('p')): c.remove(other)
            for other in c.findall(q('p'))[1:]: c.remove(other)
            set_text(p, value)
            pp = props(p,'pPr')
            for name in ('spacing','ind','jc'):
                for e in pp.findall(q(name)): pp.remove(e)
            pp.extend([el('spacing',before=0,after=0,line=240,lineRule='auto'), el('ind',firstLine=0), el('jc',val='center' if index == 0 else 'left')])
            for run in p.findall(q('r')):
                rp = props(run,'rPr')
                for name in ('rFonts','sz','b','bCs'):
                    for e in rp.findall(q(name)):rp.remove(e)
                rp.extend([el('rFonts', ascii='Times New Roman', hAnsi='Times New Roman'),el('sz',val=24),el('b',val=1 if index == 0 else 0)])
            tr.append(c)
        t.append(tr)
    return t

def replace_table(index, headers, rows, widths): body.replace(original[index],table(headers, rows, widths))
def insert_table_after(p, title, headers, rows, widths):
    caption = deepcopy(caption_template); strip_ids(caption); set_text(caption,title)
    p.addnext(caption); caption.addnext(table(headers,rows,widths))

terms = [
('Preventive maintenance','Профилактическое обслуживание — плановые работы для снижения риска отказа.'),
('Maintenance policy','Регламент — дата последней работы, периодичность и длительность следующей.'),
('Due date','Регламентный срок следующей профилактики.'),
('Maintenance window','Окно обслуживания — доступный временной интервал для целой работы.'),
('Resource','Ресурс — исполнитель с ограниченной доступностью.'),
('Capacity','Вместимость — доступное число минут исполнителей в окнах.'),
('Constraint','Ограничение — условие допустимости назначения работы.'),
('Priority rule','Правило очереди — просрочка, нарушение SLO, критичность, срок, ID.'),
('Greedy heuristic','Жадная эвристика — последовательный выбор допустимого варианта без гарантии оптимума.'),
('Explainability','Объяснимость — сохранение причин очереди и выбора окна.'),
('Approval','Утверждение — подтверждение предложения администратором до выполнения.'),
('SLA','Service Level Agreement — соглашение об уровне обслуживания.'),
('SLO','Service Level Objective — целевое значение показателя обслуживания.'),
('Availability','Доступность — доля учитываемого времени работоспособности проверки.'),
('Downtime interval','Интервал простоя — подтверждённые границы недоступности.'),
('Transaction','Транзакция — согласованная фиксация или отмена группы изменений БД.'),
('Container','Контейнер — изолированная среда запуска приложения.'),
('Backup','Резервная копия — сохранённое состояние данных для восстановления.')]
replace_table(57,['Термин','Перевод и краткое объяснение'],terms,[2551,7087])
replace_table(72,['Характеристика','Содержание'],[
('Цель','Подготовить объяснимый проект профилактики с учётом сроков и ресурса.'),
('Вход','Узлы, история проверок, регламенты, доступные окна, исполнители.'),
('Выход','Очередь и предлагаемые окна работ; причины назначения или блокировки.'),
('Участники','Администратор планирования, ответственный за узлы, владелец сервиса.'),
('Начало и окончание','Начало периода планирования; рассмотрение и сохранение проекта графика.'),
('Операции','Проверка данных, расчёт срока, ранжирование, подбор окна, согласование.'),
('Ограничения','Работа целиком в окне; нет пересечений исполнителя; неизвестное состояние уточняется.'),
('Критерии качества','Воспроизводимая очередь, явные ограничения, причины и необходимость утверждения.')],[2551,7087])
insert_table_after(find('Сущность run хранит'), 'Таблица 2.1 — Учебные регламенты профилактики',
 ['Узел','Последнее обслуживание, UTC','Период, суток','Работа, мин','Следующий срок, UTC'],[
 ['app-01','20.08.2026 22:00','30','90','19.09.2026 22:00'],
 ['db-01','03.09.2026 22:00','30','60','03.10.2026 22:00'],
 ['backup-01','01.08.2026 22:00','30','45','31.08.2026 22:00']],[1250,2500,1400,1300,3188])
replace_table(142,['Каталог или файл','Назначение','Статус'],[
['variant.json','Точное назначение варианта ИСППР','Сверено с листом ИСППР, строка 6'],
['monitoring/','Доступность, планировщик, SQLite, CLI, HTTP','Выполнено и проверено'],
['data/, tests/','История, регламенты, ресурс; 36 тестов','Выполнено и проверено'],
['diagrams/','AS-IS, TO-BE, ER, DFD, компоненты','Переработано для планирования'],
['evidence/, results/','Протоколы и проект плана','Фактические результаты'],
['compose*.yaml, deploy/loadbalancing/','Docker, Ansible, Nginx','Проверено 01.12.2026'],
['sql/postgresql_proposal.sql','Расширение схемы для PostgreSQL','Проект для последующей проверки']],[2800,4038,2800])
replace_table(155,['Группа','Ожидаемое поведение','Итог'],[
['Контрольный план','Две работы; 150 мин; backup-01 без назначения','Пройдено'],
['Очередь','Просроченная работа рассматривается первой','Пройдено'],
['Вместимость','90 мин в первом окне; 60 мин во втором','Пройдено']],[2500,5738,1400])
replace_table(157,['Группа','Ожидаемое поведение','Итог'],[
['Границы и ресурсы','Точное заполнение, несколько исполнителей, нет пересечений','Пройдено'],
['Блокирующие условия','needs_data, incident_review и no_capacity вместо неверного назначения','Пройдено'],
['Горизонт и вход','outside_horizon; отклонены неверные даты, ссылки и длительности','Пройдено'],
['Детерминированность','Перестановка входных записей не меняет план','Пройдено'],
['Доступность','Пересечения, исключения, неизвестное время, часовые пояса, N/A','Пройдено'],
['Хранилище','Повторный импорт, внешние ключи, восстановление трёх задач','Пройдено'],
['CLI и HTTP','Сохранение файлов, план в HTML/JSON, готовность, HEAD','Пройдено']],[2500,5738,1400])
insert_table_after(find('Фактический демонстрационный вывод:'),'Таблица 3.3 — Полученный проект плана профилактики',
 ['Узел / очередь','Статус','Предложенное окно, UTC','Ресурс / мин','Обоснование'],[
 ['app-01 / 1','proposed','01.10.2026 22:00–23:30','admin-1 / 90','Просрочка; нарушение SLO; требуется утверждение'],
 ['db-01 / 2','proposed','02.10.2026 22:00–23:00','admin-1 / 60','Не помещается в остаток первого окна'],
 ['backup-01 / —','needs_data','Не назначено','— / 45','Нужно уточнить состояние и полноту наблюдений']],[1500,1500,2800,1500,2338])
replace_table(185,['Операция','AS-IS','TO-BE'],[
['Сбор регламентов','Ручная общая таблица','Один проверенный входной снимок'],
['Определение очереди','Ручное сопоставление сроков','Явные основания и воспроизводимый порядок'],
['Подбор окон','Ручная проверка занятости','Целая работа в свободном интервале ресурса'],
['Недостаток данных','Возможное назначение без уточнения','Отдельный статус и причина блокировки'],
['Утверждение','Решение администратора','Решение администратора по объяснимому проекту'],
['Сохранение','Таблица и заметки','SQLite, JSON, HTML и вход для повторения']],[2500,3500,3638])

listing('Листинг 1.1', '$ docker compose -f compose.yaml run --rm -T --no-deps analyzer pwd\n/app')
listing('Листинг 1.2', '$ docker compose -f compose.yaml run --rm -T --no-deps analyzer \\\n  ls -1 data\ndemo.json')
listing('Листинг 3.2', '$ docker compose -f compose.yaml run --rm -T --no-deps analyzer\n'+(ROOT/'evidence/docker_analyzer_output.txt').read_text().strip())
listing('Листинг А.1', 'Контейнер: Linux/aarch64, Python 3.12.16, UID 10001\n$ python3 -m unittest discover -s tests -v\nRan 36 tests\nOK\nDocker: passed=true; maintenance_planning=true')
listing('Листинг Б.1', "SELECT server_id, status, proposed_start, technician_id\nFROM maintenance_task ORDER BY rank IS NULL, rank;\napp-01    | proposed   | 2026-10-01T22:00:00Z | admin-1\ndb-01     | proposed   | 2026-10-02T22:00:00Z | admin-1\nbackup-01 | needs_data | NULL                 | NULL")
# A selected excerpt, identified as such; the full genuine log remains evidence.
set_text(find('Листинг В.1'), 'Листинг В.1 — Фрагмент проверки; полный запуск — 36 тестов')
log = (ROOT/'evidence/verification.txt').read_text()
lines = [line for line in log.splitlines() if line.startswith('test_') and 'test_planning.' in line]
listing('Листинг В.1', '\n'.join(line.split(' (')[0]+' ... ok' for line in lines[:9])+'\n...\nRan 36 tests\nOK')
listing('Листинг В.2', (ROOT/'evidence/docker_analyzer_output.txt').read_text().strip())
listing('Листинг Г.1', 'for rank, task in enumerate(candidates, 1):\n' + '\n'.join('    '+line for line in [
    'duration = timedelta(minutes=task["duration_minutes"])',
    'options = [',
    '    (free[w["id"], t], t, w)',
    '    for w in windows for t in technicians',
    '    if free[w["id"], t] + duration <= w["end"]',
    ']',
    'if not options:',
    '    task["status"] = "no_capacity"',
    '    # Добавление объяснения пропущено в этом фрагменте.',
    '    continue',
    'start, technician, window = min(',
    '    options, key=lambda x: (x[0], x[1], x[2]["id"]))',
]))
# Keep small native tables and their captions together, including policy inputs.
for t in list(body)[49:]:
    if t.tag != q('tbl'): continue
    ps=t.findall('.//w:p',NS)
    for p in ps[:-1]:
        pp=props(p,'pPr')
        if pp.find(q('keepNext')) is None:pp.append(el('keepNext'))
    # The final paragraph must end the chain.
    for e in props(ps[-1],'pPr').findall(q('keepNext')):e.getparent().remove(e)
# Keep each drawing with its caption, without changing its size or role.
for p in report_paragraphs:
    if p.find('.//w:drawing',NS) is not None:
        pp=props(p,'pPr')
        if pp.find(q('keepNext')) is None:pp.append(el('keepNext'))
# Avoid a single final TOC entry stranded on its second page; retain font/spacing.
for p in body.findall('.//w:sdtContent/w:p',NS):
    h=p.find(q('hyperlink'))
    if h is not None and text(h).startswith('ПРИЛОЖЕНИЯ'):
        props(p,'pPr').append(el('pageBreakBefore'))

# Replace only the five report images. JPEG title assets and relationships stay intact.
rels = E.fromstring(package['word/_rels/document.xml.rels'])
relationships = {e.get('Id'):e.get('Target') for e in rels}
images={}
image_names=iter(['bpmn_as_is','er','dfd','bpmn_to_be','architecture'])
for p in original[49:]:
    for drawing in p.findall('.//w:drawing',NS):
        blip=drawing.find('.//a:blip',NS)
        if blip is None:continue
        target=relationships[blip.get('{'+NS['r']+'}embed')]
        if not target.lower().endswith('.png'):continue
        name=next(image_names); data=(ROOT/'diagrams'/f'{name}.png').read_bytes()
        images['word/'+target]=data
        width,height=Image.open(BytesIO(data)).size
        ext=drawing.find('.//wp:extent',NS); cx=int(ext.get('cx')); cy=round(cx*height/width); ext.set('cy',str(cy))
        for aext in drawing.findall('.//a:xfrm/a:ext',NS):aext.set('cy',str(cy))
assert len(images)==5

# Keep every bibliographic entry on one page.
for prefix, p in slots.items():
    if re.match(r'^\d+\. ', prefix):
        pp=props(p,'pPr')
        if pp.find(q('keepLines')) is None:pp.append(el('keepLines'))

# Existing TOC keeps its native field, hyperlinks and bookmark targets.
page_file=ROOT/'scripts/report_pages.json'
pages=json.loads(page_file.read_text()) if page_file.exists() else {}
for p in body.findall('.//w:sdtContent/w:p',NS):
    hyperlink=p.find(q('hyperlink'))
    if hyperlink is None:continue
    instr=hyperlink.find('.//w:instrText',NS)
    texts=hyperlink.findall('.//w:t',NS)
    if instr is None or 'PAGEREF' not in (instr.text or '') or not texts:continue
    label=''.join(t.text or '' for t in texts[:-1])
    if label in pages:texts[-1].text=str(pages[label])

assert [E.tostring(e) for e in list(body)[:49]]==protected, 'Title XML changed'
assert len(root.findall('.//{http://schemas.openxmlformats.org/officeDocument/2006/math}oMath')) >= 3
package['word/document.xml']=E.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)
package.update(images)
with ZipFile(OUTPUT,'w',ZIP_DEFLATED) as z:
    for name,data in package.items():z.writestr(name,data)
print(f'Updated {OUTPUT.name}: {len(images)} diagrams; title pages and all other package parts preserved')
