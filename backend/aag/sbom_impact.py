"""Searchable inventory of package coordinates from stored Full Syft results."""

import hashlib
import re
from itertools import batched
from urllib.parse import quote, unquote

from packageurl import PackageURL
from sqlalchemy import case, delete, insert, or_, select

from .models import Job, SBOMInventory, SBOMPackage, SBOMRescanRequest, User


def valid_text(value, limit):
    return (
        isinstance(value, str)
        and 0 < len(value) <= limit
        and value == value.strip()
        and value.isprintable()
    )


def package_url(value):
    if (
        not valid_text(value, 4096)
        or not re.match(r"^pkg:[a-zA-Z][a-zA-Z0-9.+-]*/", value)
        or value.partition("?")[0].partition("#")[0].endswith("@")
        or re.search(r"%(?![0-9a-fA-F]{2})", value)
    ):
        raise ValueError("Invalid Package URL")
    if not unquote(value, errors="strict").isprintable():
        raise ValueError("Invalid Package URL")
    if value.split("/", 1)[0].lower() in {"pkg:npm", "pkg:pypi"}:
        # Keep the decoded spelling for native name validation and case rules.
        # The library lowercases legacy npm names and only partly normalizes PyPI.
        raw = PackageURL.from_string(value, normalize_purl=False)
        return raw._replace(
            name=unquote(raw.name),
            namespace=unquote(raw.namespace) if raw.namespace else None,
            version=unquote(raw.version) if raw.version else None,
        )
    return PackageURL.from_string(value)


def base_package(purl):
    if purl.type == "npm":
        if "/" in purl.name or (purl.namespace and not re.fullmatch(r"@[^/]+", purl.namespace)):
            raise ValueError("Invalid npm package or scope")
        scope = quote(purl.namespace, safe="") + "/" if purl.namespace else ""
        return "pkg:npm/" + scope + quote(purl.name, safe="")
    name = purl.name
    if purl.type == "pypi":
        if purl.namespace or not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?", name):
            raise ValueError("Invalid PyPI project name")
        # PyPA project lookup collapses runs of dots, underscores and hyphens.
        name = re.sub(r"[-_.]+", "-", name).lower()
    return PackageURL(type=purl.type, namespace=purl.namespace, name=name).to_string()


def coordinate(package, version):
    purl = package_url(package)
    if purl.version or purl.qualifiers or purl.subpath or "?" in package or "#" in package:
        raise ValueError("Provide a base Package URL without a version, qualifiers or subpath")
    package = base_package(purl)
    if not valid_text(package, 1024) or not valid_text(version, 256):
        raise ValueError("Invalid package identifier or version")
    return package, coordinate_digest(package, version)


def coordinate_digest(package, version):
    # The NUL delimiter cannot occur in the canonical identifier or a valid version.
    return hashlib.sha256((package + "\0" + version).encode()).hexdigest()


def inventory_v1(result):
    """Project immutable v1 coordinates for both migration and new completed scans."""
    if not isinstance(result, dict):
        return False, set()
    sbom, engines = result.get("sbom"), result.get("engines")
    packages = sbom.get("packages") if isinstance(sbom, dict) else None
    if not isinstance(packages, list) or not isinstance(engines, list):
        return False, set()
    receipts = [e for e in engines if isinstance(e, dict) and e.get("name") == "syft"]
    if len(receipts) != 1:
        return False, set()
    receipt = receipts[0]
    if (
        receipt.get("status") != "completed"
        or receipt.get("required") is not True
        or type(receipt.get("packages")) is not int
        or receipt["packages"] != len(packages)
    ):
        return False, set()
    complete, keys = True, set()
    for row in packages:
        if not isinstance(row, dict) or not valid_text(row.get("version"), 256):
            complete = False
            continue
        try:
            purl = package_url(row.get("purl"))
            package = base_package(purl)
        except (ValueError, UnicodeError):
            complete = False
            continue
        if (purl.version is not None and purl.version != row["version"]) or not valid_text(
            package, 1024
        ):
            complete = False
            continue
        keys.add(coordinate_digest(package, row["version"]))
    return complete, keys


def index_scan_sbom(s, job):
    """Caller commits derived inventory in the same transaction as the result."""
    if job.profile != "full" or job.status != "COMPLETED":
        return
    complete, keys = inventory_v1(job.result)
    s.merge(SBOMInventory(job_id=job.id, complete=complete))
    s.execute(delete(SBOMPackage).where(SBOMPackage.job_id == job.id))
    for batch in batched(keys, 500):
        s.execute(
            insert(SBOMPackage), [{"job_id": job.id, "coordinate_digest": key} for key in batch]
        )


def impact_query(digest):
    matched = SBOMPackage.job_id.is_not(None)
    return (
        select(
            Job.id.label("job_id"),
            Job.source,
            Job.owner_id,
            User.name.label("owner_name"),
            Job.profile,
            Job.content_hash,
            Job.created_at,
            case((matched, "affected"), else_="unknown").label("status"),
            case((matched, "package_match"), else_="sbom_incomplete").label("reason"),
            SBOMRescanRequest.job_id.is_not(None).label("requested"),
        )
        .join(User, User.id == Job.owner_id)
        .outerjoin(SBOMInventory, SBOMInventory.job_id == Job.id)
        .outerjoin(
            SBOMPackage, (SBOMPackage.job_id == Job.id) & (SBOMPackage.coordinate_digest == digest)
        )
        .outerjoin(
            SBOMRescanRequest,
            (SBOMRescanRequest.job_id == Job.id) & (SBOMRescanRequest.coordinate_digest == digest),
        )
        .where(
            Job.status == "COMPLETED",
            Job.effective_verdict == "ALLOW",
            or_(matched, SBOMInventory.complete.is_not(True)),
        )
    )
