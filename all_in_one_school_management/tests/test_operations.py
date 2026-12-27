from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, TransactionCase, tagged

from ..qa.scenario import SchoolScenario


@tagged("post_install", "-at_install")
class TestOperations(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.s = SchoolScenario(cls.env)

    def test_b01_b02_payment(self):
        s = self.s
        run = s.prepare()
        self.assertEqual(run.balance, 0)
        first = run.action_prepare()
        self.assertEqual(run.balance, 0)
        inv = run.invoice_id
        self.assertEqual(len(inv.invoice_line_ids), 4)
        self.assertEqual(inv.currency_id.name, "INR")
        inv.action_post()
        self.assertEqual(first["res_id"], run.action_prepare()["res_id"])
        self.assertEqual((run.balance, run.billed), (30000, 30000))
        pay = s.pay(run, 20000)
        self.assertEqual(pay.amount, 20000)
        self.assertEqual(run.balance, 10000)
        self.assertIn("Payment", run.settlement)
        self.assertEqual(len(inv._get_reconciled_payments()), 1)
        self.assertEqual(run.action_receipts()["type"], "ir.actions.report")

    def test_b04_register(self):
        s = self.s
        r = s.register(confirm=False)
        self.assertIsNone(s.e._attendance_data()["percent"])
        r.action_confirm()
        self.assertEqual(s.e._attendance_data()["percent"], 100)

    def test_b05_report(self):
        s = self.s
        e = s.publish()
        self.assertEqual((e.result_ids.total, e.result_ids.maximum, e.result_ids.percentage, e.result_ids.outcome),
                         (440, 500, 88, "pass"))
        body, _ = self.env["ir.actions.report"]._render_qweb_html("all_in_one_school_management.report_school_card", e.result_ids.ids)
        self.assertIn(b"Mathematics", body)

    def test_c04_promotion(self):
        s = self.s
        new = s.promote(s.publish())
        self.assertEqual((new.roll_no, new.previous_id, new.section_id), (12, s.e, s.c))
        self.assertEqual(len(s.e.student_id.enrollment_ids), 2)

    def test_b07_bus(self):
        s = self.s
        route = s.route("East")
        s.ride(route, s.e)
        other = s.admit("Other QA")
        with self.assertRaisesRegex(ValidationError, "full"):
            s.ride(route, other)

    def test_b03_unapply_and_cancel(self):
        s = self.s
        run = s.post()
        pay = s.pay(run, 20000)
        self.assertEqual(run.balance, 10000)
        pay.sudo().action_draft()
        pay.sudo().action_cancel()
        self.assertEqual(run.balance, 30000)
        self.assertFalse(run.invoice_id._get_reconciled_payments())
        self.assertIn("Cancelled", run.settlement)

    def test_credit_note_counts_once(self):
        s = self.s
        run = s.post()
        inv = run.invoice_id
        credit = inv._reverse_moves([{"date": inv.date}], cancel=True)
        self.assertEqual(credit.state, "posted")
        self.assertEqual((run.billed, run.credits, run.balance), (30000, 30000, 0))

    def test_installments_and_plan_freeze(self):
        s = self.s
        one = s.prepare(split=True)
        two = s.as_user("billing.run", s.billing).create({
            "enrollment_id": s.e.id, "plan_id": one.plan_id.id, "installment": 2,
            "invoice_date": "2025-06-03"})
        for r in [one, two]:
            r.action_prepare()
            r.invoice_id.action_post()
        self.assertEqual((one.balance, two.balance), (22000, 8000))
        self.assertNotEqual(one.invoice_id, two.invoice_id)
        with self.assertRaises(UserError):
            one.plan_id.line_ids[:1].write({"amount": 10})

    def test_ordinary_invoice(self):
        s = self.s
        run = s.post()
        other = run.invoice_id.copy()
        self.assertFalse(other.school_run_ids)
        other.partner_id = self.env["res.partner"].create({"name": "Other contact"})
        other.action_post()
        self.assertEqual(run.balance, 30000)
        with self.assertRaises(ValidationError):
            self._attempt_rebill()

    def _attempt_rebill(self):
        draft = self.s.as_user("billing.run", self.s.billing).create({"plan_id": self.env["school.fee.plan"].search([("grade_id","=",self.s.grade.id)],limit=1).id, "enrollment_id": self.s.admit("Sibling").id})
        draft.action_prepare()
        draft.invoice_id.partner_id = self.env["res.partner"].create({"name": "Different payer"})

    def test_b04_hundred_days_and_duplicate(self):
        s = self.s
        s.hundred()
        self.assertEqual(s.e._attendance_data(), {"percent": 92.0, "present": 92, "absent": 8, "leave": 0})
        self.assertEqual(s.e.attendance_summary, "92/100 · 92%")
        with self.assertRaises(UserError):
            s.register()
        with self.assertRaises(UserError):
            s.register("2025-06-08")

    def test_corrections_and_leave(self):
        s = self.s
        day = s.register(status="leave")
        self.assertIsNone(s.e._attendance_data()["percent"])
        with self.assertRaises(UserError):
            day.line_ids.write({"status": "absent"})
        vals = {"line_id": day.line_ids.id, "status": "present", "reason": "Checked paper register"}
        with self.assertRaises(AccessError):
            s.as_user("attendance.correction", s.teacher).create(vals)
        c = s.as_user("attendance.correction", s.principal).create(vals)
        self.assertEqual(c.previous, "leave")
        self.assertEqual(s.e._attendance_data()["percent"], 100)
        s.year.state = "closed"
        with self.assertRaises(UserError):
            c.create(dict(vals, status="absent"))

    def test_transfer_retains_register(self):
        s = self.s
        r = s.register("2025-06-09")
        wizard = s.as_user("transfer", s.manager).create({
            "enrollment_id": s.e.id, "section_id": s.b.id, "date_from": "2025-06-08", "reason": "Move"})
        with self.assertRaises(UserError):
            wizard.action_apply()
        wizard.date_from = "2025-06-10"
        wizard.action_apply()
        self.assertEqual(r.sudo().line_ids.placement_id.section_id, s.a)
        self.assertEqual(s.e.section_id, s.b)
        self.assertEqual(s.e._attendance_data()["percent"], 100)

    def test_b06_mark_limits_and_missing(self):
        s = self.s
        exam = s.exam()
        m = exam.mark_ids[:1].with_user(s.teacher)
        for bad in ("101", "-1", "nan", "inf", "abc"):
            with self.assertRaises(ValidationError):
                m.write({"entry": bad})
        s.submit(exam, [85, 92, 88, 80])
        with self.assertRaisesRegex(UserError, "Computer"):
            exam.action_approve()
        with self.assertRaises(UserError):
            exam.action_publish()
        self.assertFalse(exam.result_ids)

    def test_b05_replace_and_failed_subject(self):
        s = self.s
        exam = s.publish()
        previous = exam.result_ids
        new = exam.browse(exam.action_replace()["res_id"])
        with self.assertRaises(UserError):
            new.action_prepare()
        new.reason = "Teacher review"
        new.action_prepare()
        s.submit(new, [34, 100, 100, 100, 100])
        new.action_approve()
        new.action_publish()
        self.assertEqual((new.result_ids.outcome, new.version, new.result_ids.total), ("fail", 2, 434))
        self.assertEqual((previous.outcome, previous.total), ("pass", 440))
        with self.assertRaises(UserError):
            s.batch(exam)

    def test_zero_and_absence(self):
        s = self.s
        exam = s.exam()
        s.submit(exam, ["A", "0", 100, 100, 100])
        exam.action_approve()
        self.assertFalse(exam.result_ids)
        exam.action_publish()
        self.assertEqual(exam.result_ids.outcome, "fail")
        self.assertEqual(len(exam.mark_ids.filtered("absent")), 1)
        with self.assertRaises(UserError):
            exam.mark_ids.with_user(s.teacher).action_reopen()

    def test_b07_timetable_conflicts(self):
        s = self.s
        s.slot(0, start=10, end=11)
        for teacher, room in [(s.t, "202"), (s.t2, s.room)]:
            a = s.assignment(s.b, teacher, s.assignments[0 if teacher == s.t else 1].subject_id)
            with self.assertRaisesRegex(ValidationError, "booked"):
                s.slot(0, a, 9.5, 10.5, room)
        a = s.assignment(s.a, s.t2, self.env["school.subject"].create({"code": "TEST", "name": "Test"}))
        with self.assertRaises(ValidationError):
            s.slot(0, a, 9.5, 10.5, "203")

    def test_timed_bus_change(self):
        s = self.s
        original = s.ride(s.route("Old"), s.e)
        new_route = s.route("New")
        with self.assertRaises(ValidationError):
            s.ride(new_route, s.e, "2025-09-01")
        original.write({"date_to": "2025-08-31", "change_reason": "Moved"})
        second = s.ride(new_route, s.e, "2025-09-01")
        self.assertEqual((second.date_from - original.date_to).days, 1)

    def test_c04_c05_c06_old_balance(self):
        s = self.s
        s.register()
        exam = s.publish()
        old = s.post()
        s.pay(old, 20000)
        batch = s.batch(exam)
        self.assertIn("10,000", batch.line_ids.dues)
        batch.line_ids.roll_no = 12
        batch.action_confirm()
        batch.action_confirm()
        new = batch.line_ids.next_id.sudo()
        self.assertIsNone(new._attendance_data()["percent"])
        self.assertFalse(self.env["school.billing.run"].search([("enrollment_id", "=", new.id)]))
        later = s.post(new)
        self.assertEqual((old.balance, later.balance), (10000, 35000))
        s.year.state = "closed"
        s.pay(old, 10000)
        self.assertEqual((old.balance, later.balance), (0, 35000))
        self.assertEqual((s.e._attendance_data()["percent"], exam.result_ids.total), (100, 440))
        self.assertEqual(s.e.state, "completed")

    def test_c07_repeat_graduate(self):
        s = self.s
        s.admit("Second")
        repeat = self.env["school.section"].create({
            "grade_id": s.grade.id, "year_id": s.year8.id, "name": "Repeat"})
        batch = s.batch()
        a, b = batch.line_ids
        a.write({"decision": "repeat", "target_id": repeat.id, "reason": "Review"})
        b.write({"decision": "graduate", "target_id": False, "reason": "Leaving"})
        batch.action_confirm()
        self.assertEqual(a.next_id.grade_id, s.grade)
        self.assertFalse(b.next_id)
        self.assertEqual(b.source_id.state, "completed")

    def test_c07_capacity_rollback(self):
        s = self.s
        s.admit("Second")
        s.c.capacity = 1
        batch = s.batch()
        batch.line_ids.write({"reason": "Principal review"})
        with self.assertRaisesRegex(UserError, "full"):
            batch.action_confirm()
        self.assertEqual(batch.state, "draft")
        self.assertFalse(batch.line_ids.next_id)
        self.assertEqual(s.c.seats_available, 1)
        self.assertEqual(set(batch.line_ids.source_id.mapped("state")), {"active"})

    def test_role_boundaries(self):
        s = self.s
        exam = s.exam()
        r = s.register()
        s.post()
        for model, user in (("mark", s.billing), ("result", s.transport), ("billing.run", s.teacher),
                            ("billing.run", s.manager), ("student", s.teacher), ("student", s.transport)):
            with self.assertRaises(AccessError):
                s.as_user(model, user).check_access("read")
        self.assertFalse(s.as_user("attendance", s.other).search([("register_id", "=", r.id)]))
        self.assertFalse(s.as_user("mark", s.other).search([("exam_id", "=", exam.id)]))
        with self.assertRaises(AccessError):
            exam.mark_ids[:1].with_user(s.other).write({"entry": "98"})
        with self.assertRaises(AccessError):
            exam.with_user(s.teacher).action_approve()
        with self.assertRaises(AccessError):
            s.batch().with_user(s.manager).action_confirm()

    def test_forms(self):
        s = self.s
        with Form(s.as_user("register", s.teacher)) as f:
            f.assignment_id = s.assignments[0].with_user(s.teacher)
            f.day = "2025-06-02"
        self.assertEqual(len(f.record.line_ids), 1)
        with Form(s.as_user("promotion.batch", s.principal)) as p:
            p.section_id = s.a.with_user(s.principal)
            p.target_id = s.c.with_user(s.principal)
        self.assertEqual(len(p.record.line_ids), 1)


    def test_user_menus_and_selectors(self):
        s = self.s
        for user, model in [(s.teacher, "menu_mark"), (s.billing, "menu_billing_run"),
                            (s.transport, "menu_bus_assignment"), (s.principal, "menu_exam")]:
            visible = self.env["ir.ui.menu"].with_user(user)._visible_menu_ids()
            self.assertIn(self.env.ref("all_in_one_school_management.menu_school").id, visible)
            self.assertIn(self.env.ref("all_in_one_school_management." + model).id, visible)
        entries = s.as_user("enrollment", s.billing).name_search(s.e.student_id.admission_no)
        self.assertTrue(any(x[0] == s.e.id for x in entries))
        self.assertTrue(s.as_user("teaching.assignment", s.teacher).name_search("English"))
        self.assertFalse(s.as_user("teaching.assignment", s.other).name_search("English"))

    def test_form_save_attendance(self):
        s = self.s
        r = s.register(confirm=False)
        with Form(r) as form:
            with form.line_ids.edit(0) as mark:
                mark.status = "absent"
        r.action_confirm()
        self.assertEqual(s.e._attendance_data()["absent"], 1)

    def test_stale_preview_and_early_promotion(self):
        s = self.s
        b = s.batch()
        with self.assertRaisesRegex(UserError, "reason"):
            b.action_confirm()
        s.admit("Later applicant")
        with self.assertRaisesRegex(UserError, "changed"):
            b.action_confirm()
        self.assertEqual(s.e.state, "active")

    def test_separate_billing_permission(self):
        s = self.s
        inv = s.post().invoice_id
        with self.assertRaises(AccessError):
            inv.with_user(s.teacher).check_access("read")
        self.assertFalse(s.as_user("mark", s.teacher).search([]))
        with self.assertRaises(AccessError):
            s.as_user("bus.assignment", s.teacher).check_access("read")

