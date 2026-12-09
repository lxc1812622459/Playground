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

from apparatus import render
from svg_audit import apply, parse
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


def draw(job, evidence, target):
    plan = job['diagram']
    objects = [*plan['components'], *plan['connections']]
    objects.extend(p for item in plan['components'] for p in item.get('ports', []))
    for item in objects:
        if item['source'] not in evidence:
            raise ValueError(f'Missing evidence for {item["id"]}')
    root, mapping = render(plan)
    ET.ElementTree(root).write(target, encoding='utf-8', xml_declaration=True)
    return {'elements':mapping}


def revise(job, evidence, root, target):
    source = local(root, job['starting_svg'])
    if not job['changes']:
        raise ValueError('Specify the requested changes')
    for change in job['changes']:
        if change['source'] not in evidence:
            raise ValueError(f'Missing change evidence for {change["id"]}')
    expected = parse(source)
    apply(expected, job['changes'], job.get('allow_geometry', False))
    expected.write(str(target), encoding='UTF-8', xml_declaration=True)
    if etree.tostring(parse(target), method='c14n') != etree.tostring(expected, method='c14n'):
        raise ValueError('Edited file did not round-trip with only declared changes')
    return {'starting_svg':job['starting_svg'], 'original_sha256':digest(source), 'changes':job['changes']}


def exports(svg, settings):
    width_mm, dpi = settings['width_mm'], settings['dpi']
    if not math.isfinite(width_mm) or width_mm <= 0 or not 36 <= dpi <= 1200:
        raise ValueError('Invalid physical width or raster resolution')
    pdf, png = svg.with_suffix('.pdf'), svg.with_suffix('.png')
    with pymupdf.open(svg) as source, pymupdf.open('pdf', source.convert_to_pdf()) as vector:
        page = vector[0]
        width = width_mm * 72 / 25.4
        height = width * page.rect.height / page.rect.width
        if width * height * (dpi/72)**2 > 60_000_000:
            raise ValueError('Raster exceeds 60 megapixels; use the case renderer')
        with pymupdf.open() as final:
            dest = final.new_page(width=width, height=height)
            dest.show_pdf_page(dest.rect, vector, 0)
            final.save(pdf)
    with pymupdf.open(pdf) as final:
        page = final[0]
        for label in settings.get('required_labels', []):
            if normalize(label) not in normalize(page.get_text()):
                raise ValueError(f'Label missing from rendered PDF: {label}')
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        pix.save(png)
        fonts = []
        for f in page.get_fonts(full=True):
            fonts.append({'name':f[3], 'embedded':bool(final.extract_font(f[0])[3]) if f[0] else False})
        if settings.get('require_embedded_fonts') and (not fonts or not all(f['embedded'] for f in fonts)):
            raise ValueError('PDF renderer did not embed all fonts; export with the case-supplied Office or Inkscape renderer')
    with Image.open(png) as image:
        dimensions = list(image.size)
        if abs(dimensions[0]-width_mm*dpi/25.4)>1 or not image.convert('L').getextrema()[0] < 250:
            raise ValueError('Unexpected PNG dimensions or blank rendering')
    return {'renderer':'PyMuPDF '+pymupdf.VersionBind, 'width_mm':width_mm, 'height_mm':height*25.4/72, 'dpi':dpi, 'pixels':dimensions, 'fonts':fonts}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('job', type=Path)
    ap.add_argument('source_root', type=Path)
    ap.add_argument('output', type=Path)
    args = ap.parse_args()
    job = json.loads(args.job.read_text(encoding='utf-8'))
    evidence = {key:verify_reference(value,args.source_root) for key,value in job['evidence'].items()}
    stem = job.get('stem','diagram')
    if not re.fullmatch(r'[\w-]+', stem):
        raise ValueError('Use a plain artifact name')
    args.output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        svg = Path(tmp) / (stem+'.svg')
        if job['mode'] == 'edit':
            record = revise(job,evidence,args.source_root,svg)
        elif job['mode'] == 'create':
            record = draw(job,evidence,svg)
        else:
            raise ValueError('Expected create or edit')
        input_names = {ref['file'] for ref in evidence.values()}
        if job['mode'] == 'edit':
            input_names.add(job['starting_svg'])
        input_files = {local(args.source_root, name) for name in input_names} | {args.job.resolve()}
        output_files = {(args.output / (stem+suffix)).resolve() for suffix in ('.svg','.png','.pdf','.audit.json')}
        if input_files & output_files:
            raise ValueError('Use a different destination from the source artifacts')
        record['render'] = exports(svg,job['export'])
        files = [svg, svg.with_suffix('.pdf'), svg.with_suffix('.png')]
        record.update(case_id=job['case_id'], evidence=evidence, uncertainties=job.get('uncertainties',[]), files={p.name:digest(p) for p in files})
        audit = svg.with_suffix('.audit.json')
        audit.write_text(json.dumps(record,indent=2,ensure_ascii=False),encoding='utf-8')
        for path in [*files,audit]:
            shutil.copyfile(path,args.output/path.name)


if __name__ == '__main__':
    main()
