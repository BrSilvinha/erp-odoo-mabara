"""Crea un usuario por rol del informe (Comercial, Jefe de Operaciones, Almacen, Compras).
Usan la misma clave del administrador (archivo .env); cambiela desde Configuracion > Usuarios."""
from odoo_client import call, search, ref, PWD

ROLES = [("comercial", "Usuario Comercial"), ("operaciones", "Usuario Jefe de Operaciones"),
         ("almacen", "Usuario Almacén"), ("compras", "Usuario Compras")]
print("== Usuarios por rol")
for key, name in ROLES:
    login = "%s@mabara.demo" % key
    gid = ref("mabara_service_order.group_%s" % key)
    uid = search("res.users", [["login", "=", login]], limit=1)
    if uid:
        call("res.users", "write", [uid, {"group_ids": [(4, gid)]}])
        print("   existe:", login)
        continue
    call("res.users", "create", [{"name": name, "login": login, "email": login, "password": PWD,
                                  "group_ids": [(4, gid)]}])
    print("   creado:", login)
