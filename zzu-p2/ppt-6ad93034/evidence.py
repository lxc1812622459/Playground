"""Build an evidence-linked drawing or revise an existing SVG, then render both exports."""
import argparse
import hashlib
import json
import math
import re
import shutil
import tempfile
import unicodedata
from pathlib import Path

try:
    import pymupdf
except ImportError:
    import fitz as pymupdf
from lxml import etree
from PIL import Image


from svg_audit import parse
from xml.etree import ElementTree as ET


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def normalize(value):
    return ' '.join(unicodedata.normalize('NFKC', value).split())


def local(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError(f'Invalid source file: {name}')
    return path


def verify_reference(ref, root):
    file = local(root, ref['file'])
    selector = ref['locator']
    extension = file.suffix.lower()
    if extension == '.pdf':
        with pymupdf.open(file) as doc:
            page = selector['page']
            if not isinstance(page, int) or not 1 <= page <= len(doc):
                raise ValueError(f'Invalid PDF page: {page}')
            if 'box_pt' in selector:
                region = pymupdf.Rect(selector['box_pt'])
                if region.is_empty or not doc[page-1].rect.contains(region) or not ref.get('observation', '').strip():
                    raise ValueError('Visual locator requires an in-page rectangle and a written observation')
                preview = doc[page-1].get_pixmap(clip=region, dpi=144, alpha=False)
                if min(preview.width, preview.height) < 8 or len(set(preview.samples)) == 1:
                    raise ValueError('Visual evidence crop is too small or blank')
                return {**ref, 'sha256':digest(file), 'crop_sha256':hashlib.sha256(preview.tobytes('png')).hexdigest(), 'check':'page region rendered; semantic interpretation supplied by reviewer'}
            content = doc[page-1].get_text()
    elif extension in {'.xlsx','.docx'}:
        from source_material import office_excerpt
        content=office_excerpt(file,selector)
    elif extension == '.svg':
        tree = parse(file)
        found = tree.xpath('//*[@id=$id]', id=selector['id'])
        if len(found) != 1:
            raise ValueError(f'Expected one SVG element for {selector}')
        content = ' '.join(found[0].itertext())
    elif extension in {'.txt', '.md', '.csv', '.tsv'}:
        lines = file.read_text(encoding='utf-8-sig').splitlines()
        start, end = selector['lines']
        if not 1 <= start <= end <= len(lines):
            raise ValueError(f'Invalid line range: {selector}')
        content = '\n'.join(lines[start-1:end])
    else:
        raise ValueError(f'Use a supported primary-source locator or document a manual check for {extension}')
    quote = normalize(ref['quote'])
    if not quote or quote not in normalize(content):
        raise ValueError(f'Source excerpt missing at {ref["file"]} {selector}')
    return {**ref, 'sha256': digest(file), 'check': 'locator and excerpt verified'}


