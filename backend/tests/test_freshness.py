"""Unit tests for the trained network's wrapper, using images drawn in memory."""

import io

import numpy
from PIL import Image

import freshness


def photo(size=(640, 480), colour=(240, 210, 60), image_format="JPEG"):
    buffer = io.BytesIO()
    Image.new("RGB", size, colour).save(buffer, format=image_format)
    return buffer.getvalue()


class FakeNetwork:
    """Stands in for the ONNX network: records what it is shown, answers 0.25."""

    def run(self, outputs, inputs):
        self.pixels = inputs["pixels"]
        return [numpy.array([0.25], dtype=numpy.float32)]


def test_the_photo_is_resized_and_the_probability_becomes_a_percentage(monkeypatch):
    fake = FakeNetwork()
    monkeypatch.setattr(freshness, "_network", lambda: fake)

    assert freshness.rotten_percent(photo()) == 25.0
    assert fake.pixels.shape == (1, 3, 224, 224)       # one photo, three colours, 224 x 224
    assert fake.pixels.dtype == numpy.float32
    assert 200 < fake.pixels[0, 0].mean() < 255        # the red channel of a yellow photo, 0 to 255


def test_png_photos_with_transparency_work_too(monkeypatch):
    monkeypatch.setattr(freshness, "_network", lambda: FakeNetwork())
    buffer = io.BytesIO()
    Image.new("RGBA", (100, 300), (240, 210, 60, 128)).save(buffer, format="PNG")
    assert freshness.rotten_percent(buffer.getvalue()) == 25.0


def test_the_real_network_answers_with_a_percentage():
    # The trained file itself: it loads, runs, and stays between 0 and 100.
    percent = freshness.rotten_percent(photo())
    assert 0 <= percent <= 100
