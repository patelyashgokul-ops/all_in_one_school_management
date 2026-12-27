"""Commit one fictional invoice draft on an isolated database, with two competing requests."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from odoo import api
from odoo.http.retrying import retrying
from odoo.addons.all_in_one_school_management.qa.scenario import SchoolScenario


def race(root):
    if not root.cr.dbname.startswith("ss5_race_"):
        raise RuntimeError("Use a fresh ss5_race_<suffix> test database.")
    school = SchoolScenario(root)
    item = school.prepare()
    rid, uid, cid, registry = item.id, school.billing.id, root.company.id, root.registry
    root.cr.commit()
    barrier = Barrier(2, timeout=20)

    def request(index):
        with registry.cursor() as cr:
            local = api.Environment(cr, uid, {"allowed_company_ids": [cid]})
            tries = 0

            def go():
                nonlocal tries
                tries += 1
                line = local["school.billing.run"].browse(rid)
                if tries == 1:
                    assert not line.invoice_id
                    barrier.wait()
                return line.action_prepare()["res_id"]
            return retrying(go, local), tries

    with ThreadPoolExecutor(max_workers=2) as workers:
        responses = list(workers.map(request, range(2)))
    with registry.cursor() as cr:
        local = api.Environment(cr, uid, {"allowed_company_ids": [cid]})
        run = local["school.billing.run"].browse(rid)
        assert responses[0][0] == responses[1][0] == run.invoice_id.id
        assert local["account.move"].search_count([("invoice_origin", "=", run.invoice_id.invoice_origin)]) == 1
        assert run.invoice_id.amount_total == 30000
        print("PASS one draft, two callers", responses)


race(env)
