"""Lightweight Streamable HTTP MCP endpoint for any MCP client (an AI assistant, a gateway, an automation).

Exposes only:
- add_media (calls find_or_merge with source='gemini')
- search_media (searches the MediaItem catalog)
"""

import json
from typing import Any, Dict, List, Optional, get_args

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from sqlmodel import Session

import enrich
from database import get_session
from dedupe import find_or_merge, search_media_items
from models import Completeness

router = APIRouter(tags=["mcp"])

SUPPORTED_PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")

MCP_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "add_media",
        "description": (
            "Add a physical media item (game, movie, book, or music) to the Media Overview catalog. "
            "Automatically deduplicates by external_ref, barcode, or normalized/fuzzy title + platform "
            "and returns merged=true with item_id when the product is already in the collection."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Product title (e.g. 'Mario Kart World')."},
                "platform": {
                    "type": "string",
                    "description": (
                        "Console or physical format (e.g. 'Switch 2', 'Nintendo Switch', "
                        "'PlayStation 5', '4K UHD Blu-ray', 'Paperback')."
                    ),
                },
                "creator": {"type": "string", "description": "Author (for Books) or artist (for Music)."},
                "media_type": {
                    "type": "string",
                    "description": "Category: Games, Movies, Books, Music, or Other (default: Games).",
                },
                "year": {"type": "integer", "description": "Release year."},
                "purchase_price": {"type": "number", "description": "Purchase price in EUR."},
                "store": {"type": "string", "description": "Store or retailer name."},
                "barcode": {"type": "string", "description": "EAN/UPC/ISBN barcode if known."},
                "completeness": {
                    "type": "string",
                    "enum": list(get_args(Completeness)),
                    "description": "Condition of the copy: sealed, complete, loose, or digital.",
                },
                "account": {"type": "string", "description": "Store account of a digital copy (e.g. a PSN name)."},
                "force": {
                    "type": "boolean",
                    "description": "Set true only to intentionally add a duplicate copy.",
                },
            },
            "required": ["title"],
        },
    },
    {
        "name": "search_media",
        "description": "Search physical media items currently in the Media Overview catalog.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "q": {"type": "string", "description": "Search query across title, barcode, platform, or store."},
                "media_type": {
                    "type": "string",
                    "description": "Filter by category (Games, Movies, Books, Music, Other).",
                },
                "platform": {"type": "string", "description": "Filter by platform."},
                "limit": {"type": "integer", "description": "Max number of items to return (default 20, max 100)."},
            },
        },
    },
]


def _rpc_result(req_id: Any, result: Any) -> JSONResponse:
    return JSONResponse({"jsonrpc": "2.0", "id": req_id, "result": result})


def _rpc_error(req_id: Any, code: int, message: str, status_code: int = 200) -> JSONResponse:
    return JSONResponse(
        {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}},
        status_code=status_code,
    )


def _tool_text(payload: Dict[str, Any], *, is_error: bool = False) -> Dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
        "isError": is_error,
    }


def _text(args: Dict[str, Any], key: str) -> Optional[str]:
    """A string argument; a client may send a barcode or year-like text as a JSON number."""
    val = args.get(key)
    return None if val is None else str(val)


