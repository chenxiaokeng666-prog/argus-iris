"""vLLM and SGLang: the model each serves and whether it is working. Read only.

``GET /v1/models`` names what the server serves, LoRA adapters included. The server is one resident; ``detail.models``
names them, and they are all a lease naming a model can be placed here for. iris has no unload route for either, so it frees their memory only by stopping the container
(``evict_by: stop``). Both can release VRAM while running (vLLM ``POST /sleep``, SGLang
``/release_memory_occupation``), but then they serve nothing until told to wake, their clients talk to them directly
and nothing would do that for those clients, so iris never calls either.

Busy is the requests running and waiting: vLLM's from ``/metrics``, SGLang's from ``/v1/loads`` (which needs no launch
flag, unlike its ``/metrics``). A server that will not say is busy, one that does not answer included.

``/metrics`` also says whether something else put a vLLM to sleep with its weights off the GPU
(``vllm:engine_sleep_state``). SGLang has no route that says it released its memory.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import httpx
import structlog

from argus_iris.broker.adapters.base import ServiceReading, unreachable
from argus_iris.broker.config import ServiceConfig

log = structlog.get_logger("argus_iris.adapters.openai_server")


@dataclass
class _Work:
    running: int = 0
    pending: int = 0
    asleep: bool = False  # the weights are off the GPU
    unknown: str | None = None  # why busy could not be read


class _OpenAIServerAdapter:
    def __init__(self, service: ServiceConfig) -> None:
        self.service = service
        self._unknown: str | None = None  # as last logged

    async def _get(self, client: httpx.AsyncClient, path: str) -> httpx.Response:
        resp = await client.get(f"{self.service.base_url}{path}", headers=self.service.headers())
        resp.raise_for_status()
        return resp

    async def read(self, client: httpx.AsyncClient) -> ServiceReading:
        try:
            models = sorted(str(m["id"]) for m in (await self._get(client, "/v1/models")).json()["data"])
            if not models:
                raise ValueError("/v1/models lists no model")
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, TypeError, LookupError) as exc:
            # Down, and busy: nobody said it is idle, and what it still holds may be serving requests.
            return replace(unreachable(exc), busy=True)
        try:
            work = await self._work(client)
        # OverflowError: a count of infinity.
        except (httpx.HTTPError, ValueError, AttributeError, TypeError, LookupError, OverflowError) as exc:
            work = _Work(unknown=f"{type(exc).__name__}: {exc}"[:200])
        if work.unknown and work.unknown != self._unknown:
            log.warning("server_busy_unknown", service=self.service.id, reason=work.unknown)
        self._unknown = work.unknown
        return ServiceReading(
            up=True,
            busy=bool(work.unknown) or work.running + work.pending > 0,
            queue_running=work.running,
            queue_pending=work.pending,
            available=models,  # it can load no other: a lease naming one goes only to a server that serves it
            detail={
                "models": [] if work.asleep else models,
                "sleeping": models if work.asleep else [],
                "model_state": "cpu" if work.asleep else "gpu",
                **({"busy_unknown": work.unknown} if work.unknown else {}),
            },
        )

    async def _work(self, client: httpx.AsyncClient) -> _Work:
        raise NotImplementedError


def _samples(text: str, name: str) -> list[tuple[str, float]]:
    """(labels, value) of each sample of the Prometheus metric *name*, one per engine."""
    out = []
    for line in text.splitlines():
        if line.startswith((f"{name}{{", f"{name} ")):
            labels, _, rest = line[len(name) :].rpartition("}")  # a label value may hold spaces
            out.append((labels, float(rest.split()[0])))
    return out


class VllmAdapter(_OpenAIServerAdapter):
    async def _work(self, client: httpx.AsyncClient) -> _Work:
        text = (await self._get(client, "/metrics")).text
        counts = []
        for name in ("vllm:num_requests_running", "vllm:num_requests_waiting"):
            if not (samples := _samples(text, name)):
                raise ValueError(f"/metrics has no {name} (vLLM started with --disable-log-stats?)")
            counts.append(sum(int(v) for _, v in samples))
        # Level 1 or 2 only: a level 0 sleep pauses scheduling and leaves the weights on the GPU.
        asleep = any(
            v == 1 and ('sleep_state="weights_offloaded"' in labels or 'sleep_state="discard_all"' in labels)
            for labels, v in _samples(text, "vllm:engine_sleep_state")
        )
        return _Work(counts[0], counts[1], asleep)


class SglangAdapter(_OpenAIServerAdapter):
    async def _work(self, client: httpx.AsyncClient) -> _Work:
        loads = (await self._get(client, "/v1/loads?include=core")).json()["loads"]
        if not loads:
            raise ValueError("/v1/loads reports no scheduler")
        running = sum(int(load["num_running_reqs"]) for load in loads)
        return _Work(running, sum(int(load["num_waiting_reqs"]) for load in loads))
