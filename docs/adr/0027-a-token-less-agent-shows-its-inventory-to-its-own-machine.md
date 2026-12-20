---
status: proposed
date: 2026-12-20
deciders: [smk762]
supersedes: []
superseded-by: []
tags: [security, auth]
---

# 0027. An agent with no token shows its container inventory to callers on its own machine only

## Context and problem

`/snapshot`'s `inventory` (compose labels and published ports) was withheld from everyone when the agent has no token.
The one-machine install sets no agent token, because a token also lets the agent start and stop containers. Its broker
got no inventory: the directory was empty and no tenant's manifest became a service.

## Considered options

1. **Show it to loopback callers only.** Chosen.
2. **Show it to anyone while there is no token.** Rejected: it maps the host to the network.
3. **Give the one-machine install a token.** Rejected for now: a new read-only secret for the two containers to share.

## Decision

With no `IRIS_AGENT_TOKEN`, `/snapshot` carries the inventory when the caller connects from a loopback address and the
request was not forwarded. With a token, nothing changes (ADR-0024).

## Consequences

- Good: the one-machine install lists and registers services again, with no token and no container actions.
- Bad: any process or user on that machine can read the list, Docker access or not.
- Bad: a proxy on the machine that drops the forwarding headers would pass the list on.
- A token-less agent read from another host still shares none: set `IRIS_AGENT_TOKEN` there.

## Sources

- `agent/app.py`; [ADR-0024](0024-admin-reads-and-agent-snapshots-need-a-token.md).
