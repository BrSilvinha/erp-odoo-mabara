from odoo import models, _
from odoo.exceptions import UserError

ROLES = {
    'comercial': 'Comercial',
    'operaciones': 'Jefe de Operaciones',
    'almacen': 'Almacén',
    'compras': 'Compras',
}


class MabaraRoleMixin(models.AbstractModel):
    _name = 'mabara.role.mixin'
    _description = 'Control de roles MABARA'

    def _require_role(self, *roles):
        """Permite la accion solo a los roles indicados (el Administrador del ERP los hereda todos)."""
        if self.env.su:
            return
        user = self.env.user
        if any(user.has_group('mabara_service_order.group_%s' % r) for r in roles):
            return
        raise UserError(_('Esta acción corresponde a: %s. Su usuario no tiene ese rol.')
                        % ', '.join(ROLES[r] for r in roles))
