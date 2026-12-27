"""Optional Odoo shell integration test. Commits fictional records in a disposable database only."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from odoo import Command, api
from odoo.http.retrying import retrying


def run(root):
    db = root.cr.dbname
    if not db.startswith("ss_core_race_"):
        raise RuntimeError("Use a dedicated empty test database named ss_core_race_<suffix>.")
    tag = uuid4().hex[:8]
    registry = root.registry
    company = root.company.id

    def user(role):
        return root["res.users"].with_context(no_reset_password=True, mail_create_nosubscribe=True).create({
            "name": "Sample " + role, "login": f"{role}-{tag}@example.invalid",
            "group_ids": [Command.set([root.ref("all_in_one_school_management.group_" + role).id])],
        }).id

    reg, head = user("registrar"), user("principal")
    year = root["school.year"].create({
        "name": "Race " + tag, "date_start": "2025-06-01", "date_end": "2026-05-31", "state": "open"
    })
    grade = root["school.grade"].create({"name": "QA " + tag})
    section = root["school.section"].create({
        "name": "A", "grade_id": grade.id, "year_id": year.id, "capacity": 1
    })
    parent = root["res.partner"].create({"name": "Fictional parent " + tag})
    applications = []
    for idx in (1, 2):
        app = root["school.application"].with_user(reg).create({
            "applicant_name": f"Seat test {tag} {idx}", "birth_date": "2013-01-02",
            "guardian_partner_id": parent.id, "billing_partner_id": parent.id,
            "start_date": year.date_start, "target_section_id": section.id,
        })
        app.action_verify()
        app.with_user(head).action_approve()
        applications.append(app.id)
    root.cr.commit()
    gate = Barrier(2, timeout=20)

    def worker(app_id):
        with registry.cursor() as cr:
            local = api.Environment(cr, reg, {"allowed_company_ids": [company]})
            attempts = 0

            def attempt():
                nonlocal attempts
                attempts += 1
                item = local["school.application"].browse(app_id)
                if attempts == 1:
                    # Both transactions must observe an available seat before either confirms.
                    assert item.target_section_id.seats_available == 1
                    gate.wait()
                item.action_confirm()
                return item.state
            status = retrying(attempt, local)
            return (status, attempts)

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(worker, applications))
    with registry.cursor() as cr:
        check = api.Environment(cr, reg, {"allowed_company_ids": [company]})
        rows = check["school.application"].browse(applications)
        assert sorted(rows.mapped("state")) == ["enrolled", "waitlisted"], outcomes
        assert len(rows.enrollment_id) == 1
        assert len(rows.enrollment_id.placement_ids) == 1
        assert rows.enrollment_id.section_id.seats_available == 0
        assert check["school.student"].search_count([("name", "ilike", "Seat test " + tag)]) == 1
        print("PASS concurrent final seat", outcomes, "one student, enrollment and placement")


run(env)

