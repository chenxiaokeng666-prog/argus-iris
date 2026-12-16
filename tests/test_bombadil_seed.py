"""The Bombadil seed stops when a fixture route fails, instead of exploring a half-built broker."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse

ROOT = Path(__file__).resolve().parent.parent


def _serve():
    spec = importlib.util.spec_from_file_location("bombadil_serve", ROOT / "tests" / "bombadil" / "serve.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def test_seed_raises_when_a_setup_route_fails() -> None:
    serve = _serve()
    app = FastAPI()

    @app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
    async def everything(path: str) -> JSONResponse:  # noqa: ARG001
        return JSONResponse({"detail": "no"}, status_code=500)

    async def poll_once() -> None:
        return None

    app.state.broker = type("Broker", (), {"poll_once": staticmethod(poll_once)})()
    with pytest.raises(RuntimeError, match=r"seed: POST /tenants -> 500"):
        await serve.seed(app)
