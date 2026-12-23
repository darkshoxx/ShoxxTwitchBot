"""tools/discord_scraper.py: collecting a game's data from the Discord forum and from Steam.

Discord and Steam are outside services. The fakes below stand in for a Discord server
(posts, messages, reactions, members) and for the Steam store API.
"""
import json
import types

import aiohttp
import discord
import pytest

from shoxx_twitch_bot.tools import discord_scraper as ds
from support import FakeResponse, run

ME = 222            # the made-up DISCORD_USER_ID from tests/tools/conftest.py
AUTHOR = 500


# ── fakes for Discord ─────────────────────────────────────────────────────────
class FakeReaction:
    def __init__(self, emoji, *user_ids):
        self.emoji = emoji
        self._user_ids = user_ids

    async def users(self):
        for user_id in self._user_ids:
            yield types.SimpleNamespace(id=user_id)


class FakeDiscordMessage:
    def __init__(self, content, author=ME, reactions=(), embeds=()):
        self.content = self.clean_content = content
        self.author = types.SimpleNamespace(id=author)
        self.reactions = list(reactions)
        self.embeds = list(embeds)


class FakeThread:
    def __init__(self, name, messages=(), thread_id=1, parent_id=77, owner_id=AUTHOR):
        self.name, self.id, self.parent_id, self.owner_id = name, thread_id, parent_id, owner_id
        self.jump_url = f"https://discord.test/{thread_id}"
        self._messages = list(messages)

    async def history(self, limit=None, oldest_first=True):
        for message in self._messages:
            yield message


class FakeForum(discord.ForumChannel):
    """A real ForumChannel type (the scraper checks the type), filled by hand."""

    def __init__(self, name, archived=()):
        self.name, self.id = name, 77
        self._archived = list(archived)

    async def archived_threads(self, limit=None):
        for thread in self._archived:
            yield thread


class FakeGuild:
    name = "Test Server"

    def __init__(self, channels=(), active=(), members=None):
        self.channels = list(channels)
        self._active = list(active)
        self._members = members or {}

    async def active_threads(self):
        return self._active

    def get_member(self, user_id):
        return None

    async def fetch_member(self, user_id):
        if user_id not in self._members:
            raise discord.NotFound(types.SimpleNamespace(status=404, reason="Not Found"), "unknown member")
        return types.SimpleNamespace(roles=[types.SimpleNamespace(name=r) for r in self._members[user_id]])


class FakeSteam:
    def __init__(self, apps=None, image=b"\x89PNG....image"):
        self.apps = apps or {}
        self.image = image
        self.fetched = []

    async def details(self, appid):
        return self.apps.get(appid)

    async def fetch(self, url):
        self.fetched.append(url)
        return self.image


# ── matching forum posts to games ─────────────────────────────────────────────
def test_norm():
    assert ds.norm("Pokémon: Café 2!") == "pokemoncafe2"
    assert ds.norm(None) == ""


def test_coverage():
    assert ds.coverage("", "anything") == 0.0
    assert ds.coverage("slag", "theslagrun") == 1.0
    assert ds.coverage("slagrun", "slag") == pytest.approx(8 / 11)          # haystack shorter than needle
    assert 0.7 < ds.coverage("slagrun", "theslogrunners") < 1.0             # best matching stretch


def test_score_title():
    assert ds.score_title("SLAG RUN - Dev Co", "Slag Run", "Dev Co") == 1.0
    assert ds.score_title("SLAG RUN", "Slag Run", "") == pytest.approx(0.875)   # no studio given: neutral 0.5
    assert ds.score_title("Something else", "Slag Run", "Dev Co") < 0.6


