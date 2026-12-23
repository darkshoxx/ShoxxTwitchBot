"""main.render_emotes: chat text becomes HTML for the chat overlay.

Chat text comes from strangers and is shown as HTML in OBS, so everything that is not an
emote image must be escaped.
"""
import pytest

from shoxx_twitch_bot.bot import main

CDN = "https://static-cdn.jtvnw.net/emoticons/v2/"


def emote(start, end):
    return {"start_position": str(start), "end_position": str(end)}


@pytest.mark.critical
def test_text_without_emotes_is_escaped():
    assert main.render_emotes("<script>alert(1)</script>", {}) == "&lt;script&gt;alert(1)&lt;/script&gt;"
    assert main.render_emotes('a "quoted" & <b>', None) == "a &quot;quoted&quot; &amp; &lt;b&gt;"


def test_one_emote_becomes_an_image():
    html = main.render_emotes("hi Kappa there", {"25": [emote(3, 7)]})
    assert html == f'hi <img src="{CDN}25/default/dark/1.0" class="emote" alt="Kappa"> there'


def test_several_emotes_are_placed_in_text_order():
    # given out of order on purpose
    emotes = {"2": [emote(6, 8)], "1": [emote(0, 4)]}
    html = main.render_emotes("Kappa LUL end", emotes)
    assert html.index(f"{CDN}1/") < html.index(f"{CDN}2/")
    assert html.endswith(" end")
    assert html.count("<img") == 2


def test_same_emote_twice():
    html = main.render_emotes("LUL LUL", {"abc_123": [emote(0, 2), emote(4, 6)]})
    assert html.count(f"{CDN}abc_123/") == 2


@pytest.mark.critical
def test_text_around_an_emote_is_escaped():
    html = main.render_emotes("<b> Kappa <i>", {"25": [emote(4, 8)]})
    assert html.startswith("&lt;b&gt; <img")
    assert html.endswith("&lt;i&gt;")


@pytest.mark.critical
def test_emote_id_with_unsafe_characters_is_not_used():
    bad_id = '25" onerror="alert(1)'
    html = main.render_emotes("hi Kappa", {bad_id: [emote(3, 7)]})
    assert html == "hi Kappa"
    assert "<img" not in html and "onerror" not in html


@pytest.mark.critical
def test_emote_name_is_escaped_inside_the_image_tag():
    html = main.render_emotes('"><x>', {"25": [emote(0, 4)]})
    assert 'alt="&quot;&gt;&lt;x&gt;"' in html
    assert "<x>" not in html
