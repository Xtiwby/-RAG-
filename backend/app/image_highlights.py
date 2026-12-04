"""Local-only OCR coordinates, cached independently from source transcripts."""
import hashlib
import io
import json
import os
import tempfile
from threading import Lock
from PIL import Image
from . import ocr, store, object_storage, evidence_matching

_lock = Lock()


def lines_for(document):
    with object_storage.local_path(document) as path:
        png = ocr.normalize(path)
    key = hashlib.sha256(png).hexdigest()
    cache = store.DATA / 'image-ocr-coordinates'
    target = cache / (key + '.json')
    with _lock:
        if target.is_file():
            return json.loads(target.read_text(encoding='utf-8'))
        with Image.open(io.BytesIO(png)) as image:
            width, height = image.size
        handle, name = tempfile.mkstemp(suffix='.png', prefix='rag-highlight-')
        try:
            with os.fdopen(handle, 'wb') as stream:
                stream.write(png)
            result, _ = ocr.local_engine()(name)
        finally:
            os.unlink(name)
        lines = []
        for line in result or []:
            if len(line) < 3 or not line[1] or float(line[2]) < .7:
                continue
            points = line[0]
            left = max(0, min(float(p[0]) for p in points)) / width
            top = max(0, min(float(p[1]) for p in points)) / height
            right = min(width, max(float(p[0]) for p in points)) / width
            bottom = min(height, max(float(p[1]) for p in points)) / height
            if right > left and bottom > top:
                lines.append({'text': str(line[1]), 'left': left, 'top': top,
                              'width': right-left, 'height': bottom-top})
        value = {'width': width, 'height': height, 'lines': lines}
        cache.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=cache, delete=False) as stream:
                temporary = stream.name
                json.dump(value, stream, ensure_ascii=False)
            os.replace(temporary, target)
        finally:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)
        return value


def match_lines(lines, quotes):
    normalized = [evidence_matching.canonical(line['text'])[0] for line in lines]
    source = ''.join(normalized)
    spans = []
    for quote in quotes:
        target = evidence_matching.canonical(quote)[0]
        start = source.find(target)
        if target and start >= 0 and source.find(target, start+1) < 0:
            spans.append((start, start+len(target)))
        else:
            # A vision transcript may use different punctuation or line breaks.
            # Only substantial, unique OCR lines contained verbatim in the quote
            # qualify as partial matches; generic labels are not locations.
            offset = 0
            for text in normalized:
                if len(text) >= 6 and target.count(text) == 1 and source.count(text) == 1:
                    spans.append((offset, offset+len(text)))
                offset += len(text)
    boxes = []; offset = 0
    for line, text in zip(lines, normalized):
        if any(start < offset+len(text) and end > offset for start,end in spans):
            boxes.append({key: line[key] for key in ('left','top','width','height')})
        offset += len(text)
    return boxes