def test_rank_threads_sorts_and_drops_weak_matches():
    threads = [FakeThread("Cooking Sim - Chef"), FakeThread("Slag Run 2 - Dev Co"), FakeThread("Slag Run - Dev Co")]
    ranked = ds.rank_threads(threads, "Slag Run", "Dev Co")
    assert [t.name for _, t in ranked][:2] == ["Slag Run 2 - Dev Co", "Slag Run - Dev Co"] or \
           [t.name for _, t in ranked][:2] == ["Slag Run - Dev Co", "Slag Run 2 - Dev Co"]
    assert "Cooking Sim - Chef" not in [t.name for _, t in ranked]


def choose(ranked, answer=None, monkeypatch=None):
    if monkeypatch is not None:
        def fake_input(prompt):
            if isinstance(answer, Exception):
                raise answer
            return answer
        monkeypatch.setattr("builtins.input", fake_input)
    return run(ds.choose_thread(ranked, "Game", "Studio"))


def test_choose_thread_takes_a_clear_match_without_asking():
    a, b = FakeThread("a"), FakeThread("b")
    assert choose([]) is None
    assert choose([(1.0, a), (0.8, b)]) is a           # the only full match
    assert choose([(0.92, a), (0.6, b)]) is a          # clearly better than the runner-up
    assert choose([(0.95, a)]) is a


@pytest.mark.parametrize("answer, picked", [("2", "b"), ("", None), ("9", None), ("x", None), (EOFError(), None)])
def test_choose_thread_asks_when_unsure(monkeypatch, capsys, answer, picked):
    a, b = FakeThread("a"), FakeThread("b")
    result = choose([(1.0, a), (1.0, b)], answer, monkeypatch)
    assert (result.name if result else None) == picked
    assert "not sure which post is 'Game' / 'Studio'" in capsys.readouterr().out


# ── reading a post ────────────────────────────────────────────────────────────
def test_emoji_keys():
    assert ds.emoji_key("👁\ufe0f") == "👁"
    assert ds.emoji_key(types.SimpleNamespace(id=5, name="Notebook")) == "notebook"
    assert ds._config_key(":Notebook:") == "notebook"
    assert ds._config_key("👁\ufe0f") == "👁"
    assert ds.TAG_BY_EMOJI == {"📓": "feedback", "🤖": "ai", "🇸🇲": "socials", "👁": "visibility"}


def test_reacted_by():
    reaction = FakeReaction("📓", 1, ME)
    assert run(ds.reacted_by(reaction, ME)) is True
    assert run(ds.reacted_by(reaction, 999)) is False


def test_plain_text_for_youtube():
    text = "**Bold** and __underlined__ <:custom:123> <https://example.test/x>\n- one\n* two\n\n\n\nend"
    assert ds.plain(text) == "Bold and underlined  https://example.test/x\n• one\n• two\n\nend"
    assert ds.plain(None) == ""


@pytest.mark.parametrize("text, labels, expected", [
    ("Socials: https://x.test", ds.LABELS["socials"], "https://x.test"),
    ("social media : here", ds.LABELS["socials"], "here"),
    ("AI declaration： none", ds.LABELS["ai"], "none"),
    ("AI-generated art was used", ds.LABELS["ai"], "AI-generated art was used"),      # no colon: kept
    (None, ds.LABELS["ai"], ""),
])
def test_strip_label(text, labels, expected):
    assert ds.strip_label(text, labels) == expected


@pytest.mark.critical
@pytest.mark.parametrize("text, public", [
    ("Yes", True), ("yes please!", True), ("", True), ("Visibility: yes", True),
    ("No", False), ("Not yet", False), ("unlisted please", False), ("Visibility: NO.", False), ("nah", False),
])
def test_parse_public(text, public):
    assert ds.parse_public(text) is public


def test_app_ids_author_first_without_repeats():
    embed = types.SimpleNamespace(url="https://store.steampowered.com/app/30/x", title=None, description="see app/31")
    messages = [
        FakeDiscordMessage("mine: https://store.steampowered.com/app/10/Game", author=ME),
        FakeDiscordMessage("https://STORE.steampowered.com/app/20/ and https://store.steampowered.com/app/10/",
                           author=AUTHOR, embeds=[embed]),
    ]
    assert ds.find_app_ids(messages, AUTHOR) == [20, 10, 30]


