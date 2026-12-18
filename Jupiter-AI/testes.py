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

    def test_glass(self):
        from types import SimpleNamespace
        with patch.object(j.tk,"Canvas"),patch.object(j.tk,"PhotoImage"):
            cmd=MagicMock()
            b=j.GlassButton(None,"Ajustes",cmd)
            b.place(width=116,height=38)
            b.draw()
            b.canvas.create_image.assert_called_once()
            center=SimpleNamespace(x=58,y=19)
            corner=SimpleNamespace(x=0,y=0)
            b.down(center)
            b.up(corner)
            cmd.assert_not_called()
            b.down(center)
            b.up(center)
            cmd.assert_called_once()
            self.assertEqual(b.activate(None),"break")
            self.assertEqual(cmd.call_count,2)
            for state in (False,True):
                data=j.glass_pixels(116,38,state,False,False,False)
                self.assertEqual(data.split(b"\n",3)[3][:3],bytes.fromhex(j.BG[1:]))
                self.assertNotEqual(data,j.glass_pixels(116,38,state,True,False,False))

    def test_icon(self):
        import painel,struct
        data=painel.icon_bytes()
        self.assertEqual(struct.unpack_from("<HHH",data),(0,1,7))
        for i,n in enumerate((16,24,32,48,64,128,256)):
            w,h,_,_,_,_,length,start=struct.unpack_from("<BBBBHHII",data,6+16*i)
            self.assertEqual((w or 256,h or 256),(n,n))
            self.assertEqual(data[start:start+4],b"\x89PNG")
            self.assertEqual(struct.unpack_from(">II",data,start+16),(n,n))
            self.assertLessEqual(start+length,len(data))

    def test_shortcut(self):
        import painel
        from types import SimpleNamespace
        fake=SimpleNamespace(name="nt",environ={"SystemRoot":"Windows"})
        for f in ["pythonw.exe","jupiter.py","painel.py"]:
            (self.path/f).touch()
        with patch.object(painel,"os",fake), patch.object(painel.sys,"executable",str(self.path/"python.exe")), patch.object(painel,"icon_path",return_value=self.path/"Jupiter.ico"), patch.object(painel.subprocess,"CREATE_NO_WINDOW",0,create=True), patch.object(painel.subprocess,"run",return_value=SimpleNamespace(returncode=0,stdout="Júpiter.lnk")) as run:
            self.assertEqual(painel.make_shortcut(self.path),"Júpiter.lnk")
            env=run.call_args.kwargs["env"]
            self.assertEqual(env["JUPITER_PYTHON"],str(self.path/"pythonw.exe"))
            self.assertEqual(env["JUPITER_SCRIPT"],str(self.path/"jupiter.py"))

    def test_panels(self):
        from types import SimpleNamespace
        with patch.object(j.tk,"Canvas"),patch.object(j.tk,"Frame"):
            panel=j.Panel(None,round,j.INPUT)
            panel.frame.winfo_width.return_value=420
            panel.frame.winfo_height.return_value=74
            panel.focus(True)
            self.assertTrue(panel.focused)
            self.assertEqual(panel.frame.create_polygon.call_args_list[0].kwargs["fill"],j.GREEN)
            panel.focus(False)
            self.assertFalse(panel.focused)
            text=MagicMock()
            scroll=j.ScrollTrack(None,text,round,j.CHAT)
            scroll.c.winfo_height.return_value=200
            scroll.set("0","0.5")
            scroll.press(SimpleNamespace(y=10))
            scroll.drag(SimpleNamespace(y=110))
            text.yview_moveto.assert_called_with(0.5)
            scroll.set("0","1")
            self.assertEqual(scroll.bounds()[2],0)

    def test_chat_button(self):
        with patch.object(j.tk,"Canvas"):
            fn=MagicMock()
            b=j.GlassButton(None,"Enviar",fn,True,j.INPUT)
            b.config(state="disabled")
            b.activate(None)
            fn.assert_not_called()
            stop=MagicMock()
            b.config(text="Parar",command=stop,state="normal")
            b.activate(None)
            stop.assert_called_once()
            self.assertEqual(j.glass_pixels(106,40,True,False,False,False,j.INPUT).split(b"\n",3)[3][:3],bytes.fromhex(j.INPUT[1:]))

    def test_app(self):
        for name in ("Canvas","Frame","Button","Label","Text","Scrollbar","Listbox"):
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
        self.assertTrue(a.on_home)
        a.entry.get.return_value=""
        from types import SimpleNamespace
        for width,height in [(660,550),(1312,910),(800,640)]:
            a.sky.reset_mock()
            a.paint_home(SimpleNamespace(width=width,height=height))
            self.assertTrue(a.sky.create_text.called)
            for b in [a.begin,a.resume,a.prefs,*a.shortcuts]:
                layout=b.canvas.place.call_args.kwargs
                self.assertLessEqual(layout['width']+layout['x'],width)
                self.assertLessEqual(layout['height']/2+layout['y'],height)
        a.continue_chat()
        self.assertFalse(a.on_home)
        self.assertEqual(a.history,self.old)
        a.show_home()
        a.launch(a.prompts[0][1])
        a.entry.insert.assert_called_with("1.0",a.prompts[0][1])
        self.assertFalse(a.on_home)
        self.assertEqual(len(a.store.rows()),1)
        a.entry.get.return_value="rascunho"
        a.show_home()
        a.entry.delete.reset_mock()
        a.continue_chat()
        a.entry.delete.assert_not_called()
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
