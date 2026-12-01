"""Построение точных учебных схем и редактируемых исходников SVG/BPMN."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import html
import math
import xml.etree.ElementTree as E

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'diagrams'
OUT.mkdir(exist_ok=True)
FONT='/System/Library/Fonts/Supplemental/Arial.ttf'


class Canvas:
    def __init__(self,w,h):
        self.w,self.h=w,h
        self.im=Image.new('RGB',(w,h),'white');self.d=ImageDraw.Draw(self.im)
        self.svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><rect width="100%" height="100%" fill="white"/>']
    def rect(self,x,y,w,h,fill='white',width=3):
        self.d.rounded_rectangle((x,y,x+w,y+h),radius=12,fill=fill,outline='black',width=width)
        self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="black" stroke-width="{width}"/>')
    def line(self,pts,width=3,arrow=False):
        self.d.line(pts,fill='black',width=width)
        self.svg.append('<polyline points="'+' '.join(f'{x},{y}' for x,y in pts)+f'" fill="none" stroke="black" stroke-width="{width}"/>')
        if arrow:
            x,y=pts[-1];a=math.atan2(y-pts[-2][1],x-pts[-2][0]);r=13
            q=[(x,y),(x-r*math.cos(a-.45),y-r*math.sin(a-.45)),(x-r*math.cos(a+.45),y-r*math.sin(a+.45))]
            self.d.polygon(q,fill='black');self.svg.append('<polygon points="'+' '.join(f'{xx},{yy}' for xx,yy in q)+'"/>')
    def text(self,x,y,text,size=24):
        lines=text.split('\n');font=ImageFont.truetype(FONT,size)
        for i,t in enumerate(lines):
            yy=y+(i-(len(lines)-1)/2)*(size+8)
            self.d.text((x,yy),t,font=font,fill='black',anchor='mm')
            self.svg.append(f'<text x="{x}" y="{yy}" dominant-baseline="central" text-anchor="middle" font-family="Arial" font-size="{size}">{html.escape(t)}</text>')
    def circle(self,x,y,r,end=False):
        self.d.ellipse((x-r,y-r,x+r,y+r),outline='black',fill='white',width=6 if end else 3)
        self.svg.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="white" stroke="black" stroke-width="{6 if end else 3}"/>')
    def gear(self,x,y):
        pts=[]
        for i in range(32):
            angle=2*math.pi*i/32;radius=11 if i%4 in (0,1) else 8
            pts.append((x+radius*math.cos(angle),y+radius*math.sin(angle)))
        self.d.polygon(pts,fill='white',outline='black',width=2)
        self.d.ellipse((x-3,y-3,x+3,y+3),fill='white',outline='black',width=2)
        self.svg.append('<polygon points="'+' '.join(f'{a},{b}' for a,b in pts)+'" fill="white" stroke="black" stroke-width="2"/>')
        self.svg.append(f'<circle cx="{x}" cy="{y}" r="3" fill="white" stroke="black" stroke-width="2"/>')
    def diamond(self,x,y,text='×'):
        pts=[(x,y-35),(x+35,y),(x,y+35),(x-35,y)]
        self.d.polygon(pts,fill='white',outline='black',width=3)
        self.svg.append('<polygon points="'+' '.join(f'{a},{b}' for a,b in pts)+'" fill="white" stroke="black" stroke-width="3"/>');self.text(x,y,text,33)
    def save(self,name):
        self.im.save(OUT/(name+'.png'));(OUT/(name+'.svg')).write_text(''.join(self.svg)+'</svg>',encoding='utf-8')


def bpmn(name,proposed=False):
    c=Canvas(1500,1300)
    lanes=[('Сервис мониторинга' if proposed else 'Дежурный администратор',0,800),('Ответственный специалист',800,700)]
    for title,x,w in lanes:
        c.rect(x+5,5,w-10,1290,width=2);c.text(x+w/2,42,title,27);c.line([(x+5,80),(x+w-5,80)],width=2)
    nodes={};flows=[]
    def event(id,x,y,label,end=False):
        c.circle(x,y,25,end);c.text(x if end else x+220,y+52 if end else y,label,24);nodes[id]=('endEvent' if end else 'startEvent',label,(x-25,y-25,50,50))
    def task(id,x,y,label,service=False):
        c.rect(x-220,y-48,440,96,fill='#f4f4f4');c.text(x,y,label,27);nodes[id]=('serviceTask' if service else 'task',label.replace('\n',' '),(x-220,y-48,440,96))
        if service:c.gear(x-200,y-29)
    def gate(id,x,y,label):
        c.diamond(x,y);c.text(x-185,y,'Есть\nотклонение?',24);nodes[id]=('exclusiveGateway',label,(x-35,y-35,70,70))
    def flow(a,b,pts,label=''):
        c.line(pts,arrow=True);flows.append((a,b,label,pts))
        if label:
            if pts[0][1]==pts[1][1]:c.text((pts[0][0]+pts[1][0])/2,pts[0][1]-30,label,24)
            else:c.text(pts[0][0]+65,(pts[0][1]+pts[1][1])/2,label,24)
    event('start',360,135,'Поступили данные' if proposed else 'Начало проверки')
    task('collect',360,280,'Проверить и нормализовать\nснимок событий' if proposed else 'Открыть журналы\nи проверить серверы',proposed)
    task('analyze',360,435,'Объединить интервалы\nи рассчитать доступность' if proposed else 'Сопоставить записи\nи вычислить простой',proposed)
    gate('decision',360,590,'Есть отклонение?')
    task('report',360,1010,'Сохранить JSON, БД\nи сводный отчёт' if proposed else 'Записать результат\nв общую таблицу',proposed)
    event('end',360,1190,'Отчёт готов',True)
    task('register',1135,590,'Проверить обоснование\nи подтвердить приоритет' if proposed else 'Получить сообщение\nи уточнить инцидент')
    task('repair',1135,780,'Диагностировать\nи устранить причину')
    task('verify',1135,1010,'Проверить восстановление\nи дополнить журнал')
    flow('start','collect',[(360,160),(360,232)])
    flow('collect','analyze',[(360,328),(360,387)])
    flow('analyze','decision',[(360,483),(360,555)])
    flow('decision','report',[(360,625),(360,962)],'Нет')
    flow('decision','register',[(395,590),(915,590)],'Да')
    flow('register','repair',[(1135,638),(1135,732)])
    flow('repair','verify',[(1135,828),(1135,962)])
    flow('verify','report',[(915,1010),(580,1010)])
    flow('report','end',[(360,1058),(360,1165)])
    c.save(name)
    ns='http://www.omg.org/spec/BPMN/20100524/MODEL';di='http://www.omg.org/spec/BPMN/20100524/DI';dc='http://www.omg.org/spec/DD/20100524/DC';ddi='http://www.omg.org/spec/DD/20100524/DI'
    for p,u in [('bpmn',ns),('bpmndi',di),('dc',dc),('di',ddi)]:E.register_namespace(p,u)
    root=E.Element('{'+ns+'}definitions',id=name,targetNamespace='https://example.invalid/fleet')
    process=E.SubElement(root,'{'+ns+'}process',id='process',isExecutable='false')
    lane_set=E.SubElement(process,'{'+ns+'}laneSet',id='lanes')
    for index,(label,x,w) in enumerate(lanes):
        lane=E.SubElement(lane_set,'{'+ns+'}lane',id='lane'+str(index),name=label)
        for id,(_,_,(nx,ny,nw,nh)) in nodes.items():
            if (nx<800)==(index==0):E.SubElement(lane,'{'+ns+'}flowNodeRef').text=id
    for id,(kind,label,box) in nodes.items():E.SubElement(process,'{'+ns+'}'+kind,id=id,name=label)
    diagram=E.SubElement(root,'{'+di+'}BPMNDiagram',id='diagram');plane=E.SubElement(diagram,'{'+di+'}BPMNPlane',id='plane',bpmnElement='process')
    for i,(_,x,w) in enumerate(lanes):
        shape=E.SubElement(plane,'{'+di+'}BPMNShape',id='lane_di'+str(i),bpmnElement='lane'+str(i),isHorizontal='false');E.SubElement(shape,'{'+dc+'}Bounds',x=str(x),y='0',width=str(w),height='1300')
    for id,(_,_,(x,y,w,h)) in nodes.items():
        shape=E.SubElement(plane,'{'+di+'}BPMNShape',id=id+'_di',bpmnElement=id);E.SubElement(shape,'{'+dc+'}Bounds',x=str(x),y=str(y),width=str(w),height=str(h))
    for i,(a,b,label,pts) in enumerate(flows):
        id='flow'+str(i);E.SubElement(process,'{'+ns+'}sequenceFlow',id=id,sourceRef=a,targetRef=b,name=label)
        edge=E.SubElement(plane,'{'+di+'}BPMNEdge',id=id+'_di',bpmnElement=id)
        for x,y in pts:E.SubElement(edge,'{'+ddi+'}waypoint',x=str(x),y=str(y))
    E.ElementTree(root).write(OUT/(name+'.bpmn'),encoding='utf-8',xml_declaration=True)


def er():
    c=Canvas(1600,1150)
    boxes=[('server',70,70,410,200,'PK id\nname\nzone'),('service_check',590,70,430,265,'PK id\nFK server_id → server.id\nname, criticality, slo'),('observation',1110,465,440,265,'PK id\nFK check_id → service_check.id\nat, status\ncpu_pct, memory_pct'),('interval',70,465,440,265,'PK id\nFK check_id → service_check.id\nkind, start_at, end_at'),('result',590,800,430,200,'PK FK check_id\npayload'),('run',1110,840,440,230,'PK id\nstart_at, end_at\nsource_json')]
    for title,x,y,w,h,body in boxes:
        c.rect(x,y,w,h);c.text(x+w/2,y+35,title,30);c.line([(x,y+65),(x+w,y+65)]);c.text(x+w/2,y+65+(h-65)/2,body,24)
    c.line([(480,170),(590,170)],arrow=True);c.text(535,135,'1 : N',24)
    c.line([(670,335),(670,395),(290,395),(290,465)],arrow=True);c.text(500,365,'1 : N',24)
    c.line([(950,335),(950,395),(1330,395),(1330,465)],arrow=True);c.text(1150,365,'1 : N',24)
    c.line([(805,335),(805,800)],arrow=True);c.text(865,670,'1 : 0..1',24)
    c.text(810,1080,'Один файл БД — один снимок периода. run хранит исходный JSON для повторного расчёта.',24)
    c.save('er')


def dfd():
    c=Canvas(1500,1100)
    for x,y,w,h,label in [(40,70,450,130,'Источник учебных событий\nJSON снимок'),(1010,70,450,130,'Администратор\nпроверяет вывод'),(520,400,460,180,'1 Анализ состояния\nи доступности'),(50,800,430,150,'D1 Реестр и интервалы\nSQLite'),(1010,800,450,150,'D2 Отчёты\nJSON и HTML')]:
        c.rect(x,y,w,h,fill='#f5f5f5' if x==520 else 'white');c.text(x+w/2,y+h/2,label,29)
    c.line([(265,200),(265,340),(750,340),(750,400)],arrow=True);c.text(550,275,'события, SLO, ресурсы',24)
    c.line([(1235,200),(1235,335),(980,335),(980,435)],arrow=True);c.text(1050,275,'правила и окна работ',24)
    c.line([(600,580),(600,690),(265,690),(265,800)],arrow=True);c.text(365,650,'согласованный снимок',24)
    c.line([(900,580),(900,690),(1235,690),(1235,800)],arrow=True);c.text(1130,650,'оценки и обоснования',24)
    c.line([(1460,870),(1480,870),(1480,135),(1460,135)],arrow=True);c.text(750,1035,'Администратор читает отчёт и принимает решение',24)
    c.save('dfd')


def architecture():
    c=Canvas(1500,1230)
    c.text(750,40,'ПРОВЕРЕНО ЛОКАЛЬНО',30)
    for x,y,w,h,label in [(35,100,390,130,'data/demo.json\n3 сервера и 3 проверки'),(550,100,400,130,'Python анализатор\nпроверки и расчёт'),(1080,100,385,130,'SQLite + JSON + HTML\nснимок результатов')]:c.rect(x,y,w,h);c.text(x+w/2,y+h/2,label,25)
    c.line([(425,165),(550,165)],arrow=True);c.line([(950,165),(1080,165)],arrow=True)
    c.line([(30,285),(1470,285)],width=2);c.text(750,335,'ПРОЕКТ РАЗВИТИЯ ДЛЯ LINUX',30)
    boxes=[(40,410,400,140,'Узлы инфраструктуры\nnode exporter / проверки'),(550,410,400,140,'Prometheus\nсбор метрик'),(1060,410,400,140,'Alertmanager\nуведомления'),(550,690,400,140,'Адаптер событий\nJSON контракт анализатора'),(40,970,400,140,'PostgreSQL\nдолговременный учёт'),(550,970,400,140,'Анализатор по таймеру\nsystemd или контейнер'),(1060,970,400,140,'Статический отчёт\nвнутренняя публикация')]
    for x,y,w,h,label in boxes:c.rect(x,y,w,h,fill='#f4f4f4');c.text(x+w/2,y+h/2,label,25)
    c.line([(440,480),(550,480)],arrow=True);c.line([(950,480),(1060,480)],arrow=True)
    c.line([(750,550),(750,690)],arrow=True);c.text(915,620,'API / экспорт событий',22)
    c.line([(750,830),(750,970)],arrow=True)
    c.line([(550,1040),(440,1040)],arrow=True);c.line([(950,1040),(1060,1040)],arrow=True)
    c.text(750,1185,'Адаптер, PostgreSQL интеграция, сбор метрик и публикация — последующие работы',24)
    c.save('architecture')


if __name__=='__main__':
    bpmn('bpmn_as_is');bpmn('bpmn_to_be',True);er();dfd();architecture()
    print('Созданы пять схем PNG, SVG и две модели BPMN 2.0')
