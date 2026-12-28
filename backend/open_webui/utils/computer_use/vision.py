"""Server-side screen reading for windows that do not expose UI Automation data (canvases, games, remote desktops).

OCR runs on the Zea server with the rapidocr package already shipped in the image, so the desktop agent needs no
heavy install. Text found on screen becomes numbered elements the model can click by id.
"""

from __future__ import annotations

import base64
import io
import threading

_engine = None
_lock = threading.Lock()


def _get_engine():
    global _engine
    with _lock:
        if _engine is None:
            from rapidocr import RapidOCR

            _engine = RapidOCR()
        return _engine


def ocr_regions(image_b64: str, max_regions: int = 40) -> list[dict]:
    """Text on the screenshot as [{'text', 'x', 'y'}] with the centre of each line, in screenshot pixels."""
    import numpy as np
    from PIL import Image

    image = Image.open(io.BytesIO(base64.b64decode(image_b64))).convert('RGB')
    result = _get_engine()(np.array(image))
    boxes, texts = getattr(result, 'boxes', None), getattr(result, 'txts', None)
    if boxes is None or texts is None:
        return []
    regions = []
    for box, text in zip(boxes, texts):
        text = str(text).strip()
        if not text:
            continue
        centre = np.array(box).mean(axis=0)
        regions.append({'text': text[:60], 'x': int(centre[0]), 'y': int(centre[1])})
        if len(regions) >= max_regions:
            break
    return regions
