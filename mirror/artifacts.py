"""Pinned container images and Helm charts mirrored under one GHCR prefix.

Images land at ``<prefix>/<registry>/<repository>:<tag>`` and charts at
``oci://<prefix>/charts/<name>:<version>``. A destination that already exists is
never overwritten: an image whose digest differs from its pin is an error.
"""

import hashlib
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

DOCKER_HUB = "docker.io"


@dataclass(frozen=True)
class ImageRef:
    registry: str
    repository: str
    tag: str
    digest: Optional[str]

    @property
    def source(self) -> str:
        if self.digest:
            return f"{self.registry}/{self.repository}@{self.digest}"
        return f"{self.registry}/{self.repository}:{self.tag}"

    def destination(self, prefix: str) -> str:
        return f"{prefix}/{self.registry}/{self.repository}:{self.tag}"


def parse_image_ref(ref: str) -> ImageRef:
    """Parse ``[registry/]repository[:tag][@digest]`` the way Docker resolves it."""
    name, _, digest = ref.partition("@")
    tag = "latest"
    last_slash = name.rfind("/")
    colon = name.rfind(":")
    if colon > last_slash:
        name, tag = name[:colon], name[colon + 1:]
    first, _, rest = name.partition("/")
    if rest and ("." in first or ":" in first or first == "localhost"):
        registry, repository = first, rest
    else:
        registry, repository = DOCKER_HUB, name
    if registry == DOCKER_HUB and "/" not in repository:
        repository = f"library/{repository}"
    if digest and not digest.startswith("sha256:"):
        raise ValueError(f"unsupported digest in {ref!r}")
    return ImageRef(registry, repository, tag, digest or None)


def _run(cmd: List[str], secret: Optional[str] = None) -> subprocess.CompletedProcess:
    shown = " ".join("***" if secret and secret in part else part for part in cmd)
    print(f"Running: {shown}")
    return subprocess.run(cmd, capture_output=True, text=True)


def _is_absent(err: str) -> bool:
    # GHCR answers 403 for a package that does not exist yet. Treating that as absent is safe: a real
    # permission problem then fails the copy, and nothing existing is ever overwritten.
    return any(m in err for m in ("manifest unknown", "name unknown", "not found", "403", "denied"))


def _remote_digest(ref: str, creds: str) -> Optional[str]:
    """Digest of the manifest at ref, or None when it does not exist."""
    print(f"Running: skopeo inspect --raw docker://{ref}")
    result = subprocess.run(
        ["skopeo", "inspect", "--raw", "--creds", creds, f"docker://{ref}"], capture_output=True,
    )
    if result.returncode == 0:
        return "sha256:" + hashlib.sha256(result.stdout).hexdigest()
    err = result.stderr.decode(errors="replace").lower()
    if _is_absent(err):
        return None
    raise RuntimeError(f"cannot inspect {ref}: {err.strip()}")


def mirror_pinned_image(ref: str, prefix: str, creds: str) -> None:
    image = parse_image_ref(ref)
    dest = image.destination(prefix)
    print(f"Image: {image.source} -> {dest}")
    existing = _remote_digest(dest, creds)
    if existing is not None:
        if image.digest and existing != image.digest:
            raise RuntimeError(f"{dest} holds {existing}, pinned {image.digest}; refusing to overwrite")
        print(f"  up to date ({existing})")
        return
    result = _run([
        "skopeo", "copy", "--all", "--preserve-digests", "--dest-creds", creds,
        f"docker://{image.source}", f"docker://{dest}",
    ], creds)
    if result.returncode != 0:
        raise RuntimeError(f"copy {image.source} failed: {result.stderr.strip()}")
    copied = _remote_digest(dest, creds)
    if image.digest and copied != image.digest:
        raise RuntimeError(f"{dest} copied as {copied}, expected {image.digest}")
    print(f"  copied ({copied})")


def mirror_chart(chart: dict, prefix: str) -> None:
    """Copy the chart package as-is (bundled subcharts included) to an OCI repository."""
    name, version, repo = chart["name"], str(chart["version"]), chart["repo"]
    dest_repo = f"oci://{prefix}/charts"
    print(f"Chart: {repo} {name} {version} -> {dest_repo}/{name}:{version}")
    shown = _run(["helm", "show", "chart", f"{dest_repo}/{name}", "--version", version])
    if shown.returncode == 0:
        print("  up to date")
        return
    if not _is_absent(shown.stderr.lower()):
        raise RuntimeError(f"cannot inspect {dest_repo}/{name}:{version}: {shown.stderr.strip()}")
    with tempfile.TemporaryDirectory() as tmp:
        if repo.startswith("oci://"):
            pull = ["helm", "pull", f"{repo.rstrip('/')}/{name}", "--version", version, "-d", tmp]
        else:
            pull = ["helm", "pull", name, "--repo", repo, "--version", version, "-d", tmp]
        result = _run(pull)
        if result.returncode != 0:
            raise RuntimeError(f"pull {name} {version} failed: {result.stderr.strip()}")
        packages = list(Path(tmp).glob("*.tgz"))
        if len(packages) != 1:
            raise RuntimeError(f"expected one package for {name} {version}, got {packages}")
        result = _run(["helm", "push", str(packages[0]), dest_repo])
        if result.returncode != 0:
            raise RuntimeError(f"push {name} {version} failed: {result.stderr.strip()}")
        print(result.stderr.strip() or result.stdout.strip())


def helm_login(username: str, password: str) -> None:
    result = subprocess.run(
        ["helm", "registry", "login", "ghcr.io", "--username", username, "--password-stdin"],
        input=password, capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"helm registry login failed: {result.stderr.strip()}")
