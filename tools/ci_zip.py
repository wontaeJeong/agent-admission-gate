"""Create an AAG ZIP attestation in a trusted protected CI push job.

Run an operator-installed copy with an isolated Python environment (python -I).
The checkout must come directly from the CI provider and be unused by build steps.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import load_pem_private_key

GIT_ENV = {
    "PATH": os.defpath,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_ATTR_NOSYSTEM": "1",
    "GIT_NO_REPLACE_OBJECTS": "1",
    "GIT_NO_LAZY_FETCH": "1",
    "GIT_ALLOW_PROTOCOL": "",
    "GIT_TERMINAL_PROMPT": "0",
}


def git(cwd, *args, stdout=subprocess.PIPE, objects=None):
    env = GIT_ENV if objects is None else GIT_ENV | {"GIT_OBJECT_DIRECTORY": objects}
    return subprocess.run(
        ["git", *args], env=env, cwd=cwd, stdout=stdout, stderr=subprocess.DEVNULL, check=True
    ).stdout


def ci_context(provider, env):
    if provider == "gitlab":
        if (
            env.get("CI_PIPELINE_SOURCE") != "push"
            or env.get("CI_COMMIT_REF_PROTECTED") != "true"
            or not env.get("CI_COMMIT_BRANCH")
            or env.get("CI_COMMIT_TAG")
        ):
            raise ValueError("A protected GitLab branch push is required")
        repo, sha, workspace = env["CI_PROJECT_URL"], env["CI_COMMIT_SHA"], env["CI_PROJECT_DIR"]
    else:
        if (
            env.get("GITHUB_EVENT_NAME") != "push"
            or env.get("GITHUB_REF_PROTECTED") != "true"
            or env.get("GITHUB_REF_TYPE") != "branch"
            or not re.fullmatch(r"refs/heads/[^\s]+", env.get("GITHUB_REF", ""))
        ):
            raise ValueError("A protected GHES branch push is required")
        server = env["GITHUB_SERVER_URL"]
        slug = env["GITHUB_REPOSITORY"]
        if urlsplit(server).path or slug.count("/") != 1:
            raise ValueError("Invalid GHES repository identity")
        repo, sha, workspace = server + "/" + slug, env["GITHUB_SHA"], env["GITHUB_WORKSPACE"]

    if (
        not re.fullmatch(r"https://[a-z0-9.-]+(?::[0-9]+)?(?:/[A-Za-z0-9._-]+){2,}", repo)
        or any(p in {".", ".."} for p in urlsplit(repo).path.split("/"))
        or repo.endswith(".git")
        or not re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", sha)
        or not Path(workspace).is_absolute()
    ):
        raise ValueError("Invalid CI repository or commit identity")
    return Path(workspace).resolve(strict=True), repo, sha


def checked_objects(checkout, repo, sha):
    head = git(checkout, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    # Read the literal checkout origin. Its userinfo can contain an ephemeral CI password.
    origins = git(checkout, "config", "--local", "--no-includes", "--get-all", "remote.origin.url")
    urls = origins.decode().splitlines()
    if len(urls) != 1:
        raise ValueError("The checkout needs one HTTPS origin")
    remote = urlsplit(urls[0])
    safe_url = (
        remote._replace(netloc=remote.netloc.rsplit("@", 1)[-1]).geturl().removesuffix(".git")
    )
    if (
        head != sha
        or remote.scheme != "https"
        or remote.query
        or remote.fragment
        or safe_url != repo
    ):
        raise ValueError("Checkout origin or commit does not match the CI event")
    return (
        git(checkout, "rev-parse", "--path-format=absolute", "--git-path", "objects")
        .decode()
        .strip()
    )


def produce(provider, output):
    checkout, repo, sha = ci_context(provider, os.environ)
    output_parent = output.parent.resolve(strict=True)
    output = output_parent / output.name
    key_path = Path(os.environ["AAG_CI_SIGNING_KEY_FILE"]).resolve(strict=True)
    if any(p.is_relative_to(checkout) for p in (output, key_path, Path(__file__).resolve())):
        raise ValueError("Install the signer and keep the key and output outside the checkout")
    kid = os.environ["AAG_CI_SIGNING_KEY_ID"]
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", kid):
        raise ValueError("Invalid signing key ID")
    key = load_pem_private_key(key_path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("An Ed25519 signing key is required")
    objects = checked_objects(checkout, repo, sha)

    # Refuse existing output even when it is empty or a symlink.
    output.mkdir(mode=0o700)
    archive, proof, metadata = (
        output / n for n in ("archive.zip", "attestation.jwt", "origin.json")
    )
    try:
        # Use only committed objects. Repository-local configuration, worktree attributes
        # and refs are deliberately excluded from the archive command.
        with tempfile.TemporaryDirectory(dir=output) as bare:
            fmt = "sha1" if len(sha) == 40 else "sha256"
            git(bare, "init", "--bare", "--template=", "--object-format=" + fmt, ".")
            with archive.open("xb") as target:
                git(bare, "archive", "--format=zip", sha, stdout=target, objects=objects)
        with archive.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        origin = {
            "provider": provider,
            "repository": repo,
            "commit_sha": sha,
            "artifact_sha256": digest,
        }
        now = int(time.time())
        claims = origin | {"aud": "aag:ci-zip:v1", "iat": now, "exp": now + 300}
        token = jwt.encode(claims, key, algorithm="EdDSA", headers={"kid": kid})
        proof.write_text(token, encoding="ascii")
        metadata.write_text(json.dumps(origin) + "\n", encoding="utf-8")
    except BaseException:
        for created in (archive, proof, metadata):
            created.unlink(missing_ok=True)
        output.rmdir()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=("gitlab", "ghes"))
    parser.add_argument("output", type=Path, help="new private output directory")
    args = parser.parse_args()
    try:
        produce(args.provider, args.output)
    except (KeyError, ValueError, OSError, TypeError, subprocess.CalledProcessError):
        # Underlying Git/URL/cipher errors may contain credentials or private paths.
        parser.exit(
            1,
            "Could not sign ZIP. Check protected push metadata, checkout, signing key and output directory.\n",
        )


if __name__ == "__main__":
    main()
