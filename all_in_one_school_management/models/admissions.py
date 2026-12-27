from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class Application(models.Model):
    _name = "school.application"
    _inherit = ["school.owned", "mail.activity.mixin"]
    _description = "School admission application"
    _rec_name = "number"
    _rec_names_search = ["number", "applicant_name"]
    _order = "id desc"

    number = fields.Char(string="Application no.", readonly=True, required=True, copy=False, default="/")
    applicant_name = fields.Char(required=True)
    birth_date = fields.Date(required=True)
    existing_student_id = fields.Many2one("school.student", check_company=True, ondelete="restrict")
    identity_review = fields.Char(
        string="Distinct pupil review",
        help="Only for different pupils who share a name and birth date. Record how identity was checked, "
             "without copying private document numbers. A different approver must review the decision.",
    )
    target_section_id = fields.Many2one("school.section", required=True, check_company=True, ondelete="restrict")
    year_id = fields.Many2one(related="target_section_id.year_id", store=True)
    grade_id = fields.Many2one(related="target_section_id.grade_id", store=True)
    start_date = fields.Date(required=True, string="First day")
    requested_roll = fields.Integer(string="Requested roll (0 = auto)", help="Zero selects the first available roll number.")
    guardian_partner_id = fields.Many2one("res.partner", required=True, check_company=True,
                                          string="Guardian", ondelete="restrict")
    billing_partner_id = fields.Many2one("res.partner", required=True, check_company=True,
                                         string="Billing contact", ondelete="restrict")
    document_ids = fields.One2many("school.application.document", "application_id")
    decision_ids = fields.One2many("school.decision", "application_id", readonly=True)
    state = fields.Selection([
        ("draft", "Draft"), ("verified", "Verified"), ("approved", "Approved"),
        ("waitlisted", "Waitlisted"), ("enrolled", "Enrolled"), ("rejected", "Rejected"),
        ("withdrawn", "Withdrawn"),
    ], required=True, default="draft", copy=False, readonly=True, index=True)
    verified_by = fields.Many2one("res.users", readonly=True, copy=False)
    approved_by = fields.Many2one("res.users", readonly=True, copy=False)
    enrollment_id = fields.Many2one("school.enrollment", readonly=True, check_company=True, copy=False)
    reason = fields.Char(string="Reason for return, rejection or withdrawal", copy=False)
    _application_no = models.Constraint("UNIQUE(company_id, number)", "Application number already exists.")
    _positive_roll = models.Constraint("CHECK(requested_roll >= 0)", "Roll number cannot be negative.")

    @api.onchange("target_section_id")
    def _onchange_section(self):
        if self.target_section_id:
            self.start_date = self.target_section_id.year_id.date_start

    @api.onchange("guardian_partner_id")
    def _onchange_guardian(self):
        if self.guardian_partner_id and not self.billing_partner_id:
            self.billing_partner_id = self.guardian_partner_id

    @api.onchange("existing_student_id")
    def _onchange_student(self):
        if self.existing_student_id:
            self.applicant_name = self.existing_student_id.name
            self.birth_date = self.existing_student_id.birth_date

    @api.constrains("applicant_name", "birth_date", "start_date", "target_section_id", "existing_student_id")
    def _check_details(self):
        for r in self:
            year = r.target_section_id.year_id
            if not r.applicant_name.strip() or not r.birth_date < r.start_date:
                raise ValidationError(self.env._("Check applicant name and date of birth."))
            if not year.date_start <= r.start_date <= year.date_end or year.state == "closed":
                raise ValidationError(self.env._("First day must be inside a year that is not closed."))
            if r.existing_student_id and (
                r.existing_student_id.birth_date != r.birth_date
                or r.existing_student_id.name.strip().casefold() != r.applicant_name.strip().casefold()
            ):
                raise ValidationError(self.env._("The selected student's name and birth date must match."))

    @api.model_create_multi
    def create(self, vals_list):
        self._role()
        clean = []
        for v in vals_list:
            if v.get("state", "draft") != "draft":
                raise AccessError(self.env._("New applications must start in Draft."))
            company = self.env.company
            if v.get("company_id", company.id) != company.id:
                raise AccessError(self.env._("Create applications in the active school."))
            number = self.env["ir.sequence"].next_by_code("school.application")
            if not number:
                raise UserError(self.env._("Configure the application sequence."))
            clean.append(dict(v, number=number, state="draft", approved_by=False,
                              verified_by=False, enrollment_id=False, company_id=company.id))
        return super().create(clean)

    def write(self, vals):
        self.check_access("write")
        if set(vals) & {"number", "state", "verified_by", "approved_by", "enrollment_id", "decision_ids"}:
            raise AccessError(self.env._("Use the admission workflow buttons."))
        if set(vals) - {"reason"}:
            self._role()
            if any(a.state != "draft" for a in self):
                raise UserError(self.env._("Return the application to Draft before editing."))
        if any(a.state in ("enrolled", "withdrawn", "rejected") for a in self):
            raise UserError(self.env._("This application is closed."))
        return super().write(vals)

    def _before(self, allowed, role="registrar"):
        self.ensure_one()
        self._role(role)
        self.check_access("write")
        self._serialize()
        if self.state not in allowed:
            raise UserError(self.env._("This action is not available in the current state."))

    def _move(self, new, reason=False, **values):
        old = self.state
        super().write(dict(values, state=new, reason=False))
        self.env["school.decision"]._issue(
            application_id=self.id, action=new, previous_state=old, new_state=new,
            enrollment_id=self.enrollment_id.id, reason=reason,
        )
        return True

    def _check_files(self):
        incomplete = self.document_ids.filtered(lambda d: not d.file_data or not d.filename)
        missing = self.year_id.required_kind_ids - self.document_ids.kind_id
        if missing:
            raise UserError(self.env._("Missing documents: %s", ", ".join(missing.mapped("name"))))
        if incomplete:
            raise UserError(self.env._("Each document needs a file and a filename."))

    def _check_identity(self):
        note = (self.identity_review or "").strip()
        if self.existing_student_id:
            self.existing_student_id.check_access("read")
            if note:
                raise UserError(self.env._("Remove the distinct pupil note when reusing a student."))
            return
        matches = self.env["school.student"].with_context(active_test=False).search([
            ("company_id", "=", self.company_id.id), ("birth_date", "=", self.birth_date),
        ])
        duplicate = any(s.name.strip().casefold() == self.applicant_name.strip().casefold() for s in matches)
        if duplicate and not note:
            raise UserError(self.env._(
                "Possible duplicate. Select the existing student or document why this is a different pupil "
                "in Distinct pupil review."
            ))
        if note and not duplicate:
            raise UserError(self.env._("Use Distinct pupil review only when a matching name and birth date exist."))

    def action_verify(self):
        self._before({"draft"})
        self._check_details()
        self._check_files()
        self._check_identity()
        for document in self.document_ids:
            document._verify()
        return self._move("verified", reason=self.identity_review, verified_by=self.env.uid)

    def action_approve(self):
        self._before({"verified"}, "principal")
        if self.env.user in (self.create_uid, self.verified_by):
            raise AccessError(self.env._("A different person must approve this application."))
        self._check_files()
        self._check_identity()
        return self._move("approved", reason=self.identity_review, approved_by=self.env.uid)

    def _return_or_end(self, new):
        if not (self.reason or "").strip():
            raise UserError(self.env._("Enter a reason before continuing."))
        if new == "draft":
            for document in self.document_ids:
                document._verify(reset=True)
        return self._move(new, reason=self.reason, verified_by=False, approved_by=False)

    def action_return(self):
        self._before({"verified", "approved", "waitlisted"}, "principal")
        return self._return_or_end("draft")

    def action_reject(self):
        self._before({"verified", "approved", "waitlisted"}, "principal")
        return self._return_or_end("rejected")

    def action_withdraw(self):
        self._before({"draft", "verified", "approved", "waitlisted"})
        return self._return_or_end("withdrawn")

    def action_view_enrollment(self):
        self.ensure_one()
        self.check_access("read")
        if not self.enrollment_id:
            raise UserError(self.env._("This application has no enrollment."))
        self.enrollment_id.check_access("read")
        return {"type": "ir.actions.act_window", "res_model": "school.enrollment",
                "res_id": self.enrollment_id.id, "view_mode": "form", "target": "current"}

    def action_confirm(self):
        self._before({"approved", "waitlisted", "enrolled"})
        if self.state == "enrolled":
            return self.action_view_enrollment()
        year, section = self.year_id, self.target_section_id
        year._serialize()
        section._serialize()
        self._check_details()
        self._check_files()
        self._check_identity()
        student = self.existing_student_id
        previous = self.env["school.enrollment"]
        if student:
            student._serialize()
            previous = student.enrollment_ids.sorted(lambda e: e.year_id.date_end)[-1:]
            if previous and previous.year_id.date_end >= year.date_start:
                raise UserError(self.env._("Check existing enrollments. Only a later school year can be added."))
        roll = section._allocate(self.start_date, self.requested_roll)
        if not roll:
            if self.state != "waitlisted":
                self._move("waitlisted", self.env._("No available seat."))
            return {"type": "ir.actions.client", "tag": "reload"}
        with self.env.cr.savepoint():
            if not student:
                admission_no = self.env["ir.sequence"].next_by_code("school.student")
                if not admission_no:
                    raise UserError(self.env._("Configure the student admission sequence."))
                student = self.env["school.student"]._issue(
                    name=self.applicant_name.strip(), admission_no=admission_no, birth_date=self.birth_date,
                )
            if self.guardian_partner_id not in student.guardian_ids.partner_id:
                self.env["school.guardian.link"].create({
                    "company_id": self.company_id.id, "student_id": student.id,
                    "partner_id": self.guardian_partner_id.id, "relationship": "parent",
                    "academic_access": False, "financial_access": False, "valid_from": self.start_date,
                })
            if previous:
                previous._revise(state="completed")
            enrolled = self.env["school.enrollment"]._issue(
                student_id=student.id, application_id=self.id, year_id=year.id, grade_id=self.grade_id.id,
                billing_partner_id=self.billing_partner_id.id, previous_id=previous.id,
            )
            self.env["school.placement"]._issue(
                enrollment_id=enrolled.id, section_id=section.id, roll_no=roll,
                date_from=self.start_date, date_to=year.date_end,
            )
            self._move("enrolled", enrollment_id=enrolled.id)
        return self.action_view_enrollment()


