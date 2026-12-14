"""Populate a supplied PowerPoint template or make targeted native deck edits."""
import argparse
import hashlib
import json
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.oxml.ns import qn
from pptx.util import Inches

from font_utils import best_slide_fonts, contains_cjk


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _set_cjk_font(paragraph, cjk_font):
    if not cjk_font or not contains_cjk(paragraph.text or ""):
        return
    for run in paragraph.runs:
        rPr = run._r.get_or_add_rPr()
        ea = rPr.find(qn("a:ea"))
        if ea is None:
            ea = etree.SubElement(rPr, qn("a:ea"))
        ea.set("typeface", cjk_font)


def _clear_slides(prs):
    sld_ids = prs.slides._sldIdLst
    removed = 0
    for sld in list(sld_ids):
        prs.part.drop_rel(sld.rId)
        sld_ids.remove(sld)
        removed += 1
    return removed


def _cleanup_empty_placeholders(slide):
    for ph in list(slide.placeholders):
        ptype = str(ph.placeholder_format.type)
        if any(k in ptype for k in ("FOOTER", "SLIDE_NUMBER", "DATE")):
            continue
        if ph.has_text_frame and not ph.text_frame.text.strip():
            parent = ph._element.getparent()
            if parent is not None:
                parent.remove(ph._element)


def _resolve_box(slide, prs, field):
    if "idx" in field:
        try:
            ph = slide.placeholders[field["idx"]]
            return (ph.left, ph.top, ph.width, ph.height), ph
        except KeyError:
            if "box_in" not in field and "box_ratio" not in field:
                raise
    if "box_in" in field:
        x, y, w, h = field["box_in"]
        return (int(Inches(x)), int(Inches(y)), int(Inches(w)), int(Inches(h))), None
    if "box_ratio" in field:
        rx, ry, rw, rh = field["box_ratio"]
        return (round(prs.slide_width * rx), round(prs.slide_height * ry), round(prs.slide_width * rw), round(prs.slide_height * rh)), None
    raise ValueError(f"Field requires 'idx', 'box_in', or 'box_ratio': {field}")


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


def populate(slide, fields, base, prs=None, cjk_font=None):
    from layout_fit import fit_table,fit_text
    fitted=[]
    for field in fields:
        if prs is not None and ("idx" not in field or field["idx"] not in {p.placeholder_format.idx for p in slide.placeholders}):
            box, placeholder = _resolve_box(slide, prs, field)
        else:
            placeholder = slide.placeholders[field['idx']]
            box = (placeholder.left, placeholder.top, placeholder.width, placeholder.height)
        if placeholder is not None and ('image' in field or 'table' in field) and placeholder.has_text_frame and placeholder.text.strip():
            raise ValueError('Refusing to cover populated placeholder')
        if 'table' in field:
            rows = field['table']
            if not rows or not rows[0] or any(len(row)!=len(rows[0]) for row in rows):
                raise ValueError('Require a rectangular native table')
            table = slide.shapes.add_table(len(rows),len(rows[0]),box[0],box[1],box[2],box[3]).table
            if placeholder is not None:
                fitted.append(fit_table(table,placeholder,field))
                parent = placeholder._element.getparent()
                if parent is not None:
                    parent.remove(placeholder._element)
            else:
                class _Box:
                    width, height = box[2], box[3]
                fitted.append(fit_table(table, _Box(), dict(field, idx=field.get("idx", -1))))
            if cjk_font:
                for r in table.rows:
                    for c in r.cells:
                        for p in c.text_frame.paragraphs:
                            _set_cjk_font(p, cjk_font)
            continue
        if 'image' in field:
            path = base / field['image']
            if placeholder is not None and hasattr(placeholder, 'insert_picture'):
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
                scale = min(box[2] / iw, box[3] / ih)
                w, h = round(iw * scale), round(ih * scale)
                slide.shapes.add_picture(str(path), box[0] + (box[2] - w)//2, box[1] + (box[3] - h)//2, w, h)
                if placeholder is not None:
                    parent = placeholder._element.getparent()
                    if parent is not None:
                        parent.remove(placeholder._element)
            continue
        if placeholder is not None:
            if not placeholder.has_text_frame:
                raise ValueError(f'Placeholder {field["idx"]} cannot accept text')
            target_shape = placeholder
        else:
            target_shape = slide.shapes.add_textbox(box[0], box[1], box[2], box[3])
        frame = target_shape.text_frame
        frame.clear()
        for index, item in enumerate(field['paragraphs']):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            paragraph.text = item if isinstance(item, str) else item['text']
            if isinstance(item, dict):
                paragraph.level = item.get('level', 0)
            _set_cjk_font(paragraph, cjk_font)
        if 'fit' in field:
            fitted.append(fit_text(target_shape, dict(field, idx=field.get("idx", 1))))
    return fitted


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
    plan_raw = args.plan.read_text(encoding='utf-8')
    plan = json.loads(plan_raw)
    needs_cjk = contains_cjk(plan_raw)
    _, rec_cjk = best_slide_fonts(needs_cjk=needs_cjk)
    cjk_font = plan.get('cjk_font') or (rec_cjk if needs_cjk else None)
    has_page_edits = any('page' in p for p in plan.get('pages', []))
    base_slides_cleared = 0
    should_clear = bool(plan.get('clear_base_slides')) or (
        not plan.get('keep_base_slides')
        and len(presentation.slides) > 0
        and not has_page_edits
        and (
            'template' in args.source.name.lower()
            or ('slide_count' in plan and int(plan['slide_count']) == len(plan.get('pages', [])))
        )
    )
    if should_clear:
        base_slides_cleared = _clear_slides(presentation)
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
                    row,col = edit['cell']
                    if not shape.has_table or min(row,col)<0:
                        raise ValueError('Expected a native table and nonnegative cell indices')
                    shape = shape.table.cell(row,col)
                    if shape.is_spanned:
                        raise ValueError('Use the top-left cell of a merged range')
                replace_run_text(shape, edit['before'], edit['after'])
        else:
            master, layout = item['layout']
            if min(master, layout) < 0:
                raise ValueError('Invalid master/layout index')
            slide = presentation.slides.add_slide(presentation.slide_masters[master].slide_layouts[layout])
            number = len(presentation.slides)
        fitted=populate(slide, item.get('fields', []), args.plan.parent, prs=presentation, cjk_font=cjk_font)
        if 'page' not in item:
            _cleanup_empty_placeholders(slide)
        if 'notes' in item:
            notes = slide.notes_slide.notes_text_frame
            if notes is None:
                raise ValueError(f'Slide {number} has no editable notes placeholder')
            notes.text = item['notes']
        provenance.append({'layout_fit':fitted,'page': number, 'claim': item.get('claim'), 'sources': item['sources'], 'seconds': item.get('seconds')})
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
    record = {'input': args.source.name, 'input_sha256': digest(args.source), 'base_slides_cleared': base_slides_cleared, 'output': args.output.name, 'output_sha256': digest(args.output), 'pages': provenance, 'slide_count': len(saved.slides)}
    args.output.with_suffix('.sources.json').write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
