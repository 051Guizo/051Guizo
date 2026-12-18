"""Júpiter • conversa local com Ollama. Apenas biblioteca padrão."""
import os
import socket
import sqlite3
from datetime import date, timedelta
from tkinter import simpledialog
from conversas import Store
from painel import Painel, set_window_icon
from formato import render
import json
import threading
import queue
import http.client
import tkinter as tk
from tkinter import messagebox
from pathlib import Path

MODEL = "qwen2.5:1.5b"
HOME = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "JupiterAI"
FILE = HOME / "historico.json"
NICK = os.getenv("JUPITER_APELIDO", "Gui")[:32]
SYSTEM = (f"Você é Júpiter, assistente pessoal de {NICK}. Responda em português brasileiro "
          "com clareza e simpatia. Use tu e expressões gaúchas com naturalidade. "
          "Não invente fatos. Você só conversa por texto, sem acesso a arquivos, programas ou internet.")
BG, PANEL, GREEN, TEXT, DIM = "#0b1516", "#152627", "#72e4af", "#eff9f6", "#bbd4cf"

def request(path, payload=None, timeout=5, stream=False, job=None):
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=timeout)
    try:
        body = json.dumps(payload).encode() if payload is not None else None
        conn.request("POST" if body else "GET", "/api/"+path, body, {"Content-Type":"application/json"})
        if job:
            job.sock = conn.sock
            if job.cancelled:
                return
        r = conn.getresponse()
        if r.status != 200:
            raise RuntimeError(r.read().decode(errors="replace")[:350])
        for line in r if stream else [r.read()]:
            if job and job.cancelled:
                return
            item = json.loads(line)
            if item.get("error"):
                raise RuntimeError(item["error"])
            yield item
    finally:
        conn.close()

def context(history, question):
    recent = []
    budget = 4200 - len(question)
    for i in range(len(history)-2, -1, -2):
        pair = history[i:i+2]
        budget -= sum(len(m["content"]) for m in pair)
        if budget < 0:
            break
        recent = pair + recent
    return [{"role":"system","content":SYSTEM}, *recent, {"role":"user","content":question}]

def load():
    if not FILE.exists():
        return []
    h = json.loads(FILE.read_text(encoding="utf-8"))
    if not isinstance(h,list) or len(h)%2 or not all(
        isinstance(m,dict) and m.get("role")==("user","assistant")[i%2]
        and isinstance(m.get("content"),str) for i,m in enumerate(h)):
        raise ValueError("Histórico inválido")
    return h

class Job:
    def __init__(self, action):
        self.action = action
        self.sock = None
        self.cancelled = False

    def cancel(self):
        self.cancelled = True
        if self.sock:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

def worker(action, messages, emit, job):
    try:
        if action == "check":
            models = next(request("tags"))["models"]
            emit("ready" if any(m.get("name")==MODEL for m in models) else "missing","")
        elif action == "pull":
            for item in request("pull", {"model":MODEL,"stream":True}, 300, True):
                status = item.get("status","")
                if item.get("total"):
                    status = f'Baixando modelo • {100*item.get("completed",0)/item["total"]:.0f}%'
                emit("progress",status)
                if status == "success":
                    emit("ready","")
                    return
            raise RuntimeError("Download interrompido. Tente novamente.")
        else:
            data = dict(model=MODEL, messages=messages, stream=True, keep_alive="3m",
                        options={"num_ctx":3072,"num_predict":650,"temperature":0.55})
            answer = ""
            for item in request("chat",data,240,True,job):
                chunk = item.get("message",{}).get("content","")
                if chunk:
                    answer += chunk
                    emit("chunk",chunk)
                if item.get("done") and answer.strip():
                    emit("answer",answer)
                    return
            raise RuntimeError("Resposta incompleta. Tente novamente.")
    except (OSError,http.client.HTTPException) as exc:
        emit("error",f"Confira se o Ollama está aberto e tente novamente.\n{exc}")
    except Exception as exc:
        emit("error",str(exc))

from functools import lru_cache
from math import hypot, exp

