import json, requests, arxiv
import sympy as sp
import numpy as np
import scipy
import pint

_ureg = pint.UnitRegistry()

def search_arxiv(query: str, max_results: int = 5) -> str:
    print(f"📚 [بحث في أوراق arXiv العلمية]: {query}")
    client = arxiv.Client()
    search = arxiv.Search(query=query, max_results=max_results, sort_by=arxiv.SortCriterion.Relevance)
    items = []
    for r in client.results(search):
        items.append({
            "title": r.title,
            "published": str(r.published.date()),
            "authors": [a.name for a in r.authors[:3]],
            "summary": r.summary[:500].replace("\n", " "),
            "pdf_url": r.pdf_url,
        })
    return json.dumps(items, ensure_ascii=False, indent=2)

def search_openalex(query: str, max_results: int = 5) -> str:
    print(f"🔬 [بحث في أبحاث OpenAlex]: {query}")
    r = requests.get(
        "https://api.openalex.org/works",
        params={"search": query, "per-page": max_results},
        timeout=20
    )
    r.raise_for_status()
    out = []
    for w in r.json().get("results", []):
        out.append({
            "title": w.get("title"),
            "year": w.get("publication_year"),
            "cited_by_count": w.get("cited_by_count"),
            "doi": w.get("doi"),
        })
    return json.dumps(out, ensure_ascii=False, indent=2)

def solve_physics_math(python_math_code: str) -> str:
    """تنفيذ معادلات SymPy / SciPy / Pint بحساب وحدات دقيق في بيئة معزولة"""
    print("🧮 [حساب فيزيائي ورمزي SymPy/Pint]")
    env = {"sp": sp, "np": np, "scipy": scipy, "ureg": _ureg, "Q_": _ureg.Quantity, "result": None}
    exec(python_math_code, {"__builtins__": {"range": range, "len": len, "sum": sum, "min": min, "max": max, "abs": abs, "round": round, "float": float, "int": int, "print": print}}, env)
    return str(env.get("result", "تم التنفيذ (ضع النتيجة في متغير result لإرجاعها)."))

def search_patents(query: str, max_results: int = 5) -> str:
    """بحث مجاني عن براءات الاختراع عبر Google Patents مباشرة + بديل DDGS"""
    print(f"📜 [بحث في براءات الاختراع]: {query}")
    import urllib.parse
    out = []
    try:
        q_enc = urllib.parse.quote(f"q={urllib.parse.quote(query)}")
        url = f"https://patents.google.com/xhr/query?url={q_enc}&exp="
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        if r.status_code == 200:
            for c in r.json().get("results", {}).get("cluster", []):
                for item in c.get("result", [])[:max_results]:
                    pat = item.get("patent", {})
                    if pat:
                        out.append({
                            "id": pat.get("publication_number"),
                            "title": pat.get("title", "").replace("<b>", "").replace("</b>", ""),
                            "assignee": pat.get("assignee"),
                            "date": pat.get("publication_date"),
                            "snippet": pat.get("snippet", "")[:220],
                        })
                    if len(out) >= max_results:
                        break
    except Exception:
        pass
    if not out:
        try:
            from ddgs import DDGS
            out = DDGS().text(f"{query} patent", max_results=max_results)
        except Exception as e:
            out = [{"note": f"No direct patent hits: {e}"}]
    return json.dumps(out[:max_results], ensure_ascii=False, indent=2)
