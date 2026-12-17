"""Atualizações locais e por HTTPS, sem acesso ao banco de conversas."""
import hashlib
import http.client
import json
import zipfile
import os
from pathlib import Path
import re
import tempfile
import time
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parent
META = "version.json"
NAMES = ("jupiter.py", "conversas.py", "formato.py", "atualizador.py",
         "painel.py", "Restaurar.bat", "Iniciar.bat", "testes.py")
REQUIRED = {"jupiter.py","conversas.py","formato.py","Iniciar.bat","testes.py"}
SOURCE = "051Guizo/051Guizo"
PREFIX = "Jupiter-AI"
LIMIT = 2_000_000
BACK = ".jupiter-backups"

def digest(data):
    return hashlib.sha256(data).hexdigest()

def version(s):
    if not isinstance(s,str) or not re.fullmatch(r"(0|[1-9]\d{0,3})\.(0|[1-9]\d{0,3})\.(0|[1-9]\d{0,3})",s):
        raise ValueError("Versão inválida")
    return tuple(map(int,s.split(".")))

def encode(info):
    return (json.dumps(info,ensure_ascii=False,indent=2)+"\n").encode()

def validate(info):
    version(info["version"])
    files=info["files"]
    if not isinstance(files,dict) or set(files)!=set(NAMES):
        raise ValueError("Lista de arquivos não autorizada")
    if any(not re.fullmatch("[0-9a-f]{64}",h) for h in files.values()):
        raise ValueError("SHA-256 inválido")
    if not isinstance(info["notes"],str) or len(info["notes"])>1200:
        raise ValueError("Notas inválidas")
    return info

def manifest(folder=ROOT):
    return validate(json.loads((folder/META).read_bytes()))

def inspect(folder,expected):
    for name,h in expected.items():
        path=folder/name
        if path.is_symlink() or not path.is_file() or digest(path.read_bytes())!=h:
            raise ValueError(f"{name} foi modificado ou está ausente. Instalação cancelada.")

def checked(name,data,h):
    if len(data)>LIMIT or digest(data)!=h:
        raise ValueError(f"Falha na verificação de {name}.")
    if name.endswith(".py"):
        compile(data,name,"exec")
    return data

def atomic(path,data):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)

@contextmanager
def lock(folder):
    marker=folder/".jupiter-em-atualizacao"
    try:
        marker.mkdir()
    except FileExistsError:
        raise RuntimeError("Já existe uma atualização em andamento. Consulte o guia de recuperação.")
    try:
        yield
    finally:
        marker.rmdir()

def backups(folder):
    home=folder/BACK
    if home.is_symlink():
        raise ValueError("Diretório de backup inválido")
    if not home.is_dir():
        return []
    return sorted((d for d in home.iterdir() if d.is_dir() and not d.is_symlink()
                   and (d/"backup.json").is_file()),reverse=True)

def snapshot(folder):
    home=folder/BACK
    if home.is_symlink():
        raise ValueError("Destino de backup inválido")
    dest=home/str(time.time_ns())
    dest.mkdir(parents=True)
    hashes={}
    for name in (*NAMES,META):
        f=folder/name
        if f.is_symlink():
            raise ValueError("Link não permitido")
        if f.exists():
            data=f.read_bytes()
            (dest/name).write_bytes(data)
            hashes[name]=digest(data)
    inspect(dest,hashes)
    atomic(dest/"backup.json",encode(hashes))
    return dest

def read_backup(dest):
    hashes=json.loads((dest/"backup.json").read_bytes())
    if not REQUIRED<=set(hashes)<=set((*NAMES,META)):
        raise ValueError("Backup incompleto ou inválido")
    inspect(dest,hashes)
    return {name:(dest/name).read_bytes() for name in hashes}

def replace(folder,files):
    for name in (*NAMES,META):
        path=folder/name
        if path.is_symlink():
            raise ValueError("Link não permitido")
        if name in files:
            if not path.exists() or path.read_bytes()!=files[name]:
                atomic(path,files[name])
        else:
            path.unlink(missing_ok=True)
    inspect(folder,{n:digest(b) for n,b in files.items()})