# ── Steam ─────────────────────────────────────────────────────────────────────
class FakeSteamSession:
    def __init__(self, response=None, error=None):
        self.response, self.error, self.requests = response, error, []

    def get(self, url, **kwargs):
        self.requests.append((url, kwargs.get("params")))
        session = self

        class _Context:
            async def __aenter__(self):
                if session.error:
                    raise session.error
                return session.response

            async def __aexit__(self, *exc):
                return False

        return _Context()


def test_steam_details():
    session = FakeSteamSession(FakeResponse(payload={"10": {"success": True, "data": {"name": "Game"}}}))
    assert run(ds.Steam(session).details(10)) == {"name": "Game"}
    assert session.requests == [(ds.STEAM_API, {"appids": 10, "l": "english"})]


@pytest.mark.parametrize("session", [
    FakeSteamSession(FakeResponse(payload={"10": {"success": False}})),
    FakeSteamSession(FakeResponse(payload=None)),
    FakeSteamSession(error=aiohttp.ClientError("offline")),
])
def test_steam_details_unavailable(session):
    assert run(ds.Steam(session).details(10)) is None


def test_steam_fetch():
    assert run(ds.Steam(FakeSteamSession(FakeResponse(200, body=b"img"))).fetch("https://x.test/a.jpg")) == b"img"
    assert run(ds.Steam(FakeSteamSession(FakeResponse(404, body=b"no"))).fetch("https://x.test/a.jpg")) is None
    assert run(ds.Steam(FakeSteamSession(error=aiohttp.ClientError("offline"))).fetch("https://x.test/a.jpg")) is None


def test_resolve_game_plain_link():
    steam = FakeSteam({10: {"type": "game", "name": "Game", "header_image": "https://cdn.test/h.jpg?t=1"}})
    assert run(ds.resolve_game(steam, 10)) == {"appid": 10, "name": "Game", "header": "https://cdn.test/h.jpg",
                                               "note": "", "api_ok": True}


@pytest.mark.critical
def test_resolve_game_follows_a_demo_to_the_full_game():
    steam = FakeSteam({11: {"type": "demo", "name": "Game Demo", "fullgame": {"appid": "10"}},
                       10: {"type": "game", "name": "Game", "header_image": "https://cdn.test/h.jpg"}})
    info = run(ds.resolve_game(steam, 11))
    assert info["appid"] == 10 and info["name"] == "Game"
    assert info["note"] == "link was a demo (11), using the full game (10)"


def test_resolve_game_keeps_the_demo_when_the_full_game_is_hidden():
    steam = FakeSteam({11: {"type": "demo", "name": "Game Demo", "fullgame": {"appid": "10"}}})
    info = run(ds.resolve_game(steam, 11))
    assert info["appid"] == 11 and "keeping the demo" in info["note"]


def test_resolve_game_without_api_data_guesses_the_image_address():
    info = run(ds.resolve_game(FakeSteam(), 10))
    assert info == {"appid": 10, "name": None, "header": ds.CDN_HEADER.format(appid=10), "note": "", "api_ok": False}


def test_image_extension():
    assert ds.image_extension(b"\x89PNG\r\n") == ".png"
    assert ds.image_extension(b"RIFF1234WEBPVP8 ") == ".webp"
    assert ds.image_extension(b"\xff\xd8\xff") == ".jpg"


# ── CSV rows and thumbnails ───────────────────────────────────────────────────
def test_find_row(workspace):
    workspace.write_csv("1,Slag Run,Dev Co,13-10-26,10,0:10,1:10,True,False",
                        "2,Twin Game,Studio A,13-10-26,10,0:10,1:10,True,False",
                        "3,Twin Game,Studio B,13-10-26,10,0:10,1:10,True,False",
                        "None,Mishap,Dev,13-10-26,10,0:10,1:10,False,False")
    assert ds.find_row("slag run!", "DEV CO")["Index"] == "1"
    assert ds.find_row("Slag Run", "Wrong Studio")["Index"] == "1"      # the game name alone is unique
    assert ds.find_row("Twin Game", "Studio B")["Index"] == "3"
    assert ds.find_row("Twin Game", "Wrong Studio") is None             # two rows: not guessed
    assert ds.find_row("Mishap", "Dev") is None                         # rows without a number are ignored


