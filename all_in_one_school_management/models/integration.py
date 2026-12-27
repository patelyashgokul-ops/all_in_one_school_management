from odoo import models


class PromotionLine(models.Model):
    _inherit = "school.promotion.line"

    def _dues(self):
        # Only principals and school administrators can read progression previews.
        # Disclose balances grouped by currency, without giving accounting rights.
        self.ensure_one()
        self.check_access("read")
        totals = {}
        for run in self.env["school.billing.run"].sudo().search([
            ("company_id", "=", self.company_id.id),
            ("enrollment_id.student_id", "=", self.source_id.student_id.id),
            ("enrollment_id.year_id.date_end", "<=", self.source_id.year_id.date_end),
            ("invoice_id.state", "=", "posted"),
        ]):
            c = run.currency_id
            totals[c] = totals.get(c, 0.0) + run._balance()
        return " · ".join(f"{c.name} {c.round(value):,.{c.decimal_places}f}"
                          for c, value in totals.items() if not c.is_zero(value)) or self.env._("No balance")

