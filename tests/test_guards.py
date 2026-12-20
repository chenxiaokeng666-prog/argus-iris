"""The guards the broker and the agent share (ADR-0024): the Host header, the body cap, and no echoed input."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from argus_iris import guards
from argus_iris.agent.app import Agent, AgentSettings
from argus_iris.agent.app import create_app as agent_app
from argus_iris.broker.config import BrokerConfig
from argus_iris.server.app import create_app


def broker() -> TestClient:
    return TestClient(create_app(BrokerConfig(nodes={}), poll=False))


def agent() -> TestClient:
    a = Agent(AgentSettings(node="n"), sample=lambda: None)
    return TestClient(agent_app(a.settings, agent=a, poll=False))


@pytest.mark.parametrize("app", [broker, agent])
def test_a_public_dns_name_is_not_answered_unless_listed(app, monkeypatch):
    with app() as c:
        for path in ("/health", "/metrics"):
            r = c.get(path, headers={"host": "attacker.example:8120"})
            assert r.status_code == 421 and "IRIS_ALLOWED_HOSTS" in r.json()["detail"]
        for host in ("127.0.0.1:8120", "[::1]:8120", "localhost", "rtx3090:9110", "gpu.lan", "box.local."):
            assert c.get("/health", headers={"host": host}).status_code == 200, host
        monkeypatch.setenv("IRIS_ALLOWED_HOSTS", "iris.example.net, *.tail.example.net")
        for host in ("iris.example.net:8120", "a.tail.example.net"):
            assert c.get("/health", headers={"host": host}).status_code == 200, host
        for host in ("tail.example.net", "evil-iris.example.net", "x.iris.example.net"):
            assert c.get("/health", headers={"host": host}).status_code == 421, host
        monkeypatch.setenv("IRIS_ALLOWED_HOSTS", "*")
        assert c.get("/health", headers={"host": "attacker.example"}).status_code == 200


def test_behind_ingress_the_host_is_checked_only_when_names_are_listed(monkeypatch):
    monkeypatch.setenv("IRIS_INGRESS", "1")
    with broker() as c:
        assert c.get("/health", headers={"host": "ha.example.com"}).status_code == 200
    monkeypatch.setenv("IRIS_ALLOWED_HOSTS", "ha.example.com")
    with broker() as c:
        assert c.get("/health", headers={"host": "ha.example.com"}).status_code == 200
        assert c.get("/health", headers={"host": "other.example.com"}).status_code == 421


def test_an_oversized_body_is_refused_before_it_is_read():
    big = b'{"x":"' + b"A" * guards.MAX_BODY_BYTES + b'"}'
    with broker() as c:
        headers = {"content-type": "application/json"}
        assert c.post("/tenants", content=big, headers=headers).status_code == 413
        chunked = c.post("/tenants", content=iter([big[:100], big[100:]]), headers=headers)
        assert chunked.status_code == 413
        small = c.post("/tenants", content=iter([b'{"tenant":', b'"x"}']), headers=headers)
        assert small.status_code != 413


def test_a_validation_error_never_echoes_what_was_sent():
    with broker() as c:
        r = c.post("/tenants", json={"secret-field": "s3cret-value", "tenant": "NOT A SLUG"})
        assert r.status_code == 422 and r.json()["detail"]
        assert "s3cret-value" not in r.text and "NOT A SLUG" not in r.text


@pytest.mark.parametrize("app", [broker, agent])
def test_no_api_docs_pages(app):
    with app() as c:
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert c.get(path).status_code == 404
