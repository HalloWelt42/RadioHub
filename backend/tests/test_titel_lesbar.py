"""RAD-164: Titel mit angehängten Zusatzdaten (key="value") werden lesbar; gewöhnliche Titel bleiben, wie sie sind."""
import pytest

from app.services.titelbuch import titel_aus, titel_lesbar


@pytest.mark.parametrize("roh, erwartet", [
    # NBC News Radio, gemeldet vom Nutzer (29.11.2026): ohne Künstler, nur text=
    ("""StreamTitle='- text="24-7 News - Entertainment Update 11-27 14:07" song_spot="T" spotInstanceId="-1" length="00:01:31" """
     """MediaBaseId="" TAID="0" TPID="0" cartcutId="50726-001" amgArtworkURL="" spEventID="3d6040c7-aee8-f111-838c-0242c86e7629" ';""",
     "24-7 News - Entertainment Update 11-27 14:07"),
    ("""StreamTitle='Taylor Swift - text="Anti-Hero" song_spot="M" MediaBaseId="2367394" length="00:03:20"';""", "Taylor Swift - Anti-Hero"),
    ("""StreamTitle='Nur Text song_spot="F" length="00:00:30"';""", "Nur Text"),
    ("StreamTitle='The Communards - Don't Leave Me This Way';", "The Communards - Don't Leave Me This Way"),
    ("StreamTitle='Mark Forster - Übermorgen';", "Mark Forster - Übermorgen"),
    ("StreamTitle='';", ""),
])
def test_titel_aus_zusatzdaten(roh, erwartet):
    assert titel_aus(roh) == erwartet


def test_ohne_zusatzdaten_unveraendert():
    assert titel_lesbar('  Songs mit "Anführung" im Titel  ') == 'Songs mit "Anführung" im Titel'
