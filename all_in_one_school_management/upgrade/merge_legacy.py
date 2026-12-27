"""One-time Odoo 20 pre-upgrade for the complete legacy school suite.

Start with a restored database AND its matching filestore. Use the command in
README.md. This script is deliberately outside automatic version migrations.
It never uninstalls an add-on or deletes a business record.
"""
import logging

from odoo.modules.module import Manifest

_logger = logging.getLogger(__name__)
TARGET = "all_in_one_school_management"
PRIMARY = "smart_school_communications"
SOURCES = ("smart_school_core", "smart_school_academics", "smart_school_fees",
           "smart_school_services", "smart_school_operations", "smart_school_portal",
           "smart_school", PRIMARY)
SUPPORTED = {"20.0.1.2.0", "20.0.1.2.1", "20.0.1.3.0", "20.0.1.3.1"}


def require(ok, reason):
    if not ok:
        raise RuntimeError("School migration stopped. " + reason)


def migrate(cr, version):
    manifest = Manifest.for_addon(TARGET, display_warning=False)
    require(manifest and manifest.get("version") == "20.0.2.0.0",
            "Use the 20.0.2.0.0 single-module package in the configured add-ons path.")
    cr.execute("""SELECT name, id, state, latest_version, demo FROM ir_module_module
                  WHERE name IN %s FOR UPDATE""", (SOURCES + (TARGET,),))
    modules = {name: (pk, state, release, demo) for name, pk, state, release, demo in cr.fetchall()}
    current = modules.get(TARGET)
    active = {key for key in SOURCES if key in modules and modules[key][1] == "installed"}
    if current and current[1] == "installed" and not active:
        _logger.info("The single school module is already installed. No merge required.")
        return
    require(active == set(SOURCES), "All eight legacy school components must be installed.")
    require(not current or current[1] in ("uninstalled", "uninstallable"),
            "The new module has a pending or conflicting installation.")
    require(all(modules[n][2] in SUPPORTED for n in SOURCES), "Unexpected legacy version.")
    require(not any(Manifest.for_addon(n, display_warning=False) for n in SOURCES),
            "Move the eight legacy code folders outside all add-ons paths while Odoo is stopped.")
    cr.execute("""SELECT DISTINCT m.name FROM ir_module_module_dependency d
                  JOIN ir_module_module m ON m.id=d.module_id
                  WHERE d.name IN %s AND m.name NOT IN %s
                  AND m.state IN ('installed','to install','to upgrade','to remove')""",
               (SOURCES, SOURCES + (TARGET,)))
    dependent = [r[0] for r in cr.fetchall()]
    require(not dependent, "Adapt these custom dependents first: " + ", ".join(dependent))
    cr.execute("SELECT 1 FROM ir_model_data WHERE module=%s LIMIT 1", (TARGET,))
    require(not cr.fetchone(), "The target namespace already contains external identifiers.")
    cr.execute("""SELECT name FROM ir_model_data WHERE module IN %s GROUP BY name
                  HAVING count(DISTINCT (model, res_id, noupdate)) > 1""", (SOURCES,))
    collisions = [r[0] for r in cr.fetchall()]
    require(not collisions, "Conflicting external IDs: " + ", ".join(collisions))
    old_ids = tuple(modules[n][0] for n in SOURCES)
    cr.execute("""SELECT name FROM ir_model_constraint WHERE module IN %s
                  GROUP BY name HAVING count(*)>1""", (old_ids,))
    require(not cr.fetchone(), "Conflicting constraint ownership.")
    previous, _, release, demo = modules[PRIMARY]
    if current:
        owner = current[0]
        cr.execute("""UPDATE ir_module_module SET state='installed',latest_version=%s,demo=%s
                      WHERE id=%s""", (release, demo, owner))
    else:
        owner = previous
        cr.execute("UPDATE ir_module_module SET name=%s WHERE id=%s", (TARGET, owner))
        cr.execute("""UPDATE ir_model_data SET name=%s WHERE module='base' AND name=%s
                      AND model='ir.module.module' AND res_id=%s""",
                   ("module_" + TARGET, "module_" + PRIMARY, owner))
        require(cr.rowcount == 1, "The original application external ID is missing.")
    # The retired registry rows are kept for audit. No uninstall hooks are run.
    cr.execute("""UPDATE ir_module_module SET state='uninstallable', application=false,
                  auto_install=false WHERE id IN %s AND id<>%s""", (old_ids, owner))
    cr.execute("UPDATE ir_model_constraint SET module=%s WHERE module IN %s", (owner, old_ids))
    cr.execute("UPDATE ir_model_relation SET module=%s WHERE module IN %s", (owner, old_ids))
    # Odoo gives shared ORM field definitions one alias per defining add-on.
    # Collapse only aliases of the identical record, checked above.
    cr.execute("""DELETE FROM ir_model_data d USING ir_model_data keep
                  WHERE d.module IN %s AND keep.module IN %s AND d.id>keep.id
                  AND d.name=keep.name AND d.model=keep.model
                  AND d.res_id IS NOT DISTINCT FROM keep.res_id""", (SOURCES, SOURCES))
    cr.execute("UPDATE ir_model_data SET module=%s WHERE module IN %s", (TARGET, SOURCES))
    moved = cr.rowcount
    # Keep the original view and template IDs. The ensuing Odoo module update
    # refreshes arch_fs, action tags, template calls and all packaged assets.
    for source in SOURCES:
        prefix = source + "."
        # Update group references in inherited views before Odoo validates
        # the parent forms. Restrict the change to school-owned views.
        cr.execute("""UPDATE ir_ui_view SET arch_db=replace(arch_db::text,%s,%s)::jsonb
                      WHERE strpos(arch_db::text,%s)>0 AND id IN
                      (SELECT res_id FROM ir_model_data WHERE module=%s AND model='ir.ui.view')""",
                   (prefix + "group_", TARGET + ".group_", prefix + "group_", TARGET))
        cr.execute("""UPDATE ir_ui_view SET key=%s || substring(key FROM %s)
                      WHERE left(key,%s)=%s AND id IN
                      (SELECT res_id FROM ir_model_data WHERE module=%s AND model='ir.ui.view')""",
                   (TARGET + ".", len(prefix) + 1, len(prefix), prefix, TARGET))
    cr.execute("UPDATE ir_config_parameter SET key=%s WHERE key=%s",
               (TARGET + ".green_valley_ready", PRIMARY + ".green_valley_ready"))
    _logger.info("Transferred %s school external identifiers. Continue with the module upgrade.", moved)