def test_find_row_without_a_csv(workspace):
    assert ds.find_row("Slag Run", "Dev Co") is None


def test_pick_thumbnail_stem(workspace):
    assert ds.pick_thumbnail_stem(None, "Slag Run", "Slag Run - Dev Co", None) == "Slag Run - Dev Co"
    assert ds.pick_thumbnail_stem("5", "Slag Run", "key", None) == "5"
    (workspace.thumbs / "5.jpg").write_bytes(b"")
    assert ds.pick_thumbnail_stem("5", "Slag Run 2", "key", None) == "5_Slag Run"
    (workspace.raw / "5_Old Name.png").write_bytes(b"")
    assert ds.pick_thumbnail_stem("5", "Slag Run", "key", "5_Old Name.png") == "5_Old Name"


def test_download_header_replaces_an_older_download(workspace):
    (workspace.raw / "5.jpg").write_bytes(b"old")
    steam = FakeSteam(image=b"\x89PNG new image")
    assert run(ds.download_header(steam, "https://cdn.test/h.jpg", "5")) == "5.png"
    assert [p.name for p in workspace.raw.iterdir()] == ["5.png"]
    assert (workspace.raw / "5.png").read_bytes() == b"\x89PNG new image"


def test_download_header_without_data(workspace):
    assert run(ds.download_header(FakeSteam(image=None), "https://cdn.test/h.jpg", "5")) is None
    assert list(workspace.raw.iterdir()) == []


def test_author_role_status():
    guild = FakeGuild(members={AUTHOR: [ds.REQUIRED_ROLE, "other"], 501: ["other"]})
    assert run(ds.author_role_status(guild, None)) is None
    assert run(ds.author_role_status(guild, AUTHOR)) is True
    assert run(ds.author_role_status(guild, 501)) is False
    assert run(ds.author_role_status(guild, 999)) is None           # not on the server any more


# ── one post -> one record ────────────────────────────────────────────────────
def full_thread():
    return FakeThread("SLAG RUN - Dev Co", [
        FakeDiscordMessage("Our game: https://store.steampowered.com/app/11/Slag_Run_Demo/", author=AUTHOR),
        FakeDiscordMessage("AI: **none** used", author=AUTHOR, reactions=[FakeReaction("🤖", ME)]),
        FakeDiscordMessage("Socials: <https://x.test/dev>", author=AUTHOR, reactions=[FakeReaction("🇸🇲", ME)]),
        FakeDiscordMessage("Feedback: great start", reactions=[FakeReaction("📓", ME)]),
        FakeDiscordMessage("feedback:  Great   start", reactions=[FakeReaction("📓", ME)]),       # a repeat
        FakeDiscordMessage("the jump feels floaty", reactions=[FakeReaction("📓\ufe0f", ME)]),
        FakeDiscordMessage("not mine to mark", reactions=[FakeReaction("📓", 999)]),             # someone else's reaction
        FakeDiscordMessage("Not yet please", author=AUTHOR, reactions=[FakeReaction("👁\ufe0f", ME), FakeReaction("👍", ME)]),
    ])


