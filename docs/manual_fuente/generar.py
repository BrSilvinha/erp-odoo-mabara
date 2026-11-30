"""Genera docs/Manual_de_usuario_ERP_MABARA.pdf a partir de manual.html.
Requiere: pip install playwright pymupdf  y Google Chrome."""
import pathlib
import re

import pymupdf
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parent / "Manual_de_usuario_ERP_MABARA.pdf"
VERSION = "Versión 1.1 - 30 de noviembre de 2026"

src = (HERE / "manual.html").read_text(encoding="utf-8")
part = lambda tag: re.search(r"<!--%s-->(.*?)<!--/%s-->" % (tag, tag), src, re.S).group(1)
head, cover, body = part("HEAD"), part("COVER"), part("BODY")
tmp = [HERE / "_portada.html", HERE / "_cuerpo.html", HERE / "_portada.pdf", HERE / "_cuerpo.pdf"]
tmp[0].write_text(head + cover + "</body></html>", encoding="utf-8")
tmp[1].write_text(head + body + "</body></html>", encoding="utf-8")

margin = {"top": "20mm", "bottom": "20mm", "left": "18mm", "right": "18mm"}
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page()
    pg.goto(tmp[0].as_uri())
    pg.wait_for_timeout(800)
    pg.pdf(path=str(tmp[2]), format="A4", print_background=True, margin=margin)
    pg.goto(tmp[1].as_uri())
    pg.wait_for_timeout(1500)
    pg.pdf(path=str(tmp[3]), format="A4", print_background=True, display_header_footer=True,
           header_template='<div style="font-size:8px;width:100%;padding:0 18mm;display:flex;justify-content:space-between">'
                           '<span>MABARA CONTRATISTAS GENERALES SCRL</span><span>Manual de usuario - Sistema ERP</span></div>',
           footer_template='<div style="font-size:8px;width:100%;padding:3px 18mm 0;display:flex;justify-content:space-between;border-top:1px solid #000">'
                           '<span>' + VERSION + '</span>'
                           '<span>Página <span class="pageNumber"></span> de <span class="totalPages"></span></span></div>',
           margin={"top": "22mm", "bottom": "22mm", "left": "18mm", "right": "18mm"})
    b.close()

out = pymupdf.open(tmp[2])
out.insert_pdf(pymupdf.open(tmp[3]))
out.set_metadata({"title": "Manual de usuario - Sistema ERP MABARA", "author": "MABARA Contratistas Generales SCRL"})
out.save(OUT, garbage=3, deflate=True)
print("paginas:", len(out))
out.close()
for f in tmp:
    f.unlink(missing_ok=True)