@lru_cache(maxsize=36)
def glass_pixels(w,h,primary,hover,pressed,focused,background=BG):
    """Superfície em PPM com bordas suavizadas, sem depender de Pillow."""
    bg=bytes.fromhex(background[1:])
    pad=max(2,round(h*.065))
    radius=h/2-pad
    base=(91,210,161) if primary else (24,51,50)
    buf=bytearray()
    for y in range(h):
        dy=y+.5-h/2
        v=(dy+radius)/(2*radius)
        light=28*exp(-max(0,v)*8)+13*v*v+(9 if hover else 0)-(15 if pressed else 0)
        for x in range(w):
            dx=max(abs(x+.5-w/2)-(w-h)/2,0)
            d=radius-hypot(dx,dy)
            if d < -2.1:
                buf.extend(bg)
                continue
            u=x/w
            # Reflexos diagonais em lados opostos da borda.
            beam=max(0,1-abs(u+.20*v-.23)*3.2)**2
            rim=max(0,1-abs(u-.74)*3.3)**2
            shine=(24 if primary else 16)*beam+10*rim*v
            shine+=max(0,1-abs(v-.14+.10*u)*12)*max(0,1-u*1.7)*18
            shine+=max(0,1-abs(v-.91)*10)*rim*15
            edge=max(0,min(1,1.45-d))
            border=27+max(0,1-v)*33+beam*75+rim*v*74
            if focused:
                border+=47
            glow=light+shine+border*edge
            opacity=max(0,min(1,d+.5))
            if focused and -2<d<-.65:
                glow=95
                opacity=.48
            for k,factor in enumerate((.85,1,.98)):
                val=max(0,min(255,base[k]+glow*factor))
                buf.append(round(bg[k]+(val-bg[k])*opacity))
    return f"P6\n{w} {h}\n255\n".encode()+buf

class GlassButton:
    """Botão em cápsula com clique, foco por Tab e ativação por teclado."""
    def __init__(self,parent,title,command,primary=False,background=BG):
        self.background=background
        self.disabled=False
        self.canvas=c=tk.Canvas(parent,bg=background,bd=0,highlightthickness=0,
                                takefocus=True,cursor="hand2",width=1,height=1)
        self.title,self.command,self.primary=title,command,primary
        self.font=("Segoe UI",-14,"bold")
        self.width=self.height=0
        self.hover=self.pressed=self.focused=False
        self.pending=None
        c.bind("<Enter>",lambda e:self.change("hover",True))
        c.bind("<Leave>",lambda e:self.change("hover",False))
        c.bind("<FocusIn>",lambda e:self.change("focused",True))
        c.bind("<FocusOut>",lambda e:self.change("focused",False))
        c.bind("<ButtonPress-1>",self.down)
        c.bind("<ButtonRelease-1>",self.up)
        for key in ("<Return>","<space>","<KP_Enter>"):
            c.bind(key,self.activate)

    def focus_set(self):
        self.canvas.focus_set()

    def activate(self,event):
        if not self.disabled:
            self.command()
        return "break"

    def inside(self,event):
        h,w=self.height,self.width
        return hypot(max(0,abs(event.x-w/2)-(w-h)/2),event.y-h/2)<=h*.46

    def down(self,event):
        if not self.disabled and self.inside(event):
            self.focus_set()
            self.change("pressed",True)

    def up(self,event):
        fire=self.pressed and self.inside(event)
        self.change("pressed",False)
        if fire and not self.disabled:
            self.command()

    def change(self,name,value):
        setattr(self,name,value)
        self.schedule()

    def config(self,text=None,font=None,command=None,state=None):
        if command is not None:
            self.command=command
        if state is not None:
            self.disabled=state=="disabled"
            if self.disabled:
                self.pressed=False
            self.canvas.config(cursor="arrow" if self.disabled else "hand2",takefocus=not self.disabled)
        if text is not None:
            self.title=text
        if font:
            self.font=font
        self.schedule()

    def place(self,**layout):
        self.width,self.height=layout["width"],layout["height"]
        self.canvas.place(**layout)
        self.schedule()

    def schedule(self):
        if self.height>=12 and self.width>=self.height and self.pending is None:
            self.pending=self.canvas.after_idle(self.draw)

    def draw(self):
        self.pending=None
        w,h=self.width,self.height
        if h<12 or w<h:
            return
        c=self.canvas
        pixels=glass_pixels(w,h,self.primary and not self.disabled,self.hover and not self.disabled,
                            self.pressed,self.focused and not self.disabled,self.background)
        self.surface=tk.PhotoImage(master=c,data=pixels,format="PPM")
        c.delete("all")
        c.create_image(0,0,anchor="nw",image=self.surface)
        c.create_text(w/2,h/2+int(self.pressed),text=self.title,font=self.font,
                      fill="#93aca6" if self.disabled else "#062b21" if self.primary else "#f0fff9")


CHAT="#102324"
RAIL="#122a29"
INPUT="#173532"

