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
