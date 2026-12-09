"""Unit tests for the dark-area measurement, using images drawn in memory."""

import io

import pytest
from PIL import Image, ImageDraw

import pixels

YELLOW = (240, 210, 60)     # banana skin
BROWN = (110, 60, 20)       # bruise
BLACK = (20, 15, 10)        # rot
SKIN = (224, 172, 105)      # the hand holding the fruit
WHITE = (250, 250, 250)
GREY = (120, 125, 130)      # a table


def jpeg(image):
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=95)
    return buffer.getvalue()


def fruit_photo(fruit_colour, background=WHITE, size=400):
    """A round 'fruit' in the middle of a plain background."""
    image = Image.new("RGB", (size, size), background)
    ImageDraw.Draw(image).ellipse((80, 80, size - 80, size - 80), fill=fruit_colour)
    return image


def measure(image, box=None):
    return pixels.dark_area_percent(jpeg(image), box)


@pytest.mark.parametrize("colour", [YELLOW, SKIN])   # a hand is not a bruise
def test_a_healthy_colour_measures_zero(colour):
    assert measure(fruit_photo(colour)) == pytest.approx(0, abs=3)


@pytest.mark.parametrize("colour", [BROWN, BLACK])
def test_a_dark_fruit_measures_almost_everything(colour):
    # Not exactly 100: shrinking the photo blends the fruit's outline with
    # the white background, and those blended pixels are not "dark".
    assert measure(fruit_photo(colour)) > 88


def test_the_background_does_not_count_even_when_it_is_dark():
    assert measure(fruit_photo(YELLOW, background=BLACK)) == pytest.approx(0, abs=3)
    assert measure(fruit_photo(YELLOW, background=GREY)) == pytest.approx(0, abs=3)


def test_two_background_colours_are_both_removed():
    # A white photo that was rotated: black triangles in the corners.
    image = fruit_photo(YELLOW)
    draw = ImageDraw.Draw(image)
    draw.polygon([(0, 0), (160, 0), (0, 160)], fill=(0, 0, 0))
    draw.polygon([(400, 400), (240, 400), (400, 240)], fill=(0, 0, 0))
    assert measure(image) == pytest.approx(0, abs=3)


def test_half_dark_fruit_measures_about_half():
    image = fruit_photo(YELLOW)
    draw = ImageDraw.Draw(image)
    draw.pieslice((80, 80, 320, 320), 90, 270, fill=BROWN)   # left half of the fruit
    assert measure(image) == pytest.approx(50, abs=5)


def test_small_spots_measure_a_small_percentage():
    image = fruit_photo(YELLOW)
    draw = ImageDraw.Draw(image)
    for x, y in ((150, 150), (220, 170), (180, 230)):
        draw.ellipse((x, y, x + 18, y + 18), fill=BROWN)
    assert 0 < measure(image) < 8


def test_with_a_busy_background_the_box_tells_where_the_fruit_is():
    # No colour dominates the edge: stripes of many colours.
    image = Image.new("RGB", (400, 400))
    draw = ImageDraw.Draw(image)
    stripes = [(200, 30, 30), (30, 160, 60), (40, 60, 200), (230, 230, 40),
               (150, 40, 180), (30, 30, 30), (240, 240, 240), (240, 130, 20)]
    for index, colour in enumerate(stripes):
        draw.rectangle((index * 50, 0, index * 50 + 50, 400), fill=colour)
    draw.rectangle((120, 120, 280, 280), fill=BROWN)          # the "fruit"
    box = {"Left": 0.3, "Top": 0.3, "Width": 0.4, "Height": 0.4}
    assert measure(image, box) == pytest.approx(100, abs=3)


def test_returns_none_when_there_is_nothing_to_measure():
    assert measure(Image.new("RGB", (300, 300), WHITE)) is None
