"""JASPER bug-hunt test app: FastAPI + SQLite project tracker.

Intentional bug (for the test): the frontend JS posts to /api/wrong-save
which does not exist -> 404. The real endpoint is /api/projects.
"""
import sqlite3
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

DB_PATH = Path(__file__).parent / "projects.db"

app = FastAPI(title="JASPER Project Tracker")


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS projects ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "name TEXT NOT NULL, "
        "created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"
    )
    return conn


class ProjectIn(BaseModel):
    name: str


@app.on_event("startup")
def startup() -> None:
    get_db().close()


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return """
    <!DOCTYPE html>
    <html lang="ar" dir="rtl">
    <head>
      <meta charset="utf-8">
      <title>JASPER Project Tracker</title>
      <style>
        body { font-family: sans-serif; background: #111; color: #eee;
               display: flex; justify-content: center; padding-top: 60px; }
        .card { background: #1e1e1e; padding: 24px; border-radius: 12px;
                width: 340px; box-shadow: 0 4px 16px rgba(0,0,0,.5); }
        h1 { font-size: 20px; }
        input { width: 100%; padding: 10px; margin: 12px 0; border-radius: 8px;
                border: 1px solid #444; background: #2a2a2a; color: #fff; }
        button { width: 100%; padding: 10px; border: none; border-radius: 8px;
                 background: #4f8cff; color: white; font-size: 16px; cursor: pointer; }
        #status { margin-top: 12px; font-size: 14px; min-height: 20px; }
        .ok { color: #58d68d; } .err { color: #ff6b6b; }
        ul { margin-top: 16px; padding-right: 20px; }
      </style>
    </head>
    <body>
      <div class="card">
        <h1>🚀 JASPER — إدارة المشاريع</h1>
        <input id="name" type="text" placeholder="اسم المشروع">
        <button id="save">حفظ</button>
        <div id="status"></div>
        <ul id="list"></ul>
      </div>
      <script>
        async function loadProjects() {
          const r = await fetch('/api/projects');
          const data = await r.json();
          document.getElementById('list').innerHTML =
            data.map(p => '<li>' + p.name + '</li>').join('');
        }
        document.getElementById('save').addEventListener('click', async () => {
          const name = document.getElementById('name').value.trim();
          const status = document.getElementById('status');
          if (!name) { status.textContent = 'اكتب اسم المشروع الأول!';
                       status.className = 'err'; return; }
          const res = await fetch('/api/projects', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({name})
          });
          if (res.ok) {
            status.textContent = '✅ اتحفظ المشروع بنجاح';
            status.className = 'ok';
            document.getElementById('name').value = '';
            loadProjects();
          } else {
            status.textContent = '❌ فشل الحفظ: HTTP ' + res.status;
            status.className = 'err';
          }
        });
        loadProjects();
      </script>
    </body>
    </html>
    """


@app.post("/api/projects")
def add_project(p: ProjectIn) -> dict:
    conn = get_db()
    cur = conn.execute("INSERT INTO projects (name) VALUES (?)", (p.name,))
    conn.commit()
    conn.close()
    return {"id": cur.lastrowid, "name": p.name, "status": "saved"}


@app.get("/api/projects")
def list_projects() -> list[dict]:
    conn = get_db()
    rows = conn.execute("SELECT id, name FROM projects ORDER BY id").fetchall()
    conn.close()
    return [{"id": r[0], "name": r[1]} for r in rows]
