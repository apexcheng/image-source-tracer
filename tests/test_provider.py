from image_source_tracer.providers.serpapi_lens import GoogleLensProvider


def test_lens_fixture_parser():
    rows = GoogleLensProvider._parse(
        {
            "visual_matches": [
                {
                    "position": 1,
                    "title": "Blue keycap",
                    "link": "https://example.com/keycap",
                    "source": "Example",
                    "image": "https://example.com/keycap.jpg",
                    "thumbnail": "https://example.com/thumb.jpg",
                }
            ]
        }
    )
    assert len(rows) == 1
    assert rows[0].source_page_url == "https://example.com/keycap"
    assert rows[0].provider == "google_lens"
