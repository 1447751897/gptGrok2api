from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from api.support import require_admin
from services.email_assistant_service import email_assistant_service


class ImportMailboxesRequest(BaseModel):
    text: str = Field(min_length=1)
    replace: bool = False


class UpdateMailboxRequest(BaseModel):
    label: str | None = None
    note: str | None = None


def create_router() -> APIRouter:
    router = APIRouter()

    @router.get("/api/email-assistant/mailboxes")
    async def list_mailboxes(
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=0, le=200),
        search: str = Query(default=""),
        authorization: str | None = Header(default=None),
    ):
        require_admin(authorization)
        return await run_in_threadpool(
            email_assistant_service.list_mailboxes,
            page=page,
            page_size=page_size,
            search=search,
        )

    @router.post("/api/email-assistant/mailboxes/import")
    async def import_mailboxes(body: ImportMailboxesRequest, authorization: str | None = Header(default=None)):
        require_admin(authorization)
        try:
            return await run_in_threadpool(
                email_assistant_service.import_mailboxes,
                body.text,
                replace=body.replace,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail={"error": str(exc)}) from exc

    @router.patch("/api/email-assistant/mailboxes/{mailbox_id}")
    async def update_mailbox(
        mailbox_id: str,
        body: UpdateMailboxRequest,
        authorization: str | None = Header(default=None),
    ):
        require_admin(authorization)
        try:
            mailbox = await run_in_threadpool(
                email_assistant_service.update_mailbox,
                mailbox_id,
                label=body.label,
                note=body.note,
            )
            return {"mailbox": mailbox}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail={"error": str(exc)}) from exc

    @router.delete("/api/email-assistant/mailboxes/{mailbox_id}")
    async def delete_mailbox(mailbox_id: str, authorization: str | None = Header(default=None)):
        require_admin(authorization)
        try:
            return await run_in_threadpool(email_assistant_service.delete_mailbox, mailbox_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail={"error": str(exc)}) from exc

    @router.get("/api/email-assistant/mailboxes/{mailbox_id}/messages")
    async def fetch_messages(
        mailbox_id: str,
        limit: int = Query(default=20, ge=1, le=50),
        proxy: str = Query(default=""),
        authorization: str | None = Header(default=None),
    ):
        require_admin(authorization)
        try:
            return await run_in_threadpool(
                email_assistant_service.fetch_messages,
                mailbox_id,
                limit=limit,
                proxy=proxy,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail={"error": str(exc)}) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail={"error": str(exc)}) from exc

    return router
