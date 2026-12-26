#!/usr/bin/env bash
# Use ONLY on an ephemeral GitHub-hosted VM for this repository. Never on a dev
# machine or application host. Network is allowed here for trusted provisioning,
# not in ProjectX's execution containers.
set -euo pipefail
if [[ "${GITHUB_ACTIONS:-}" != true || "${RUNNER_ENVIRONMENT:-}" != github-hosted || "${GITHUB_REPOSITORY:-}" != keshav-const/ProjectX || "${GITHUB_REF:-}" != refs/heads/projectx-v2 ]]; then
  echo "Refusing to provision outside authorized disposable ProjectX CI" >&2
  exit 2
fi
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends ca-certificates curl gnupg
# Signed upstream APT repository, as documented by gVisor.
curl -fsSL https://gvisor.dev/archive.key | sudo gpg --batch --yes --dearmor -o /usr/share/keyrings/gvisor-archive-keyring.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/gvisor-archive-keyring.gpg] https://storage.googleapis.com/gvisor/releases release main" | sudo tee /etc/apt/sources.list.d/gvisor.list >/dev/null
sudo apt-get update -qq
sudo apt-get install -y runsc
sudo runsc install
sudo systemctl restart docker
runsc --version
docker info --format '{{json .Runtimes}}' | python3 -c 'import json,sys; d=json.load(sys.stdin); assert "runsc" in d; print("Docker runtime paths:", {k:v.get("path") for k,v in d.items()})'
python3 --version
# Tags are discovered only in provisioning; build against resolved registry
# digests and execute by exact local image ID. Record both for the validation.
docker pull --platform linux/amd64 python:3.12-bookworm
docker pull --platform linux/amd64 node:24-bookworm-slim
python_base="$(docker image inspect --format '{{index .RepoDigests 0}}' python:3.12-bookworm)"
node_base="$(docker image inspect --format '{{index .RepoDigests 0}}' node:24-bookworm-slim)"
[[ "$python_base" =~ @sha256:[0-9a-f]{64}$ && "$node_base" =~ @sha256:[0-9a-f]{64}$ ]]
echo "Provisioned Python base: $python_base"
echo "Provisioned Node base: $node_base"
docker build --platform linux/amd64 --network none --pull=false --build-arg "PYTHON_BASE=$python_base" --build-arg "NODE_BASE=$node_base" -t projectx-runsc-ci:local -f infra/runsc/Dockerfile infra/runsc
image_id="$(docker image inspect --format '{{.Id}}' projectx-runsc-ci:local)"
[[ "$image_id" =~ ^sha256:[0-9a-f]{64}$ ]]
echo "Candidate local image: $image_id"
printf 'PROJECTX_LIVE_SANDBOX_IMAGE_ID=%s\n' "$image_id" >> "$GITHUB_ENV"