def glass_frame(c,w,h,px,base,focused=False):
    """Contorno luminoso com interior uniforme para leitura."""
    c.delete("rim")
    if min(w,h)<12:
        return
    radius=min(px(24),w/2-1,h/2-1)
    def layer(i,tint):
        x,y=i,i
        X,Y=w-i,h-i
        r=max(1,radius-i)
        c.create_polygon(x+r,y,X-r,y,X,y,X,y+r,X,Y-r,X,Y,X-r,Y,
                         x+r,Y,x,Y,x,Y-r,x,y+r,x,y,
                         smooth=True,splinesteps=28,fill=tint,outline="",tags="rim")
    layer(0,GREEN if focused else "#436b62")
    thickness=max(1,px(1))
    depth=min(px(10),int(radius)-1)
    rgb=bytes.fromhex(base[1:])
    for i in range(thickness,depth+1):
        strength=(1-i/depth)**3*(.32 if focused else .16)
        layer(i,"#%02x%02x%02x"%tuple(round(a+(b-a)*strength) for a,b in zip(rgb,(120,218,185))))
    if w>radius*3:
        c.create_line(radius,thickness/2,w*.40,thickness/2,
                      fill="#b2ffdb" if focused else "#82ac9e",width=thickness,tags="rim")
        c.create_line(w*.70,h-thickness,w-radius,h-thickness,
                      fill="#4e8976" if focused else "#355f57",width=thickness,tags="rim")

class Panel:
    def __init__(self,parent,px,base,width=1):
        self.px,self.color=px,base
        self.frame=tk.Canvas(parent,bg=BG,highlightthickness=0,bd=0,width=width,height=1)
        self.inner=tk.Frame(self.frame,bg=base)
        self.inner.pack(fill="both",expand=True,padx=px(13),pady=px(12))
        self.focused=False
        self.frame.bind("<Configure>",lambda e:self.redraw(e.width,e.height))

    def redraw(self,w,h):
        glass_frame(self.frame,w,h,self.px,self.color,self.focused)

    def focus(self,value):
        self.focused=value
        self.redraw(self.frame.winfo_width(),self.frame.winfo_height())

class ScrollTrack:
    def __init__(self,parent,widget,px,bg):
        self.widget,self.px=widget,px
        self.c=tk.Canvas(parent,width=px(10),height=1,bg=bg,bd=0,highlightthickness=0,cursor="hand2")
        self.c.pack(side="right",fill="y")
        self.start,self.end,self.offset=0.,1.,0.
        self.c.bind("<Configure>",lambda e:self.paint())
        self.c.bind("<Button-1>",self.press)
        self.c.bind("<B1-Motion>",self.drag)
        self.c.bind("<MouseWheel>",lambda e:widget.yview_scroll(-3 if e.delta>0 else 3,"units"))
        widget.configure(yscrollcommand=self.set)

    def set(self,a,b):
        self.start,self.end=float(a),float(b)
        self.paint()

    def bounds(self):
        h=max(1,self.c.winfo_height())
        size=min(h,max(self.px(24),h*(self.end-self.start)))
        travel=max(0,h-size)
        top=travel*self.start/max(1e-9,1-self.end+self.start)
        return top,size,travel

    def paint(self):
        self.c.delete("all")
        top,size,travel=self.bounds()
        if travel>0:
            x=self.px(5)
            self.c.create_line(x,top+self.px(3),x,top+size-self.px(3),
                               fill="#508879",width=self.px(5),capstyle="round")

    def press(self,e):
        top,size,_=self.bounds()
        self.offset=e.y-top if top<=e.y<=top+size else size/2
        self.drag(e)

    def drag(self,e):
        _,_,travel=self.bounds()
        if travel:
            ratio=min(1,max(0,(e.y-self.offset)/travel))
            self.widget.yview_moveto(ratio*(1-self.end+self.start))

