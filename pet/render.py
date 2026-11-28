import io
import json
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from fontTools.ttLib import TTFont
from .core import ROOT, SCENES


def font_path(value):
    path = Path(value)
    if not path.is_absolute():
        path = ROOT / path
    if not path.exists():
        raise ValueError('请在 config.json 配置可用的中文字体路径')
    return str(path)


@lru_cache(maxsize=8)
def glyphs(path):
    with TTFont(path, fontNumber=0) as face:
        return frozenset(face.getBestCmap())


@lru_cache(maxsize=32)
def load_font(path, size):
    return ImageFont.truetype(path, size)


def font(cfg, size, text='', key='font'):
    path = font_path(cfg[key])
    required = {ord(c) for c in text if not c.isspace()}
    if not required.issubset(glyphs(path)):
        fallback = cfg.get('fallback_font')
        if not fallback:
            raise ValueError('字体缺少正文字符，请配置 fallback_font')
        path = font_path(fallback)
        if not required.issubset(glyphs(path)):
            raise ValueError('正文含字体不支持的字符，请更换字符或字体')
    return load_font(path, size)


def wrap(text, face, width=152):
    lines = []
    for paragraph in text.split('\n'):
        line = ''
        for char in paragraph:
            if face.getlength(line + char) > width:
                lines.append(line)
                line = ''
            line += char
        lines.append(line)
    return lines


def render(scene, text, signature, cfg):
    if scene not in SCENES:
        raise ValueError('未知场景')
    if not text.strip() or any(ord(c) < 32 and c != '\n' for c in text):
        raise ValueError('正文为空或包含控制字符')
    if len(text.replace('\n', '')) > 24:
        raise ValueError('正文最多24字（含标点）；请精简后发送')
    if len(signature) > 8 or any(ord(c) < 32 for c in signature):
        raise ValueError('署名最多8字，且不得包含换行')
    face = font(cfg, 18, text)
    lines = wrap(text, face)
    if len(lines) > 3:
        raise ValueError('正文超过三行，请精简或调整换行')
    path = ROOT / cfg['assets'] / (scene + '.png')
    with Image.open(path) as source:
        if source.width * 19 != source.height * 37:
            raise ValueError('素材比例须为37:19')
        image = source.convert('RGB').resize((296, 152), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(image)
    draw.rectangle((132, 0, 295, 151), fill='white')
    if cfg.get('japanese_enabled', False):
        labels = json.loads((ROOT / 'japanese.json').read_text(encoding='utf-8'))
        label = labels[scene]
        japanese_face = font(cfg, 14, label, key='japanese_font')
        if japanese_face.getlength(label) > 152:
            raise ValueError('日语短句过长')
        draw.text((136, 14), label, font=japanese_face, fill='black', anchor='lt')
        top = 46 + (3 - len(lines)) * 8
    else:
        top = 26 + (3 - len(lines)) * 12
    for i, line in enumerate(lines):
        draw.text((136, top + i * 26), line, font=face, fill='black', anchor='lt')
    if signature:
        draw.text((136, 126), signature, font=font(cfg, 12, signature), fill='black', anchor='lt')
    image = image.convert('L').point(lambda p: 255 if p >= 175 else 0, mode='1')
    buffer = io.BytesIO()
    image.save(buffer, format='PNG')
    return buffer.getvalue()
