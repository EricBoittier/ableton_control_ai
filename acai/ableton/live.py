"""Request/response OSC client for AbletonOSC.

``Live.send`` fires a message; ``Live.query`` sends one and waits for the
reply on the same address. AbletonOSC replies to the sender's host on
port 11001 by default.
"""

from __future__ import annotations

import socket
import time
from typing import Any

from pythonosc.osc_message import OscMessage
from pythonosc.osc_message_builder import OscMessageBuilder

from acai.utils import LIVE_IN_PORT, LIVE_IP, PY_LISTEN_PORT


class LiveTimeout(RuntimeError):
    """AbletonOSC did not answer in time (Live closed, or script not loaded)."""


class Live:
    def __init__(
        self,
        host: str = LIVE_IP,
        port: int = LIVE_IN_PORT,
        reply_port: int = PY_LISTEN_PORT,
        timeout: float = 2.0,
    ) -> None:
        self.addr = (host, port)
        self.timeout = timeout
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", reply_port))

    def close(self) -> None:
        self.sock.close()

    def __enter__(self) -> "Live":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    @staticmethod
    def _build(address: str, args: tuple) -> bytes:
        b = OscMessageBuilder(address=address)
        for a in args:
            b.add_arg(a)
        return b.build().dgram

    def send(self, address: str, *args: Any) -> None:
        self.sock.sendto(self._build(address, args), self.addr)

    def query(self, address: str, *args: Any) -> list:
        """Send ``address`` and return the reply's arguments.

        Getters echo their index arguments first (e.g. the track index); those
        are left in place, so callers slice them off.
        """
        self.sock.settimeout(self.timeout)
        self.send(address, *args)
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                data, _ = self.sock.recvfrom(65536)
            except socket.timeout:
                raise LiveTimeout(f"No reply to {address} from AbletonOSC") from None
            msg = OscMessage(data)
            if msg.address == address:
                return list(msg.params)
            if msg.address == "/live/error":
                raise RuntimeError(f"AbletonOSC error for {address}: {list(msg.params)}")
            if time.monotonic() > deadline:
                raise LiveTimeout(f"No reply to {address} from AbletonOSC")

    def sync(self) -> None:
        """Wait until Live has processed everything sent so far."""
        self.query("/live/test")
