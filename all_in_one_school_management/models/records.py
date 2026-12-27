from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class IssuedRecord(models.AbstractModel):
    _name = "school.issued"
    _inherit = "school.owned"
    _description = "Records issued by the admissions workflow"

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(self.env._("Create this record through the school workflow."))

    def write(self, vals):
        raise AccessError(self.env._("Use the corresponding school action to change this record."))

    @api.model
    def _issue(self, **values):
        # Never inherit caller-provided default_* values when issuing linked records.
        clean = self.with_context({}, allowed_company_ids=[self.env.company.id], lang=self.env.lang)
        return super(IssuedRecord, clean).create(dict(company_id=self.env.company.id, **values))

    def _revise(self, **values):
        return super().write(values)


class Student(models.Model):
    _name = "school.student"
    _inherit = "school.issued"
    _description = "Student"
    _order = "admission_no"
    _rec_names_search = ["admission_no", "name"]

    admission_no = fields.Char(required=True, index=True, copy=False)
    name = fields.Char(required=True, index=True)
    birth_date = fields.Date(required=True)
    active = fields.Boolean(default=True)
    guardian_ids = fields.One2many("school.guardian.link", "student_id", readonly=True)
    enrollment_ids = fields.One2many("school.enrollment", "student_id", readonly=True)
    placement_ids = fields.One2many("school.placement", "student_id", readonly=True)
    _number_unique = models.Constraint("UNIQUE(company_id, admission_no)", "Admission number already in use.")

    @api.depends("admission_no", "name")
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f"{rec.admission_no} · {rec.name}"


