"""Configurações do atualizador. Toda interação gráfica ocorre na thread do Tk."""
import os
import sys
import queue
import threading
import tkinter as tk
from tkinter import messagebox, filedialog
import atualizador as up

from pathlib import Path
import subprocess
import struct
import zlib
import math
import tempfile

def planet_png(n):
    """Planeta da tela inicial em RGBA, com antisserrilhamento para ícones pequenos."""
    def chunk(tag,b):
        return struct.pack(">I",len(b))+tag+b+struct.pack(">I",zlib.crc32(tag+b))
    def pixel(x,y):
        a,b=.96*x-.28*y,.28*x+.96*y
        ring=math.hypot(a/1.65,b/.40)
        d=math.hypot(x,y)
        if math.hypot(x-1.25,y+.94)<.115:
            return (128,255,193)
        if b>0 and abs(ring-1)<.145:
            return (181,255,220)
        if d<1.12:
            if b>0 and abs(ring-1)<.29:
                return (13,60,49)
            t=y/1.12
            light=.57-.24*t+.09*math.sin(13*t)+.04*math.cos(32*t)-.13*x
            return (int(15+130*light),min(255,int(57+180*light)),int(61+134*light))
        if abs(ring-1)<.145:
            return (91,215,172)
        return None
    rows=bytearray()
    k=4 if n<64 else 2
    coords=[((p+.5)/(n*k)-.5)*3.82 for p in range(n*k)]
    for y in range(n):
        rows.append(0)
        for x in range(n):
            r=g=b=a=0
            for j in range(y*k,y*k+k):
                for i in range(x*k,x*k+k):
                    rgb=pixel(coords[i],coords[j])
                    if rgb:
                        r+=rgb[0]; g+=rgb[1]; b+=rgb[2]; a+=1
            count=max(a,1)
            rows.extend((r//count,g//count,b//count,round(a*255/(k*k))))
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",n,n,8,6,0,0,0))
            +chunk(b"IDAT",zlib.compress(rows))+chunk(b"IEND",b""))

def icon_bytes():
    sizes=(16,24,32,48,64,128,256)
    header=bytearray(struct.pack("<HHH",0,1,len(sizes)))
    data=bytearray()
    for n in sizes:
        image=planet_png(n)
        header.extend(struct.pack("<BBBBHHII",n%256,n%256,0,0,1,32,len(image),6+16*len(sizes)+len(data)))
        data.extend(image)
    return bytes(header+data)

def icon_path():
    folder=Path(os.environ.get("LOCALAPPDATA") or Path.home())/"JupiterAI"
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/"Jupiter-planet-v1.ico"
    if not path.is_file() or path.stat().st_size<512:
        data=icon_bytes()
        with tempfile.NamedTemporaryFile(dir=folder,delete=False) as temp:
            temp.write(data)
        os.replace(temp.name,path)
    return path

def set_window_icon(root):
    if os.name=="nt":
        try:
            root.iconbitmap(default=str(icon_path()))
        except (OSError,tk.TclError):
            pass

def make_shortcut(folder):
    if os.name!="nt":
        raise OSError("O atalho da área de trabalho requer Windows.")
    exe=Path(sys.executable).with_name("pythonw.exe")
    script=Path(folder).resolve()/"jupiter.py"
    if not exe.is_file():
        raise FileNotFoundError("Instale o Python para Windows com pythonw.exe e Tcl/Tk.")
    if not script.is_file() or not (script.parent/"painel.py").is_file():
        raise FileNotFoundError("Selecione a pasta da Júpiter que contém Iniciar.bat e jupiter.py.")
    powershell=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    env=dict(os.environ,JUPITER_PYTHON=str(exe),JUPITER_SCRIPT=str(script),JUPITER_ICON=str(icon_path()))
    command=r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$desktop=[Environment]::GetFolderPath('DesktopDirectory')
if (!$desktop) { throw 'Desktop unavailable' }
$ws=New-Object -ComObject WScript.Shell
$name='J'+[char]250+'piter'
$path=Join-Path $desktop ($name+'.lnk')
if (Test-Path -LiteralPath $path) {
    $existing=$ws.CreateShortcut($path)
    if ($existing.Description -ne 'Jupiter AI local') {
        $path=Join-Path $desktop ($name+' AI.lnk')
        if ((Test-Path -LiteralPath $path) -and ($ws.CreateShortcut($path).Description -ne 'Jupiter AI local')) {
            throw 'Shortcut name already in use'
        }
    }
}
$link=$ws.CreateShortcut($path)
$link.TargetPath=$env:JUPITER_PYTHON
$link.Arguments='"'+$env:JUPITER_SCRIPT+'"'
$link.WorkingDirectory=Split-Path -LiteralPath $env:JUPITER_SCRIPT
$link.IconLocation=$env:JUPITER_ICON+',0'
$link.Description='Jupiter AI local'
$link.Save()
if (!(Test-Path -LiteralPath $path)) { throw 'Unable to save shortcut' }
Write-Output $path
"""
    r=subprocess.run([str(powershell),"-NoProfile","-NonInteractive","-Command",command],
                     env=env,creationflags=subprocess.CREATE_NO_WINDOW,
                     capture_output=True,encoding="utf-8",errors="replace",timeout=25)
    if r.returncode or not r.stdout.strip():
        raise OSError("Não foi possível criar o atalho. "+r.stderr[:400])
    return r.stdout.strip()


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
        tk.Button(w,text="Criar atalho na área de trabalho",command=self.desktop,
                  bg="#254640",fg="#e9f9f3",bd=0,pady=6).pack(fill="x",pady=4)
        has_backup=bool(up.backups(up.ROOT))
        tk.Button(w,text="Restaurar último backup" if has_backup else "Sem backup nesta pasta",
                  command=self.rollback,state="normal" if has_backup else "disabled",bd=0,pady=6).pack(fill="x",pady=6)
        self.status=label("Consultando…" if self.busy else "Conversas e zoom permanecem no computador.")

    def desktop(self):
        if not self.busy:
            try:
                path=make_shortcut(up.ROOT)
                messagebox.showinfo("Atalho criado","Abra a Júpiter pelo ícone do planeta.\n"+path,parent=self.win)
            except Exception as exc:
                messagebox.showerror("Atalho",str(exc),parent=self.win)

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