@pytest.mark.integration
@pytest.mark.critical
def test_gather_thread_builds_the_full_record(workspace):
    steam = FakeSteam({11: {"type": "demo", "name": "Slag Run Demo", "fullgame": {"appid": "10"}},
                       10: {"type": "game", "name": "Slag Run", "header_image": "https://cdn.test/10/header.jpg?t=5"}})
    guild = FakeGuild(members={AUTHOR: [ds.REQUIRED_ROLE]})
    record = run(ds.gather_thread(full_thread(), guild, steam, "Slag Run", "Dev Co", "Slag Run - Dev Co", index="5"))

    assert record["steam_url"] == "https://store.steampowered.com/app/10/"
    assert record["steam_appid"] == 10 and record["steam_name"] == "Slag Run" and record["linked_appids"] == [11]
    assert record["ai_declaration"] == "none used"
    assert record["socials"] == "https://x.test/dev"
    assert record["feedback"] == "great start\n\nthe jump feels floaty"
    assert record["public"] is False and record["visibility_answer"] == "Not yet please"
    assert record["author_has_role"] is True
    assert record["thumbnail"] == "5.png" and steam.fetched == ["https://cdn.test/10/header.jpg"]
    assert record["_notes"] == ["link was a demo (11), using the full game (10)"]
    assert record["_counts"] == {"feedback": 3, "ai": 1, "socials": 1, "visibility": 1}
    assert record["thread_title"] == "SLAG RUN - Dev Co" and record["index"] == "5"

    lines = "\n".join(ds.describe(record))
    assert "visibility: UNLISTED (answer: 'Not yet please')" in lines
    assert "WARN" not in lines


@pytest.mark.integration
def test_gather_thread_with_an_unmarked_post(workspace):
    thread = FakeThread("Bare Post", [FakeDiscordMessage("hello", author=AUTHOR)])
    record = run(ds.gather_thread(thread, FakeGuild(members={AUTHOR: []}), FakeSteam(), "Bare", "Dev", "Bare - Dev"))
    assert record["steam_url"] == "" and record["steam_appid"] is None and record["thumbnail"] is None
    assert record["public"] is True                     # no eye reaction: public by default
    assert record["feedback"] == record["socials"] == record["ai_declaration"] == ""
    lines = "\n".join(ds.describe(record))
    assert "NO STEAM LINK FOUND" in lines and "none downloaded" in lines
    assert lines.count("WARN no message of yours marked") == 3
    assert "WARN the author doesn't have the" in lines
    assert "(no eye reaction, default)" in lines


# ── data file ─────────────────────────────────────────────────────────────────
def test_data_file_round_trip(workspace):
    assert ds.load_data() == {}
    ds.save_data({"Pokémon - Dev": {"index": "1"}})
    assert "Pokémon" in workspace.data.read_text(encoding="utf-8")
    assert ds.load_data() == {"Pokémon - Dev": {"index": "1"}}
    assert [p.name for p in workspace.videos.iterdir()] == ["discord_data.json"]      # no temp file left


def test_key_for_matches_the_video_file_name():
    assert ds.key_for("Slag Run 2!", "Dev & Co") == "Slag Run - Dev Co"
    with pytest.raises(ValueError):
        ds.key_for("123", "Dev")


def test_load_threads_joins_active_and_archived_posts():
    active = FakeThread("active", thread_id=1)
    elsewhere = FakeThread("other channel", thread_id=2, parent_id=5)
    archived = FakeThread("archived", thread_id=3)
    forum = FakeForum("first-submissions", archived=[archived, active])
    threads = run(ds.load_threads(FakeGuild(active=[active, elsewhere]), forum))
    assert sorted(t.name for t in threads) == ["active", "archived"]


# ── jobs and command line ─────────────────────────────────────────────────────
def test_build_jobs(workspace):
    workspace.write_csv("1,Slag Run,Dev Co,13-10-26,10,0:10,1:10,True,False",
                        "2,New Game,Studio,13-10-26,10,0:10,1:10,True,False",
                        "3,1234,Studio,13-10-26,10,0:10,1:10,True,False",
                        "None,Mishap,Dev,13-10-26,10,0:10,1:10,False,False")
    ds.save_data({"Slag Run - Dev Co": {}})
    args = types.SimpleNamespace(csv=True, all=False, game=None, studio=None)
    assert ds.build_jobs(args) == [("New Game", "Studio")]
    args.all = True
    # with --all, the row with the unusable name is listed too; the bot skips it later
    assert ds.build_jobs(args) == [("Slag Run", "Dev Co"), ("New Game", "Studio"), ("1234", "Studio")]
    assert ds.build_jobs(types.SimpleNamespace(csv=False, game="A", studio="B")) == [("A", "B")]


