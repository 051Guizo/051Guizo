"""Histórico por conversa, em SQLite local."""
import sqlite3
import json
from datetime import datetime

def now():
    return datetime.now().isoformat(timespec="microseconds")

class Store:
    def __init__(self, folder, legacy):
        folder.mkdir(exist_ok=True, parents=True)
        self.db = sqlite3.connect(folder / "jupiter.sqlite3")
        self.db.executescript("""
            PRAGMA secure_delete=ON;
            CREATE TABLE IF NOT EXISTS prefs(k TEXT PRIMARY KEY,v TEXT);
            CREATE TABLE IF NOT EXISTS chats(
                id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT,updated TEXT,body TEXT);
        """)
        with self.db:
            if not self.get("imported"):
                old = legacy()
                if old:
                    self.put(None, old, "Histórico da versão anterior")
                self.set("imported", "yes")

    def get(self, key, default=None):
        row = self.db.execute("SELECT v FROM prefs WHERE k=?", (key,)).fetchone()
        return row[0] if row else default

    def set(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO prefs VALUES (?,?)", (key,str(value)))

    def pref(self, key, value):
        with self.db:
            self.set(key,value)

    def rows(self):
        return self.db.execute("SELECT id,title,updated FROM chats ORDER BY updated DESC,id DESC").fetchall()

    def read(self, key):
        row = self.db.execute("SELECT body FROM chats WHERE id=?", (key,)).fetchone()
        return json.loads(row[0]) if row else []

    def put(self,key,history,title=None):
        body = json.dumps(history,ensure_ascii=False)
        with self.db:
            if key is None:
                title = title or " ".join(history[0]["content"].split())[:60]
                key = self.db.execute("INSERT INTO chats(title,updated,body) VALUES (?,?,?)",
                                      (title,now(),body)).lastrowid
            else:
                changed = self.db.execute("UPDATE chats SET updated=?, body=? WHERE id=?", (now(),body,key))
                if not changed.rowcount:
                    raise ValueError("Conversa removida em outra janela.")
            self.set("active",key)
        return key

    def rename(self,key,title):
        with self.db:
            self.db.execute("UPDATE chats SET title=? WHERE id=?", (title.strip()[:80],key))

    def remove(self,key):
        with self.db:
            self.db.execute("DELETE FROM chats WHERE id=?", (key,))
            self.set("active","")
