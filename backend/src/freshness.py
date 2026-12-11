"""Our own trained model: how rotten does this fruit look?

freshness.onnx is a small neural network (MobileNetV3) that we trained
ourselves on about 29,000 labelled photos of fresh and rotten produce
(see training/). It answers in a few hundredths of a second, inside the
Lambda function, without calling any AWS service.

It gives one number: the probability that the produce is rotten. That number
is a second opinion next to the vision model's description, and the fuzzy
system weighs both.
"""

import io
from functools import lru_cache
from pathlib import Path

import numpy
from PIL import Image, ImageOps

MODEL_FILE = Path(__file__).with_name("freshness.onnx")
SIZE = 224   # the network looks at 224 x 224 pixels


@lru_cache(maxsize=1)
def _network():
    """Load the network once; later requests reuse it.

    onnxruntime is imported here, not at the top of the file, so that the
    other two commands never pay the time it takes to load.
    """
    import onnxruntime
    return onnxruntime.InferenceSession(str(MODEL_FILE), providers=["CPUExecutionProvider"])


def rotten_percent(image_bytes):
    """How sure the network is that the produce is rotten, from 0 to 100."""
    photo = ImageOps.exif_transpose(Image.open(io.BytesIO(image_bytes))).convert("RGB")
    photo = photo.resize((SIZE, SIZE))

    # The network expects the shape (photos, colours, height, width).
    pixels = numpy.asarray(photo, dtype=numpy.float32).transpose(2, 0, 1)[numpy.newaxis]
    (probability,) = _network().run(None, {"pixels": pixels})
    return round(float(probability[0]) * 100, 1)
