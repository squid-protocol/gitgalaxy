"""#10687: undo the offline network guard (and its env opt-in) a test switched on in the pytest process.

`gitgalaxy.tools.readiness.offline.install()` patches `socket` for the life of the process: right for a CLI, but an
in-process `aggregate` / `assess` / `--offline` call in one test then refuses every later network test on the same
xdist worker. conftest.py calls `restore()` around each test. The originals are read here at import, before any test.
"""

import os
import socket
import sys

# offline.OFFLINE_ENV, spelled out: this module must not import gitgalaxy (test_offline_guard_isolation pins it).
OFFLINE_ENV = "GITGALAXY_ASSESS_OFFLINE"

_METHODS = ("connect", "connect_ex", "sendto", "sendmsg")  # usually inherited from _socket.socket
_FUNCTIONS = ("create_connection", "getaddrinfo", "gethostbyname", "gethostbyname_ex", "gethostbyaddr", "socketpair")

_own_methods = {name: socket.socket.__dict__[name] for name in _METHODS if name in socket.socket.__dict__}
_functions = {name: getattr(socket, name) for name in _FUNCTIONS if hasattr(socket, name)}
_env = os.environ.get(OFFLINE_ENV)


def restore() -> None:
    """Put back the env opt-in, and the real socket entry points if the guard is installed."""
    if _env is None:
        os.environ.pop(OFFLINE_ENV, None)
    else:
        os.environ[OFFLINE_ENV] = _env
    offline = sys.modules.get("gitgalaxy.tools.readiness.offline")
    if offline is None or not offline.installed():
        return
    for name in _METHODS:
        if name in _own_methods:
            setattr(socket.socket, name, _own_methods[name])
        elif name in socket.socket.__dict__:
            delattr(socket.socket, name)
    for name, original in _functions.items():
        setattr(socket, name, original)
    offline._installed = False
