from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timezone
from threading import Lock
from typing import Any
from urllib.parse import unquote, urlparse

from services.config import DATA_DIR
from services.json_file import read_json_object, write_json_file
from services.register.mail_provider import (
    OutlookTokenProvider,
    _config,
    _extract_code,
)

EMAIL_ASSISTANT_FILE = DATA_DIR / "email_assistant.json"
_store_lock = Lock()

_LINK_RE = re.compile(
    r"""(?ix)
    (?:
        href\s*=\s*["']([^"']+)["']
        |
        ((?:https?://|www\.)[^\s<>"')\]]+)
    )
    """
)

_VERIFY_HINTS = (
    "verify",
    "confirm",
    "activation",
    "activate",
    "security",
    "signin",
    "sign-in",
    "login",
    "auth",
    "otp",
    "code",
    "x.ai",
    "openai",
    "accounts.",
    "验证",
    "确认",
)


def _utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _new_id(email: str) -> str:
    digest = hashlib.sha1(f"{email.lower()}:{secrets.token_hex(4)}".encode("utf-8")).hexdigest()[:12]
    return f"mail_{digest}"


def _default_store() -> dict[str, Any]:
    return {"mailboxes": [], "updated_at": ""}


def _load_store() -> dict[str, Any]:
    data = read_json_object(EMAIL_ASSISTANT_FILE, name="email_assistant.json")
    mailboxes = data.get("mailboxes") if isinstance(data.get("mailboxes"), list) else []
    cleaned: list[dict[str, Any]] = []
    for item in mailboxes:
        if not isinstance(item, dict):
            continue
        email = str(item.get("email") or "").strip()
        client_id = str(item.get("client_id") or "").strip()
        refresh_token = str(item.get("refresh_token") or "").strip()
        if "@" not in email or not client_id or not refresh_token:
            continue
        cleaned.append(
            {
                "id": str(item.get("id") or _new_id(email)),
                "email": email,
                "password": str(item.get("password") or ""),
                "client_id": client_id,
                "refresh_token": refresh_token,
                "label": str(item.get("label") or ""),
                "note": str(item.get("note") or ""),
                "created_at": str(item.get("created_at") or _utcnow()),
                "updated_at": str(item.get("updated_at") or item.get("created_at") or _utcnow()),
                "last_error": str(item.get("last_error") or ""),
                "last_checked_at": str(item.get("last_checked_at") or ""),
            }
        )
    return {"mailboxes": cleaned, "updated_at": str(data.get("updated_at") or "")}


def _save_store(store: dict[str, Any]) -> None:
    payload = {
        "mailboxes": store.get("mailboxes") if isinstance(store.get("mailboxes"), list) else [],
        "updated_at": _utcnow(),
    }
    write_json_file(EMAIL_ASSISTANT_FILE, payload)


def _mask_token(value: str) -> str:
    text = str(value or "").strip()
    if len(text) <= 10:
        return "*" * len(text)
    return f"{text[:4]}...{text[-4:]}"


def _public_mailbox(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": item.get("id"),
        "email": item.get("email"),
        "label": item.get("label") or "",
        "note": item.get("note") or "",
        "created_at": item.get("created_at") or "",
        "updated_at": item.get("updated_at") or "",
        "last_error": item.get("last_error") or "",
        "last_checked_at": item.get("last_checked_at") or "",
        "has_password": bool(str(item.get("password") or "").strip()),
        "client_id_mask": _mask_token(str(item.get("client_id") or "")),
        "refresh_token_mask": _mask_token(str(item.get("refresh_token") or "")),
    }


def _find_mailbox(store: dict[str, Any], mailbox_id: str) -> dict[str, Any] | None:
    target = str(mailbox_id or "").strip()
    for item in store.get("mailboxes") or []:
        if isinstance(item, dict) and str(item.get("id") or "") == target:
            return item
    return None


def _clean_link(raw: str) -> str:
    value = unquote(str(raw or "").strip())
    value = value.rstrip(".,);]}>\"'")
    if value.startswith("www."):
        value = f"https://{value}"
    if not value.startswith(("http://", "https://")):
        return ""
    parsed = urlparse(value)
    if not parsed.netloc:
        return ""
    return value


def _link_score(url: str) -> int:
    lower = url.lower()
    score = 0
    for hint in _VERIFY_HINTS:
        if hint in lower:
            score += 3
    if any(token in lower for token in ("token=", "code=", "otp=", "verify=", "confirm=")):
        score += 2
    if lower.startswith("https://"):
        score += 1
    return score


