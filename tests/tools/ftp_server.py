"""A small FTP server (RFC 959, with RFC 2428's EPSV) on 127.0.0.1 for tests of cobolrt/job/FtpSend.java. It shares no code
with that client; `test_batch_ftp_step_10493.py` checks the server itself with curl. One user, passive data connections,
files kept in memory as they came over the wire."""

from __future__ import annotations

import socket
import threading
from types import TracebackType


class FtpServer:
    """`refuse` maps a command to the reply it gets instead of being run, e.g. {"STOR": "550 no", "EPSV": "500 no"}."""

    def __init__(self, user: str, password: str, refuse: dict[str, str] | None = None) -> None:
        self.user, self.password, self.refuse = user, password, refuse or {}
        self.files: dict[str, bytes] = {}
        self.commands: list[str] = []
        self._listener = socket.create_server(("127.0.0.1", 0))
        self.host = f"127.0.0.1:{self._listener.getsockname()[1]}"

    def __enter__(self) -> FtpServer:
        threading.Thread(target=self._serve, daemon=True).start()
        return self

    def __exit__(self, kind: type[BaseException] | None, e: BaseException | None, tb: TracebackType | None) -> None:
        self._listener.close()

    def _serve(self) -> None:
        while True:
            try:
                control, _ = self._listener.accept()
            except OSError:
                return
            with control:
                control.settimeout(30)
                try:
                    self._session(control)
                except OSError:
                    pass  # the client went away; the next one is served

    def _session(self, control: socket.socket) -> None:
        def say(line: str) -> None:
            control.sendall((line + "\r\n").encode("ascii"))

        say("220-A test server\r\n220 ready")  # a reply of two lines
        folder, named, inside = "/", "", False
        data: socket.socket | None = None
        for raw in control.makefile("rb"):
            line = raw.decode("utf-8").rstrip("\r\n")
            word, _, rest = line.partition(" ")
            word = word.upper()
            self.commands.append(line)
            if word in self.refuse:
                say(self.refuse[word])
            elif word == "USER":
                named = rest
                say("331 password")
            elif word == "PASS":
                inside = (named, rest) == (self.user, self.password)
                say("230 in" if inside else f"530 {named} cannot log in")
            elif word == "QUIT":
                say("221 bye")
                return
            elif not inside:
                say("530 not logged in")
            elif word == "TYPE":
                say("200 type " + rest)
            elif word == "PWD":
                say(f'257 "{folder}"')
            elif word == "CWD":
                folder = rest if rest.startswith("/") else folder.rstrip("/") + "/" + rest
                say("250 " + folder)
            elif word in ("EPSV", "PASV"):
                data = socket.create_server(("127.0.0.1", 0))
                port = data.getsockname()[1]
                # an address nobody listens on: a client must not follow it
                say(f"229 (|||{port}|)" if word == "EPSV" else f"227 (10,255,255,1,{port // 256},{port % 256})")
            elif word in ("LIST", "STOR") and data is not None:
                say("150 go")
                with data, data.accept()[0] as peer:
                    if word == "LIST":
                        peer.sendall("".join(f"{n}\r\n" for n in self.files).encode("ascii"))
                    else:
                        self.files[folder.rstrip("/") + "/" + rest] = b"".join(iter(lambda: peer.recv(65536), b""))
                data = None
                say("226 done")
            else:
                say("502 not here")
