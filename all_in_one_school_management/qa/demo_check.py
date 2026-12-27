"""Run through Odoo shell on a disposable database with demo data. Commits the sample admission."""
from odoo import Command


def run(root):
    if not root.cr.dbname.startswith("ss_core_demo_"):
        raise RuntimeError("Run in a fresh ss_core_demo_<suffix> test database only.")
    app = root.ref("all_in_one_school_management.aarav")
    assert app.number == "APP-0042", app.number
    assert app.document_ids.file_data.content == b"Sample only"
    if app.state == "draft":
        registrar = root.ref("base.user_admin")
        principal = root["res.users"].with_context(no_reset_password=True).create({
            "login": "sample.principal@example.invalid", "name": "Sample Principal",
            "group_ids": [Command.set([root.ref("all_in_one_school_management.group_principal").id])],
        })
        app.with_user(registrar).action_verify()
        app.with_user(principal).action_approve()
        app.with_user(registrar).action_confirm()
        root.cr.commit()
    assert app.state == "enrolled"
    e = app.enrollment_id
    assert app.with_user(root.ref("base.user_admin")).action_confirm()["res_id"] == e.id
    assert e.student_id.admission_no == "GV-0001", e.student_id.admission_no
    assert e.student_id.name == "Aarav Patel"
    assert e.section_id == root.ref("all_in_one_school_management.section_a") and e.roll_no == 24
    assert e.section_id.seats_available == 39
    assert len(e.student_id.guardian_ids) == len(e.student_id.enrollment_ids) == len(e.placement_ids) == 1
    print("PASS", app.number, e.student_id.display_name, e.section_id.display_name, "roll", e.roll_no,
          "available", e.section_id.seats_available, "enrollment_id", e.id)


run(env)
