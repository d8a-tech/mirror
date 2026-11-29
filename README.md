# Docker Mirror 🪞

A Skopeo-based solution that automatically mirrors Docker Hub images to GitHub Container Registry (GHCR), helping you bypass Docker Hub rate limits and retention policies.

It's for private use, but feel free to fork and use it yourself. Requires no setup, just works.

## Infrastructure artifacts

`images` and `charts` in `mirror-config.yaml` hold the third-party artifacts used by our infrastructure.

- Image `<registry>/<repository>:<tag>@<digest>` → `ghcr.io/d8a-tech/mirror/<registry>/<repository>:<tag>`, all platforms, same digest.
- Chart `<name>` `<version>` → `oci://ghcr.io/d8a-tech/mirror/charts/<name>` `<version>`, the original package unchanged.

An existing destination is never overwritten; a digest mismatch fails the run. The workflow runs on changes, weekly and on demand.

To add or bump an artifact: add a new pinned entry (keep the old one for rollback), merge, wait for the workflow, then switch the reference in the consumer. New packages must be made public once in the package settings.
