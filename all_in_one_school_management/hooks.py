from odoo.exceptions import UserError


def pre_init_hook(env):
    """Prevent a second copy of a school registry on an older database."""
    legacy = ('smart_school_core', 'smart_school_academics', 'smart_school_services', 'smart_school_fees', 'smart_school_operations', 'smart_school_portal', 'smart_school', 'smart_school_communications')
    if env["ir.module.module"].sudo().search_count([
        ("name", "in", legacy), ("state", "in", ["installed", "to install", "to upgrade", "to remove"])
    ]):
        raise UserError(env._(
            "This database uses the earlier multi-add-on school package. "
            "Keep its records and follow the migration instructions in README.md. "
            "Do not uninstall the school modules."
        ))
