"""Render resume / cover letter JSON to ATS-friendly HTML and PDF (via headless Edge/Chrome)."""
import html
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .config import TEMPLATES

E = lambda s: html.escape(str(s or ""))


def _section(title, body):
    return f'<section><h2>{E(title)}</h2>{body}</section>'


def _row(left, right, cls=""):
    return f'<div class="row {cls}"><span>{left}</span><span>{right}</span></div>'


def _bullets(items):
    return "<ul>" + "".join(f"<li>{E(b)}</li>" for b in items if b) + "</ul>"


def resume_html(r):
    parts = []
    contact = " &bull; ".join(E(c) for c in r.get("contact", []))
    parts.append(f'<header><h1>{E(r.get("name"))}</h1><div class="contact">{contact}</div></header>')
    for sec in r.get("section_order") or ["summary", "education", "experience", "projects", "skills", "certifications", "profiles"]:
        if sec == "summary" and r.get("summary"):
            parts.append(_section(r.get("summary_title", "Summary"), f'<p class="summary">{E(r["summary"])}</p>'))
        elif sec == "education" and r.get("education"):
            body = ""
            for ed in r["education"]:
                body += _row(f"<b>{E(ed.get('school'))}</b>", f"<b>{E(ed.get('location'))}</b>")
                body += _row(f"<b>{E(ed.get('degree'))}</b>", f"<i>{E(ed.get('dates'))}</i>")
                body += "".join(f'<div class="line">{E(d)}</div>' for d in ed.get("details", []))
            parts.append(_section("Education", body))
        elif sec == "experience" and r.get("experience"):
            body = ""
            for x in r["experience"]:
                body += _row(f"<b>{E(x.get('org'))}</b>", f"<b>{E(x.get('dates'))}</b>")
                body += _row(f"<i>{E(x.get('role'))}</i>", f"<i>{E(x.get('location'))}</i>")
                body += _bullets(x.get("bullets", []))
            parts.append(_section("Experience", body))
        elif sec == "projects" and r.get("projects"):
            body = ""
            for p in r["projects"]:
                name = E(p.get("name"))
                if p.get("url"):
                    name = f'<a href="{E(p["url"])}">{name}</a>'
                body += f'<div class="proj"><b>{name}</b></div>'
                if p.get("tech"):
                    body += f'<div class="tech"><i>{E(p["tech"])}</i></div>'
                body += _bullets(p.get("bullets", []))
            parts.append(_section(r.get("projects_title", "Project Experience"), body))
        elif sec == "skills" and r.get("skills"):
            body = "".join(f'<div class="line"><b>{E(s["label"])}:</b> {E(s["items"])}</div>' for s in r["skills"])
            parts.append(_section("Skills", body))
        elif sec == "certifications" and r.get("certifications"):
            items = []
            for c in r["certifications"]:
                org, sep, rest = c.partition(": ")
                items.append(f"<li><b>{E(org)}</b>: {E(rest)}</li>" if sep else f"<li>{E(c)}</li>")
            parts.append(_section("Licenses & Certifications", "<ul>" + "".join(items) + "</ul>"))
        elif sec == "profiles" and r.get("profiles"):
            links = "".join(f'<span><b>{E(p["label"])}:</b> <a href="{E(p["url"])}">{E(p.get("text") or p["url"])}</a></span>' for p in r["profiles"])
            parts.append(_section("Profiles", f'<div class="profiles">{links}</div>'))
    css = (TEMPLATES / "resume.css").read_text(encoding="utf-8")
    return f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{E(r.get("name"))} Resume</title><style>{css}</style></head><body>{"".join(parts)}</body></html>'


def cover_html(c):
    css = (TEMPLATES / "resume.css").read_text(encoding="utf-8")
    paras = "".join(f"<p>{E(p)}</p>" for p in c.get("paragraphs", []))
    contact = " &bull; ".join(E(x) for x in c.get("contact", []))
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Cover letter</title><style>{css}</style></head>'
            f'<body class="letter"><header><h1>{E(c.get("name"))}</h1><div class="contact">{contact}</div></header>'
            f'<div class="meta">{E(c.get("date"))}<br>{E(c.get("to") or "Hiring Team")}<br>{E(c.get("company"))}</div>'
            f'<p>{E(c.get("greeting") or "Hi,")}</p>{paras}<p>{E(c.get("signoff") or "Thanks,")}<br>{E(c.get("name"))}</p></body></html>')


def find_browser():
    env = os.environ.get("JOBHUNT_BROWSER")
    cands = [env] if env else []
    if sys.platform == "win32":
        for base in (os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"), os.environ.get("PROGRAMFILES", r"C:\Program Files"),
                     os.environ.get("LOCALAPPDATA", "")):
            cands += [rf"{base}\Microsoft\Edge\Application\msedge.exe", rf"{base}\Google\Chrome\Application\chrome.exe"]
    elif sys.platform == "darwin":
        cands += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                  "/Applications/Chromium.app/Contents/MacOS/Chromium"]
    cands += [shutil.which(n) for n in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "msedge", "chrome")]
    for c in cands:
        if c and Path(c).exists():
            return c
    return None


def to_pdf(html_path, pdf_path):
    b = find_browser()
    if not b:
        return False, "No Chrome/Edge/Chromium found; open the .html file and Print to PDF."
    html_path, pdf_path = Path(html_path).resolve(), Path(pdf_path).resolve()
    cmd = [b, "--headless=new", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer", "--print-to-pdf-no-header",
           f"--print-to-pdf={pdf_path}", html_path.as_uri()]
    try:
        subprocess.run(cmd, capture_output=True, timeout=90)
    except Exception as e:
        return False, str(e)
    if not pdf_path.exists():
        return False, "browser did not write the PDF"
    pages = page_count(pdf_path)
    return True, f"{pages} page(s)" if pages else "ok"


def page_count(pdf_path):
    try:
        from pypdf import PdfReader
        return len(PdfReader(str(pdf_path)).pages)
    except Exception:
        try:
            return Path(pdf_path).read_bytes().count(b"/Type /Page") - Path(pdf_path).read_bytes().count(b"/Type /Pages") or None
        except Exception:
            return None
