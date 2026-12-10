# JASPER Command Center

# JASPER Command Center — Architecture Spec

## Overview
A professional dark-mode engineering dashboard (JASPER's first real website) built with FastAPI + HTML/Tailwind CSS (CDN).

## Stack
- **Backend:** Python + FastAPI (serves HTML and JSON API)
- **Frontend:** Single HTML page, Tailwind CSS via CDN, custom dark "engineering-luxury" theme (deep navy/black, cyan/amber accents, monospace data panels, grid lines)
- **Testing:** pytest + FastAPI TestClient
- **Linting:** Ruff

## Data Sources (read at request time)
- `/kaggle/working/jasper/memory/facts.json` → system name, owner, environment, repo, tools, goals, rules
- `/kaggle/working/jasper/memory/lessons.json` → list of lessons (topic, lesson, date)
- Workspace file listing → files in `/kaggle/working` (top-level, excluding hidden dirs)

## Routes
| Route | Method | Description |
|---|---|---|
| `/` | GET | Main dashboard HTML page (200) |
| `/api/status` | GET | JSON: `{status: "online", system, owner, environment, lessons_count, files_count, timestamp}` (200) |

## Layout (single page)
1. **Header:** JASPER name + tagline, owner name, environment badge, GitHub repo link
2. **Stats row:** cards (Lessons learned, Files in workspace, Tools, Goals)
3. **Lessons panel:** list of lessons with topic + date
4. **Workspace files panel:** file list with icons
5. **Goals & Rules panel**
6. **Footer:** "Built by JASPER for Youssef Nagy"

## File Structure
```
dashboard/
  app.py            # FastAPI app
  templates.html    # (inline HTML string in app.py for simplicity)
  test_dashboard.py # pytest tests
```

## Design Language
- Background: `#05070d` / panels `#0b1020` with subtle borders `#1e2a45`
- Accents: cyan `#22d3ee` + amber `#f59e0b`
- Fonts: Inter (UI) + JetBrains Mono (data)
- Grid background pattern, glowing accents, uppercase tracking-wide labels