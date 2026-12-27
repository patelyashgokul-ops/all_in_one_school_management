"""Fictional integration fixture for an isolated school database. No commits."""
from datetime import date, timedelta

from odoo import Command

SUBJECTS = ["English", "Mathematics", "Science", "Social Science", "Computer"]
SCORES = [85, 92, 88, 80, 95]


class SchoolScenario:
    def __init__(self, env, seeded=False):
        self.env = env
        key = "demo" if seeded else "qa"
        self.room = "East-201" if seeded else "QA-201"

        def user(name, group):
            return env["res.users"].with_context(no_reset_password=True, mail_create_nosubscribe=True).create({
                "name": "Example " + name, "login": f"ss5.{key}.{name}@example.invalid",
                "group_ids": [Command.set([env.ref("all_in_one_school_management." + group).id])],
            })

        self.manager = user("admin", "group_manager")
        self.principal = user("principal", "group_principal")
        self.teacher = user("teacher", "group_teacher")
        self.other = user("other", "group_teacher")
        self.billing = user("billing", "group_billing")
        self.transport = user("driver", "group_transport")

        if seeded:
            def demo(code):
                return env.ref("all_in_one_school_management." + code)
            self.year, self.year8 = demo("year_25"), demo("year_26")
            self.grade, self.grade8 = demo("grade7"), demo("grade8")
            self.a, self.b, self.c = demo("section_a"), demo("section_b"), demo("section_next")
            self.year8.state = "open"
            self.parent, app = demo("guardian_raj"), demo("aarav")
            self.e = self.confirm(app)
        else:
            self.year, self.year8 = env["school.year"].create([
                {"name": "School QA 25", "date_start": "2025-06-01", "date_end": "2026-05-31", "state": "open"},
                {"name": "School QA 26", "date_start": "2026-06-01", "date_end": "2027-05-31", "state": "open"},
            ])
            self.grade8 = env["school.grade"].create({"name": "School QA 8"})
            self.grade = env["school.grade"].create({"name": "School QA 7", "next_grade_id": self.grade8.id})
            self.a, self.b, self.c = env["school.section"].create([
                {"name": name, "year_id": y.id, "grade_id": g.id, "capacity": 40}
                for name, y, g in [("A", self.year, self.grade), ("B", self.year, self.grade),
                                  ("B", self.year8, self.grade8)]
            ])
            self.parent = env["res.partner"].create({"name": "Raj Patel QA"})
            self.e = self.admit("Sample Pupil", 24)

        self.t, self.t2 = self.as_user("teacher", self.manager).create([
            {"user_id": self.teacher.id, "staff_no": key + "S5-1"}, {"user_id": self.other.id, "staff_no": key + "S5-2"}])
        self.assignments = []
        for i, name in enumerate(SUBJECTS):
            subject = self.as_user("subject", self.manager).create({"name": name, "code": key + "S5-" + str(i)})
            self.assignments.append(self.assignment(self.a, self.t, subject))
        self.slot(0)
        self.currency = env.ref("base.INR")
        self.currency.active = True

    def as_user(self, model, user):
        return self.env["school." + model].with_user(user)

    def confirm(self, app):
        app.with_user(self.manager).action_verify()
        app.with_user(self.principal).action_approve()
        app.with_user(self.manager).action_confirm()
        return app.sudo().enrollment_id

    def admit(self, name, roll=0, target=None):
        target = target or self.a
        return self.confirm(self.as_user("application", self.manager).create({
            "applicant_name": name, "birth_date": "2013-07-18", "start_date": target.year_id.date_start + timedelta(days=1),
            "guardian_partner_id": self.parent.id, "billing_partner_id": self.parent.id,
            "target_section_id": target.id, "requested_roll": roll}))

    def assignment(self, section, teacher, subject):
        return self.as_user("teaching.assignment", self.manager).create({
            "teacher_id": teacher.id, "section_id": section.id, "subject_id": subject.id,
            "date_from": section.year_id.date_start, "date_to": section.year_id.date_end})

    def slot(self, weekday, assignment=None, start=9, end=10, room=None):
        assignment = assignment or self.assignments[0]
        return self.as_user("slot", self.manager).create({
            "assignment_id": assignment.id, "weekday": str(weekday),
            "start_time": start, "end_time": end, "room": room or self.room})

    def register(self, day="2025-06-02", status="present", confirm=True):
        r = self.as_user("register", self.teacher).create({
            "day": day, "assignment_id": self.assignments[0].id})
        r.line_ids.write({"status": status})
        if confirm:
            r.action_confirm()
        return r

    def hundred(self):
        for i in range(1, 5):
            self.slot(i)
        for n in range(100):
            day = date(2025, 6, 2) + timedelta(days=n // 5 * 7 + n % 5)
            self.register(day, "present" if n < 92 else "absent")

    def exam(self, name="Annual"):
        exam = self.as_user("exam", self.principal).create({
            "name": name, "section_id": self.a.id, "day": "2026-03-02",
            "subject_ids": [Command.create({"assignment_id": a.id}) for a in self.assignments]})
        exam.action_prepare()
        return exam

    def submit(self, exam, scores=SCORES):
        for row in exam.mark_ids.with_user(self.teacher):
            i = [x.id for x in self.assignments].index(row.assignment_id.id)
            if i < len(scores):
                row.write({"entry": str(scores[i])})
                row.action_submit()

    def publish(self):
        exam = self.exam()
        self.submit(exam)
        exam.action_approve()
        exam.action_publish()
        return exam

    def batch(self, exam=None):
        return self.as_user("promotion.batch", self.principal).create({
            "section_id": self.a.id, "target_id": self.c.id, "exam_id": exam.id if exam else False})

    def promote(self, exam):
        batch = self.batch(exam)
        batch.line_ids.write({"roll_no": 12})
        batch.action_confirm()
        batch.action_confirm()
        return batch.line_ids.next_id.sudo()

    def route(self, name, capacity=1):
        return self.as_user("route", self.transport).create({
            "name": name, "bus": name, "trip": "in", "price": 5000, "capacity": capacity,
            "stop_ids": [Command.create({"sequence": 10, "name": "East", "time": 7.5}),
                         Command.create({"sequence": 20, "name": "School", "time": 8.0})]})

    def ride(self, route, enrollment, start="2025-06-02"):
        return self.as_user("bus.assignment", self.transport).create({
            "admission_no": enrollment.student_id.admission_no, "year_id": self.year.id,
            "route_id": route.id, "pickup_id": route.stop_ids[0].id, "drop_id": route.stop_ids[1].id,
            "date_from": start, "date_to": "2026-05-31"})

    def prepare(self, enrollment=None, split=False):
        e = enrollment or self.e
        account = self.env["account.account"].search([
            ("company_ids", "in", self.env.company.ids), ("account_type", "=", "income")], limit=1)
        if not account:
            raise RuntimeError("The test fixture needs a chart with an income account.")
        items = [("Tuition", 22000), ("Exam", 2000), ("Transport", 5000), ("Activity", 1000)]
        if e.year_id == self.year8:
            items = [("Tuition", 35000)]
        plan = self.as_user("fee.plan", self.billing).create({
            "name": "Example annual fees", "year_id": e.year_id.id, "grade_id": e.grade_id.id,
            "currency_id": self.currency.id,
            "line_ids": [Command.create({
                "name": name, "amount": amount, "account_id": account.id,
                "installment": 2 if split and n > 0 else 1,
                "due_date": e.year_id.date_start + timedelta(days=60 if split and n > 0 else 30),
            }) for n, (name, amount) in enumerate(items)],
        })
        return self.as_user("billing.run", self.billing).create({
            "plan_id": plan.id, "enrollment_id": e.id, "invoice_date": e.year_id.date_start + timedelta(days=2)})

    def post(self, enrollment=None):
        run = self.prepare(enrollment)
        run.action_prepare()
        run.invoice_id.action_post()
        return run

    def pay(self, run, amount):
        bank = self.env["account.journal"].search([
            ("company_id", "=", self.env.company.id), ("type", "=", "bank")], limit=1)
        method = bank.inbound_payment_method_line_ids.filtered(lambda m: m.code == "manual")[:1]
        if not method:
            raise RuntimeError("Use a test bank with a manual incoming payment method.")
        # Only in this isolated fixture. An outstanding account is needed for a posted payment.
        method.payment_account_id = bank.default_account_id
        return self.env["account.payment.register"].with_user(self.billing).with_context(
            active_model="account.move", active_ids=run.invoice_id.ids).create({
                "payment_date": date(2026, 9, 15) if self.year.state == "closed" else date(2025, 6, 14), "journal_id": bank.id,
                "payment_method_line_id": method.id, "amount": amount, "currency_id": self.currency.id,
            })._create_payments()

