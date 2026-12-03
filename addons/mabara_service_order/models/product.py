import math
from odoo.tools import float_compare
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    abc_class = fields.Selection([('A', 'A'), ('B', 'B'), ('C', 'C')], 'Clasificación ABC')
    old_codes = fields.Char('Codigos anteriores')
    short_name = fields.Char('Descripcion corta')
    item_type = fields.Selection([('Material eléctrico', 'Material eléctrico'), ('Otro', 'Otro')],
                                 'Tipo de item', default='Material eléctrico')
    mabara_location_id = fields.Many2one('stock.location', 'Ubicación de inventario',
                                         compute='_compute_mabara_location', store=True, readonly=False,
                                         domain=[('usage', '=', 'internal')])
    # Parametros OFICIALES (Tablas XI-XIII del documento)
    annual_demand = fields.Float('Demanda anual proyectada (D)', digits=(16, 0))
    holding_rate = fields.Float('Tasa de mantenimiento', default=0.15)
    order_cost = fields.Float('Costo por pedido (S)')
    monthly_demand = fields.Float('Demanda mensual (d)')
    monthly_sigma = fields.Float('Desv. estandar mensual')
    lead_time_months = fields.Float('Lead time (meses)', digits=(6, 2))
    service_z = fields.Float('Z (nivel de servicio)', default=1.645, digits=(6, 3))
    eoq_official = fields.Float('EOQ (documento)', digits=(16, 0))
    safety_stock_official = fields.Float('Stock de seguridad (documento)', digits=(16, 0))
    reorder_point_official = fields.Float('Punto de reorden (documento)', digits=(16, 0))
    # Verificacion con las formulas del documento
    holding_cost = fields.Float('H = costo x tasa', compute='_compute_policy_check', digits=(10, 3))
    eoq_check = fields.Float('EOQ recalculado', compute='_compute_policy_check')
    ss_check = fields.Float('SS recalculado', compute='_compute_policy_check')
    rop_check = fields.Float('ROP recalculado', compute='_compute_policy_check')
    lead_time_days = fields.Integer('Lead time (dias)', compute='_compute_policy_check')

    @api.depends('company_id')
    def _compute_mabara_location(self):
        wh = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        for t in self:
            t.mabara_location_id = t.mabara_location_id or wh.lot_stock_id

    @api.depends('annual_demand', 'holding_rate', 'order_cost', 'standard_price', 'monthly_demand',
                 'monthly_sigma', 'lead_time_months', 'service_z')
    def _compute_policy_check(self):
        for t in self:
            h = t.standard_price * t.holding_rate
            t.holding_cost = h
            t.eoq_check = round(math.sqrt(2 * t.annual_demand * t.order_cost / h)) if h > 0 else 0
            ss = t.service_z * t.monthly_sigma * math.sqrt(t.lead_time_months) if t.lead_time_months > 0 else 0
            t.ss_check = round(ss)
            t.rop_check = round(t.monthly_demand * t.lead_time_months + ss)
            t.lead_time_days = round(t.lead_time_months * 30)

    def action_apply_inventory_policy(self):
        """ROP -> minimo; ROP + EOQ -> maximo; lead time -> plazo del proveedor."""
        wh = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        buy = self.env['stock.route'].search([('rule_ids.action', '=', 'buy')], limit=1)
        for t in self:
            if not (t.reorder_point_official and t.eoq_official):
                raise UserError(_('%s no tiene EOQ/ROP definidos.') % t.display_name)
            product = t.product_variant_id
            if buy:
                t.route_ids = [(4, buy.id)]
            # Odoo 19 no tiene multiplo de pedido: se pide hasta ROP + EOQ (pedido ~ EOQ al llegar al ROP)
            vals = {'product_min_qty': t.reorder_point_official,
                    'product_max_qty': t.reorder_point_official + t.eoq_official, 'trigger': 'auto'}
            op = self.env['stock.warehouse.orderpoint'].search(
                [('product_id', '=', product.id), ('warehouse_id', '=', wh.id)], limit=1)
            if op:
                op.write(vals)
            else:
                vals.update(product_id=product.id, warehouse_id=wh.id, location_id=wh.lot_stock_id.id)
                if buy:
                    vals['route_id'] = buy.id
                self.env['stock.warehouse.orderpoint'].create(vals)
            t.seller_ids.write({'delay': t.lead_time_days})
        return True


