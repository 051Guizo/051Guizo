"""Execute na pasta do projeto completo antes de publicar uma versão."""
import sys
import atualizador as up

def build(ver,notes):
    hashes={n:up.digest((up.ROOT/n).read_bytes()) for n in up.NAMES}
    info=up.validate(dict(version=ver,notes=notes,files=hashes))
    for name,h in hashes.items():
        up.checked(name,(up.ROOT/name).read_bytes(),h)
    up.atomic(up.ROOT/up.META,up.encode(info))

def patch(old,new,destination):
    import zipfile
    if up.version(new["version"])<=up.version(old["version"]):
        raise ValueError("A versão do patch deve ser maior.")
    with zipfile.ZipFile(destination,"x",zipfile.ZIP_DEFLATED) as z:
        z.writestr(up.META,up.encode(new))
        for name,h in new["files"].items():
            if old["files"].get(name)!=h:
                z.writestr(name,up.checked(name,(up.ROOT/name).read_bytes(),h))

if __name__=="__main__":
    if len(sys.argv)!=3:
        sys.exit('Uso: py -3 preparar.py 1.3.1 "Descrição das mudanças"')
    old=up.manifest()
    if up.version(sys.argv[1])<=up.version(old["version"]):
        sys.exit("Use uma versão mais recente.")
    build(*sys.argv[1:])
    patch(old,up.manifest(),up.ROOT.parent/("Jupiter_Patch_"+sys.argv[1]+".zip"))
