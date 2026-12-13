"""The broker's generated caller and operator tokens, for an install with no token file (ADR-0014).

Every route that changes something needs the caller token, and is closed while it is unset (ADR-0013). A production
broker reads it from its broker-only file (ADR-0011). A standalone install has no such file, so with
``IRIS_GENERATE_CALLER_TOKEN=1`` the broker makes one itself, the first time it starts. It makes the operator token
(``operator_token_env``, for the ``/operator`` routes that change iris's own configuration) the same way, in
``<state_dir>/operator-token``:

* Only when the token's variable (``caller_token_env``) is unset or blank. A token from the environment or the env
  file always wins, and is never written anywhere.
* It is kept in ``<state_dir>/caller-token``, mode 0600, beside the registrations: the broker's own volume, so no host
  path needs a particular owner. A restart reads it back; deleting the file and restarting makes a new one.
* ``argus-iris token`` prints it (``--operator`` the operator token) (``docker compose exec broker argus-iris token``). The log says where it is, never
  what it is.

A file that another user owns, or that anyone else may read, is refused: the broker logs why and starts with the
routes closed, as with no token at all.
"""

from __future__ import annotations

import os
import secrets
import stat
from pathlib import Path

import structlog

from argus_iris.broker.config import BrokerConfig

log = structlog.get_logger(__name__)

GENERATE_ENV = "IRIS_GENERATE_CALLER_TOKEN"
TOKEN_FILE = "caller-token"
OPERATOR_TOKEN_FILE = "operator-token"


class TokenFileRefused(RuntimeError):
    """The token file exists but is not one the broker may trust."""


def token_path(config: BrokerConfig, *, operator: bool = False) -> Path | None:
    """Where a generated token lives: ``<state_dir>/caller-token`` (``operator-token``), or ``None`` with no state
    directory."""
    state_dir = os.environ.get("IRIS_STATE_DIR") or config.state_dir
    return Path(state_dir) / (OPERATOR_TOKEN_FILE if operator else TOKEN_FILE) if state_dir else None


def read_token(path: Path) -> str | None:
    """The token in *path*, or ``None`` when there is no file. Raises :class:`TokenFileRefused` for a file that is
    not a regular file of this user's, readable by nobody else, holding one token."""
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise TokenFileRefused(f"{path} cannot be opened: {exc.strerror}") from exc
    with os.fdopen(fd, "rb") as fh:
        st = os.fstat(fh.fileno())
        if not stat.S_ISREG(st.st_mode):
            raise TokenFileRefused(f"{path} is not a regular file")
        if st.st_uid != os.geteuid():
            raise TokenFileRefused(f"{path} belongs to uid {st.st_uid}, not this process's {os.geteuid()}")
        if stat.S_IMODE(st.st_mode) & 0o077:
            raise TokenFileRefused(f"{path} is mode {stat.S_IMODE(st.st_mode):o}: others may read it (want 600)")
        raw = fh.read(4096)
    try:
        token = raw.decode("ascii").strip()
    except UnicodeDecodeError:
        raise TokenFileRefused(f"{path} does not hold one token (not plain text)") from None
    if not token or any(c.isspace() for c in token):
        raise TokenFileRefused(f"{path} does not hold one token")
    return token


def _create(path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)  # never over a file another start just made
    with os.fdopen(fd, "w") as fh:
        fh.write(token + "\n")
    return token


def ensure_caller_token(config: BrokerConfig) -> str | None:
    """Put the generated caller and operator tokens in the environment when the install asks for them and has none.

    Returns how the caller token was found: ``"generated"`` (a new file), ``"read"`` (the file from an earlier start),
    or ``None`` when nothing was done: generation is off, the variable is already set, there is no state directory, or
    the file was refused (logged). The operator token is handled the same way, independently. Values are never
    logged."""
    if os.environ.get(GENERATE_ENV) != "1":
        return None
    _ensure(config, config.operator_token_env, operator=True)
    return _ensure(config, config.caller_token_env, operator=False)


def _ensure(config: BrokerConfig, name: str, *, operator: bool) -> str | None:
    if os.environ.get(name, "").strip():
        return None
    path = token_path(config, operator=operator)
    if path is None:
        log.warning("token_not_generated", reason="no state directory (IRIS_STATE_DIR)", variable=name)
        return None
    try:
        token = read_token(path)
        how = "read"
        if token is None:
            try:
                token, how = _create(path), "generated"
            except FileExistsError:  # made between our read and create: use that one
                token = read_token(path)
    except (TokenFileRefused, OSError) as exc:
        log.warning("generated_token_refused", path=str(path), reason=str(exc), variable=name)
        return None
    if token is None:
        return None
    os.environ[name] = token
    show = "argus-iris token --operator" if operator else "argus-iris token"
    log.info("generated_token", how=how, path=str(path), variable=name, read_it_with=show)
    return how