class FakeScraperClient:
    started = []

    def __init__(self, jobs, args):
        self.jobs, self.exit_code = jobs, 7

    def run(self, token, log_handler=None):
        FakeScraperClient.started.append((self.jobs, token))


@pytest.fixture
def client(monkeypatch):
    FakeScraperClient.started = []
    monkeypatch.setattr(ds, "Scraper", FakeScraperClient)
    return FakeScraperClient


def test_main_needs_a_game_and_a_studio(argv, client):
    argv("Only Game")
    with pytest.raises(SystemExit):
        ds.main()


def test_main_without_a_token(argv, client, capsys):
    argv("Game", "Studio")
    assert ds.main() == 1
    assert "DISCORD_TOKEN not found" in capsys.readouterr().out
    assert client.started == []


def test_main_starts_the_client(argv, client, monkeypatch):
    monkeypatch.setenv("DISCORD_TOKEN", "made-up-token")
    argv("game=Slag Run", "studio=Dev Co")                  # this spelling is forgiven
    assert ds.main() == 7
    assert client.started == [([("Slag Run", "Dev Co")], "made-up-token")]


def test_main_with_nothing_to_do(argv, client, workspace, monkeypatch, capsys):
    monkeypatch.setenv("DISCORD_TOKEN", "made-up-token")
    workspace.write_csv("1,Slag Run,Dev Co,13-10-26,10,0:10,1:10,True,False")
    ds.save_data({"Slag Run - Dev Co": {}})
    argv("--csv")
    assert ds.main() == 0
    assert "Nothing to do" in capsys.readouterr().out
    assert client.started == []


@pytest.mark.parametrize("guild_id, user_id, message", [
    ("abc", 222, "must be plain numbers"),
    (111, "x1", "must be plain numbers"),
    (0, 222, "Set GUILD_ID and DISCORD_USER_ID in"),
    (None, 222, "Set GUILD_ID and DISCORD_USER_ID in"),
    (111, None, "Set GUILD_ID and DISCORD_USER_ID in"),
])
def test_main_checks_the_two_ids(argv, client, monkeypatch, capsys, guild_id, user_id, message):
    monkeypatch.setenv("DISCORD_TOKEN", "made-up-token")
    monkeypatch.setattr(ds, "GUILD_ID", guild_id)
    monkeypatch.setattr(ds, "MY_USER_ID", user_id)
    argv("Game", "Studio")
    assert ds.main() == 1
    assert message in capsys.readouterr().out
    assert client.started == []


@pytest.mark.parametrize("raw, expected", [("123", 123), (" 123 ", 123), ("", None), (None, None), ("12a", "12a")])
def test_ids_are_read_from_the_environment_without_failing(monkeypatch, raw, expected):
    """A missing or wrong value must not stop the file from being imported; main() reports it."""
    if raw is None:
        monkeypatch.delenv("SOME_ID", raising=False)
    else:
        monkeypatch.setenv("SOME_ID", raw)
    assert ds._id_from_env("SOME_ID") == expected


# ── the bot itself ────────────────────────────────────────────────────────────
def make_scraper(monkeypatch, guild, jobs=(), list_only=False):
    scraper = ds.Scraper(list(jobs), types.SimpleNamespace(list=list_only))
    monkeypatch.setattr(scraper, "get_guild", lambda guild_id: guild)
    return scraper


async def no_wait(seconds):
    return None


integration = pytest.mark.integration


