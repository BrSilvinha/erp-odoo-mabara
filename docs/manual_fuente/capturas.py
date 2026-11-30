"""Toma las capturas del manual desde el ERP en ejecucion. Requiere: pip install playwright pillow  y Google Chrome.
Solo lee pantallas; los formularios "nuevo" se abandonan sin guardar."""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "scripts"))
from odoo_client import LOGIN, PWD, ROOT, URL, search  # noqa: E402
from PIL import Image  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

IMG = HERE / "img"
IMG.mkdir(exist_ok=True)
logo = Image.open(ROOT / "addons" / "mabara_theme" / "static" / "img" / "logo_mabara.png").convert("RGBA")
fondo = Image.new("RGBA", logo.size, (255, 255, 255, 255))
fondo.alpha_composite(logo)
fondo.convert("RGB").save(IMG / "logo_color.png")

ficha = "/odoo/action-stock.product_template_action_product/%d" % search(
    "product.template", [("default_code", "=", "MAT-0001")])[0]
PANTALLAS = [
    ("r1_productos", "/odoo/action-stock.product_template_action_product?view_type=list"),
    ("r2_ficha", ficha),
    ("r3_reglas", "/odoo/action-mabara_service_order.action_orderpoint_mabara"),
    ("r7_os", "/odoo/action-mabara_service_order.action_service_order/new"),
    ("r9_proveedor_nuevo", "/odoo/action-base.action_partner_form/new"),
    ("r10_ubicacion_nueva", "/odoo/action-stock.action_location_form/new"),
    ("r13_existencias", "/odoo/physical-inventory"),
]

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1500, "height": 900})
    errores = []
    pg.on("pageerror", lambda e: errores.append(str(e)))
    pg.goto(URL + "/web/login")
    pg.fill("input[name=login]", LOGIN)
    pg.fill("input[name=password]", PWD)
    pg.click("button[type=submit]")
    pg.wait_for_selector(".o_main_navbar", timeout=60000)
    pg.wait_for_timeout(2500)

    def abrir(ruta):
        pg.goto(URL + ruta)
        pg.wait_for_timeout(4000)
        pg.mouse.move(1495, 895)

    def foto(nombre):
        pg.wait_for_timeout(600)
        pg.screenshot(path=str(IMG / (nombre + ".png")))

    for nombre, ruta in PANTALLAS:
        abrir(ruta)
        foto(nombre)
    abrir(ficha)
    for tab in ("Inventario", "Compras"):
        pg.click(".o_notebook .nav-link:has-text('%s')" % tab)
        foto("r2_tab_%s" % tab)
    abrir("/odoo/physical-inventory")
    pg.click(".o_control_panel .fa-cog")
    foto("r11_inventario_menu")
    b.close()
print(errores or "capturas OK")
