"""Offline verification of a short-lived CI statement about the exact received ZIP."""

import base64
import hashlib
import json
import re
from typing import Annotated, Literal
from urllib.parse import urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, load_pem_public_key
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

KID = Annotated[str, Field(pattern=r"^[A-Za-z0-9._-]{1,128}$")]
AUDIENCE = "aag:ci-zip:v1"
CLAIMS = {"aud", "provider", "repository", "commit_sha", "artifact_sha256", "iat", "exp"}
HOST_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def repository_label(value: str) -> str:
    # This label is stored verbatim. It is never resolved or passed to Git.
    if len(value) > 2048 or not value.isascii() or not value.isprintable():
        raise ValueError("Invalid repository label")
    parsed = urlsplit(value)
    host = parsed.hostname or ""
    port = parsed.port
    parts = parsed.path.split("/")[1:]
    authority = host if port is None else f"{host}:{port}"
    if (
        len(host) > 253
        or not all(HOST_LABEL.fullmatch(label) for label in host.split("."))
        or port == 0
        or len(parts) < 2
        or any(not re.fullmatch(r"[A-Za-z0-9._-]+", p) or p in {".", ".."} for p in parts)
        or parsed.path.endswith(".git")
        or value != f"https://{authority}{parsed.path}"
    ):
        raise ValueError("Invalid repository label")
    return value


class ZipSigner(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    provider: Literal["gitlab", "ghes"]
    repository: str
    api_key_id: str = Field(min_length=1, max_length=64)
    public_key: str = Field(min_length=1, max_length=1024)

    _repository = field_validator("repository")(repository_label)

    @field_validator("public_key")
    @classmethod
    def ed25519_public_key(cls, value):
        try:
            key = load_pem_public_key(value.encode())
        except ValueError:
            raise ValueError("Expected an Ed25519 public key") from None
        if not isinstance(key, Ed25519PublicKey):
            raise ValueError("Expected an Ed25519 public key")
        pem = key.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo).decode()
        if pem.strip() != value.strip().replace("\r\n", "\n"):
            raise ValueError("Expected a single PEM public key")
        return pem


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Ambiguous signed fields")
    return fields


def strict_segment(segment):
    raw = base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4))
    if base64.urlsafe_b64encode(raw).rstrip(b"=").decode() != segment:
        raise ValueError("Invalid JWS encoding")
    return raw


def verify_ci_statement(token, key_id, trust, repository, commit, artifact):
    if not key_id:
        raise HTTPException(403, "Trusted CI API key required")
    try:
        if len(token) > 8192:
            raise ValueError("Oversized CI attestation")
        header_part, payload_part, signature = token.split(".")
        header = json.loads(strict_segment(header_part), object_pairs_hook=unique_fields)
        if not isinstance(header, dict) or set(header) - {"alg", "kid", "typ"}:
            raise ValueError("Invalid CI header")
        if header.get("alg") != "EdDSA" or header.get("typ", "JWT") != "JWT":
            raise ValueError("Invalid CI algorithm or type")
        signer = trust.get(header["kid"])
        if signer is None or key_id != signer.api_key_id:
            raise HTTPException(403, "Untrusted CI submitter or signing key")
        # Reject ambiguous representations even if another JSON/JWS reader would accept them.
        json.loads(strict_segment(payload_part), object_pairs_hook=unique_fields)
        strict_segment(signature)
        claims = jwt.decode(
            token,
            signer.public_key,
            algorithms=["EdDSA"],
            audience=AUDIENCE,
            options={"require": sorted(CLAIMS), "strict_aud": True},
        )
        if (
            set(claims) != CLAIMS
            or type(claims["iat"]) is not int
            or type(claims["exp"]) is not int
            or not 0 < claims["exp"] - claims["iat"] <= 600
            or claims["provider"] != signer.provider
            or claims["repository"] != signer.repository
            or claims["repository"] != repository
            or claims["commit_sha"] != commit
            or claims["artifact_sha256"] != artifact
        ):
            raise ValueError("CI claims mismatch")
    except (jwt.PyJWTError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        # Never echo the bearer, JWS, private repository or raw request.
        raise HTTPException(422, "Invalid CI ZIP attestation") from None
    return {
        "status": "verified",
        "provider": signer.provider,
        "key_id": header["kid"],
        "attestation_sha256": hashlib.sha256(token.encode("ascii")).hexdigest(),
    }


def zip_provenance(archive, repository, commit, attestation, key_id, trust):
    artifact = hashlib.sha256(archive).hexdigest()
    if repository is None and commit is None and attestation is None:
        return {"status": "unverified", "artifact_sha256": artifact}
    try:
        if (
            repository is None
            or commit is None
            or not re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", commit)
            or not commit.strip("0")
        ):
            raise ValueError("Incomplete source")
        repository_label(repository)
    except ValueError:
        raise HTTPException(
            422, "Provide a canonical HTTPS repository and full commit SHA"
        ) from None
    proof = {"status": "declared"}
    if attestation is not None:
        proof = verify_ci_statement(attestation, key_id, trust, repository, commit, artifact)
    return {**proof, "repository": repository, "commit_sha": commit, "artifact_sha256": artifact}
