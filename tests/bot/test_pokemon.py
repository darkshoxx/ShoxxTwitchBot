"""pokemon.py: the Pokémon type list (PokéAPI) and the calls into the WhoDisPokemon library.

PokéAPI is an outside service and WhoDisPokemon is our own library: both are replaced here.
"""
import requests

from shoxx_twitch_bot.bot import pokemon
from support import run


class FakeApiResponse:
    def __init__(self, status_code, ids=()):
        self.status_code = status_code
        self._ids = ids

    def json(self):
        return {"pokemon": [{"pokemon": {"name": f"p{i}", "url": f"https://pokeapi.co/api/v2/pokemon/{i}/"}}
                            for i in self._ids]}


def test_type_list_keeps_only_real_dex_numbers(monkeypatch):
    asked = []

    def fake_get(url, timeout):
        asked.append((url, timeout))
        return FakeApiResponse(200, [4, 5, 1025, 1026, 10034])

    monkeypatch.setattr(requests, "get", fake_get)
    assert run(pokemon.get_pokemon_type_list(" Fire ")) == [4, 5, 1025]
    assert asked == [("https://pokeapi.co/api/v2/type/fire", 5)]


def test_type_list_is_empty_when_the_api_answers_with_an_error(monkeypatch):
    monkeypatch.setattr(requests, "get", lambda url, timeout: FakeApiResponse(404))
    assert run(pokemon.get_pokemon_type_list("fire")) == []


def test_type_list_is_empty_when_the_api_cannot_be_reached(monkeypatch):
    def unreachable(url, timeout):
        raise requests.ConnectionError("no internet")

    monkeypatch.setattr(requests, "get", unreachable)
    assert run(pokemon.get_pokemon_type_list("fire")) == []


def test_module_run_asks_for_fire(monkeypatch):
    monkeypatch.setattr(requests, "get", lambda url, timeout: FakeApiResponse(200, [4]))
    assert run(pokemon.run()) == [4]


def test_question_and_answer_videos_go_to_the_overlay_folder(isolated, monkeypatch):
    calls = []
    monkeypatch.setattr(pokemon, "prepare_question", lambda dex, out: calls.append(("question", dex, out)))
    monkeypatch.setattr(pokemon, "prepare_answer", lambda dex, out: calls.append(("answer", dex, out)))
    pokemon.generate_question_video(25)
    pokemon.generate_answer_video(25)
    assert calls == [("question", 25, str(isolated.tmp / "question.mp4")),
                     ("answer", 25, str(isolated.tmp / "answer.mp4"))]


def test_type_names():
    assert len(pokemon.poketypes) == len(set(pokemon.poketypes)) == 19
    assert "fire" in pokemon.poketypes
