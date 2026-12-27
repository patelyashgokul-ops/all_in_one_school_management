from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import SQL


class SchoolOwned(models.AbstractModel):
    _name = "school.owned"
    _description = "School company boundary"
    _check_company_auto = True

    company_id = fields.Many2one(
        "res.company", string="School", required=True, index=True,
        default=lambda self: self.env.company, ondelete="restrict",
    )

    def _role(self, role="registrar"):
        if not self.env.su and not self.env.user.has_group("all_in_one_school_management.group_" + role):
            raise AccessError(self.env._("This operation requires the corresponding school role."))
        self.check_access("read")
        if not self.env.su and any(x.company_id != self.env.company for x in self):
            raise AccessError(self.env._("Switch to this school's company first."))

    def _serialize(self):
        # Updating the shared row forces a stale REPEATABLE READ writer to retry
        # in a fresh transaction. A plain advisory lock would keep its stale snapshot.
        self.check_access("read")
        for row_id in sorted(set(self.ids)):
            self.env.cr.execute(SQL(
                "UPDATE %s SET write_date = write_date WHERE id = %s",
                SQL.identifier(self._table), row_id,
            ), log_exceptions=False)
            if self.env.cr.rowcount != 1:
                raise UserError(self.env._("The record has changed. Reload and retry."))

    def write(self, vals):
        if "company_id" in vals and any(r.company_id.id != vals["company_id"] for r in self):
            raise ValidationError(self.env._("A school record cannot change company."))
        return super().write(vals)


class SchoolYear(models.Model):
    _name = "school.year"
    _inherit = "school.owned"
    _description = "Academic year"
    _order = "date_start desc, id"

    name = fields.Char(required=True)
    date_start = fields.Date(required=True)
    date_end = fields.Date(required=True)
    state = fields.Selection([
        ("planned", "Planned"), ("open", "Open"), ("closed", "Closed")
    ], required=True, default="planned")
    required_kind_ids = fields.Many2many(
        "school.document.kind", string="Required documents", check_company=True,
    )
    _name_unique = models.Constraint("UNIQUE(company_id, name)", "Year name already used.")
    _dates = models.Constraint("CHECK(date_start < date_end)", "Check the school year dates.")

    def write(self, vals):
        for year in self:
            if year.state == "closed":
                raise UserError(self.env._("Closed years are frozen."))
            if year.state == "open" and vals.get("state") == "planned":
                raise UserError(self.env._("An open year cannot go back to planned."))
            if {"date_start", "date_end", "name"} & vals.keys() and self.env["school.section"].search_count(
                [("year_id", "=", year.id)], limit=1
            ):
                raise UserError(self.env._("Do not change year dates or identity after adding sections."))
        return super().write(vals)


class SchoolGrade(models.Model):
    _name = "school.grade"
    _inherit = "school.owned"
    _description = "Grade"
    _order = "sequence, name"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    next_grade_id = fields.Many2one("school.grade", check_company=True, ondelete="restrict")
    _grade_unique = models.Constraint("UNIQUE(company_id, name)", "Grade already exists.")
    _not_self = models.Constraint("CHECK(next_grade_id != id)", "Choose a different next grade.")

    def write(self, vals):
        if "name" in vals and self.env["school.section"].search_count([("grade_id", "in", self.ids)], limit=1):
            raise UserError(self.env._("A grade with sections cannot be renamed."))
        return super().write(vals)


class DocumentKind(models.Model):
    _name = "school.document.kind"
    _inherit = "school.owned"
    _description = "Admission document type"

    name = fields.Char(required=True)
    _type_unique = models.Constraint("UNIQUE(company_id, name)", "Document type already exists.")


class SchoolSection(models.Model):
    _name = "school.section"
    _inherit = "school.owned"
    _description = "Class section"
    _order = "year_id desc, grade_id, name"
    _rec_names_search = ["name", "grade_id.name", "year_id.name"]

    name = fields.Char(string="Section", required=True)
    year_id = fields.Many2one("school.year", required=True, check_company=True, ondelete="restrict")
    grade_id = fields.Many2one("school.grade", required=True, check_company=True, ondelete="restrict")
    teacher_id = fields.Many2one("res.users", string="Class teacher", check_company=True,
                                 domain=[("share", "=", False)])
    capacity = fields.Integer(default=40, required=True)
    placement_ids = fields.One2many("school.placement", "section_id", readonly=True)
    seats_available = fields.Integer(compute="_compute_available", string="Seats at year end")
    _cap_positive = models.Constraint("CHECK(capacity > 0)", "Capacity must be positive.")
    _name_unique = models.Constraint(
        "UNIQUE(company_id, year_id, grade_id, name)", "Section already exists for this year and grade."
    )

    @api.depends("name", "year_id.name", "grade_id.name")
    def _compute_display_name(self):
        for r in self:
            r.display_name = f"{r.grade_id.name} / {r.name} · {r.year_id.name}"

    @api.depends("capacity", "placement_ids.date_to", "year_id.date_end")
    def _compute_available(self):
        for r in self:
            r.seats_available = r.capacity - sum(
                p.date_to == r.year_id.date_end for p in r.placement_ids
            )

    def _allocate(self, start, roll=0):
        """Reserve a roll valid for the entire remaining year. Caller locks first."""
        self.ensure_one()
        if self.year_id.state != "open" or not self.year_id.date_start <= start <= self.year_id.date_end:
            raise ValidationError(self.env._("Choose a date in an open academic year."))
        scoped = self.env["school.placement"].search([
            ("section_id", "=", self.id), ("date_to", ">=", start),
        ])
        # Capacity is the maximum simultaneous count, not the number of historical rolls.
        events = {}
        for line in scoped:
            left = max(start, line.date_from).toordinal()
            end = line.date_to.toordinal() + 1
            events[left] = events.get(left, 0) + 1
            events[end] = events.get(end, 0) - 1
        used = 0
        for event in sorted(events):
            used += events[event]
            if used >= self.capacity:
                return False
        taken = set(scoped.mapped("roll_no"))
        if roll < 0 or roll in taken:
            raise ValidationError(self.env._("Choose an unused positive roll or leave it at zero for automatic numbering."))
        if roll:
            return roll
        return next(n for n in range(1, len(taken) + 2) if n not in taken)

    @api.constrains("year_id", "grade_id", "capacity", "name", "teacher_id")
    def _validate_section(self):
        for rec in self:
            if rec.year_id.state == "closed":
                raise UserError(self.env._("Closed years are frozen."))
            if rec.placement_ids:
                counts = {}
                for line in rec.placement_ids:
                    start, end = line.date_from.toordinal(), line.date_to.toordinal() + 1
                    counts[start] = counts.get(start, 0) + 1
                    counts[end] = counts.get(end, 0) - 1
                used = 0
                for when in sorted(counts):
                    used += counts[when]
                    if used > rec.capacity:
                        raise ValidationError(self.env._("Capacity cannot be lower than existing occupancy."))

    def write(self, vals):
        if {"year_id", "grade_id", "name"} & vals.keys():
            raise ValidationError(self.env._("Create a new section rather than changing a section's identity."))
        return super().write(vals)

