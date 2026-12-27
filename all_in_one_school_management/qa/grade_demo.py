"""Run via Odoo shell on a disposable demo database. Posts fictional entries."""
from odoo.addons.all_in_one_school_management.qa.scenario import SchoolScenario


def check(root):
    if not root.cr.dbname.startswith("ss5_demo_"):
        raise RuntimeError("Use a fresh demo test database named ss5_demo_<suffix>.")
    app = root.ref("all_in_one_school_management.aarav")
    assert app.number == "APP-0042"
    if app.state == "draft":
        school = SchoolScenario(root, seeded=True)
        assert school.e.student_id.admission_no == "GV-0001"
        school.ride(school.route("East-1"), school.e)
        school.hundred()
        exam = school.publish()
        old = school.post()
        school.pay(old, 20000)
        assert old.balance == 10000
        new = school.promote(exam)
        assert not root["school.billing.run"].search_count([("enrollment_id", "=", new.id)])
        school.post(new)
    pupil = app.enrollment_id.student_id
    before, after = pupil.enrollment_ids.sorted(lambda e: e.year_id.date_start)
    assert pupil.admission_no == "GV-0001" and (before.roll_no, after.roll_no) == (24, 12)
    assert after.previous_id == before and after.section_id == root.ref("all_in_one_school_management.section_next")
    assert before._attendance_data()["percent"] == 92 and after._attendance_data()["percent"] is None
    card = root["school.result"].search([("enrollment_id", "=", before.id)])
    assert (card.total, card.maximum, card.percentage, card.outcome) == (440, 500, 88, "pass")
    old, later = [root["school.billing.run"].search([("enrollment_id", "=", e.id)]) for e in (before, after)]
    assert old.currency_id.name == later.currency_id.name == "INR"
    assert (old.billed, old.balance, later.balance) == (30000, 10000, 35000)
    receipt = old.invoice_id._get_reconciled_payments()
    assert receipt.amount == 20000
    reports = root["ir.actions.report"]
    card_html = reports._render_qweb_html("all_in_one_school_management.report_school_card", card.ids)[0]
    receipt_html = reports._render_qweb_html("account.action_report_payment_receipt", receipt.ids)[0]
    assert b"Mathematics" in card_html and b"20,000" in receipt_html
    root.cr.commit()
    print("PASS Grade 7 / A, 24 | 92/100 | 440/500 | INR 30000 - 20000 = 10000")
    print("PASS Grade 8 / B, 12 | no attendance | INR 35000 | total open INR 45000")
    print("PASS rendered QWeb card and native receipt")
    return card_html, receipt_html


card_html, receipt_html = check(env)