class StockWarehouseOrderpoint(models.Model):
    _inherit = 'stock.warehouse.orderpoint'

    m_code = fields.Char('Código maestro', related='product_id.default_code')
    m_name = fields.Char('Descripción estándar', related='product_id.name')
    m_uom = fields.Char('Unidad de medida', related='product_id.uom_id.name')
    m_abc = fields.Selection(related='product_id.product_tmpl_id.abc_class', string='Clasificación ABC')
    m_demand = fields.Float('Demanda anual proyectada', related='product_id.product_tmpl_id.annual_demand',
                            digits=(16, 0))
    m_eoq = fields.Float('EOQ (cantidad a pedir)', related='product_id.product_tmpl_id.eoq_official',
                         digits=(16, 0))
    m_ss = fields.Float('Stock de seguridad', related='product_id.product_tmpl_id.safety_stock_official',
                        digits=(16, 0))
    m_rop = fields.Float('Punto de reorden (ROP)', related='product_id.product_tmpl_id.reorder_point_official',
                         digits=(16, 0))
    m_lead = fields.Float('Lead time (meses)', related='product_id.product_tmpl_id.lead_time_months',
                          digits=(6, 2))
    m_state = fields.Char('Estado', compute='_compute_m_state')

    def _compute_m_state(self):
        for o in self:
            o.m_state = 'Activo' if o.active else 'Archivado'

    # ---- Alerta al LLEGAR al punto de reorden (Odoo solo avisa por debajo del minimo) ----------------
    m_stock = fields.Float('Stock actual', related='qty_on_hand', digits=(16, 0))
    m_min = fields.Float('Mínimo (ROP)', related='product_min_qty', digits=(16, 0))
    m_max = fields.Float('Máximo (ROP + EOQ)', related='product_max_qty', digits=(16, 0))
    m_alert = fields.Selection([('ok', 'Normal'), ('alert', 'REPONER')], string='Alerta',
                               compute='_compute_m_alert')

    @api.depends('qty_on_hand', 'product_min_qty', 'qty_forecast')
    def _compute_m_alert(self):
        for o in self:
            rounding = o.product_uom.rounding or 0.01
            o.m_alert = 'alert' if float_compare(o.qty_forecast, o.product_min_qty, precision_rounding=rounding) <= 0 else 'ok'

    @api.depends('replenishment_uom_id', 'product_min_qty', 'product_max_qty',
                 'product_id', 'location_id', 'product_id.seller_ids.delay', 'company_id.horizon_days')
    def _compute_qty_to_order_computed(self):
        """Igual que Odoo, pero pide tambien cuando el stock es IGUAL al minimo (ROP): <= en lugar de <."""
        def to_compute(orderpoint):
            rounding = orderpoint.product_uom.rounding
            return (orderpoint.id and float_compare(orderpoint.qty_forecast, orderpoint.product_min_qty,
                                                    precision_rounding=rounding) <= 0)

        orderpoints = self.filtered(to_compute)
        qty_in_progress_by_orderpoint = orderpoints._quantity_in_progress()
        for orderpoint in orderpoints:
            orderpoint.qty_to_order_computed = orderpoint._get_qty_to_order(
                qty_in_progress_by_orderpoint=qty_in_progress_by_orderpoint)
        (self - orderpoints).qty_to_order_computed = False

    def _get_qty_to_order(self, qty_in_progress_by_orderpoint=None):
        self.ensure_one()
        qty_to_order = 0.0
        qty_in_progress_by_orderpoint = qty_in_progress_by_orderpoint or {}
        qty_in_progress = qty_in_progress_by_orderpoint.get(self.id)
        if qty_in_progress is None:
            qty_in_progress = self._quantity_in_progress()[self.id]
        rounding = self.product_uom.rounding
        if float_compare(self.qty_forecast, self.product_min_qty, precision_rounding=rounding) <= 0:
            product_context = self._get_product_context()
            qty_forecast_with_visibility = self.product_id.with_context(product_context).read(
                ['virtual_available'])[0]['virtual_available'] + qty_in_progress
            qty_to_order = max(self.product_min_qty, self.product_max_qty) - qty_forecast_with_visibility
            qty_to_order = self._get_multiple_rounded_qty(qty_to_order)
        return qty_to_order

    @api.depends('location_id', 'product_min_qty', 'route_id', 'product_id.route_ids',
                 'product_id.stock_move_ids.date', 'product_id.stock_move_ids.state',
                 'product_id.seller_ids', 'product_id.seller_ids.delay', 'company_id.horizon_days')
    def _compute_deadline_date(self):
        super()._compute_deadline_date()
        today = fields.Date.today()
        for o in self:
            if float_compare(o.qty_on_hand, o.product_min_qty, precision_rounding=o.product_uom.rounding or 0.01) == 0:
                o.deadline_date = today
