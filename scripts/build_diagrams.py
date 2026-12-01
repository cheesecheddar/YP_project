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
    c=Canvas(1500,1400)
    lanes=[('Администратор планирования',0,800),('Ответственный за узлы',800,700)]
    for title,x,width in lanes:
        c.rect(x+5,5,width-10,1390,width=2);c.text(x+width/2,42,title,27);c.line([(x+5,80),(x+width-5,80)],width=2)
    nodes={};flows=[]
    def event(id,x,y,label,end=False):
        c.circle(x,y,24,end);c.text(x+210 if not end else x,y if not end else y+45,label,23)
        nodes[id]=('endEvent' if end else 'startEvent',label,(x-24,y-24,48,48))
    def task(id,x,y,label,service=False):
        c.rect(x-220,y-45,440,90,fill='#f4f4f4');c.text(x,y,label,25)
        nodes[id]=('serviceTask' if service else 'task',label.replace('\n',' '),(x-220,y-45,440,90))
        if service:c.gear(x-200,y-27)
    def flow(a,b,pts,label=''):
        c.line(pts,arrow=True);flows.append((a,b,label,pts))
        if label:c.text((pts[0][0]+pts[1][0])/2+45,(pts[0][1]+pts[1][1])/2-25,label,23)
    event('start',350,125,'Получен снимок' if proposed else 'Начало планирования')
    task('collect',350,270,'Проверить вход и рассчитать\nисторическую доступность' if proposed else 'Собрать регламенты, сроки\nи сведения об узлах',proposed)
    task('analyze',350,430,'Ранжировать работы\nи подобрать окна' if proposed else 'Сопоставить сроки\nи выбрать работы',proposed)
    c.diamond(350,600);c.text(165,600,'Нужны\nуточнения?',23);nodes['decision']=('exclusiveGateway','Нужны уточнения?',(315,565,70,70))
    task('clarify',1120,600,'Уточнить состояние узлов\nи параметры работ')
    task('resource',1120,800,'Уточнить окна\nи доступность исполнителей')
    task('prepare',350,800,'Показать проект плана\nи причины рекомендаций' if proposed else 'Составить график\nв общей таблице',proposed)
    task('approve',350,1000,'Проверить и согласовать\nпредлагаемые работы')
    task('save',350,1170,'Сохранить предложения\nи обоснования' if proposed else 'Зафиксировать\nсогласованный график',proposed)
    event('end',350,1330,'Проект плана рассмотрен',True)
    flow('start','collect',[(350,149),(350,225)])
    flow('collect','analyze',[(350,315),(350,385)])
    flow('analyze','decision',[(350,475),(350,565)])
    flow('decision','prepare',[(350,635),(350,755)],'Нет')
    flow('decision','clarify',[(385,600),(900,600)],'Да')
    flow('clarify','resource',[(1120,645),(1120,755)])
    flow('resource','analyze',[(1340,800),(1440,800),(1440,430),(570,430)])
    flow('prepare','approve',[(350,845),(350,955)])
    flow('approve','save',[(350,1045),(350,1125)])
    flow('save','end',[(350,1215),(350,1306)])
    c.save(name)
    ns='http://www.omg.org/spec/BPMN/20100524/MODEL';di='http://www.omg.org/spec/BPMN/20100524/DI';dc='http://www.omg.org/spec/DD/20100524/DC';ddi='http://www.omg.org/spec/DD/20100524/DI'
    for p,u in [('bpmn',ns),('bpmndi',di),('dc',dc),('di',ddi)]:E.register_namespace(p,u)
    root=E.Element('{'+ns+'}definitions',id=name,targetNamespace='https://example.invalid/preventive-maintenance')
    process=E.SubElement(root,'{'+ns+'}process',id='process',isExecutable='false');lane_set=E.SubElement(process,'{'+ns+'}laneSet',id='lanes')
    for index,(label,x,width) in enumerate(lanes):
        lane=E.SubElement(lane_set,'{'+ns+'}lane',id='lane'+str(index),name=label)
        for id,(_,_,(nx,ny,nw,nh)) in nodes.items():
            if (nx<800)==(index==0):E.SubElement(lane,'{'+ns+'}flowNodeRef').text=id
    for id,(kind,label,box) in nodes.items():E.SubElement(process,'{'+ns+'}'+kind,id=id,name=label)
    diagram=E.SubElement(root,'{'+di+'}BPMNDiagram',id='diagram');plane=E.SubElement(diagram,'{'+di+'}BPMNPlane',id='plane',bpmnElement='process')
    for i,(_,x,width) in enumerate(lanes):
        shape=E.SubElement(plane,'{'+di+'}BPMNShape',id='lane_di'+str(i),bpmnElement='lane'+str(i),isHorizontal='false');E.SubElement(shape,'{'+dc+'}Bounds',x=str(x),y='0',width=str(width),height='1400')
    for id,(_,_,(x,y,width,height)) in nodes.items():
        shape=E.SubElement(plane,'{'+di+'}BPMNShape',id=id+'_di',bpmnElement=id);E.SubElement(shape,'{'+dc+'}Bounds',x=str(x),y=str(y),width=str(width),height=str(height))
    for i,(a,b,label,pts) in enumerate(flows):
        id='flow'+str(i);E.SubElement(process,'{'+ns+'}sequenceFlow',id=id,sourceRef=a,targetRef=b,name=label)
        edge=E.SubElement(plane,'{'+di+'}BPMNEdge',id=id+'_di',bpmnElement=id)
        for x,y in pts:E.SubElement(edge,'{'+ddi+'}waypoint',x=str(x),y=str(y))
    E.ElementTree(root).write(OUT/(name+'.bpmn'),encoding='utf-8',xml_declaration=True)


