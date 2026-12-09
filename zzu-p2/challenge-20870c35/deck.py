"""Populate a supplied PowerPoint template or make targeted native deck edits."""
import argparse
import hashlib
import json
from pathlib import Path

from pptx import Presentation


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace_run_text(shape, old, new):
    if not old or not hasattr(shape,'text_frame'):
        raise ValueError('Need an editable shape and nonempty starting text')
    hits = []
    for paragraph in shape.text_frame.paragraphs:
        runs = list(paragraph.runs)
        content = ''.join(run.text for run in runs)
        begin = content.find(old)
        if begin >= 0:
            if content.find(old,begin+1) >= 0:
                raise ValueError('Ambiguous edit')
            hits.append((runs,begin))
    if len(hits) != 1:
        raise ValueError('Expected exactly one occurrence in a single paragraph')
    runs, begin = hits[0]
    pos = 0
    for run in runs:
        value = run.text
        end = pos + len(value)
        if end > begin and pos < begin+len(old):
            prefix = value[:max(0,begin-pos)]
            suffix = value[max(0,begin+len(old)-pos):]
            run.text = prefix + (new if pos <= begin else '') + suffix
        pos = end


def populate(slide, fields, base):
    for field in fields:
        placeholder = slide.placeholders[field['idx']]
        if 'native_chart' in field:
            from native_chart import copy_chart
            copy_chart(slide,placeholder,field['native_chart'])
            continue
        if 'table' in field:
            rows = field['table']
            if not rows or not rows[0] or any(len(row)!=len(rows[0]) for row in rows):
                raise ValueError('Require a rectangular native table')
            table = slide.shapes.add_table(len(rows),len(rows[0]),placeholder.left,placeholder.top,placeholder.width,placeholder.height).table
            for r, row in enumerate(rows):
                for c, value in enumerate(row):
                    table.cell(r,c).text = str(value)
            for col,ratio in zip(table.columns,field.get('column_ratios',[])):
                col.width = round(placeholder.width*ratio)
            continue
        if 'image' in field:
            path = base / field['image']
            if hasattr(placeholder, 'insert_picture'):
                picture = placeholder.insert_picture(str(path))
                if field.get('contain', True):
                    image = picture.image
                    iw, ih = image.size
                    scale = min(picture.width / iw, picture.height / ih)
                    w, h = round(iw * scale), round(ih * scale)
                    picture.left += (picture.width - w) // 2
                    picture.top += (picture.height - h) // 2
                    picture.width, picture.height = w, h
                    picture.crop_left = picture.crop_right = picture.crop_top = picture.crop_bottom = 0
            else:
                from PIL import Image
                with Image.open(path) as image:
                    iw, ih = image.size
                scale = min(placeholder.width / iw, placeholder.height / ih)
                w, h = round(iw * scale), round(ih * scale)
                slide.shapes.add_picture(str(path), placeholder.left + (placeholder.width - w)//2, placeholder.top + (placeholder.height - h)//2, w, h)
            continue
        if not placeholder.has_text_frame:
            raise ValueError(f'Placeholder {field["idx"]} cannot accept text')
        frame = placeholder.text_frame
        frame.clear()
        for index, item in enumerate(field['paragraphs']):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            paragraph.text = item if isinstance(item, str) else item['text']
            if isinstance(item, dict):
                paragraph.level = item.get('level', 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('plan', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--inspect', action='store_true')
    args = parser.parse_args()
    presentation = Presentation(args.source)
    if args.inspect:
        layouts = [{'master': m, 'layout': n, 'name': layout.name, 'placeholders': [{'idx': shape.placeholder_format.idx, 'type': str(shape.placeholder_format.type), 'name': shape.name, 'width': shape.width, 'height': shape.height} for shape in layout.placeholders]} for m, master in enumerate(presentation.slide_masters) for n, layout in enumerate(master.slide_layouts)]
        slides = [{'page': i, 'layout': slide.slide_layout.name, 'shapes': [{'id': shape.shape_id, 'name': shape.name, 'text': shape.text if shape.has_text_frame else None} for shape in slide.shapes]} for i, slide in enumerate(presentation.slides, 1)]
        print(json.dumps({'size': [presentation.slide_width, presentation.slide_height], 'layouts': layouts, 'slides': slides}, indent=2, ensure_ascii=False))
        return
    if args.source.resolve() == args.output.resolve():
        parser.error('Use a distinct output path')
    plan = json.loads(args.plan.read_text(encoding='utf-8'))
    provenance = []
    for item in plan['pages']:
        if not all(isinstance(s, str) and s.strip() for s in item['sources']) or not item['sources']:
            raise ValueError('Supply actual source locators for every planned page')
        if 'page' in item:
            number = item['page']
            if number < 1 or number > len(presentation.slides):
                raise ValueError('Existing page number out of bounds')
            slide = presentation.slides[number-1]
            for edit in item.get('edits', []):
                shape = next(s for s in slide.shapes if s.shape_id == edit['shape_id'])
                if 'cell' in edit:
                    row,col=edit['cell']
                    if not shape.has_table or min(row,col)<0:
                        raise ValueError('Expected native table and valid cell coordinates')
                    shape=shape.table.cell(row,col)
                    if shape.is_spanned:
                        raise ValueError('Edit the merge origin')
                replace_run_text(shape, edit['before'], edit['after'])
        else:
            master, layout = item['layout']
            if min(master, layout) < 0:
                raise ValueError('Invalid master/layout index')
            slide = presentation.slides.add_slide(presentation.slide_masters[master].slide_layouts[layout])
            number = len(presentation.slides)
        populate(slide, item.get('fields', []), args.plan.parent)
        if 'notes' in item:
            notes = slide.notes_slide.notes_text_frame
            if notes is None:
                raise ValueError(f'Slide {number} has no editable notes placeholder')
            notes.text = item['notes']
        provenance.append({'page': number, 'claim': item.get('claim'), 'sources': item['sources'], 'seconds': item.get('seconds')})
    if 'slide_count' in plan and len(presentation.slides) != plan['slide_count']:
        raise ValueError('Wrong final slide count')
    durations = [item['seconds'] for item in provenance if item['seconds'] is not None]
    if any(not isinstance(t, (int, float)) or t <= 0 for t in durations):
        raise ValueError('Page durations must be positive')
    if 'max_seconds' in plan and (len(durations) != len(provenance) or sum(durations) > plan['max_seconds']):
        raise ValueError('Page durations are incomplete or exceed time budget')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    presentation.save(args.output)
    saved = Presentation(args.output)
    if len(presentation.slides) != len(saved.slides):
        raise ValueError('Round-trip changed slide count')
    record = {'input': args.source.name, 'input_sha256': digest(args.source), 'output': args.output.name, 'output_sha256': digest(args.output), 'pages': provenance, 'slide_count': len(saved.slides)}
    args.output.with_suffix('.sources.json').write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
