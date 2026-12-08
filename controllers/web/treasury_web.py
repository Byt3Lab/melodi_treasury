from __future__ import annotations

from core.page_builder import Component, Page
from core.routing import Request, Response
from core.routing.decorator import require_permission
from base.components import admin_layout


class TreasuryWebController:
    """Contrôleur Web SPA pour MELODI Trésorerie (/admin/melodi_treasury/). Zéro requête DB."""

    @staticmethod
    @require_permission("melodi_treasury.treasury:read")
    async def index(request: Request, response: Response):
        content = Component(module_name="melodi_treasury", name="treasury_shell")
        content.add_template("spa/treasury_shell.html")
        page = Page("MELODI Trésorerie", admin_layout(content))
        return await response.render_page(page)