def er():
    c=Canvas(1800,1130)
    boxes=[('server',60,60,430,210,'PK id\nname, zone'),
           ('maintenance_policy',650,60,600,255,'PK FK server_id → server.id\nlast_service_at\ninterval_days, duration_minutes'),
           ('maintenance_task',650,550,600,365,'PK id; FK server_id → server.id\ndue_at, duration_minutes, rank, status\nFK window_id → planning_window.id\nFK technician_id → technician.id\nproposed_start, proposed_end\nrequires_approval, reasons_json'),
           ('planning_window',60,550,440,230,'PK id\nstart_at, end_at'),
           ('technician',1370,550,360,195,'PK id')]
    for title,x,y,width,height,content in boxes:
        c.rect(x,y,width,height);c.text(x+width/2,y+35,title,29);c.line([(x,y+65),(x+width,y+65)]);c.text(x+width/2,y+65+(height-65)/2,content,23)
    c.line([(490,165),(650,165)],arrow=True);c.text(568,125,'1 : 0..1',22)
    c.line([(275,270),(275,420),(950,420),(950,550)],arrow=True);c.text(610,385,'1 : N',24)
    c.line([(500,665),(650,665)],arrow=True);c.text(575,625,'1 : N',23)
    c.line([(1370,650),(1250,650)],arrow=True);c.text(1310,610,'1 : N',23)
    c.text(930,1010,'У предложения до назначения window_id и technician_id могут быть NULL.',25)
    c.text(930,1070,'История проверок и таблицы снимка используются как вход для расчёта доступности.',24)
    c.save('er')


def dfd():
    c=Canvas(1500,1100)
    boxes=[(40,70,450,150,'Источник истории узлов\nJSON: проверки и интервалы'),(1010,70,450,150,'Администратор\nрегламенты, окна, исполнители'),
           (500,410,500,180,'1 Поддержать планирование\nпрофилактики'),(50,800,430,150,'D1 SQLite\nузлы, политики и история'),(1010,800,450,150,'D2 Предложения плана\nSQLite, JSON, HTML')]
    for x,y,width,height,label in boxes:c.rect(x,y,width,height,fill='#f4f4f4' if x==500 else 'white');c.text(x+width/2,y+height/2,label,26)
    c.line([(265,220),(265,330),(650,330),(650,410)],arrow=True);c.text(500,285,'история и состояние узлов',23)
    c.line([(1235,220),(1235,335),(860,335),(860,410)],arrow=True);c.text(1060,285,'правила и ограничения',23)
    c.line([(600,590),(600,680),(265,680),(265,800)],arrow=True);c.text(340,645,'согласованный снимок',23)
    c.line([(900,590),(900,680),(1235,680),(1235,800)],arrow=True);c.text(1130,645,'окна, очередь и причины',23)
    c.line([(1460,875),(1480,875),(1480,145),(1460,145)],arrow=True)
    c.text(750,1035,'Администратор рассматривает предложения; выполнение работ остаётся вне компонента.',24)
    c.save('dfd')


def architecture():
    c=Canvas(1500,1040)
    boxes=[(40,70,400,170,'JSON: история узлов,\nрегламенты, окна и ресурсы'),(550,70,400,170,'core.py\nрасчёт доступности'),
           (1060,70,400,210,'planning.py\nочередь и подбор окон\nс обоснованиями'),(1060,500,400,150,'storage.py / SQLite\nполитики и предложения'),
           (550,500,400,180,'CLI / HTTP / HTML\nпроект плана и причины'),(40,500,400,180,'Администратор\nпроверяет и согласовывает')]
    for x,y,width,height,label in boxes:c.rect(x,y,width,height,fill='white');c.text(x+width/2,y+height/2,label,25)
    c.line([(440,155),(550,155)],arrow=True);c.line([(950,155),(1060,155)],arrow=True)
    c.line([(1260,280),(1260,500)],arrow=True);c.text(1350,390,'хранение',22)
    c.line([(1160,280),(1160,380),(750,380),(750,500)],arrow=True);c.text(870,345,'рекомендации и ограничения',23)
    c.line([(550,590),(440,590)],arrow=True)
    c.rect(550,820,910,130,fill='#f4f4f4');c.text(1005,885,'Проверенный Docker-стенд: два HTTP-экземпляра и Nginx\nAnsible формирует конфигурацию балансировщика',25)
    c.line([(750,820),(750,680)],arrow=True)
    c.text(750,1005,'Утверждение и выполнение профилактических работ не автоматизированы.',25)
    c.save('architecture')


if __name__=='__main__':
    bpmn('bpmn_as_is');bpmn('bpmn_to_be',True);er();dfd();architecture()
    print('Созданы пять схем ИСППР и две редактируемые модели BPMN 2.0')
