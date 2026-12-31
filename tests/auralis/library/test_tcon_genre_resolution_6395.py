"""ID3v1 numeric genre references resolve to genre names (#6395)."""

import pytest
from mutagen.id3 import ID3, TCON

from auralis.library.scanner.metadata_extractor import MetadataExtractor


@pytest.mark.parametrize("raw", ["(17)", "(17)Rock", "17"])
def test_numeric_tcon_reference_resolves_to_rock(raw):
    tags = ID3()
    tags.add(TCON(encoding=3, text=[raw]))

    metadata = MetadataExtractor().extract_metadata(tags)

    assert metadata["genre"] == "Rock"


def test_multi_valued_numeric_tcon_resolves_each_genre():
    tags = ID3()
    tags.add(TCON(encoding=3, text=["(17)Rock", "(9)Metal"]))

    metadata = MetadataExtractor().extract_metadata(tags)

    assert metadata["genre"] == ["Rock", "Metal"]
