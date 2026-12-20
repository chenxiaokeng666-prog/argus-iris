"""Facts about a resident that both residency and the actions read, kept apart so neither imports the other for them."""

from __future__ import annotations

from argus_iris.models import Resident, ResidentSource

RESIDUAL_SLACK_MB = 64  # a resident within this of what its last eviction left is still evicted


def on_gpu(r: Resident) -> bool:
    """The service says its model holds VRAM now (cortex's ``ResidentHealth.on_gpu``). False when it says nothing."""
    return r.detail.get("model_state") == "gpu"


def no_unload(r: Resident) -> bool:
    """A service resident with no route that frees it: an external service, or a llama-server that is not (known to
    be) a router. Only stopping its container does, where the service says ``evict_by: stop``."""
    if r.source == ResidentSource.LLAMA_CPP:
        return r.detail.get("server_mode") != "router"
    return r.source == ResidentSource.EXTERNAL
