"""Our own image processing: how much of the fruit is dark or brown?

This is the one measurement we compute ourselves, pixel by pixel, instead of
asking an AI service. It uses Pillow, a library for opening images.

Method
------
1. Shrink the photo: we need proportions, not detail, and fewer pixels means
   a faster Lambda.
2. SEGMENT (separate fruit from background). The edge of a photo is almost
   always background, so the colours that dominate the edge are background
   colours; every pixel with one of those colours is ignored.
3. Convert RGB to HSV. In HSV, "dark" and "brown" are easy to describe:
     H = hue (which colour), S = saturation (how vivid), V = value (how bright)
4. Among the fruit pixels, count those that are very dark, or brown
   (orange hue + low brightness).

When the background is busy (a kitchen, a store) no colour dominates the
edge. Then we fall back to the bounding box from Rekognition, or to an
ellipse in the centre of the photo.
"""

import colorsys
import io
from collections import Counter

from PIL import Image, ImageOps

SIZE = 96   # the photo is shrunk to SIZE x SIZE pixels
EDGE = 3    # width, in pixels, of the edge used to learn the background

# Background detection.
BUCKET = 32             # colours are grouped in steps of 32 (8 levels per channel)
DOMINANT_SHARE = 0.15   # a colour covering 15 % of the edge is "background"
SIMILAR = 40            # how close to a background colour a pixel must be
MIN_FRUIT_SHARE = 0.03  # below 3 % of the photo there is nothing to measure

# Dark / brown detection, in HSV with each channel from 0 to 1.
VERY_DARK_V = 0.30      # black spots, rot
BROWN_MAX_H = 42 / 360  # hue from red to orange...
BROWN_MAX_V = 0.55      # ...that is also dark...
BROWN_MIN_S = 0.25      # ...and not grey


def is_dark(red, green, blue):
    """Is this pixel a dark spot or a brown bruise?"""
    h, s, v = colorsys.rgb_to_hsv(red / 255, green / 255, blue / 255)
    if v < VERY_DARK_V:
        return True
    return h <= BROWN_MAX_H and v < BROWN_MAX_V and s > BROWN_MIN_S


def background_colours(pixels):
    """The colours that dominate the edge of the photo.

    `pixels` is a list of rows; each row is a list of (r, g, b).
    """
    edge = [
        pixels[y][x]
        for y in range(SIZE) for x in range(SIZE)
        if x < EDGE or y < EDGE or x >= SIZE - EDGE or y >= SIZE - EDGE
    ]
    groups = Counter((r // BUCKET, g // BUCKET, b // BUCKET) for r, g, b in edge)
    colours = []
    for group, count in groups.items():
        if count >= DOMINANT_SHARE * len(edge):
            members = [p for p in edge if (p[0] // BUCKET, p[1] // BUCKET, p[2] // BUCKET) == group]
            colours.append(tuple(sum(channel) // len(members) for channel in zip(*members)))
    return colours


def is_background(pixel, colours):
    return any(
        max(abs(pixel[0] - c[0]), abs(pixel[1] - c[1]), abs(pixel[2] - c[2])) < SIMILAR
        for c in colours
    )


def _to_rows(image):
    """Shrink the image and return its pixels as rows of (r, g, b)."""
    data = image.resize((SIZE, SIZE)).tobytes()   # r,g,b,r,g,b,...
    return [
        [(data[i], data[i + 1], data[i + 2]) for i in range(y * SIZE * 3, (y + 1) * SIZE * 3, 3)]
        for y in range(SIZE)
    ]


def dark_area_percent(image_bytes, box=None):
    """Percentage (0-100) of the fruit that is dark or brown.

    `box` is Rekognition's bounding box (fractions of the image size).
    Returns None when the fruit cannot be separated from the background.
    """
    image = Image.open(io.BytesIO(image_bytes))
    image = ImageOps.exif_transpose(image).convert("RGB")  # respect phone rotation
    width, height = image.size

    colours = background_colours(_to_rows(image))

    in_ellipse = False
    if box:
        # Rekognition located the fruit: measure inside its box.
        left, top = box["Left"] * width, box["Top"] * height
        right, bottom = left + box["Width"] * width, top + box["Height"] * height
        image = image.crop((int(left), int(top), int(right), int(bottom)))
    elif not colours:
        # Busy background and no box: assume the object is in the centre.
        image = image.crop((int(width * 0.2), int(height * 0.2), int(width * 0.8), int(height * 0.8)))
        in_ellipse = True

    pixels = _to_rows(image)
    centre = (SIZE - 1) / 2
    dark = fruit = 0
    for y in range(SIZE):
        for x in range(SIZE):
            # The corners of a centre crop are background: keep the ellipse only.
            if in_ellipse and ((x - centre) / centre) ** 2 + ((y - centre) / centre) ** 2 > 1:
                continue
            pixel = pixels[y][x]
            if is_background(pixel, colours):
                continue
            fruit += 1
            if is_dark(*pixel):
                dark += 1

    if fruit < MIN_FRUIT_SHARE * SIZE * SIZE:
        return None
    return round(100 * dark / fruit, 1)