@integration
def test_scraper_lists_the_posts(monkeypatch, capsys):
    forum = FakeForum("🎮-First-Submissions", archived=[FakeThread("Zeta", thread_id=2)])
    guild = FakeGuild(channels=[types.SimpleNamespace(name="first-submissions-text"), forum],
                      active=[FakeThread("alpha", thread_id=1)])
    scraper = make_scraper(monkeypatch, guild, list_only=True)
    run(scraper.work())
    output = capsys.readouterr().out
    assert "2 post(s) in #🎮-First-Submissions." in output
    assert output.index("  alpha") < output.index("  Zeta")
    assert scraper.exit_code == 0


@integration
@pytest.mark.critical
def test_scraper_fetches_a_game_and_saves_it_under_the_csv_spelling(workspace, monkeypatch, capsys):
    workspace.write_csv("5,Slag Run,Dev Co,13-10-26,10,0:10,1:10,True,False")
    ds.save_data({"slag run - dev co": {"index": "5", "thumbnail": None}})         # earlier, different spelling
    forum = FakeForum("first-submissions")
    guild = FakeGuild(channels=[forum], active=[full_thread()], members={AUTHOR: [ds.REQUIRED_ROLE]})
    steam = FakeSteam({11: {"type": "game", "name": "Slag Run", "header_image": "https://cdn.test/h.jpg"}})
    monkeypatch.setattr(ds, "Steam", lambda session: steam)
    scraper = make_scraper(monkeypatch, guild, jobs=[("slag run", "dev co"), ("123", "Nobody"), ("Unknown Game", "Nobody")])

    run(scraper.work())

    data = json.loads(workspace.data.read_text(encoding="utf-8"))
    assert list(data) == ["Slag Run - Dev Co"]                   # the old spelling was replaced
    assert data["Slag Run - Dev Co"]["index"] == "5" and data["Slag Run - Dev Co"]["steam_appid"] == 11
    assert (workspace.raw / "5.png").exists()
    output = capsys.readouterr().out
    assert "FETCH (1/3) slag run - dev co   (CSV Index 5)" in output
    assert "SKIP  (2/3) 123 - Nobody" in output
    assert "is not in the CSV" in output and "SKIP no matching post found" in output
    assert scraper.exit_code == 1                                # one job found no post


@integration
def test_scraper_without_the_forum_channel(monkeypatch, capsys):
    scraper = make_scraper(monkeypatch, FakeGuild(channels=[types.SimpleNamespace(name="general")]))
    run(scraper.work())
    assert scraper.exit_code == 1
    assert "No forum channel containing 'first-submissions'" in capsys.readouterr().out


@integration
@pytest.mark.parametrize("guilds, hint", [
    ([], "This bot is not in ANY server."),
    ([types.SimpleNamespace(name="Other Server", id=999)], "Other Server   ID 999"),
])
def test_scraper_explains_a_missing_server(monkeypatch, capsys, guilds, hint):
    monkeypatch.setattr(ds.asyncio, "sleep", no_wait)
    monkeypatch.setattr(ds.Scraper, "guilds", property(lambda self: guilds))
    scraper = make_scraper(monkeypatch, None)
    run(scraper.work())
    assert scraper.exit_code == 1
    output = capsys.readouterr().out
    assert "No server with ID 111 is visible to this bot." in output and hint in output


@integration
def test_on_ready_runs_once_and_closes(monkeypatch):
    scraper = ds.Scraper([], types.SimpleNamespace(list=True))
    calls = []

    async def fake_work():
        calls.append("work")
        raise RuntimeError("boom")

    async def fake_close():
        calls.append("close")

    monkeypatch.setattr(scraper, "work", fake_work)
    monkeypatch.setattr(scraper, "close", fake_close)
    monkeypatch.setattr(ds.traceback, "print_exc", lambda: calls.append("traceback"))
    run(scraper.on_ready())
    run(scraper.on_ready())                                  # Discord can send "ready" more than once
    assert calls == ["work", "traceback", "close"]
    assert scraper.exit_code == 1
