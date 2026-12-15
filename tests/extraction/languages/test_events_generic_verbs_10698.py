# ruff: noqa: S101
"""#10698: generic send / publish / emit / poll verbs are not event sites; only an event receiver or a call form counts."""

from __future__ import annotations

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _n(lang: str, src: str) -> int:
    return len(LANGUAGE_DEFINITIONS[lang]["rules"]["events"].findall(src))


@pytest.mark.parametrize(
    "src",
    [
        "super(DceRpcSocket, self).send(pkt)",
        "self._transport.send(data)",
        "tls.send(b'x')",
        "self.request.send(response)",
        "gdb.send('continue')",
        "o.send(None)",
        "sock.emit_bytes(x)",
    ],
)
def test_python_generic_verbs_are_not_events(src):
    assert _n("python", src) == 0


@pytest.mark.parametrize(
    "src",
    [
        "post_save.send(sender=User)",
        "my_signal.send(sender=self)",
        "blinker.signal('a').send(1)",
        "self.event_bus.emit('x')",
        "socketio.emit('x', d)",
        "sio.emit('x')",
        "dispatcher.send(e)",
        "self.emit('change')",
        "emit('change')",
    ],
)
def test_python_event_receivers_still_count(src):
    assert _n("python", src) == 1


@pytest.mark.parametrize(
    "src",
    [
        'expvar.Publish("counter", ctr)',
        "p.mdb.Emit(&sws)",
        "var in kafka.ListClustersV2Input",
        "x := kafka.ListClustersV2Input{}",
    ],
)
def test_go_generic_verbs_are_not_events(src):
    assert _n("go", src) == 0


@pytest.mark.parametrize(
    "src",
    [
        'bus.Publish("t", e)',
        "s.eventBus.Emit(e)",
        'nc.Publish("t", b)',
        'js.PublishAsync("t", b)',
        "w := kafka.NewWriter(cfg)",
        "r := kafka.Reader{}",
        "c, _ := rabbitmq.Dial(u)",
        "var b EventBus",
    ],
)
def test_go_event_sites_still_count(src):
    assert _n("go", src) == 1


@pytest.mark.parametrize(
    "src",
    [
        "MTP_Handle->events.poll = 0;",
        "select-gpios = <&tlmm 1>;",
        "int select_mode = 1;",
        "ops->poll(file, wait);",
        "bool poll;",
    ],
)
def test_c_poll_select_words_are_not_events(src):
    assert _n("c", src) == 0


@pytest.mark.parametrize(
    "src",
    [
        "epoll_wait(fd, ev, 10, -1);",
        "n = select(nfds, &r, 0, 0, &tv);",
        "poll(fds, 1, 100);",
        "kevent(kq, 0, 0, ev, 1, 0);",
    ],
)
def test_c_multiplexing_calls_still_count(src):
    assert _n("c", src) == 1