def commit(folder,files):
    previous=snapshot(folder)
    try:
        replace(folder,files)
    except Exception:
        replace(folder,read_backup(previous))
        raise
    return previous

def restore(folder=ROOT):
    with lock(folder):
        entries=backups(folder)
        if not entries:
            raise ValueError("Nenhum backup disponível.")
        return commit(folder,read_backup(entries[0]))

def install(folder,old,new,fetch):
    validate(new)
    if version(new["version"])<=version(old["version"]):
        raise ValueError("A versão precisa ser mais recente.")
    with lock(folder):
        if old["version"]=="1.2.0":
            if any((folder/n).exists() for n in (*NAMES,META) if n not in old["files"]):
                raise ValueError("Já há uma atualização ou arquivos extras nessa pasta.")
        elif manifest(folder)!=old:
            raise ValueError("A instalação mudou. Verifique novamente.")
        inspect(folder,old["files"])
        data={}
        for name,h in new["files"].items():
            b=(folder/name).read_bytes() if old["files"].get(name)==h else fetch(name)
            data[name]=checked(name,b,h)
        data[META]=encode(new)
        inspect(folder,old["files"])
        return commit(folder,data)

def local_package(path,old):
    """Lê em memória apenas os arquivos esperados, sem extrair o ZIP."""
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        allowed=set(NAMES)|{META,"Atualizar.bat","instalar.py","LEIA-ME.txt","base.json"}
        if len(set(names))!=len(names) or not set(names)<=allowed or META not in names:
            raise ValueError("Selecione um ZIP de atualização da Júpiter, não o projeto completo.")
        if any(i.file_size>LIMIT or i.flag_bits & 1 for i in z.infolist()):
            raise ValueError("Pacote grande demais ou protegido por senha.")
        info=validate(json.loads(z.read(META)))
        if version(info["version"])<=version(old["version"]):
            raise ValueError("O pacote não é mais recente que a versão instalada.")
        data={}
        for name,h in info["files"].items():
            if old["files"].get(name)!=h:
                if name not in names:
                    raise ValueError("Patch incompatível com esta versão. Falta "+name)
                data[name]=checked(name,z.read(name),h)
    return info,data.__getitem__

def get(host,path):
    c=http.client.HTTPSConnection(host,timeout=15)
    try:
        c.request("GET",path,headers={"User-Agent":"Jupiter-AI-Updater"})
        r=c.getresponse()
        if r.status!=200:
            raise RuntimeError(f"GitHub HTTP {r.status}. Confira a publicação e a conexão.")
        b=r.read(LIMIT+1)
        if len(b)>LIMIT:
            raise ValueError("Arquivo acima do limite de atualização")
        return b
    finally:
        c.close()

def remote():
    record=json.loads(get("api.github.com",f"/repos/{SOURCE}/commits/main"))
    sha=record["sha"]
    if not re.fullmatch("[0-9a-f]{40}",sha):
        raise ValueError("Revisão inválida")
    def fetch(name):
        if name not in (*NAMES,META):
            raise ValueError("Arquivo não autorizado")
        return get("raw.githubusercontent.com",f"/{SOURCE}/{sha}/{PREFIX}/{name}")
    return validate(json.loads(fetch(META))),fetch,sha

if __name__=="__main__":
    import tkinter as tk
    from tkinter import messagebox
    tk.Tk().withdraw()
    if not backups(ROOT):
        messagebox.showinfo("Restauração","Esta pasta ainda não tem backup. Para atualizar, abra Iniciar.bat e clique na engrenagem.")
    elif messagebox.askyesno("Restaurar Júpiter","Feche a Júpiter antes de continuar. Restaurar o último backup do programa?"):
        try:
            restore()
            messagebox.showinfo("Júpiter","Restauração concluída. Abra Iniciar.bat.")
        except Exception as e:
            messagebox.showerror("Restauração",str(e))
