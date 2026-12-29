"""Stand-ins for the outside world, used by the tests.

Nothing here talks to Twitch, OBS, the overlay server or any other program. Every fake
records what the code under test asked it to do, so a test can check it afterwards.
"""
import asyncio
import json
import types


def run(coro):
    """Run a coroutine to its end and return the result."""
    return asyncio.run(coro)


# ── Twitch chat ───────────────────────────────────────────────────────────────
class FakeUser:
    def __init__(self, name, user_id="u1", color=None, badges=None):
        self.name = name
        self.id = user_id
        self.color = color
        self.badges = badges


class FakeRoom:
    def __init__(self, name):
        self.name = name


class FakeMessage:
    """Stands in for twitchAPI's ChatMessage. Records every reply."""

    def __init__(self, text, user="viewer", first=False, emotes=None, badges=None,
                 color=None, msg_id="msg-1", room="darkshoxx", user_id="u1"):
        self.text = text
        self.user = FakeUser(user, user_id, color, badges)
        self.first = first
        self.emotes = emotes
        self.id = msg_id
        self.room = FakeRoom(room)
        self.replies = []

    async def reply(self, text):
        self.replies.append(text)


class FakeCommand:
    """Stands in for twitchAPI's ChatCommand (a message that starts with '!')."""

    def __init__(self, name, parameter, user="viewer"):
        self.name = name
        self.parameter = parameter
        self.user = FakeUser(user)
        self.replies = []

    async def reply(self, text):
        self.replies.append(text)


class FakeCategory:
    def __init__(self, cat_id, name):
        self.id = cat_id
        self.name = name


class FakeStream:
    def __init__(self, viewer_count):
        self.viewer_count = viewer_count


class FakeTwitch:
    """Stands in for the Twitch API client. Records what the bot asks it to do."""

    def __init__(self, categories=None, streams=None):
        self.categories = categories or {}   # search text (lower case) -> list of FakeCategory
        self.streams = streams or []
        self.searches = []
        self.category_changes = []
        self.bans = []
        self.deleted_messages = []
        self.closed = False

    async def search_categories(self, query):
        self.searches.append(query)
        for cat in self.categories.get(query.lower(), []):
            yield cat

    async def get_streams(self, game_id):
        for stream in self.streams:
            yield stream

    async def modify_channel_information(self, broadcaster_id, game_id):
        self.category_changes.append((broadcaster_id, game_id))

    async def ban_user(self, broadcaster_id, moderator_id, user_id, reason):
        self.bans.append((broadcaster_id, moderator_id, user_id, reason))

    async def delete_chat_message(self, broadcaster_id, moderator_id, message_id):
        self.deleted_messages.append((broadcaster_id, moderator_id, message_id))

    async def close(self):
        self.closed = True


class FakeBot:
    """Stands in for the chat bot object: has a Twitch client and can send messages."""

    def __init__(self, twitch=None, fail_send=False):
        self.twitch = twitch or FakeTwitch()
        self.sent = []
        self.fail_send = fail_send
        self.COOLDOWN_DICT = {}

    async def send_message(self, channel, text):
        if self.fail_send:
            raise RuntimeError("chat is down")
        self.sent.append((channel, text))


# ── HTTP through aiohttp ──────────────────────────────────────────────────────
class FakeResponse:
    def __init__(self, status=200, payload=None, body=b""):
        self.status = status
        self._payload = payload
        self._body = body

    async def json(self, **kwargs):
        return self._payload

    async def read(self):
        return self._body


class _FakeRequest:
    """What session.get()/post() returns: can be awaited or used with `async with`."""

    def __init__(self, http, method, url, kwargs):
        self._http, self._method, self._url, self._kwargs = http, method, url, kwargs

    def _result(self):
        self._http.calls.append((self._method, self._url, self._kwargs.get("json")))
        if self._http.fail:
            raise ConnectionError("server not reachable")
        if self._url in self._http.responses:
            return self._http.responses[self._url]
        if self._url.endswith("/layout"):
            return FakeResponse(200, self._http.layout)
        return FakeResponse(200, {"ok": True})

    def __await__(self):
        async def _do():
            return self._result()
        return _do().__await__()

    async def __aenter__(self):
        return self._result()

    async def __aexit__(self, *exc):
        return False


