"""Immutable candidate gVisor profile; no arbitrary CLI args or image tags."""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

from .runtime import validate_selector

IMAGE_ID = re.compile(r"^sha256:[0-9a-f]{64}$")
CONTAINER_NAME = re.compile(r"^projectx-investigation-[0-9a-f]{32}$")
PROFILE_IDS = {"python-unittest": "docker-runsc-offline-python-v1", "node-typescript": "docker-runsc-offline-node-v1"}
LABEL = "io.projectx.ephemeral=investigation"


@dataclass(frozen=True)
class SandboxPolicy:
    image_id: str
    runtime_name: str = "python-unittest"

    def __post_init__(self):
        if self.runtime_name not in PROFILE_IDS:
            raise ValueError("Unsupported sandbox runtime")
        if not isinstance(self.image_id, str) or not IMAGE_ID.fullmatch(self.image_id):
            raise ValueError("Use an operator-provisioned immutable local image ID (sha256:<64 hex>)")

    def verify_daemon(self, info: dict[str, Any]) -> None:
        runtimes = info.get("Runtimes")
        if info.get("OSType") != "linux" or not isinstance(runtimes, dict) or "runsc" not in runtimes:
            raise ValueError("A dedicated Linux Docker daemon with explicit runsc runtime is required")
        for capability in ("MemoryLimit", "SwapLimit", "CpuCfsQuota", "PidsLimit"):
            if info.get(capability) is not True:
                raise ValueError(f"Sandbox daemon is missing enforced resource capability: {capability}")

    def verify_image(self, image: dict[str, Any]) -> None:
        config = image.get("Config")
        if image.get("Id") != self.image_id or image.get("Os") != "linux" or not isinstance(config, dict):
            raise ValueError("Sandbox image identity or platform does not match")
        if config.get("Volumes"):
            raise ValueError("Sandbox image declares writable volumes; use a volume-free image")

    def create_args(self, name: str, guest_code: str, test_id: str, timeout: float) -> list[str]:
        if not CONTAINER_NAME.fullmatch(name):
            raise ValueError("Invalid generated container name")
        validate_selector(self.runtime_name, test_id)
        if not 0.1 <= timeout <= 120:
            raise ValueError("Invalid sandbox witness timeout")
        return [
            "container", "create", "--name", name, "--label", LABEL,
            "--runtime", "runsc", "--pull", "never", "--network", "none",
            "--read-only", "--user", "65532:65532", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--no-healthcheck",
            "--memory", "512m", "--memory-swap", "512m", "--cpus", "1",
            "--pids-limit", "64", "--shm-size", "8m",
            "--ulimit", "nofile=128:128", "--ulimit", "core=0:0",
            "--tmpfs", "/work:rw,nosuid,nodev,noexec,size=160m,mode=1777",
            "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=16m,mode=1777",
            "--log-driver", "none", "--restart", "no", "--stop-timeout", "1",
            "--hostname", "projectx-sandbox", "--workdir", "/work",
            "--env", "HOME=/work/home", "--env", "TMPDIR=/tmp",
            "--env", "LANG=C.UTF-8", "--env", "PYTHONIOENCODING=utf-8",
            "--interactive", "--entrypoint", "/usr/local/bin/python",
            self.image_id, "-I", "-c", guest_code, self.runtime_name, test_id, str(timeout),
        ]

    def metadata(self) -> dict:
        return {"profile": PROFILE_IDS[self.runtime_name], "image_id": self.image_id, "runtime": "runsc",
                "network": "none", "memory_mib": 512, "cpus": 1, "pids": 64,
                "work_tmpfs_mib": 160, "tmp_tmpfs_mib": 16, "shm_mib": 8,
                "validation": "experimental_unverified"}