def extract_links(message: dict[str, Any]) -> list[dict[str, Any]]:
    text = "\n".join(
        [
            str(message.get("subject") or ""),
            str(message.get("text_content") or ""),
            str(message.get("html_content") or ""),
        ]
    )
    found: list[str] = []
    seen: set[str] = set()
    for match in _LINK_RE.finditer(text):
        raw = match.group(1) or match.group(2) or ""
        link = _clean_link(raw)
        if not link:
            continue
        key = link.lower()
        if key in seen:
            continue
        seen.add(key)
        found.append(link)
    ranked = sorted(found, key=_link_score, reverse=True)
    results: list[dict[str, Any]] = []
    for url in ranked:
        score = _link_score(url)
        results.append(
            {
                "url": url,
                "score": score,
                "likely_verify": score >= 3,
            }
        )
    return results


def _serialize_received_at(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    text = str(value or "").strip()
    return text


def _public_message(message: dict[str, Any]) -> dict[str, Any]:
    text = str(message.get("text_content") or "").strip()
    html = str(message.get("html_content") or "").strip()
    preview = text or re.sub(r"<[^>]+>", " ", html)
    preview = re.sub(r"\s+", " ", preview).strip()
    if len(preview) > 180:
        preview = preview[:177] + "..."
    code = _extract_code(message) or ""
    links = extract_links(message)
    to_value = message.get("to")
    if isinstance(to_value, list):
        to_list = [str(item).strip() for item in to_value if str(item).strip()]
    else:
        to_list = [part.strip() for part in str(to_value or "").split(",") if part.strip()]
    return {
        "message_id": str(message.get("message_id") or ""),
        "subject": str(message.get("subject") or ""),
        "sender": str(message.get("sender") or ""),
        "to": to_list,
        "preview": preview,
        "text_content": text,
        "html_content": html,
        "received_at": _serialize_received_at(message.get("received_at")),
        "code": code,
        "links": links,
        "verify_links": [item["url"] for item in links if item.get("likely_verify")],
    }


def _apply_mailbox_filters(
    items: list[dict[str, Any]],
    *,
    search: str = "",
) -> list[dict[str, Any]]:
    keyword = (search or "").strip().lower()
    if not keyword:
        return items
    matched: list[dict[str, Any]] = []
    for item in items:
        email = str(item.get("email") or "").lower()
        label = str(item.get("label") or "").lower()
        if keyword in email or keyword in label:
            matched.append(item)
    return matched


def list_mailboxes(
    *,
    page: int = 1,
    page_size: int = 0,
    search: str = "",
) -> dict[str, Any]:
    """列出邮箱。page<=0 或 page_size<=0 表示不分页，返回全部（向后兼容）。

    分页模式返回字段: total/page/page_size/total_pages/mailboxes/updated_at
    不分页模式返回字段: total/mailboxes/updated_at（兼容旧调用方）
    """
    with _store_lock:
        store = _load_store()
    items = [_public_mailbox(item) for item in store.get("mailboxes") or []]
    items = _apply_mailbox_filters(items, search=search)

    page = max(1, int(page or 1))
    page_size = int(page_size or 0)
    total = len(items)

    if page_size <= 0:
        return {
            "total": total,
            "mailboxes": items,
            "updated_at": store.get("updated_at") or "",
        }

    page_size = max(1, min(200, page_size))
    total_pages = (total + page_size - 1) // page_size
    start = (page - 1) * page_size
    end = start + page_size
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages if total_pages > 0 else 1,
        "mailboxes": items[start:end],
        "updated_at": store.get("updated_at") or "",
    }


def import_mailboxes(text: str, *, replace: bool = False) -> dict[str, Any]:
    from services.register.mail_provider import _parse_outlook_credentials_with_report

    credentials, report = _parse_outlook_credentials_with_report(text)
    now = _utcnow()
    imported = 0
    updated = 0
    with _store_lock:
        store = _default_store() if replace else _load_store()
        existing = {
            str(item.get("email") or "").strip().lower(): item
            for item in store.get("mailboxes") or []
            if isinstance(item, dict)
        }
        for credential in credentials:
            email = str(credential.get("email") or "").strip()
            key = email.lower()
            current = existing.get(key)
            if current is None:
                item = {
                    "id": _new_id(email),
                    "email": email,
                    "password": str(credential.get("password") or ""),
                    "client_id": str(credential.get("client_id") or ""),
                    "refresh_token": str(credential.get("refresh_token") or ""),
                    "label": "",
                    "note": "",
                    "created_at": now,
                    "updated_at": now,
                    "last_error": "",
                    "last_checked_at": "",
                }
                store.setdefault("mailboxes", []).append(item)
                existing[key] = item
                imported += 1
            else:
                current["password"] = str(credential.get("password") or current.get("password") or "")
                current["client_id"] = str(credential.get("client_id") or current.get("client_id") or "")
                current["refresh_token"] = str(credential.get("refresh_token") or current.get("refresh_token") or "")
                current["updated_at"] = now
                current["last_error"] = ""
                updated += 1
        _save_store(store)
        total = len(store.get("mailboxes") or [])
    return {
        "imported": imported,
        "updated": updated,
        "total": total,
        "report": report,
        "mailboxes": list_mailboxes()["mailboxes"],
    }


