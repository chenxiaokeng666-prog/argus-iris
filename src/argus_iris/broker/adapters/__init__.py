"""Service adapters: read what a service holds in VRAM (and, from rollout step 4, evict and warm it).

Adapters only read; evicting and warming go through :mod:`argus_iris.broker.actions`.
"""

from __future__ import annotations

import httpx

from argus_iris.broker.adapters.base import Adapter, ModelReading, ServiceReading
from argus_iris.broker.adapters.comfyui import ComfyUIAdapter
from argus_iris.broker.adapters.external import ExternalAdapter
from argus_iris.broker.adapters.http import ArgusHttpAdapter
from argus_iris.broker.adapters.llamacpp import LlamaCppAdapter
from argus_iris.broker.adapters.ollama import OllamaAdapter
from argus_iris.broker.adapters.openai_server import SglangAdapter, VllmAdapter
from argus_iris.broker.config import RegisteredService, ServiceConfig

__all__ = ["Adapter", "ModelReading", "ServiceReading", "build_adapter"]


class PendingAdapter:
    """A tenant's service no operator has approved (ADR-0025): iris sends it nothing."""

    def __init__(self, service: RegisteredService) -> None:
        self.service = service

    async def read(self, client: httpx.AsyncClient) -> ServiceReading:
        return ServiceReading(up=False, error="waiting for an operator to approve it: iris sends it nothing yet")


def build_adapter(service: ServiceConfig) -> Adapter:
    if isinstance(service, RegisteredService) and not service.approved:
        return PendingAdapter(service)
    match service.adapter:
        case "comfyui":
            return ComfyUIAdapter(service)
        case "ollama":
            return OllamaAdapter(service)
        case "llama-cpp":
            return LlamaCppAdapter(service)
        case "vllm":
            return VllmAdapter(service)
        case "sglang":
            return SglangAdapter(service)
        case "argus-http":
            return ArgusHttpAdapter(service)
        case "external":
            return ExternalAdapter(service)
    raise ValueError(f"unknown adapter {service.adapter!r}")  # pragma: no cover - the config validates it
