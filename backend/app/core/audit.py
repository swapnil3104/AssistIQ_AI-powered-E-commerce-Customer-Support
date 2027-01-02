import json
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models import AuditLog

_SENSITIVE_KEYS = {
    "password",
    "password_hash",
    "ssn",
    "credit_card",
    "otp",
    "token",
    "secret",
    "authorization",
}


def redact_sensitive(value: Any) -> Any:
    """Recursively redact sensitive fields from audit metadata without mutating input."""
    if isinstance(value, dict):
        return {
            k: "[REDACTED]" if str(k).lower() in _SENSITIVE_KEYS else redact_sensitive(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [redact_sensitive(item) for item in value]
    return value


def write_audit_log(
    db: Session,
    actor_id: int,
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: int,
    metadata: Optional[dict[str, Any]] = None,
) -> None:
    """Persist a sanitized, JSON-serialized audit log entry."""
    safe_metadata = redact_sensitive(metadata) if metadata else {}
    audit_entry = AuditLog(
        actor_id=actor_id,
        actor_role=actor_role,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        metadata_json=json.dumps(safe_metadata),
    )
    db.add(audit_entry)
    db.commit()
