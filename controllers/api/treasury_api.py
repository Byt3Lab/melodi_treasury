from __future__ import annotations

from typing import Any

from core.routing import Request, Response
from core.routing.decorator import require_permission
from modules.melodi_treasury.config import TreasuryConfig
from modules.melodi_treasury.services import TreasuryError, TreasuryService


class TreasuryAPIController:
    """Contrôleur API REST JSON autonome pour `melodi_treasury`."""

    @staticmethod
    def _get_service(request: Request) -> TreasuryService:
        module = getattr(request, "module", None) or request.app.module_manager.modules.get("melodi_treasury")
        if module and getattr(module, "treasury_service", None):
            return module.treasury_service
        return TreasuryService(module)

    @staticmethod
    async def _read_json(request: Request) -> dict[str, Any]:
        if hasattr(request, "get_json"):
            data = request.get_json()
            if hasattr(data, "__await__"):
                data = await data
            return data if isinstance(data, dict) else {}
        data = getattr(request, "json", None)
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _query(request: Request) -> dict[str, Any]:
        return getattr(request, "args", None) or getattr(request, "query", None) or {}

    @staticmethod
    def _parse_pagination(q: dict[str, Any]) -> tuple[int, int]:
        try:
            limit = int(q.get("limit", TreasuryConfig.DEFAULT_LIMIT))
        except (TypeError, ValueError):
            limit = TreasuryConfig.DEFAULT_LIMIT
        try:
            offset = int(q.get("offset", 0))
        except (TypeError, ValueError):
            offset = 0
        return limit, offset

    @staticmethod
    def _error_response(response: Response, exc: Exception):
        if isinstance(exc, TreasuryError):
            return response.render_json(
                {"success": False, "error": {"code": exc.code, "message": exc.message, "details": exc.details}},
                status_code=exc.status_code,
            )
        return response.render_json(
            {"success": False, "error": {"code": "INTERNAL_ERROR", "message": str(exc)}},
            status_code=500,
        )

    @staticmethod
    @require_permission("melodi_treasury.treasury:read")
    async def stats(request: Request, response: Response):
        try:
            q = TreasuryAPIController._query(request)
            data = await TreasuryAPIController._get_service(request).get_stats(
                source_module=q.get("source_module") or None
            )
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return TreasuryAPIController._error_response(response, exc)

    @staticmethod
    @require_permission("melodi_treasury.treasury:read")
    async def list_journals(request: Request, response: Response):
        try:
            items = await TreasuryAPIController._get_service(request).list_journals()
            return response.render_json({"success": True, "data": items})
        except Exception as exc:
            return TreasuryAPIController._error_response(response, exc)

    @staticmethod
    @require_permission("melodi_treasury.treasury:write")
    async def create_journal(request: Request, response: Response):
        try:
            body = await TreasuryAPIController._read_json(request)
            data = await TreasuryAPIController._get_service(request).create_journal(body)
            return response.render_json({"success": True, "data": data}, status_code=201)
        except Exception as exc:
            return TreasuryAPIController._error_response(response, exc)

    @staticmethod
    @require_permission("melodi_treasury.treasury:write")
    async def delete_journal(request: Request, response: Response):
        try:
            jid = request.params.get("journal_id") or TreasuryAPIController._query(request).get("id")
            data = await TreasuryAPIController._get_service(request).delete_journal(str(jid or ""))
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return TreasuryAPIController._error_response(response, exc)

    @staticmethod
    @require_permission("melodi_treasury.treasury:read")
    async def list_transactions(request: Request, response: Response):
        try:
            q = TreasuryAPIController._query(request)
            limit, offset = TreasuryAPIController._parse_pagination(q)
            res = await TreasuryAPIController._get_service(request).list_transactions(
                search=q.get("search") or q.get("q") or None,
                journal_id=q.get("journal_id") or None,
                transaction_type=q.get("transaction_type") or None,
                source_module=q.get("source_module") or None,
                limit=limit,
                offset=offset,
            )
            return response.render_json(
                {"success": True, "data": res["items"], "meta": {"total": res["total"], "limit": limit, "offset": offset}}
            )
        except Exception as exc:
            return TreasuryAPIController._error_response(response, exc)

    @staticmethod
    @require_permission("melodi_treasury.treasury:write")
    async def record_transaction(request: Request, response: Response):
        try:
            body = await TreasuryAPIController._read_json(request)
            user = getattr(request, "user", None)
            uid = getattr(user, "id", None) if user is not None and not isinstance(user, dict) else (user or {}).get("id")
            data = await TreasuryAPIController._get_service(request).record_transaction(
                body, created_by=str(uid) if uid else None
            )
            return response.render_json({"success": True, "data": data}, status_code=201)
        except Exception as exc:
            return TreasuryAPIController._error_response(response, exc)

    @staticmethod
    @require_permission("melodi_treasury.treasury:write")
    async def transfer(request: Request, response: Response):
        try:
            body = await TreasuryAPIController._read_json(request)
            data = await TreasuryAPIController._get_service(request).transfer(
                str(body.get("from_journal_id") or ""),
                str(body.get("to_journal_id") or ""),
                body.get("amount", 0),
                label=str(body.get("label") or "Virement interne"),
                source_module=body.get("source_module"),
                source_reference=body.get("source_reference"),
            )
            return response.render_json({"success": True, "data": data}, status_code=201)
        except Exception as exc:
            return TreasuryAPIController._error_response(response, exc)

    @staticmethod
    @require_permission("melodi_treasury.treasury:write")
    async def reconcile(request: Request, response: Response):
        try:
            body = await TreasuryAPIController._read_json(request)
            q = TreasuryAPIController._query(request)
            tid = body.get("transaction_id") or body.get("id") or q.get("id")
            data = await TreasuryAPIController._get_service(request).reconcile_transaction(str(tid or ""))
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return TreasuryAPIController._error_response(response, exc)

    @staticmethod
    @require_permission("melodi_treasury.treasury:write")
    async def delete_transaction(request: Request, response: Response):
        try:
            tid = request.params.get("tx_id") or TreasuryAPIController._query(request).get("id")
            data = await TreasuryAPIController._get_service(request).delete_transaction(str(tid or ""))
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return TreasuryAPIController._error_response(response, exc)

    @staticmethod
    @require_permission("melodi_treasury.treasury:write")
    async def seed_defaults(request: Request, response: Response):
        try:
            data = await TreasuryAPIController._get_service(request).seed_defaults()
            return response.render_json({"success": True, "data": data})
        except Exception as exc:
            return TreasuryAPIController._error_response(response, exc)
