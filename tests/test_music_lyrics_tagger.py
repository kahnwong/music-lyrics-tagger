from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from click.testing import CliRunner


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    # The CLI reads config and constructs both clients at import time.
    home = tmp_path_factory.mktemp("home")
    config = home / ".config" / "music-lyrics-tagger" / "config.yaml"
    config.parent.mkdir(parents=True)
    config.write_text("LYRICS_PROVIDER: genius\nGENIUS_TOKEN: test-token\n")
    with (
        patch.dict("os.environ", HOME=str(home)),
        patch("azapi.AZlyrics"),
        patch("lyricsgenius.Genius"),
    ):
        from music_lyrics_tagger import cli

    return cli


def test_version(app):
    result = CliRunner().invoke(app.cli, ["--version"])
    assert result.exit_code == 0
    assert result.output.startswith("cli, version ")


def test_file_discovery(app, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "album").mkdir()
    for name in ["album/b.flac", "a.m4a", "album/Instrumental.flac", "notes.txt"]:
        (tmp_path / name).touch()

    assert app.utils.get_current_dir_files() == [
        str(tmp_path / "a.m4a"),
        str(tmp_path / "album/b.flac"),
    ]


@pytest.mark.parametrize("found", [True, False])
def test_genius_lyrics(app, found):
    client = Mock()
    client.search_song.return_value = (
        SimpleNamespace(title="Test", lyrics="2 ContributorsTest LyricsOne\nTwo42Embed")
        if found
        else None
    )
    result = app.lyrics.get_lyrics(
        {"artist": "Artist", "title": "Test(Live)"}, provider="genius", genius=client
    )
    client.search_song.assert_called_once_with("Test", "Artist")
    assert result == ("One\r\nTwo" if found else "")


def test_azlyrics(app):
    client = Mock(lyrics="One\nTwo")
    result = app.lyrics.get_lyrics(
        {"artist": "Artist", "title": "Test(Live)"},
        provider="azlyrics",
        azlyrics=client,
    )
    client.getLyrics.assert_called_once_with()
    assert (client.artist, client.title, result) == ("Artist", "Test", "One\r\nTwo")


@pytest.mark.parametrize(
    "file,artist_key,title_key,lyrics_key,obsolete",
    [
        ("test.flac", "albumartist", "title", "unsynced lyrics", ["©lyr"]),
        (
            "test.m4a",
            "aART",
            "©nam",
            "©lyr",
            [
                "----:com.apple.iTunes:unsynced lyrics",
                "----:com.apple.iTunes:UNSYNCED LYRICS",
            ],
        ),
    ],
)
def test_tag_round_trip(app, file, artist_key, title_key, lyrics_key, obsolete):
    class Audio(dict):
        save = Mock()

        @property
        def tags(self):
            return self

    tags = {artist_key: ["Artist"], title_key: ["Title"]}
    audio = Audio(tags)
    audio.update({key: ["Old lyrics"] for key in obsolete})
    with patch.object(app.tag.mutagen, "File", return_value=audio):
        assert app.tag.get_metadata(file) == {"artist": "Artist", "title": "Title"}
        app.tag.write_lyrics(file, "New lyrics")

    assert audio == {**tags, lyrics_key: ["New lyrics"]}
    audio.save.assert_called_once_with()


def test_unsupported_metadata_format(app):
    with pytest.raises(ValueError, match="Unsupported audio format: mp3"):
        app.tag.get_metadata("test.mp3")
