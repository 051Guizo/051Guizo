"""Rodar com py -3 testes.py. Dados temporários e Ollama simulado."""
import tempfile
from unittest.mock import patch,MagicMock
import unittest
import io
import json
import jupiter as j
from pathlib import Path
from contextlib import ExitStack

class Sync:
    def __init__(self,target,args,daemon):
        self.run=lambda:target(*args)
    def start(self):
        self.run()

class Suite(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack()
        self.addCleanup(self.stack.close)
        self.path=Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.enter_context(patch.object(j,"HOME",self.path))
        self.stack.enter_context(patch.object(j,"FILE",self.path/"historico.json"))
        self.old=[dict(role="user",content="um"),dict(role="assistant",content="dois")]
        j.FILE.write_text(json.dumps(self.old),encoding="utf8")

    def test_storage(self):
        s=j.Store(self.path,j.load)
        key=s.rows()[0][0]
        self.assertEqual(s.read(key),self.old)
        s.rename(key,"Ação")
        s.pref("size",18)
        s.db.close()
        s=j.Store(self.path,j.load)
        self.assertEqual(len(s.rows()),1)
        self.assertEqual(s.rows()[0][1],"Ação")
        self.assertEqual(s.get("size"),"18")
        s.remove(key)
        s.db.close()
        s=j.Store(self.path,j.load)
        self.assertEqual(s.rows(),[])
        self.assertEqual(j.load(),self.old)
        s.db.close()

    def test_markdown(self):
        out=[]
        j.render("# Título\n**olá**\n- item\n```py\nx = 2 ** 3\n```",lambda s,t="text":out.append((s,t)))
        self.assertIn(("olá","strong"),out)
        self.assertIn(("x = 2 ** 3\n","code"),out)
        self.assertIn(("Título\n","head"),out)

    def test_app(self):
        for name in ("Frame","Button","Label","Text","Scrollbar","Listbox"):
            self.stack.enter_context(patch.object(j.tk,name,side_effect=lambda *a,**k: MagicMock()))
        http=self.stack.enter_context(patch.object(j.http.client,"HTTPConnection"))
        self.stack.enter_context(patch.object(j.threading,"Thread",Sync))
        self.stack.enter_context(patch.object(j.messagebox,"showwarning"))
        def reply(*items):
            r=io.BytesIO(b"\n".join(json.dumps(x).encode() for x in items))
            r.status=200
            http.return_value.getresponse.return_value=r
        reply(dict(models=[dict(name=j.MODEL)]))
        root=MagicMock()
        root.winfo_fpixels.return_value=120
        root.winfo_screenwidth.return_value=1920
        root.winfo_screenheight.return_value=1080
        a=j.App(root)
        a.poll()
        self.assertTrue(a.ready)
        a.resize(610)
        self.assertFalse(a.visible)
        a.toggle()
        self.assertTrue(a.visible)
        a.zoom(1)
        self.assertEqual(a.store.get("size"),"13")
        a.entry.get.return_value=""
        a.select(None)
        a.entry.get.return_value="teste"
        reply(dict(message=dict(content="atrasada"),done=True))
        a.send()
        a.stop()
        reply(dict(message=dict(content="nova"),done=True))
        a.send()
        a.poll()
        self.assertEqual(a.history[-1]["content"],"nova")
        self.assertEqual(len(a.store.rows()),2)
        self.assertEqual(len(a.history),2)
        a.send()
        a.partial="rascunho"
        a.stop()
        a.poll()
        self.assertIn("interrompida",a.history[-1]["content"])
        a.copy("ok")
        root.clipboard_append.assert_called_once_with("ok")
        a.close()

if __name__=="__main__":
    unittest.main()