class App:
    def __init__(self, root):
        self.root = root
        self.updates=Painel(self)
        root.title(f"Júpiter {self.updates.version}   •   Conversa local")
        scale = root.winfo_fpixels("1i") / 96
        px = self.px = lambda n: round(n * scale)
        w = min(px(1050), int(root.winfo_screenwidth() * .93))
        h = min(px(730), int(root.winfo_screenheight() * .84))
        root.geometry(f"{w}x{h}")
        root.minsize(min(w,px(530)), min(h,px(440)))
        root.configure(bg=BG)
        root.option_add("*Font","{Segoe UI} 11")
        self.events = queue.Queue()
        self.job = None
        self.ready = False
        self.drafts = {}
        self.partial = ""
        try:
            self.store = Store(HOME,load)
            rows = self.store.rows()
            key = self.store.get("active")
            self.key = int(key) if key else None
            if self.key not in [row[0] for row in rows]:
                self.key = None
            self.history = self.store.read(self.key)
            self.size = int(self.store.get("size",12))
        except (ValueError,OSError,sqlite3.Error) as exc:
            messagebox.showerror("Histórico indisponível",f"{exc}\nConfira os arquivos em {HOME}.")
            root.destroy()
            return
        root.report_callback_exception = self.failure
        root.protocol("WM_DELETE_WINDOW",self.close)

        def btn(parent,title,fn,side="left",accent=False):
            widths={"☰":40,"⚙":40,"⌂  Início":86,"+ Nova conversa":150,"A+":43,"A−":43,
                    "Enviar  ↑":106,"Verificar":134,"Renomear":109,"Excluir":87}
            b=GlassButton(parent,title,fn,accent,parent.cget("bg"))
            b.width=px(widths[title])
            b.height=px(40 if accent else 36)
            b.canvas.config(width=b.width,height=b.height)
            b.canvas.pack(side=side,padx=px(3),pady=px(2))
            b.config(font=("Segoe UI",-px(14),"bold"))
            return b
        def line(parent,bg=BG):
            f=tk.Frame(parent,bg=bg)
            f.pack(fill="x",padx=px(10),pady=px(3))
            return f

        top=self.top=line(root)
        btn(top,"☰",self.toggle)
        self.home_btn=btn(top,"⌂  Início",self.show_home)
        btn(top,"⚙",self.updates.open,"right")
        self.new=btn(top,"+ Nova conversa",lambda:self.select(None),"right",True)
        btn(top,"A+",lambda:self.zoom(1),"right")
        btn(top,"A−",lambda:self.zoom(-1),"right")
        self.body=tk.Frame(root,bg=BG)
        self.body.pack(fill="both",expand=True)
        self.history_panel=Panel(self.body,px,RAIL,px(260))
        self.side=self.history_panel.frame
        self.side.pack_propagate(False)
        rail=self.history_panel.inner
        tk.Label(rail,text="HISTÓRICO",fg=DIM,bg=RAIL,font=("Segoe UI",10,"bold")).pack(anchor="w",padx=px(14),pady=px(12))
        controls=tk.Frame(rail,bg=RAIL)
        controls.pack(side="bottom",pady=px(8))
        self.rename_btn=btn(controls,"Renomear",self.rename)
        self.delete_btn=btn(controls,"Excluir",self.delete)
        self.list=tk.Listbox(rail,bg=RAIL,fg=TEXT,bd=0,highlightthickness=0,
            selectbackground="#265047",selectforeground=GREEN,activestyle="none",
            exportselection=False,font=("Segoe UI",10))
        self.history_scroll=ScrollTrack(rail,self.list,px,RAIL)
        self.list.pack(fill="both",expand=True,padx=px(3))
        self.list.bind("<<ListboxSelect>>",self.choose)
        self.main=tk.Frame(self.body,bg=BG)
        self.hint=tk.Label(self.main,bg=BG,fg=DIM,font=("Segoe UI",9))
        self.hint.pack(side="bottom",pady=px(4))
        self.composer=Panel(self.main,px,INPUT)
        self.composer.frame.pack(side="bottom",fill="x",padx=px(10),pady=(px(8),0))
        box=self.composer.inner
        self.submit=btn(box,"Enviar  ↑",self.send,"right",True)
        self.entry=tk.Text(box,height=2,bg=INPUT,fg=TEXT,insertbackground=GREEN,wrap="word",
                           highlightthickness=0,bd=0,padx=px(6),pady=px(2),undo=True,
                           selectbackground="#306855",selectforeground=TEXT)
        self.entry.pack(fill="x",expand=True)
        self.entry.bind("<FocusIn>",lambda e:self.composer.focus(True))
        self.entry.bind("<FocusOut>",lambda e:self.composer.focus(False))
        self.entry.bind("<Return>",self.enter)
        self.composer.frame.bind("<Button-1>",lambda e:self.entry.focus_set())
        self.conversation=Panel(self.main,px,CHAT)
        self.conversation.frame.pack(fill="both",expand=True,padx=px(10))
        area=self.conversation.inner
        bar=line(area,CHAT)
        self.check=btn(bar,"Verificar",lambda:self.start("check"),"right")
        self.status=tk.Label(bar,bg=CHAT,fg=GREEN,font=("Segoe UI",10),anchor="w")
        self.status.pack(fill="both",expand=True)
        self.title=tk.Label(area,bg=CHAT,fg=TEXT,anchor="w",font=("Segoe UI",12,"bold"))
        self.title.pack(fill="x",padx=px(6))
        tk.Frame(area,height=px(1),bg="#285048").pack(fill="x",padx=px(6),pady=px(6))
        self.chat=tk.Text(area,bg=CHAT,fg=TEXT,wrap="word",bd=0,padx=px(8),pady=px(4),
                          highlightthickness=0,spacing2=px(4),state="disabled",
                          selectbackground="#306855",selectforeground=TEXT)
        self.chat_scroll=ScrollTrack(area,self.chat,px,CHAT)
        self.chat.pack(fill="both",expand=True)
        self.chat.tag_configure("user",foreground="#b5ebd4",spacing1=px(16),spacing3=px(5),justify="right",rmargin=px(12))
        self.chat.tag_configure("question",foreground="#e0fff0",spacing1=px(8),spacing3=px(8),
                                lmargin1=px(45),lmargin2=px(45),rmargin=px(12),justify="right")
        self.chat.tag_configure("assistant",foreground=GREEN,spacing1=px(12),spacing3=px(5))
        self.chat.tag_configure("code",background="#172d2d",lmargin1=px(10),lmargin2=px(10))
        self.chat.tag_configure("mono",foreground=GREEN,background=PANEL)
        self.chat.tag_configure("quote",foreground=DIM,lmargin1=px(14),lmargin2=px(14))
        self.chat.tag_configure("lang",foreground=GREEN,background="#254340")
        self.chat.tag_configure("head",spacing1=px(6),spacing3=px(3))
        self.chat.tag_configure("copy",foreground="#94bdb2",spacing1=px(6),spacing3=px(12))
        self.chat.tag_bind("copy","<Enter>",lambda e:self.chat.config(cursor="hand2"))
        self.chat.tag_bind("copy","<Leave>",lambda e:self.chat.config(cursor="xterm"))
        self.chat.tag_bind("copy","<Button-1>",self.copy_at)
        self.zoom(None)
        for key,delta in (("plus",1),("equal",1),("minus",-1),("0",0),("KP_Add",1),("KP_Subtract",-1)):
            root.bind("<Control-"+key+">",lambda event,d=delta:self.zoom(d))
        root.bind("<Escape>",lambda e:self.stop())
        root.bind("<Control-n>",lambda e:self.select(None))
        self.build_home()
        self.narrow=None
        self.resize(w)
        root.bind("<Configure>",lambda e:self.resize(e.width) if e.widget==root else None)
        self.refresh()
        self.draw()
        self.show_home()
        self.start("check")
        root.after(50,self.poll)
        root.after(3000,self.updates.automatic)

    def build_home(self):
        px=self.px
        self.on_home=False
        self.waiting=None
        self.home=tk.Frame(self.root,bg=BG)
        self.sky=tk.Canvas(self.home,bg=BG,highlightthickness=0,bd=0)
        self.sky.place(relwidth=1,relheight=1)
        self.sky.bind("<Configure>",self.paint_home)
        self.shortcuts=[]
        def action(title,command,primary=False):
            return GlassButton(self.home,title,command,primary)
        self.begin=action("Nova conversa   →",lambda:self.launch(),True)
        self.resume=action("Continuar conversa",self.continue_chat)
        self.prefs=action("⚙  Ajustes",self.updates.open)
        self.prompts=[
            ("✎   Escrever","Me ajuda a escrever um texto sobre "),
            ("≡   Organizar","Me ajuda a organizar em etapas o seguinte projeto: "),
            ("‹/›   Programar","Me ajuda a entender este código e sugere melhorias:\n"),
        ]
        for label,prompt in self.prompts:
            self.shortcuts.append(action(label,lambda s=prompt:self.launch(s)))
        self.root.bind("<Control-Home>",lambda e:self.show_home())

    def show_home(self):
        if self.job and self.job.action!="check":
            self.hint.config(text="Conclua a operação ou interrompa a resposta para voltar ao início.")
            return
        self.on_home=True
        self.top.pack_forget()
        self.body.pack_forget()
        self.home.pack(fill="both",expand=True)
        rows=self.store.rows()
        self.resume_key=self.key or (rows[0][0] if rows else None)
        if self.resume_key or self.entry.get("1.0","end-1c").strip():
            self.resume.config(text="Voltar ao rascunho" if self.entry.get("1.0","end-1c").strip() else "Continuar conversa")
        else:
            self.resume.config(text="Como usar")
        self.begin.focus_set()

    def leave_home(self):
        self.waiting=None
        if self.on_home:
            self.on_home=False
            self.home.pack_forget()
            self.top.pack(fill="x",padx=self.px(10),pady=self.px(5))
            self.body.pack(fill="both",expand=True)
            self.layout(not self.narrow)
        self.entry.focus_set()

    def continue_chat(self):
        if self.entry.get("1.0","end-1c").strip():
            self.leave_home()
            return
        if self.job or not self.resume_key or self.key==self.resume_key:
            if not self.resume_key and not self.entry.get("1.0","end-1c").strip():
                messagebox.showinfo("Primeiros passos","Escolhe Nova conversa ou um atalho. Edita o texto e aperta Enter. O menu ☰ mostra o histórico. Usa Início para voltar aqui.")
                return
            self.leave_home()
        else:
            self.select(self.resume_key)

    def launch(self,prompt=""):
        if self.job:
            self.waiting=prompt
            self.begin.config(text="Aguarde…")
            return
        if self.key and self.drafts.get(None,"").strip():
            if not messagebox.askyesno("Novo chat","Descartar o rascunho de nova conversa?"):
                return
            self.drafts.pop(None,None)
        self.select(None)
        if not self.on_home and prompt:
            self.entry.insert("1.0",prompt)
            self.entry.mark_set("insert","end-1c")

    def paint_home(self,event):
        c=self.sky
        c.delete("all")
        px=self.px
        w,h=event.width,event.height
        if w<10 or h<10:
            return
        cx=w//2
        compact=h<px(570) or w<px(660)
        unit=min(px(1_000)/1000,w/510,h/425)
        def u(n):
            return max(1,round(n*unit))
        def label(x,y,s,size,color=TEXT,bold=False,anchor="center"):
            c.create_text(x,y,text=s,fill=color,anchor=anchor,
                font=("Segoe UI",-u(size),"bold" if bold else "normal"))
        cy=round(h*.25)
        radius=min(u(72),round(h*.10))
        import math
        # Halo discreto atrás do planeta, em harmonia com as cápsulas.
        for i in range(32,0,-1):
            a=(1-i/32)**2
            rr=radius*(1+1.15*i/32)
            color="#%02x%02x%02x"%(11+int(4*a),21+int(36*a),22+int(26*a))
            c.create_oval(cx-rr,cy-rr,cx+rr,cy+rr,fill=color,outline="")
        for i in range(42):
            x=(i*199+31)%w
            y=(i*83+9)%max(1,int(h*.385))
            d=u(1.8) if i%6==0 else 1
            if x>w-u(150) and y<u(55):
                continue
            c.create_oval(x-d,y-d,x+d,y+d,fill="#406b61" if i%4 else "#7bb9a0",outline="")
        def orbit(start,end,color,width):
            points=[]
            for degree in range(start,end+1,4):
                a=math.radians(degree)
                x=radius*1.78*math.cos(a)
                y=radius*.36*math.sin(a)
                points.extend((cx+x*.96+y*.28,cy-x*.28+y*.96))
            c.create_line(*points,fill=color,width=width,smooth=True)
        orbit(180,360,"#468b79",u(2))
        r=radius
        c.create_oval(cx-r,cy-r,cx+r,cy+r,outline="",fill="#214f49")
        for i in range(-r+1,r):
            a=i/r
            half=math.sqrt(r*r-i*i)
            light=.52-.27*a+.09*math.sin(13*a)+.04*math.cos(32*a)
            color="#%02x%02x%02x"%(int(15+130*light),int(57+180*light),int(61+134*light))
            c.create_line(cx-half,cy+i,cx+half,cy+i,fill=color)
        orbit(0,180,"#12342f",u(6))
        orbit(0,180,"#b0ffdb",u(2))
        x,y=cx+1.35*r,cy-.82*r
        c.create_oval(x-u(4),y-u(4),x+u(4),y+u(4),outline="",fill=GREEN)
        label(u(23),u(28),"J Ú P I T E R    /    "+self.updates.version,12,GREEN,True,"w")
        self.prefs.place(x=w-u(135),y=u(9),width=u(116),height=u(38))
        self.prefs.config(font=("Segoe UI",-u(14),"bold"))
        label(cx,h*.435,"Olá, eu sou a Júpiter.",27 if compact else 38,TEXT,True)
        who=NICK if len(NICK)<=14 else NICK[:13]+"…"
        label(cx,h*.518,f"Como posso te ajudar hoje, {who}?",16 if compact else 19,DIM)
        width=min(w-u(44),u(600))
        gap=u(10)
        for i,b in enumerate((self.begin,self.resume)):
            b.place(x=cx-width//2+i*((width+gap)//2),y=round(.634*h),anchor="w",
                    width=(width-gap)//2,height=min(u(50),round(h*.10)))
            b.config(font=("Segoe UI",-u(15),"bold"))
        label(cx,h*.755,"OU ESCOLHE UM PONTO DE PARTIDA",11,DIM,True)
        for i,b in enumerate(self.shortcuts):
            b.place(x=cx-width//2+i*((width+gap)//3),y=round(.85*h),anchor="w",
                    width=(width-2*gap)//3,height=min(u(45),round(h*.098)))
            b.config(font=("Segoe UI",-u(14),"bold"))
        label(cx,h*.958,"Conversa local   •   Histórico salvo neste computador",12,"#92b3ab")

    def failure(self,kind,exc,tb):
        messagebox.showerror("Júpiter",str(exc))

    def close(self):
        if self.job:
            self.job.cancel()
        self.store.db.close()
        self.root.destroy()

    def resize(self,width):
        narrow=width<self.px(790)
        if self.narrow!=narrow:
            self.narrow=narrow
            self.layout(not narrow)

    def layout(self,visible):
        self.visible=visible
        self.side.pack_forget()
        self.main.pack_forget()
        if visible:
            self.side.pack(side="left",padx=(self.px(10),0),pady=(0,self.px(8)),fill="both" if self.narrow else "y",expand=self.narrow)
        if not visible or not self.narrow:
            self.main.pack(fill="both",expand=True)

    def toggle(self):
        self.layout(not self.visible)

    def zoom(self,delta):
        if delta is not None:
            self.size=max(9,min(20,self.size+delta)) if delta else 12
            self.store.pref("size",self.size)
        n=self.size
        for field in (self.chat,self.entry):
            field.configure(font=("Segoe UI",n))
        for tag in ("assistant","user","lang","copy"):
            self.chat.tag_configure(tag,font=("Segoe UI",max(9,n-2),"bold"))
        for tag in ("code","mono"):
            self.chat.tag_configure(tag,font=("Consolas",max(9,n-1)))
        for tag,size,style in (("head",n+2,"bold"),("strong",n,"bold"),("em",n,"italic")):
            self.chat.tag_configure(tag,font=("Segoe UI",size,style))
        self.help()
        return "break"

    def help(self):
        self.hint.config(text=f"Enter envia    •    Shift + Enter pula linha    •    {self.size} pt")

    def refresh(self):
        self.ids=[]
        self.list.delete(0,"end")
        self.title.config(text="Nova conversa")
        last=None
        today=date.today()
        for key,title,stamp in self.store.rows():
            day=date.fromisoformat(stamp[:10])
            if day!=last:
                label="Hoje" if day==today else "Ontem" if day==today-timedelta(days=1) else day.strftime("%d/%m/%Y")
                self.list.insert("end","  "+label.upper())
                self.list.itemconfig(len(self.ids),fg=GREEN)
                self.ids.append(None)
                last=day
            if key==self.key:
                self.title.config(text=title)
            self.list.insert("end","  "+(title[:25]+"…" if len(title)>26 else title))
            self.ids.append(key)
        self.highlight()
        self.buttons()

    def highlight(self):
        self.list.selection_clear(0,"end")
        if self.key and self.key in self.ids:
            i=self.ids.index(self.key)
            self.list.selection_set(i)
            self.list.see(i)

    def buttons(self):
        busy=self.job is not None
        for btn in (self.rename_btn,self.delete_btn):
            btn.config(state="disabled" if busy or not self.key else "normal")
        for btn in (self.new,self.check):
            btn.config(state="disabled" if busy else "normal")
        chat=busy and self.job.action=="chat"
        self.entry.config(state="disabled" if chat else "normal")
        self.submit.config(text="Parar" if chat else "Enviar  ↑",command=self.stop if chat else self.send,
                           state="normal" if chat or (self.ready and not busy) else "disabled")

    def choose(self,event):
        sel=self.list.curselection()
        if not sel:
            return
        key=self.ids[sel[0]]
        if key is None or self.job:
            self.highlight()
        else:
            self.select(key)

    def select(self,key):
        if self.job:
            return
        if self.key or key:
            self.drafts[self.key]=self.entry.get("1.0","end-1c")
        elif self.entry.get("1.0","end-1c").strip() and not messagebox.askyesno("Novo chat","Descartar o rascunho atual?"):
            return
        else:
            self.drafts.pop(None,None)
        self.leave_home()
        self.key=key
        self.store.pref("active",key or "")
        self.history=self.store.read(key)
        self.entry.delete("1.0","end")
        self.entry.insert("1.0",self.drafts.get(key,""))
        self.entry.edit_reset()
        self.refresh()
        self.draw()
        if self.narrow:
            self.layout(False)
        self.entry.focus_set()

    def rename(self):
        title=simpledialog.askstring("Renomear conversa","Novo título",initialvalue=self.title.cget("text"),parent=self.root)
        if title and title.strip():
            self.store.rename(self.key,title)
            self.refresh()

    def delete(self):
        if messagebox.askyesno("Excluir conversa","Excluir esta conversa deste computador? Essa ação não pode ser desfeita."):
            old=self.key
            self.store.remove(old)
            self.select(None)
            self.drafts.pop(old,None)

    def write(self,text,tag="text"):
        self.chat.insert("end",text,tag)

    def copy_at(self,event):
        for tag in self.chat.tag_names(f"@{event.x},{event.y}"):
            if tag.startswith("btn_"):
                self.copy(self.history[-100:][int(tag[4:])]["content"])
                return "break"

    def copy(self,value):
        self.root.clipboard_clear()
        self.root.clipboard_append(value)
        self.hint.config(text="Resposta copiada")
        self.root.after(1600,self.help)

    def draw(self):
        self.chat.config(state="normal")
        self.chat.delete("1.0","end")
        for tag in self.chat.tag_names():
            if tag.startswith("btn_"):
                self.chat.tag_delete(tag)
        if not self.history:
            self.write("✦   JÚPITER\n","assistant")
            self.write("Escreve tua mensagem abaixo. Usa Shift + Enter pra pular uma linha.\n")
        for i,m in enumerate(self.history[-100:]):
            value=m["content"]
            if m["role"]=="user":
                self.write(NICK.upper()+"\n","user")
                self.write(value+"\n","question")
            else:
                self.write("✦   JÚPITER\n","assistant")
                render(value,self.write)
                tag=f"btn_{i}"
                self.write("⧉  Copiar resposta",("copy",tag))
                self.write("\n")
        self.chat.config(state="disabled")
        self.chat.see("end")
        self.help()

    def enter(self,event):
        if not event.state & 1:
            self.send()
            return "break"

    def send(self):
        if not self.ready or self.job:
            return
        q=self.entry.get("1.0","end-1c").strip()
        if not q:
            return
        if len(q)>2400:
            messagebox.showinfo("Mensagem longa","Envie até 2.400 caracteres por vez.")
            return
        self.question=q
        self.partial=""
        self.chat.config(state="normal")
        self.write(NICK.upper()+"\n","user")
        self.write(q+"\n","question")
        self.write("✦   JÚPITER\n","assistant")
        self.chat.config(state="disabled")
        self.chat.see("end")
        self.start("chat",context(self.history,q))

    def start(self,task,messages=None):
        if self.job:
            return
        self.job=job=Job(task)
        self.buttons()
        self.status.config(text={"chat":"Pensando…","check":"Verificando Ollama…","pull":"Iniciando download…"}[task])
        if task=="chat":
            self.animate(job,0)
        def emit(k,v):
            self.events.put((job,k,v))
        threading.Thread(target=worker,args=(task,messages,emit,job),daemon=True).start()

    def animate(self,job,i):
        if job is self.job and not self.partial:
            self.status.config(text="Pensando"+"."*(1+i%3))
            self.root.after(350,lambda:self.animate(job,i+1))

    def stop(self):
        if self.job and self.job.action=="chat":
            self.job.cancel()
            self.job=None
            self.buttons()
            self.status.config(text="●  Local    ·    "+MODEL)
            if self.partial.strip():
                self.finish(self.partial+"\n\n*Resposta interrompida.*")
            else:
                self.draw()
            self.hint.config(text="Resposta interrompida")

    def finish(self,answer):
        history=self.history+[dict(role="user",content=self.question),dict(role="assistant",content=answer)]
        key=self.store.put(self.key,history)
        self.drafts.pop(self.key,None)
        self.key=key
        self.history=history
        self.entry.delete("1.0","end")
        self.entry.edit_reset()
        self.refresh()
        self.draw()
        self.entry.focus_set()

    def poll(self):
        self.root.after(50,self.poll)
        for _ in range(100):
            try:
                job,k,v=self.events.get_nowait()
            except queue.Empty:
                return
            if job is not self.job:
                continue
            if k=="chunk":
                self.partial+=v
                self.status.config(text="Respondendo…")
                self.chat.config(state="normal")
                self.write(v)
                self.chat.config(state="disabled")
                self.chat.see("end")
                continue
            if k=="progress":
                self.status.config(text=v)
                continue
            self.job=None
            self.begin.config(text="Nova conversa   →")
            self.ready=k in ("ready","answer")
            self.check.config(text="Verificar",command=lambda:self.start("check"))
            self.buttons()
            if k=="error":
                self.draw()
                self.status.config(text="Confira o Ollama")
                if not self.on_home:
                    messagebox.showwarning("Conexão com o Ollama",v)
            elif k=="missing":
                self.status.config(text="Modelo ausente • "+MODEL)
                self.check.config(text="Baixar modelo",command=lambda:self.start("pull"))
            else:
                self.status.config(text="●  Local    ·    "+MODEL)
                if k=="answer":
                    self.finish(v)
                if not self.on_home:
                    self.entry.focus_set()
            if self.waiting is not None:
                requested,self.waiting=self.waiting,None
                if self.on_home:
                    self.launch(requested)

if __name__=="__main__":
    # Tell Windows to render at system DPI before creating any Tk window.
    if os.name == "nt":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            ctypes.windll.user32.SetProcessDPIAware()
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("JupiterAI.Desktop.Local")
        except (AttributeError,OSError):
            pass
    window=tk.Tk()
    set_window_icon(window)
    App(window)
    window.mainloop()
