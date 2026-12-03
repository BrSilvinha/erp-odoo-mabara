"""Fases 6 y 7 - Configura Odoo y carga el maestro REAL de 257 materiales (data/materiales_257.csv).

NO crea proveedores, clientes, ubicaciones ni ordenes de servicio de prueba (eso es opcional: 06_demo_data.py).
Carga el "Inventario actual" solo en materiales SIN movimientos de stock (nunca pisa operaciones ya registradas).
La clasificacion ABC no viene en el Excel y se deja vacia (no se inventa).
Idempotente: sirve para instalar y para actualizar una instalacion existente.
La variable de entorno MABARA_SIN_STOCK=1 omite el stock (la usa setup_all.ps1 -Demo).
"""
import base64
import csv
import os
from odoo_client import ROOT, call, create, ref, search, search_read, write

DATA = ROOT / "data"


def rows(name):
    with open(DATA / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# ---------------------------------------------------------------- 1. Ajustes
print("== Ajustes generales")
fields = call("res.config.settings", "fields_get", [], {"attributes": ["type"]})
want = {"group_stock_multi_locations": True,         # ubicaciones de almacen
        "group_product_variant": True,               # pestana "Atributos y variantes"
        "po_order_approval": True,                   # aprobacion de OC
        "po_double_validation_amount": 1000.0}       # OC >= S/ 1,000 requiere aprobacion
vals = {k: v for k, v in want.items() if k in fields}
print("   ajustes aplicados:", vals, "| no disponibles:", [k for k in want if k not in fields])
sid = create("res.config.settings", vals)
call("res.config.settings", "execute", [[sid]])

# ---------------------------------------------------------------- 1b. Empresa y logo
print("== Empresa y logo")
logo = ROOT / "addons" / "mabara_theme" / "static" / "img" / "logo_mabara.png"
if logo.exists():
    write("res.company", [1], {"name": "MABARA CONTRATISTAS GENERALES SCRL",
                               "logo": base64.b64encode(logo.read_bytes()).decode()})

data = rows("materiales_257.csv")

# ---------------------------------------------------------------- 2. Unidades
print("== Unidades de medida")
UOM = {}
NATIVE = {"m": ["m", "Metro", "Meter"], "unidad": ["Unidades", "Unidad", "Units", "Unit"]}
for u in sorted({r["unidad"] for r in data}):
    ids = []
    for cand in NATIVE.get(u, [u]):
        ids = search("uom.uom", [["name", "=", cand]])
        if ids:
            break
    UOM[u] = ids[0] if ids else create("uom.uom", {"name": u})
print("  ", UOM)

# ---------------------------------------------------------------- 3. Familias (categorias del Excel)
print("== Familias de materiales")
parent = ref("product.product_category_goods")
CATEG = {}
for fam in sorted({r["familia"] for r in data}):
    ids = search("product.category", [["name", "=", fam]])
    if ids:
        write("product.category", ids, {"parent_id": parent})
    CATEG[fam] = ids[0] if ids else create("product.category", {"name": fam, "parent_id": parent})
print("  ", len(CATEG), "familias")

# ---------------------------------------------------------------- 4. Productos
print("== Maestro de materiales (%d registros de MABARA_257)" % len(data))
buy = search("stock.route", [["rule_ids.action", "=", "buy"]], limit=1)
PROD = {}
for r in data:
    code = r["codigo_maestro"]
    vals = {
        "name": r["descripcion"], "default_code": code, "type": "consu", "is_storable": True,
        "categ_id": CATEG[r["familia"]], "uom_id": UOM[r["unidad"]], "sale_ok": True, "purchase_ok": True,
        "standard_price": float(r["costo"]), "annual_demand": float(r["demanda_anual"]),
        "holding_rate": float(r["tasa_mant"]), "order_cost": float(r["costo_pedido"]),
        "monthly_demand": float(r["demanda_mensual"]), "monthly_sigma": float(r["desv_mensual"]),
        "lead_time_months": float(r["lead_time_meses"]), "service_z": float(r["z"]),
        "eoq_official": float(r["eoq"]), "safety_stock_official": float(r["stock_seguridad"]),
        "reorder_point_official": float(r["rop"]), "route_ids": [(6, 0, buy)],
        "old_codes": r["codigos_anteriores"], "short_name": r["descripcion_corta"],
    }
    ids = search("product.template", [["default_code", "=", code]])
    if ids:
        write("product.template", ids, vals)
        PROD[code] = ids[0]
    else:
        PROD[code] = create("product.template", vals)
print("  ", len(PROD), "materiales")

# ---------------------------------------------------------------- 5. Reglas de reabastecimiento
# Se crean en modo MANUAL: con stock 0 el modo automatico generaria 257 solicitudes de cotizacion en el primer
# cron. Cuando cargue el stock real, cambie el disparador a "Automatico" en Inventario > Reglas de reabastecimiento.
print("== Reglas de reabastecimiento (ROP -> minimo, ROP+EOQ -> maximo, lead time 0.23 meses = 7 dias)")
# action_apply_inventory_policy deja cada regla en automatico: se guarda el disparador previo para restaurarlo
existing = {o["id"]: o["trigger"] for o in search_read("stock.warehouse.orderpoint", [], ["trigger"])}
skipped = []
for r in data:
    if float(r["rop"]) > 0 and float(r["eoq"]) > 0:
        call("product.template", "action_apply_inventory_policy", [[PROD[r["codigo_maestro"]]]])
    else:
        skipped.append(r["codigo_maestro"])
# Materiales con ROP = 0 (demanda muy baja): tambien tienen su regla, minimo 0 y maximo = EOQ
if skipped:
    tmpl_ids = [PROD[c] for c in skipped]
    variants = {p["product_tmpl_id"][0]: p["id"] for p in
                search_read("product.product", [["product_tmpl_id", "in", tmpl_ids]], ["product_tmpl_id"])}
    ruled = {o["product_id"][0] for o in search_read(
        "stock.warehouse.orderpoint", [["product_id", "in", list(variants.values())]], ["product_id"])}
    wh = search("stock.warehouse", [], limit=1)[0]
    loc = ref("stock.stock_location_stock")
    eoq = {PROD[r["codigo_maestro"]]: float(r["eoq"]) for r in data}
    nuevas = [{"product_id": variants[t], "warehouse_id": wh, "location_id": loc, "product_min_qty": 0,
               "product_max_qty": eoq[t], "trigger": "manual", "route_id": buy[0]}
              for t in tmpl_ids if variants[t] not in ruled]
    if nuevas:
        call("stock.warehouse.orderpoint", "create", [nuevas])
ops = search("stock.warehouse.orderpoint", [])
new_ops = [o for o in ops if o not in existing]
manual = new_ops + [o for o, t in existing.items() if t == "manual"]
if manual:  # nuevas en manual; las que ya existian conservan el disparador que tenian
    write("stock.warehouse.orderpoint", manual, {"trigger": "manual"})
print("  ", len(ops), "reglas (%d nuevas en modo manual); de ellas con ROP = 0 en el Excel: %d"
      % (len(new_ops), len(skipped)))

# ---------------------------------------------------------------- 6. Inventario actual
if os.environ.get("MABARA_SIN_STOCK") == "1":
    print("== Inventario actual: omitido (modo demo)")
else:
    print("== Inventario actual (columna del Excel)")
    variant = {p["product_tmpl_id"][0]: p["id"] for p in
               search_read("product.product", [["product_tmpl_id", "in", list(PROD.values())]], ["product_tmpl_id"])}
    ids = list(variant.values())
    # Solo cuentan movimientos REALIZADOS o existencias distintas de 0. Una OS que verifico existencias sin stock deja
    # un movimiento pendiente: ese material si debe recibir su inventario.
    used = {m["product_id"][0] for m in search_read(
        "stock.move", [["product_id", "in", ids], ["state", "=", "done"]], ["product_id"])}
    used |= {q["product_id"][0] for q in search_read(
        "stock.quant", [["product_id", "in", ids], ["location_id.usage", "=", "internal"], ["quantity", "!=", 0]],
        ["product_id"])}
    stock_loc = ref("stock.stock_location_stock")
    vals, kept, zero = [], [], 0
    for r in data:
        pid = variant[PROD[r["codigo_maestro"]]]
        qty = float(r["inventario_actual"])
        if qty <= 0:  # el Excel trae 0: se carga con 5 unidades (pedido del cliente)
            qty = 5.0
            zero += 1
        if pid in used:
            kept.append(r["codigo_maestro"])
        else:
            vals.append({"product_id": pid, "location_id": stock_loc, "inventory_quantity": qty})
    if vals:
        quants = call("stock.quant", "create", [vals], {"context": {"inventory_mode": True}})
        call("stock.quant", "action_apply_inventory", [quants])
    print("   cargados: %d | de ellos con 0 en el Excel (cargados con 5): %d | no modificados porque ya tenian stock o movimientos realizados: %d"
          % (len(vals), zero, len(kept)))
    if kept and len(kept) <= 20:
        print("   no modificados (revisar su stock en Inventario > Existencias):", ", ".join(kept))
# ---------------------------------------------------------------- 7. Proveedor general
# Permite generar la cotizacion / orden de compra desde la solicitud de una OS mientras no esten los proveedores
# reales. Solo se asigna a materiales SIN proveedor (nunca reemplaza uno registrado). Precio = costo del Excel.
if os.environ.get("MABARA_SIN_STOCK") != "1":
    print("== Proveedor general")
    ids = search("res.partner", [["name", "=", "PROVEEDOR GENERAL"]])
    supplier = ids[0] if ids else create("res.partner", {"name": "PROVEEDOR GENERAL", "company_type": "company",
                                                          "supplier_rank": 1})
    with_seller = {s["product_tmpl_id"][0] for s in search_read(
        "product.supplierinfo", [["product_tmpl_id", "in", list(PROD.values())]], ["product_tmpl_id"])}
    vals = [{"partner_id": supplier, "product_tmpl_id": PROD[r["codigo_maestro"]], "price": float(r["costo"]),
             "min_qty": 0, "delay": round(float(r["lead_time_meses"]) * 30)}
            for r in data if PROD[r["codigo_maestro"]] not in with_seller]
    if vals:
        call("product.supplierinfo", "create", [vals])
    print("   asignado a %d materiales; %d ya tenian proveedor" % (len(vals), len(with_seller)))
print("Listo.")