class GuardianLink(models.Model):
    _name = "school.guardian.link"
    _inherit = "school.owned"
    _description = "Student and guardian relationship"
    _rec_name = "partner_id"

    student_id = fields.Many2one("school.student", required=True, index=True,
                                 check_company=True, ondelete="restrict")
    partner_id = fields.Many2one("res.partner", string="Guardian", required=True,
                                 check_company=True, ondelete="restrict", index=True)
    relationship = fields.Selection([("parent", "Parent"), ("guardian", "Guardian"),
                                     ("emergency", "Emergency contact")], required=True, default="parent")
    valid_from = fields.Date(required=True, default=fields.Date.context_today)
    valid_to = fields.Date()
    academic_access = fields.Boolean(default=False)
    financial_access = fields.Boolean(default=False)
    _one_link = models.Constraint("UNIQUE(student_id, partner_id)", "This guardian is already linked.")
    _dates = models.Constraint("CHECK(valid_to >= valid_from)", "Invalid guardian validity period.")

    @api.model_create_multi
    def create(self, vals_list):
        if not (self.env.su or self.env.user.has_group("all_in_one_school_management.group_manager")):
            vals_list = [dict(v, academic_access=False, financial_access=False) for v in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        self._role("manager")
        if {"student_id", "partner_id"} & vals.keys():
            raise ValidationError(self.env._("End the old link and add a new one."))
        return super().write(vals)

    @api.constrains("relationship", "academic_access", "financial_access")
    def _check_grants(self):
        for rec in self:
            if rec.relationship == "emergency" and (rec.academic_access or rec.financial_access):
                raise ValidationError(self.env._("Emergency contacts cannot have portal permissions."))


class Enrollment(models.Model):
    _name = "school.enrollment"
    _inherit = "school.issued"
    _description = "Annual school enrollment"
    _order = "id desc"
    _rec_names_search = ["student_id.name", "student_id.admission_no"]

    student_id = fields.Many2one("school.student", required=True, index=True,
                                 check_company=True, ondelete="restrict")
    year_id = fields.Many2one("school.year", required=True, index=True, check_company=True, ondelete="restrict")
    grade_id = fields.Many2one("school.grade", required=True, check_company=True, ondelete="restrict")
    application_id = fields.Many2one("school.application", required=True, check_company=True, ondelete="restrict")
    billing_partner_id = fields.Many2one("res.partner", check_company=True, required=True, ondelete="restrict")
    previous_id = fields.Many2one("school.enrollment", check_company=True, ondelete="restrict")
    state = fields.Selection([("active", "Active"), ("completed", "Completed")], default="active", required=True)
    placement_ids = fields.One2many("school.placement", "enrollment_id", readonly=True)
    section_id = fields.Many2one("school.section", string="Last section", compute="_compute_last", store=True)
    roll_no = fields.Integer(compute="_compute_last", store=True)
    _unique_year = models.Constraint("UNIQUE(student_id, year_id)", "Already enrolled for this year.")
    _one_application = models.Constraint("UNIQUE(application_id)", "Application was already confirmed.")
    _one_next = models.Constraint("UNIQUE(previous_id)", "This enrollment already has a successor.")

    @api.depends("student_id", "year_id")
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f"{rec.student_id.display_name} · {rec.year_id.name}"

    @api.depends("placement_ids.section_id", "placement_ids.roll_no", "placement_ids.date_from")
    def _compute_last(self):
        for rec in self:
            last = rec.placement_ids.sorted("date_from")[-1:]
            rec.section_id = last.section_id
            rec.roll_no = last.roll_no if last else 0

    @api.constrains("previous_id", "student_id", "year_id")
    def _check_previous(self):
        for r in self:
            if r.previous_id and (r.previous_id.student_id != r.student_id
                                  or r.previous_id.year_id.date_end >= r.year_id.date_start):
                raise ValidationError(self.env._("Previous enrollment must belong to the same student in an earlier year."))

    def action_transfer(self):
        self.ensure_one()
        self._role()
        return {
            "type": "ir.actions.act_window", "res_model": "school.transfer",
            "name": self.env._("Transfer section"), "view_mode": "form", "target": "new",
            "context": {"default_enrollment_id": self.id},
        }


class Placement(models.Model):
    _name = "school.placement"
    _inherit = "school.issued"
    _description = "Dated section placement"
    _order = "date_from desc, id desc"
    _rec_name = "section_id"

    enrollment_id = fields.Many2one("school.enrollment", required=True, index=True,
                                    check_company=True, ondelete="restrict")
    student_id = fields.Many2one(related="enrollment_id.student_id", store=True, index=True)
    year_id = fields.Many2one(related="enrollment_id.year_id", store=True)
    section_id = fields.Many2one("school.section", required=True, index=True,
                                 check_company=True, ondelete="restrict")
    roll_no = fields.Integer(required=True)
    date_from = fields.Date(required=True)
    date_to = fields.Date(required=True)
    _interval = models.Constraint("CHECK(date_to >= date_from AND roll_no > 0)", "Invalid dates or roll number.")

    @api.constrains("enrollment_id", "section_id", "date_from", "date_to", "roll_no")
    def _check_placement(self):
        for r in self:
            s, e = r.section_id, r.enrollment_id
            if (e.year_id != s.year_id or e.grade_id != s.grade_id
                    or r.date_from < e.year_id.date_start or r.date_to > e.year_id.date_end):
                raise ValidationError(self.env._("Placement must match the enrollment's grade and school year."))
            if self.search_count([
                ("id", "!=", r.id), ("date_from", "<=", r.date_to), ("date_to", ">=", r.date_from),
                "|", ("enrollment_id", "=", e.id), "&", ("section_id", "=", s.id), ("roll_no", "=", r.roll_no),
            ], limit=1):
                raise ValidationError(self.env._("Overlapping enrollment or roll number."))


class Decision(models.Model):
    _name = "school.decision"
    _inherit = "school.issued"
    _description = "School decision log"
    _order = "id desc"
    _rec_name = "action"

    application_id = fields.Many2one("school.application", required=True, check_company=True, ondelete="restrict")
    enrollment_id = fields.Many2one("school.enrollment", check_company=True, ondelete="restrict")
    action = fields.Char(required=True)
    actor_id = fields.Many2one("res.users", required=True, default=lambda self: self.env.user, ondelete="restrict")
    decided_at = fields.Datetime(required=True, default=fields.Datetime.now)
    reason = fields.Char()
    previous_state = fields.Char()
    new_state = fields.Char()


class Transfer(models.TransientModel):
    _name = "school.transfer"
    _description = "Move to another section"
    _check_company_auto = True

    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    enrollment_id = fields.Many2one("school.enrollment", required=True, check_company=True)
    year_id = fields.Many2one(related="enrollment_id.year_id")
    grade_id = fields.Many2one(related="enrollment_id.grade_id")
    section_id = fields.Many2one("school.section", required=True, check_company=True)
    date_from = fields.Date(required=True)
    roll_no = fields.Integer(help="Leave zero for automatic allocation.")
    reason = fields.Char(required=True)

    def action_apply(self):
        self.ensure_one()
        self.check_access("write")
        e, target = self.enrollment_id, self.section_id
        e._role()
        target._role()
        e.year_id._serialize()
        e._serialize()
        old = e.placement_ids.sorted("date_from")[-1:]
        if not old or e.state != "active" or e.year_id.state != "open":
            raise UserError(self.env._("Only active enrollments in open years can transfer."))
        if target == old.section_id or target.grade_id != e.grade_id or target.year_id != e.year_id:
            raise UserError(self.env._("Select another section in the same year and grade."))
        if not old.date_from < self.date_from <= old.date_to or not self.reason.strip():
            raise UserError(self.env._("Enter a reason and a date after the current placement began."))
        (old.section_id | target)._serialize()
        roll = target._allocate(self.date_from, self.roll_no)
        if not roll:
            raise UserError(self.env._("No seats available in this section."))
        with self.env.cr.savepoint():
            old._revise(date_to=self.date_from - timedelta(days=1))
            self.env["school.placement"]._issue(
                enrollment_id=e.id, section_id=target.id, roll_no=roll,
                date_from=self.date_from, date_to=e.year_id.date_end,
            )
            self.env["school.decision"]._issue(
                application_id=e.application_id.id, enrollment_id=e.id, action="transfer",
                previous_state=old.section_id.display_name, new_state=target.display_name, reason=self.reason,
            )
        return {"type": "ir.actions.act_window_close"}

