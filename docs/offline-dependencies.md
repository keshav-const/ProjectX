# Offline dependencies: narrow Node candidate policy

The materializer is designed for reproducible backend regression fixtures, not general npm compatibility. It reads package.json and package-lock.json from the validated commit archive, not an operator's dirty checkout. It accepts package-lock v3 only and a small flat mandatory graph (maximum 32 packages; no optional, peer, dev or workspace packages; no nested copies). A vendored node_modules directory in source is rejected.

The trusted operator separately acquires and verifies registry tarballs before running the investigation. Save each compressed tarball as its SHA-512 hex digest plus `.tgz` in an operator-owned cache. The lock's SHA-512 SRI must match the bytes exactly. The materializer never contacts a registry, calls npm, runs scripts or extracts a package into the host working tree. Unsupported lifecycle hooks, links, native addons, archive traversal and metadata mismatches fail closed.

It produces a deterministic bounded tar containing only regular files under `node_modules/<package>/...`. The manifest records the root lock digest, tar digest, file count and exact package content identities. This is content reproducibility, not an independent package security audit or a full npm semver resolver. Do not provision packages without an independently approved source. Guest transport and evidence integration are separate from the materializer.

## Run an isolated Node investigation with a cache

```sh
python -m investigator --repo /operator/trusted/repo \
  --known-good <base> --suspect <head> \
  --runtime node-typescript --sandbox-image-id "$PROJECTX_LIVE_SANDBOX_IMAGE_ID" \
  --dependency-cache /operator/approved-offline-cache \
  --witness /operator/test.mts --test-id test_case \
  --output .projectx/offline-node-report.json --trust-local-code
```

Both commit closures are validated before the first guest is created. The optional transport member is bounded to 8 MiB; it is extracted to /work/node_modules inside the candidate container so native package imports resolve from the witness and source tree. The report records a dependency_bundle manifest per commit, validated by the local viewer. No cache is mounted or copied wholesale, and no npm process is invoked. Dependency-free snapshots work without a cache. If a root manifest declares unsupported dependencies or a needed package is missing, the investigation fails closed rather than downgrading to host execution. The synthetic fixture in the live test suite constructs its own original package and never accesses the npm registry.
