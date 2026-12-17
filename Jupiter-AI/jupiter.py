"""Júpiter • conversa local com Ollama. Apenas biblioteca padrão."""
import os
import socket
import sqlite3
from datetime import date, timedelta
from tkinter import simpledialog
from conversas import Store
from painel import Painel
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
            b=tk.Button(parent,text=title,command=fn,relief="flat",bd=0,
                bg=GREEN if accent else "#203636",fg=BG if accent else TEXT,
                font=("Segoe UI",10,"bold"),cursor="hand2",activebackground="#aeffda",
                activeforeground=BG,disabledforeground="#77918c",padx=px(10),pady=px(6))
            b.pack(side=side,padx=px(3),pady=px(4))
            return b
        def line(parent,bg=BG):
            f=tk.Frame(parent,bg=bg)
            f.pack(fill="x",padx=px(10),pady=px(3))
            return f

        top=line(root)
        btn(top,"☰",self.toggle)
        tk.Label(top,text="Júpiter",font=("Segoe UI",17,"bold"),bg=BG,fg=GREEN).pack(side="left",padx=px(8))
        btn(top,"⚙",self.updates.open,"right")
        self.new=btn(top,"+ Nova conversa",lambda:self.select(None),"right",True)
        btn(top,"A+",lambda:self.zoom(1),"right")
        btn(top,"A−",lambda:self.zoom(-1),"right")
        self.body=tk.Frame(root,bg=BG)
        self.body.pack(fill="both",expand=True)
        self.side=tk.Frame(self.body,bg=PANEL,width=px(255))
        self.side.pack_propagate(False)
        tk.Label(self.side,text="CONVERSAS",fg=DIM,bg=PANEL,font=("Segoe UI",10,"bold")).pack(anchor="w",padx=px(14),pady=px(12))
        controls=tk.Frame(self.side,bg=PANEL)
        controls.pack(side="bottom",pady=px(8))
        self.rename_btn=btn(controls,"Renomear",self.rename)
        self.delete_btn=btn(controls,"Excluir",self.delete)
        sb=tk.Scrollbar(self.side)
        sb.pack(side="right",fill="y")
        self.list=tk.Listbox(self.side,bg=PANEL,fg=TEXT,bd=0,highlightthickness=0,
            selectbackground="#265047",selectforeground=GREEN,activestyle="none",
            exportselection=False,yscrollcommand=sb.set,font=("Segoe UI",10))
        self.list.pack(fill="both",expand=True,padx=px(8))
        sb.configure(command=self.list.yview)
        self.list.bind("<<ListboxSelect>>",self.choose)
        self.main=tk.Frame(self.body,bg=BG)
        bar=line(self.main)
        self.check=btn(bar,"Verificar",lambda:self.start("check"),"right")
        self.status=tk.Label(bar,bg=BG,fg=GREEN,font=("Segoe UI",10),anchor="w")
        self.status.pack(fill="both",expand=True)
        self.title=tk.Label(self.main,bg=BG,fg=TEXT,anchor="w",font=("Segoe UI",12,"bold"))
        self.title.pack(fill="x",padx=px(16))
        self.hint=tk.Label(self.main,bg=BG,fg=DIM,font=("Segoe UI",9))
        self.hint.pack(side="bottom",pady=px(5))
        box=tk.Frame(self.main,bg=PANEL)
        box.pack(side="bottom",fill="x",padx=px(12),pady=px(4))
        self.submit=btn(box,"Enviar",self.send,"right",True)
        self.entry=tk.Text(box,height=3,bg=PANEL,fg=TEXT,insertbackground=GREEN,wrap="word",
                           bd=0,padx=px(12),pady=px(8),undo=True)
        self.entry.pack(fill="x",expand=True)
        self.entry.bind("<Return>",self.enter)
        area=tk.Frame(self.main,bg=BG)
        area.pack(fill="both",expand=True,padx=px(10),pady=px(4))
        scroll=tk.Scrollbar(area)
        scroll.pack(side="right",fill="y")
        self.chat=tk.Text(area,bg=BG,fg=TEXT,wrap="word",bd=0,padx=px(10),pady=px(8),
                          spacing2=px(4),yscrollcommand=scroll.set,state="disabled")
        self.chat.pack(fill="both",expand=True)
        scroll.config(command=self.chat.yview)
        self.chat.tag_configure("user",foreground=DIM,spacing1=px(12),spacing3=px(5))
        self.chat.tag_configure("assistant",foreground=GREEN,spacing1=px(12),spacing3=px(5))
        self.chat.tag_configure("code",background="#172d2d",lmargin1=px(10),lmargin2=px(10))
        self.chat.tag_configure("mono",foreground=GREEN,background=PANEL)
        self.chat.tag_configure("quote",foreground=DIM,lmargin1=px(14),lmargin2=px(14))
        self.chat.tag_configure("lang",foreground=GREEN,background="#254340")
        self.chat.tag_configure("head",spacing1=px(6),spacing3=px(3))
        self.chat.tag_configure("copy",foreground=GREEN,underline=True)
        self.chat.tag_bind("copy","<Enter>",lambda e:self.chat.config(cursor="hand2"))
        self.chat.tag_bind("copy","<Leave>",lambda e:self.chat.config(cursor="xterm"))
        self.chat.tag_bind("copy","<Button-1>",self.copy_at)
        self.zoom(None)
        for key,delta in (("plus",1),("equal",1),("minus",-1),("0",0),("KP_Add",1),("KP_Subtract",-1)):
            root.bind("<Control-"+key+">",lambda event,d=delta:self.zoom(d))
        root.bind("<Escape>",lambda e:self.stop())
        root.bind("<Control-n>",lambda e:self.select(None))
        self.narrow=None
        self.resize(w)
        root.bind("<Configure>",lambda e:self.resize(e.width) if e.widget==root else None)
        self.refresh()
        self.draw()
        self.start("check")
        root.after(50,self.poll)
        root.after(3000,self.updates.automatic)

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
            self.side.pack(side="left",fill="both" if self.narrow else "y",expand=self.narrow)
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
        self.submit.config(text="Parar" if chat else "Enviar",command=self.stop if chat else self.send,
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
            self.write("JÚPITER\n","assistant")
            self.write(f"Bah, {NICK}! O que vamos fazer hoje?\n")
        for i,m in enumerate(self.history[-100:]):
            value=m["content"]
            if m["role"]=="user":
                self.write(NICK.upper()+"\n","user")
                self.write(value+"\n")
            else:
                self.write("JÚPITER\n","assistant")
                render(value,self.write)
                tag=f"btn_{i}"
                self.write("Copiar resposta",("copy",tag))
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
        self.write(q+"\n")
        self.write("JÚPITER\n","assistant")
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
            self.status.config(text="●  Local    /    "+MODEL)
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
            self.ready=k in ("ready","answer")
            self.check.config(text="Verificar",command=lambda:self.start("check"))
            self.buttons()
            if k=="error":
                self.draw()
                self.status.config(text="Confira o Ollama")
                messagebox.showwarning("Conexão com o Ollama",v)
            elif k=="missing":
                self.status.config(text="Modelo ausente • "+MODEL)
                self.check.config(text="Baixar modelo",command=lambda:self.start("pull"))
            else:
                self.status.config(text="●  Local    /    "+MODEL)
                if k=="answer":
                    self.finish(v)
                self.entry.focus_set()

if __name__=="__main__":
    # Tell Windows to render at system DPI before creating any Tk window.
    if os.name == "nt":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            ctypes.windll.user32.SetProcessDPIAware()
    window=tk.Tk()
    App(window)
    window.mainloop()
