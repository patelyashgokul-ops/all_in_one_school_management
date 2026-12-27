from datetime import date
from unittest.mock import patch

from odoo import Command
from odoo.tools.binary import BinaryBytes
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestSchoolAdmission(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.reg = new_test_user(cls.env, context={"no_reset_password": True}, login="qa.school.reg", groups="all_in_one_school_management.group_registrar")
        cls.head = new_test_user(cls.env, context={"no_reset_password": True}, login="qa.school.head", groups="all_in_one_school_management.group_principal")
        cls.other = new_test_user(cls.env, context={"no_reset_password": True}, login="qa.school.other")
        cls.manager = new_test_user(cls.env, context={"no_reset_password": True}, login="qa.school.admin", groups="all_in_one_school_management.group_manager")
        cls.parent = cls.env["res.partner"].create({"name": "Raj Patel QA"})
        cls.year = cls.env["school.year"].with_user(cls.manager).create({
            "name": "QA 2025-26", "date_start": "2025-06-01", "date_end": "2026-05-31", "state": "open",
        })
        cls.grade = cls.env["school.grade"].with_user(cls.manager).create({"name": "QA Grade 7"})
        cls.a, cls.b = cls.env["school.section"].with_user(cls.manager).create([
            {"name": name, "capacity": 40, "grade_id": cls.grade.id, "year_id": cls.year.id}
            for name in ["A", "B"]
        ])
        cls.App = cls.env["school.application"].with_user(cls.reg)
        cls.kind = cls.env["school.document.kind"].create({"name": "QA age proof"})
        cls.base_vals = {
            "applicant_name": "Aarav Patel QA", "target_section_id": cls.a.id,
            "start_date": "2025-06-02", "birth_date": "2013-07-18",
            "guardian_partner_id": cls.parent.id, "billing_partner_id": cls.parent.id,
            "requested_roll": 24,
        }

    def application(self, **extra):
        return self.App.create(dict(self.base_vals, **extra))

    def approved(self, **extra):
        app = self.application(**extra)
        app.action_verify()
        app.with_user(self.head).action_approve()
        return app

    def admit(self, **extra):
        app = self.approved(**extra)
        app.action_confirm()
        return app.enrollment_id

    def test_a01_admit(self):
        app = self.approved()
        self.assertFalse(app.enrollment_id)
        app.action_confirm()
        e = app.enrollment_id
        self.assertEqual(app.state, "enrolled")
        self.assertEqual(e.student_id.name, "Aarav Patel QA")
        self.assertTrue(e.student_id.admission_no)
        self.assertEqual(e.student_id.guardian_ids.partner_id.id, self.parent.id)
        self.assertFalse(e.student_id.guardian_ids.financial_access)
        self.assertFalse(e.student_id.guardian_ids.academic_access)
        self.assertEqual((e.section_id.id, e.roll_no), (self.a.id, 24))
        self.assertEqual(e.placement_ids.student_id.id, e.student_id.id)
        self.assertEqual(self.a.seats_available, 39)
        self.assertEqual(app.approved_by.id, self.head.id)
        self.assertEqual(set(app.decision_ids.mapped("action")), {"verified", "approved", "enrolled"})

    def test_a02_confirm_retry(self):
        app = self.approved()
        first = app.action_confirm()
        second = app.action_confirm()
        self.assertEqual(first["res_id"], second["res_id"])
        self.assertEqual(len(app.enrollment_id.placement_ids), 1)
        self.assertEqual(len(app.enrollment_id.student_id.enrollment_ids), 1)
        self.assertEqual(len(app.decision_ids), 3)

    def test_a03_full_then_retry(self):
        self.a.capacity = 1
        self.admit()
        app = self.approved(applicant_name="Other Student", requested_roll=0)
        app.action_confirm()
        self.assertEqual(app.state, "waitlisted")
        self.assertFalse(app.enrollment_id)
        self.assertFalse(self.env["school.student"].search([("name", "=", "Other Student")]))
        self.a.capacity = 2
        app.action_confirm()
        self.assertEqual(app.enrollment_id.roll_no, 1)

    def test_a04_documents_and_state(self):
        self.year.required_kind_ids = [Command.link(self.kind.id)]
        app = self.application()
        with self.assertRaises(UserError):
            app.action_confirm()
        with self.assertRaisesRegex(UserError, "QA age proof"):
            app.action_verify()
        doc = self.env["school.application.document"].with_user(self.reg).create({
            "application_id": app.id, "kind_id": self.kind.id, "filename": "sample.txt",
            "file_data": BinaryBytes(b"Fictional sample"),
        })
        app.action_verify()
        self.assertEqual(doc.checked_by.id, self.reg.id)
        with self.assertRaises(UserError):
            doc.write({"filename": "changed.txt"})
        with self.assertRaises(UserError):
            app.write({"applicant_name": "Wrong name"})
        review = app.with_user(self.head)
        review.reason = "Review identity"
        review.action_return()
        self.assertFalse(app.verified_by)
        self.assertEqual(doc.verification_state, "pending")
        with self.assertRaises(AccessError):
            doc.with_user(self.other).read(["file_data"])

    def test_a05_duplicate_year(self):
        e = self.admit()
        app = self.approved(existing_student_id=e.student_id.id)
        with self.assertRaisesRegex(UserError, "existing enrollments"):
            app.action_confirm()
        self.assertFalse(app.enrollment_id)
        duplicate = self.application()
        with self.assertRaisesRegex(UserError, "Possible duplicate"):
            duplicate.action_verify()

    def test_a06_transfer_history(self):
        e = self.admit()
        wizard = self.env["school.transfer"].with_user(self.reg).create({
            "enrollment_id": e.id, "section_id": self.b.id, "date_from": "2025-10-01",
            "reason": "Section change", "roll_no": 12,
        })
        wizard.action_apply()
        a, b = e.placement_ids.sorted("date_from")
        self.assertEqual(a.date_to, date(2025, 9, 30))
        self.assertEqual(b.date_from, date(2025, 10, 1))
        self.assertEqual((e.section_id.id, e.roll_no), (self.b.id, 12))
        self.assertEqual(len(e.student_id.enrollment_ids), 1)
        self.assertEqual((self.a.seats_available, self.b.seats_available), (40, 39))
        with self.assertRaises(UserError):
            wizard.action_apply()

    def test_a07_company_boundary(self):
        second = self.env["res.company"].create({"name": "QA separate school"})
        grade = self.env["school.grade"].with_company(second).create({"name": "Other grade"})
        self.assertFalse(self.env["school.grade"].with_user(self.reg).search([("id", "=", grade.id)]))
        with self.assertRaises(AccessError):
            grade.with_user(self.reg).read(["name"])
        with self.assertRaises(UserError):
            self.env["school.section"].with_context(allowed_company_ids=[self.env.company.id, second.id]).create({
                "name": "X", "year_id": self.year.id, "grade_id": grade.id,
                "company_id": self.env.company.id,
            })

    def test_roles_and_workflow(self):
        app = self.application()
        with self.assertRaises(AccessError):
            app.with_user(self.other).read(["number"])
        with self.assertRaises(AccessError):
            app.with_user(self.other).action_verify()
        with self.assertRaises(AccessError):
            app.write({"state": "approved"})
        app.action_verify()
        with self.assertRaises(AccessError):
            app.action_approve()
        self.reg.group_ids = [Command.link(self.env.ref("all_in_one_school_management.group_principal").id)]
        with self.assertRaisesRegex(AccessError, "different person"):
            app.action_approve()
        with self.assertRaises(AccessError):
            self.env["school.decision"].with_user(self.reg).create({"action": "approved"})
        with self.assertRaises(AccessError):
            self.env["school.student"].with_user(self.reg).create({"name": "Manual"})

    def test_rollback_after_placement_failure(self):
        app = self.approved()
        with patch.object(type(self.env["school.placement"]), "_issue", side_effect=ValidationError("QA failure")):
            with self.assertRaisesRegex(ValidationError, "QA failure"):
                app.action_confirm()
        self.assertEqual(app.state, "approved")
        self.assertFalse(app.enrollment_id)
        self.assertFalse(self.env["school.student"].search([("name", "=", app.applicant_name)]))
        self.assertEqual(self.a.seats_available, 40)

    def test_roll_collision(self):
        e = self.admit()
        other = self.approved(applicant_name="Another student")
        with self.assertRaisesRegex(ValidationError, "unused"):
            other.action_confirm()
        self.assertEqual(e.roll_no, 24)
        self.assertFalse(other.enrollment_id)

    def test_returning_student(self):
        old = self.admit()
        y = self.env["school.year"].create({
            "name": "QA next", "date_start": "2026-06-01", "date_end": "2027-05-31", "state": "open",
        })
        g = self.env["school.grade"].create({"name": "QA Grade 8"})
        s = self.env["school.section"].create({"name": "B", "year_id": y.id, "grade_id": g.id})
        new = self.admit(existing_student_id=old.student_id.id, start_date="2026-06-01",
                         target_section_id=s.id, requested_roll=12)
        self.assertEqual(new.previous_id, old)
        self.assertEqual(new.student_id, old.student_id)
        self.assertEqual(len(old.student_id.guardian_ids), 1)
        self.assertEqual((old.roll_no, new.roll_no), (24, 12))
        self.assertEqual(old.state, "completed")
        self.assertEqual(old.placement_ids.section_id.id, self.a.id)

    def test_form_defaults(self):
        with Form(self.App) as form:
            form.applicant_name = "Aarav form"
            form.birth_date = date(2013, 7, 18)
            form.target_section_id = self.a
            form.guardian_partner_id = self.parent
        app = form.record
        self.assertEqual(app.start_date, self.year.date_start)
        self.assertEqual(app.billing_partner_id.id, self.parent.id)
        self.assertEqual(app.state, "draft")

    def test_form_document_creation_and_review(self):
        self.year.required_kind_ids = [Command.link(self.kind.id)]
        app = self.application(document_ids=[Command.create({
            "kind_id": self.kind.id, "filename": "sample.txt", "file_data": "U2FtcGxl",
        })])
        self.assertEqual(app.document_ids.file_data.content, b"Sample")
        app.action_verify()
        app.with_user(self.head).action_approve()
        app.action_confirm()
        self.assertEqual(app.state, "enrolled")

    def test_rejection_and_withdrawal(self):
        app = self.application()
        app.action_verify()
        head = app.with_user(self.head)
        with self.assertRaises(UserError):
            head.action_reject()
        head.reason = "Incomplete record"
        head.action_reject()
        self.assertEqual(app.state, "rejected")
        self.assertEqual(app.decision_ids[0].reason, "Incomplete record")
        app2 = self.application(reason="Family withdrew")
        app2.action_withdraw()
        self.assertEqual(app2.state, "withdrawn")
        self.assertFalse(app.enrollment_id or app2.enrollment_id)

    def test_guardian_rights(self):
        e = self.admit()
        contact = self.env["res.partner"].create({"name": "Second QA guardian"})
        link = self.env["school.guardian.link"].with_user(self.reg).create({
            "student_id": e.student_id.id, "partner_id": contact.id,
            "relationship": "emergency", "academic_access": True, "financial_access": True,
        })
        self.assertFalse(link.academic_access or link.financial_access)
        with self.assertRaises(ValidationError):
            link.with_user(self.manager).write({"academic_access": True})
        self.assertEqual(len(e.student_id.guardian_ids), 2)

    def test_permissions_and_close(self):
        e = self.admit()
        link = e.student_id.guardian_ids
        with self.assertRaises(AccessError):
            link.write({"financial_access": True})
        link.with_user(self.manager).write({"academic_access": True})
        self.assertTrue(link.academic_access)
        self.year.state = "closed"
        with self.assertRaises(UserError):
            self.year.write({"state": "open"})
        with self.assertRaises(UserError):
            self.application(applicant_name="Closed year")


    def test_distinct_pupils(self):
        first = self.admit()
        second = self.application(requested_roll=25)
        with self.assertRaisesRegex(UserError, "Possible duplicate"):
            second.action_verify()
        second.identity_review = "Verified separate birth documents for two different children."
        second.action_verify()
        with self.assertRaises(UserError):
            second.action_confirm()
        second.with_user(self.head).action_approve()
        second.action_confirm()
        self.assertNotEqual(second.enrollment_id.student_id, first.student_id)
        self.assertEqual(second.enrollment_id.roll_no, 25)
        self.assertIn(second.identity_review, second.decision_ids.mapped("reason"))

    def test_no_implicit_portal_login(self):
        e = self.admit()
        link = e.student_id.guardian_ids.with_user(self.manager)
        link.write({"academic_access": True, "financial_access": False})
        self.assertFalse(self.parent.user_ids)
        self.assertTrue(link.academic_access)
        self.assertFalse(link.financial_access)
        portal = new_test_user(self.env, context={"no_reset_password": True},
                               login="qa.school.family", groups="base.group_portal")
        with self.assertRaises(AccessError):
            e.student_id.with_user(portal).read(["admission_no"])

