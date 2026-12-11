"""#10687: the offline guard one test switches on in-process does not reach the next test.

Every way in is a case. Each case starts by using a real loopback connection, so it also proves the case before it was
undone; the last test does the same for the last case. Split across xdist workers they still pass on their own.
"""

import argparse
import os
import socket

import _offline_isolation
import pytest

from gitgalaxy import cli
from gitgalaxy.tools.readiness import offline


def _connect() -> None:
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        server.settimeout(5)
        port = server.getsockname()[1]
        # Accept each one: only Linux queues a second connection past a backlog of 1.
        with socket.create_connection(("127.0.0.1", port), timeout=5):
            server.accept()[0].close()
        with socket.socket() as client:
            client.settimeout(5)
            client.connect(("127.0.0.1", port))
            server.accept()[0].close()


def _assert_clean() -> None:
    assert not offline.installed()
    assert os.environ.get(offline.OFFLINE_ENV) == _offline_isolation._env
    _connect()


ROUTES = {
    "install": offline.install,  # assess.build and _init_worker(offline=True) call exactly this
    "enable_if_requested": lambda: offline.enable_if_requested(["--offline"]),  # also sets the env opt-in
    "enforce": lambda: offline.enforce(argparse.Namespace(offline=True)),  # a report CLI's --offline
    "cli_aggregate": lambda: cli.main(["aggregate"]),  # no reports: a usage exit, guard already on
}


@pytest.mark.parametrize("route", ROUTES)
def test_a_guard_turned_on_in_process_is_gone_for_the_next_test(route):
    _assert_clean()
    ROUTES[route]()
    assert offline.installed()
    with pytest.raises(offline.OfflineViolation):
        _connect()


def test_the_network_is_back_after_the_last_route():
    _assert_clean()


def test_restore_undoes_the_guard_and_the_env_opt_in():
    """The same without depending on test order."""
    offline.enable_if_requested(["--offline"])
    _offline_isolation.restore()
    _assert_clean()


def test_the_helper_spells_the_env_name_the_guard_uses():
    assert _offline_isolation.OFFLINE_ENV == offline.OFFLINE_ENV
