"""Owner-scoped receipts shared by Git and ZIP submissions."""

import hashlib
import json

from fastapi import HTTPException

from .models import ScanSubmission
from .notifications import conflict_insert


def submission_identity(key, request, upload, filename, profile, force, origin, provenance=None):
    if request:
        fields = request.model_dump(exclude={"credential"})
        if request.credential:
            fields["credential_digest"] = hashlib.sha256(
                request.credential.get_secret_value().encode()
            ).hexdigest()
        intent = ["git", fields]
    else:
        artifact = (
            provenance["artifact_sha256"] if provenance else hashlib.sha256(upload).hexdigest()
        )
        intent = ["upload", filename, profile, force, origin, artifact]
        if provenance and provenance["status"] != "unverified":
            intent.append(provenance)
    return (
        hashlib.sha256(key.encode()).hexdigest(),
        hashlib.sha256(
            json.dumps(intent, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
    )


def prior_receipt(session, owner, identity):
    key, digest = identity
    receipt = session.get(ScanSubmission, (owner, key))
    if receipt is None:
        return None
    if digest != receipt.request_digest:
        raise HTTPException(409, "Idempotency key already used for a different submission")
    # Reproduce an acceptance receipt without granting scan:read through a write-only key.
    return {"id": receipt.job_id, "status": "PENDING"}


def reserve_receipt(session, owner, identity, job_id):
    key, digest = identity
    statement = (
        conflict_insert(session, ScanSubmission)
        .values(owner_id=owner, key_digest=key, request_digest=digest, job_id=job_id)
        .on_conflict_do_nothing(index_elements=["owner_id", "key_digest"])
        .returning(ScanSubmission.job_id)
    )
    if session.scalar(statement) is None:
        return prior_receipt(session, owner, identity)
    return None
