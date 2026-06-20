"""WebSocket protocol client for writable.site Datapages API v0.0."""

import json
import asyncio
from datetime import datetime

SPEC = "Datapages API v0.0"

STATUS_MAP = {
    1: "Not yet started",
    2: "In progress",
    3: "Completed program",
    4: "Paused",
    5: "Left",
}
STATUS_REVERSE = {v: k for k, v in STATUS_MAP.items()}

GOAL_NAMES = {
    1: "Join MDI",
    2: "Code of Honor",
    3: "Team Standards",
    4: "Commitment Ceremony",
    5: "Measurable Goal",
    6: "CPR",
    7: "Deliver a Teach",
    8: "MDI Vision/Mission",
    9: "Study Code of Honor",
    10: "Use the Circle",
    11: "Lead Fun",
    12: "Lead Ceremony",
    13: "Core Team F2F",
    14: "Lead Team Meeting",
    15: "Trust and Reveal",
    16: "Completion Ceremony",
    17: "Optional 1",
    18: "Optional 2",
    19: "Lead a Meal",
    20: "Build Fire",
    21: "Special",
}


class WritableClient:
    """Connect to a writable.site Datapages WebSocket and issue RPC calls."""

    def __init__(self, ws_url):
        self.ws_url = ws_url
        self._ws = None
        self._seq = 0
        self._pending = {}
        self._connected = asyncio.Event()
        self._stream_handlers = {}

    def _next_seq(self):
        self._seq += 1
        return self._seq

    async def connect(self):
        import websockets

        self._ws = await websockets.connect(
            self.ws_url, additional_headers={"Origin": "https://writable.site"}
        )
        self._reader_task = asyncio.create_task(self._reader())
        await self._connected.wait()

    async def _reader(self):
        import websockets

        try:
            async for raw in self._ws:
                try:
                    await self._handle_message(json.loads(raw))
                except Exception:
                    pass
        except websockets.exceptions.ConnectionClosed:
            pass

    async def _handle_message(self, msg):
        if not isinstance(msg, list) or len(msg) < 2:
            return
        seq = msg[0]
        if not isinstance(seq, int):
            return
        evt = msg[1] if len(msg) > 1 else None
        args = msg[2:] if len(msg) > 2 else []

        if seq < 0:
            req_seq = abs(seq)
            err = evt
            result = args[0] if args else None
            if req_seq in self._pending:
                resolve, reject, timer = self._pending.pop(req_seq)
                if timer:
                    timer.cancel()
                (reject if err else resolve)(
                    Exception(f"RPC error: {err}") if err else result
                )

        elif seq > 0:
            if evt == "_internal_ping":
                await self._ws.send(
                    json.dumps(
                        [
                            -seq,
                            None,
                            int(datetime.now().timestamp() * 1000),
                        ]
                    )
                )
                self._connected.set()
            elif evt == "here" and args:
                de = args[0]
                pid = de.get("pageId") if isinstance(de, dict) else args[0]
                data = de.get("data") if isinstance(de, dict) else (args[1] if len(args) > 1 else None)
                for h in self._stream_handlers.values():
                    h("here", pid, data)
            elif evt == "gone" and args:
                de = args[0]
                pid = de.get("pageId") if isinstance(de, dict) else args[0]
                for h in self._stream_handlers.values():
                    h("gone", pid, None)
            elif evt == "waiting":
                for h in self._stream_handlers.values():
                    h("waiting", None, None)
            else:
                await self._ws.send(
                    json.dumps(
                        [
                            -seq,
                            {
                                "message": f"no offered function {json.dumps(evt)}",
                                "name": "NoSuchFunction",
                            },
                            None,
                        ]
                    )
                )

        elif seq == 0:
            if (
                isinstance(evt, list)
                and len(evt) == 2
                and evt[0] == SPEC
                and evt[1] == "notify"
                and len(args) >= 2
            ):
                payload = args[1] if len(args) > 1 else {}
                if isinstance(payload, dict):
                    ie = payload.get("event")
                    pid = payload.get("pageId")
                    d = payload.get("data")
                    for h in self._stream_handlers.values():
                        h(ie, pid, d)

    async def rpc(self, op, *args, spec=SPEC, timeout=15):
        seq = self._next_seq()
        payload = json.dumps([seq, [spec, op], *args])
        loop = asyncio.get_event_loop()
        future = loop.create_future()
        timer = (
            loop.call_later(timeout, lambda: self._timeout_rpc(seq))
            if timeout
            else None
        )
        self._pending[seq] = (
            lambda v: future.set_result(v),
            lambda e: future.set_exception(e),
            timer,
        )
        await self._ws.send(payload)
        return await future

    def _timeout_rpc(self, seq):
        if seq in self._pending:
            _, reject, timer = self._pending.pop(seq)
            reject(Exception(f"RPC timeout (seq={seq})"))

    async def streaming_view(self, name, pattern, options=None, handler=None):
        if handler:
            self._stream_handlers[name] = handler
        return await self.rpc("streamingView", name, pattern, options or {})

    async def close(self):
        if self._ws:
            await self._ws.close()
        if hasattr(self, "_reader_task"):
            self._reader_task.cancel()