class Document(models.Model):
    _name = "school.application.document"
    _inherit = "school.owned"
    _description = "Admission document"
    _rec_name = "filename"

    application_id = fields.Many2one("school.application", required=True, index=True,
                                     check_company=True, ondelete="restrict")
    kind_id = fields.Many2one("school.document.kind", required=True, check_company=True, ondelete="restrict")
    filename = fields.Char(required=True)
    file_data = fields.Binary(required=True, attachment=False)
    checked_by = fields.Many2one("res.users", readonly=True, copy=False)
    verification_state = fields.Selection([("pending", "Pending"), ("verified", "Verified")],
                                          readonly=True, default="pending", required=True, copy=False)
    _unique = models.Constraint("UNIQUE(application_id, kind_id)", "This document type is already attached.")

    def _verify(self, reset=False):
        super().write({"checked_by": False if reset else self.env.uid,
                       "verification_state": "pending" if reset else "verified"})

    @api.model_create_multi
    def create(self, vals_list):
        for v in vals_list:
            self.env["school.application"].browse(v.get("application_id"))._before({"draft"})
        return super().create([dict(v, checked_by=False, verification_state="pending") for v in vals_list])

    def write(self, vals):
        for app in self.application_id:
            app._before({"draft"})
        if {"application_id", "checked_by", "verification_state"} & vals.keys():
            raise AccessError(self.env._("Use verification on the application."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _only_drafts(self):
        for app in self.application_id:
            app._before({"draft"})

