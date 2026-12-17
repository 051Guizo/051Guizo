"""Configurações do atualizador. Toda interação gráfica ocorre na thread do Tk."""
import os
import sys
import queue
import threading
import tkinter as tk
from tkinter import messagebox, filedialog
import atualizador as up

class Painel:
    def __init__(self,app):
        self.app=app
        self.root=app.root
        self.version=up.manifest()["version"]
        self.win=None
        self.busy=False

    def automatic(self):
        if self.app.store.get("github")=="1" and not self.busy:
            self.check(True)

    def open(self):
        if self.win and self.win.winfo_exists():
            self.win.lift()
            return
        w=self.win=tk.Toplevel(self.root)
        w.title("Configurações • Júpiter")
        w.transient(self.root)
        w.configure(bg="#152627",padx=20,pady=18)
        def label(text):
            l=tk.Label(w,text=text,fg="#e9f9f3",bg="#152627",justify="left",wraplength=390)
            l.pack(anchor="w",pady=5)
            return l
        label("Júpiter   /   "+self.version).config(font=("Segoe UI",15,"bold"))
        label("GitHub   •   "+up.SOURCE+"/"+up.PREFIX+"   ·   main")
        label("Escolha GitHub ou um ZIP salvo no computador. A instalação pede confirmação e cria um backup nesta pasta.")
        self.enabled=tk.IntVar(w,value=int(self.app.store.get("github","0")))
        tk.Checkbutton(w,text="Verificar ao abrir a Júpiter",variable=self.enabled,
            command=lambda:self.app.store.pref("github",self.enabled.get()),
            bg="#152627",fg="#72e4af",selectcolor="#0b1516").pack(anchor="w",pady=6)
        for title,action in (("Verificar no GitHub",self.check),("Instalar atualização local (.zip)",self.local)):
            tk.Button(w,text=title,command=action,bg="#72e4af",fg="#0b1516",bd=0,pady=6).pack(fill="x",pady=4)
        has_backup=bool(up.backups(up.ROOT))
        tk.Button(w,text="Restaurar último backup" if has_backup else "Sem backup nesta pasta",
                  command=self.rollback,state="normal" if has_backup else "disabled",bd=0,pady=6).pack(fill="x",pady=6)
        self.status=label("Consultando…" if self.busy else "Conversas e zoom permanecem no computador.")

    def note(self,msg):
        if self.win and self.win.winfo_exists():
            self.status.config(text=msg)

    def async_call(self,fn,done,quiet=False):
        self.busy=True
        results=queue.Queue()
        def run():
            try:
                results.put((True,fn()))
            except Exception as exc:
                results.put((False,str(exc)))
        def poll():
            if results.empty():
                self.root.after(100,poll)
                return
            self.busy=False
            ok,value=results.get()
            self.note("")
            if ok:
                done(value)
            else:
                self.note(value)
                if not quiet:
                    messagebox.showerror("Atualização",value,parent=self.root)
        threading.Thread(target=run,daemon=True).start()
        self.root.after(100,poll)

    def check(self,quiet=False):
        if self.busy:
            return
        self.note("Consultando o GitHub…")
        def found(result):
            new,fetch,sha=result
            old=up.manifest()
            if up.version(new["version"])<=up.version(old["version"]):
                self.note("Nenhuma versão mais recente disponível.")
                return
            names=[n for n,h in new["files"].items() if h!=old["files"].get(n)]
            self.note("Disponível • "+new["version"])
            prompt=(f'{self.version} → {new["version"]}\nGitHub • {up.SOURCE} • {sha[:10]}\n\n'
                    +new["notes"]+"\n\nArquivos alterados\n"+", ".join(names)+
                    "\n\nInstalar com backup e reiniciar? Rascunhos não enviados serão perdidos.")
            if messagebox.askyesno("Atualização disponível",prompt,parent=self.root):
                self.apply(lambda:up.install(up.ROOT,old,new,fetch))
        self.async_call(up.remote,found,quiet)

    def local(self):
        if self.busy:
            return
        path=filedialog.askopenfilename(parent=self.win,title="Escolha o patch da Júpiter",
                                        filetypes=[("Atualização ZIP","*.zip")])
        if not path or self.busy:
            return
        try:
            old=up.manifest()
            new,fetch=up.local_package(path,old)
        except Exception as exc:
            messagebox.showerror("Pacote local",str(exc),parent=self.win)
            return
        prompt=(f'{self.version} → {new["version"]}\n{path}\n\n'+new["notes"]+
                "\n\nEste pacote contém código executável sem assinatura. Só prossiga se confiar na origem."
                "\nInstalar e reiniciar? Rascunhos não enviados serão perdidos.")
        if messagebox.askyesno("Instalar arquivo local",prompt,parent=self.win):
            self.apply(lambda:up.install(up.ROOT,old,new,fetch))

    def rollback(self):
        if not self.busy and messagebox.askyesno("Restaurar","Voltar ao último backup e reiniciar? Rascunhos serão perdidos.",parent=self.root):
            self.apply(up.restore)

    def apply(self,fn):
        if self.app.job:
            messagebox.showinfo("Aguarde","Conclua a operação atual e tente novamente.")
            return
        dialog=tk.Toplevel(self.root)
        dialog.title("Júpiter")
        dialog.transient(self.root)
        tk.Label(dialog,text="Verificando arquivos e aplicando alterações…",padx=20,pady=25).pack()
        dialog.protocol("WM_DELETE_WINDOW",lambda:None)
        dialog.grab_set()
        self.root.protocol("WM_DELETE_WINDOW",lambda:None)
        self.busy=True
        def safe():
            try:
                fn()
                return None
            except Exception as e:
                return str(e) or "Falha ao instalar."
        def complete(error):
            dialog.destroy()
            self.root.protocol("WM_DELETE_WINDOW",self.app.close)
            if error:
                messagebox.showerror("Atualização cancelada",error,parent=self.root)
                return
            self.app.store.db.close()
            try:
                import subprocess
                subprocess.Popen([sys.executable,str(up.ROOT/"jupiter.py")],cwd=up.ROOT)
                self.root.destroy()
            except OSError:
                messagebox.showinfo("Reiniciar","Abra Iniciar.bat para concluir.")
                self.root.destroy()
        self.async_call(safe,complete)