def delete_mailbox(mailbox_id: str) -> dict[str, Any]:
    target = str(mailbox_id or "").strip()
    with _store_lock:
        store = _load_store()
        before = len(store.get("mailboxes") or [])
        store["mailboxes"] = [
            item
            for item in store.get("mailboxes") or []
            if not (isinstance(item, dict) and str(item.get("id") or "") == target)
        ]
        after = len(store["mailboxes"])
        if after == before:
            raise KeyError(f"邮箱不存在: {target}")
        _save_store(store)
    return list_mailboxes()


def update_mailbox(mailbox_id: str, *, label: str | None = None, note: str | None = None) -> dict[str, Any]:
    target = str(mailbox_id or "").strip()
    with _store_lock:
        store = _load_store()
        item = _find_mailbox(store, target)
        if item is None:
            raise KeyError(f"邮箱不存在: {target}")
        if label is not None:
            item["label"] = str(label or "").strip()
        if note is not None:
            item["note"] = str(note or "").strip()
        item["updated_at"] = _utcnow()
        _save_store(store)
        public = _public_mailbox(item)
    return public


def _provider_for(item: dict[str, Any], *, message_limit: int, proxy: str = "") -> OutlookTokenProvider:
    entry = {
        "label": item.get("label") or item.get("email"),
        "provider_ref": f"email_assistant:{item.get('id')}",
        "mode": "auto",
        "message_limit": message_limit,
        "mailboxes": [
            {
                "email": item.get("email"),
                "password": item.get("password") or "",
                "client_id": item.get("client_id"),
                "refresh_token": item.get("refresh_token"),
            }
        ],
    }
    conf = _config({"request_timeout": 30, "wait_timeout": 30, "wait_interval": 2, "proxy": proxy})
    return OutlookTokenProvider(entry, conf)


def fetch_messages(mailbox_id: str, *, limit: int = 20, proxy: str = "") -> dict[str, Any]:
    target = str(mailbox_id or "").strip()
    limit = max(1, min(50, int(limit or 20)))
    with _store_lock:
        store = _load_store()
        item = _find_mailbox(store, target)
        if item is None:
            raise KeyError(f"邮箱不存在: {target}")
        mailbox_snapshot = dict(item)

    provider = _provider_for(mailbox_snapshot, message_limit=limit, proxy=proxy)
    try:
        mailbox = {
            "address": mailbox_snapshot["email"],
            "login_email": mailbox_snapshot["email"],
            "client_id": mailbox_snapshot["client_id"],
            "refresh_token": mailbox_snapshot["refresh_token"],
            "password": mailbox_snapshot.get("password") or "",
        }
        raw_messages = provider.fetch_recent_messages(mailbox)
        messages = [_public_message(message) for message in raw_messages[:limit]]
        error = ""
    except Exception as exc:
        messages = []
        error = str(exc)
    finally:
        try:
            provider.close()
        except Exception:
            pass

    with _store_lock:
        store = _load_store()
        item = _find_mailbox(store, target)
        if item is not None:
            item["last_checked_at"] = _utcnow()
            item["last_error"] = error
            item["updated_at"] = _utcnow()
            _save_store(store)
            public_mailbox = _public_mailbox(item)
        else:
            public_mailbox = _public_mailbox(mailbox_snapshot)
            public_mailbox["last_error"] = error
            public_mailbox["last_checked_at"] = _utcnow()

    if error:
        raise RuntimeError(error)

    return {
        "mailbox": public_mailbox,
        "total": len(messages),
        "messages": messages,
    }


email_assistant_service = type(
    "EmailAssistantService",
    (),
    {
        "list_mailboxes": staticmethod(list_mailboxes),
        "import_mailboxes": staticmethod(import_mailboxes),
        "delete_mailbox": staticmethod(delete_mailbox),
        "update_mailbox": staticmethod(update_mailbox),
        "fetch_messages": staticmethod(fetch_messages),
        "extract_links": staticmethod(extract_links),
    },
)()