class _FakeWsMessage:
    def __init__(self, msg_type, data=None):
        self.type = msg_type
        self.data = data


class _FakeWebSocket:
    def __init__(self, messages):
        self._messages = list(messages)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self._messages:
            raise StopAsyncIteration
        return self._messages.pop(0)


class FakeHttp:
    """Controls and records all HTTP the code under test tries to do through aiohttp."""

    def __init__(self):
        self.calls = []          # (method, url, json body)
        self.fail = False        # True: every request raises, as if the server were down
        self.layout = {"queue_open": False}
        self.responses = {}      # url -> FakeResponse, for anything that needs a special answer
        self.ws_messages = []    # messages every WebSocket connection will deliver
        self.ws_connects = 0
        self.on_ws_connect = None

    def events(self):
        """The JSON bodies posted to the overlay server's /event route."""
        return [body for method, url, body in self.calls if url.endswith("/event")]

    def urls(self, method=None):
        return [url for m, url, _ in self.calls if method is None or m == method]

    @staticmethod
    def ws_text(data):
        import aiohttp
        return _FakeWsMessage(aiohttp.WSMsgType.TEXT, json.dumps(data))

    @staticmethod
    def ws_closed():
        import aiohttp
        return _FakeWsMessage(aiohttp.WSMsgType.CLOSED)

    def session_class(self):
        http = self

        class FakeSession:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *exc):
                return False

            def get(self, url, **kwargs):
                return _FakeRequest(http, "GET", url, kwargs)

            def post(self, url, **kwargs):
                return _FakeRequest(http, "POST", url, kwargs)

            def ws_connect(self, url, **kwargs):
                http.ws_connects += 1
                if http.on_ws_connect:
                    http.on_ws_connect()
                if http.fail:
                    raise ConnectionError("server not reachable")
                return _FakeWebSocket(http.ws_messages)

        return FakeSession


# ── The wheel program's socket ────────────────────────────────────────────────
class FakeSocketModule:
    """Stands in for the `socket` module inside main.py."""
    AF_INET = 2
    SOCK_STREAM = 1

    def __init__(self):
        self.sent = []
        self.connected_to = []
        self.fail = False
        outer = self

        class _Socket:
            def __init__(self, *args):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def connect(self, address):
                if outer.fail:
                    raise ConnectionRefusedError("nobody listening")
                outer.connected_to.append(address)

            def sendall(self, data):
                outer.sent.append(data)

        self.socket = _Socket


# ── OBS ───────────────────────────────────────────────────────────────────────
class FakeObs:
    """Stands in for the OBS WebSocket client class `obsws`."""

    def __init__(self):
        self.requests = []       # (request name, its settings)
        self.webcam_active = True    # what the "activate" button toggles; None: OBS reports nothing
        self.button_works = True
        self.fail_connect = False
        self.connected = 0
        self.disconnected = 0
        outer = self

        class _Ws:
            def __init__(self, host, port, password):
                outer.address = (host, port)

            def connect(self):
                if outer.fail_connect:
                    raise ConnectionRefusedError("OBS not running")
                outer.connected += 1

            def call(self, request):
                outer.requests.append((request.name, dict(request.dataout)))
                if request.name == "PressInputPropertiesButton" and outer.button_works \
                        and outer.webcam_active is not None:
                    outer.webcam_active = not outer.webcam_active
                if request.name == "GetInputSettings":
                    settings = {} if outer.webcam_active is None else {"active": outer.webcam_active}
                    return types.SimpleNamespace(datain={"inputKind": "dshow_input", "inputSettings": settings})
                return types.SimpleNamespace(datain={})

            def disconnect(self):
                outer.disconnected += 1

        self.cls = _Ws