def _handle_add_media(
    args: Dict[str, Any], session: Session, background: Optional[BackgroundTasks] = None
) -> Dict[str, Any]:
    title = str(args.get("title") or "").strip()
    if not title:
        return _tool_text({"error": "Missing required argument 'title'"}, is_error=True)

    platform_raw = _text(args, "platform")
    media_type_raw = _text(args, "media_type") or "Games"
    year_raw = args.get("year")
    price_raw = args.get("purchase_price")

    try:
        year = int(year_raw) if year_raw is not None else None
        purchase_price = float(price_raw) if price_raw is not None else None
    except (TypeError, ValueError) as exc:
        return _tool_text({"error": f"Invalid numeric parameter: {exc}"}, is_error=True)

    completeness = args.get("completeness") or None
    if completeness not in (None, *get_args(Completeness)):
        return _tool_text({"error": f"completeness must be one of {', '.join(get_args(Completeness))}"}, is_error=True)

    try:
        item, merged, reason = find_or_merge(
            session,
            title=title,
            platform=platform_raw.strip() if platform_raw else None,
            media_type=media_type_raw,
            year=year,
            purchase_price=purchase_price,
            store=_text(args, "store"),
            barcode=_text(args, "barcode"),
            creator=_text(args, "creator"),
            completeness=completeness,
            account=_text(args, "account"),
            source="gemini",
            force=bool(args.get("force", False)),
        )
    except ValueError as exc:
        return _tool_text({"error": str(exc)}, is_error=True)

    if background is not None and enrich.needs_enrich(item):
        background.add_task(enrich.enrich_in_background, item.id)

    return _tool_text(
        {
            "merged": merged,
            "item_id": str(item.id),
            "title": item.title,
            "platform": item.platform,
            "media_type": item.media_type,
            "match_reason": reason,
        }
    )


def _handle_search_media(args: Dict[str, Any], session: Session) -> Dict[str, Any]:
    try:
        limit = max(1, min(int(args.get("limit", 20)), 100))
    except (TypeError, ValueError):
        limit = 20

    items = search_media_items(
        session,
        q=_text(args, "q"),
        media_type=_text(args, "media_type"),
        platform=_text(args, "platform"),
    )[:limit]

    return _tool_text(
        {
            "count": len(items),
            "items": [
                {
                    "id": str(i.id),
                    "title": i.title,
                    "creator": i.creator,
                    "platform": i.platform,
                    "media_type": i.media_type,
                    "year": i.year,
                    "purchase_price": i.purchase_price,
                    "store": i.store,
                    "barcode": i.barcode,
                    "completeness": i.completeness,
                    "account": i.account,
                }
                for i in items
            ],
        }
    )


@router.get("/mcp")
@router.get("/mcp/", include_in_schema=False)
def mcp_get_not_supported():
    return Response(status_code=405, headers={"Allow": "POST, DELETE"})


@router.delete("/mcp")
@router.delete("/mcp/", include_in_schema=False)
def mcp_delete_session():
    return Response(status_code=204)


@router.post("/mcp")
@router.post("/mcp/", include_in_schema=False)
async def mcp_endpoint(request: Request, background: BackgroundTasks, session: Session = Depends(get_session)):
    try:
        body = await request.json()
    except Exception:
        return _rpc_error(None, -32700, "Parse error", status_code=400)

    if not isinstance(body, dict):
        return _rpc_error(None, -32600, "Invalid Request", status_code=400)

    method = body.get("method")
    req_id = body.get("id")
    params = body.get("params") or {}

    # JSON-RPC notifications (no id) get 202 Accepted per MCP Streamable HTTP
    if "id" not in body or req_id is None:
        return Response(status_code=202)

    if method == "initialize":
        requested = params.get("protocolVersion")
        proto = requested if requested in SUPPORTED_PROTOCOLS else "2025-03-26"
        return _rpc_result(
            req_id,
            {
                "protocolVersion": proto,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "media-overview", "version": "1.0.0"},
            },
        )

    if method == "ping":
        return _rpc_result(req_id, {})

    if method == "tools/list":
        return _rpc_result(req_id, {"tools": MCP_TOOLS})

    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        # The tools do blocking database work (under dedupe.WRITE_LOCK): off the event loop, in the thread pool.
        if name == "add_media":
            return _rpc_result(req_id, await run_in_threadpool(_handle_add_media, arguments, session, background))
        if name == "search_media":
            return _rpc_result(req_id, await run_in_threadpool(_handle_search_media, arguments, session))
        return _rpc_error(req_id, -32601, f"Unknown tool: {name}")

    return _rpc_error(req_id, -32601, f"Method not found: {method}")
