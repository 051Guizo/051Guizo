import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
import atualizador as up

class UpdateTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.old=up.manifest()
        for n in (*up.NAMES,up.META):
            (self.folder/n).write_bytes((up.ROOT/n).read_bytes())
        self.new=up.manifest()
        self.new["version"]="9999.9999.9999"
        self.data=(self.folder/'formato.py').read_bytes()+b'\n# teste\n'
        self.new["files"]["formato.py"]=up.digest(self.data)
        (self.folder/"jupiter.sqlite3").write_bytes(b"conversas")
        self.before=self.files()

    def files(self):
        return {p.name:p.read_bytes() for p in self.folder.iterdir() if p.is_file()}

    def test_incremental(self):
        calls=[]
        def fake(host,path):
            calls.append((host,path))
            if host=="api.github.com":
                return up.encode({"sha":"a"*40})
            self.assertIn("/"+"a"*40+"/",path)
            return up.encode(self.new) if path.endswith("version.json") else self.data
        with patch.object(up,"get",fake):
            new,fetch,_=up.remote()
            up.install(self.folder,self.old,new,fetch)
        self.assertEqual(len(calls),3)
        self.assertTrue(calls[-1][1].endswith("formato.py"))
        self.assertEqual(up.manifest(self.folder),self.new)
        self.assertEqual(self.files()["jupiter.sqlite3"],b"conversas")
        up.restore(self.folder)
        self.assertEqual(self.files(),self.before)

    def test_modified(self):
        (self.folder/"formato.py").write_bytes(b"# local")
        with self.assertRaises(ValueError):
            up.install(self.folder,self.old,self.new,lambda n:self.data)
        self.assertEqual(self.files()["formato.py"],b"# local")

    def test_corrupt(self):
        with self.assertRaises(ValueError):
            up.install(self.folder,self.old,self.new,lambda n:b"corrupt")
        self.assertEqual(self.files(),self.before)

    def test_unsafe(self):
        self.new["files"]["../destino"]="a"*64
        with self.assertRaises(ValueError):
            up.validate(self.new)

    def test_rollback(self):
        atomic=up.atomic
        def fail(path,data):
            if path.name==up.META:
                raise OSError("falha simulada")
            atomic(path,data)
        with patch.object(up,"atomic",fail), self.assertRaises(OSError):
            up.install(self.folder,self.old,self.new,lambda n:self.data)
        self.assertEqual(self.files(),self.before)

    def test_local(self):
        path=self.folder/"update.zip"
        with up.zipfile.ZipFile(path,"w") as z:
            z.writestr(up.META,up.encode(self.new))
            z.writestr("formato.py",self.data)
        info,fetch=up.local_package(path,self.old)
        path.unlink()
        up.install(self.folder,self.old,info,fetch)
        self.assertEqual(up.manifest(self.folder),self.new)
        up.restore(self.folder)
        self.assertEqual(self.files(),self.before)

    def test_bad_zip(self):
        for name in ["../formato.py","formato.py","extra.bat"]:
            path=self.folder/"bad.zip"
            with up.zipfile.ZipFile(path,"w") as z:
                z.writestr(up.META,up.encode(self.new))
                z.writestr(name,b"invalid")
            with self.assertRaises(ValueError):
                up.local_package(path,self.old)

    def test_older(self):
        self.new['version']='1.2.0'
        with self.assertRaises(ValueError):
            up.install(self.folder,self.old,self.new,lambda n:self.data)
        self.assertEqual(self.files(),self.before)

if __name__=="__main__":
    unittest.main()
