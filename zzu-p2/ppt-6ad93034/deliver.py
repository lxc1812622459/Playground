"""Bind slide claims to local evidence, then produce editable slides and a page audit."""
import argparse
import io
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pymupdf
from pptx import Presentation
from PIL import Image, ImageDraw
import math

from evidence import verify_reference, local, digest, normalize
from evidence_rows import verify_changes
from fact_check import contains as fact_contains, in_table as fact_in_table
from profile_name import PROFILE


def load_slide_ref(ref, root):
    path = local(root,ref['file'])
    if path.suffix.lower() != '.pptx':
        return verify_reference(ref,root)
    deck = Presentation(path)
    loc = ref['locator']
    page = loc['page']
    if not 1 <= page <= len(deck.slides):
        raise ValueError('Invalid source slide')
    shape = next(s for s in deck.slides[page-1].shapes if s.shape_id == loc['shape_id'])
    if not ref.get('quote') or normalize(ref['quote']) not in normalize(shape.text):
        raise ValueError('Source slide text differs')
    return dict(ref, sha256=digest(path),check='slide, shape and excerpt verified')


def prepare_fields(page, refs, root, tmp):
    fields = []
    for index,f in enumerate(page.get('fields',[])):
        f = dict(f)
        if 'crop_ref' in f:
            key = f.pop('crop_ref')
            if key not in page['sources']:
                raise ValueError('Uncited figure source')
            ref = refs[key]
            loc = ref['locator']
            with pymupdf.open(local(root,ref['file'])) as pdf:
                crop = tmp/f"crop-{page['_ordinal']}-{index}.png"
                pdf[loc['page']-1].get_pixmap(clip=pymupdf.Rect(loc['box_pt']),dpi=220,alpha=False).save(crop)
            f.update(image=str(crop),contain=True)
        elif 'image' in f:
            f['image'] = str(local(root,f['image']))
        fields.append(f)
    return fields


def transfer(page, template, root, tmp):
    spec = page['transfer']
    src = Presentation(local(root,spec['file']))
    if not 1 <= spec['page'] <= len(src.slides):
        raise ValueError('Source slide out of range')
    slide = src.slides[spec['page']-1]
    targets = {m['shape_id']:m['idx'] for m in spec['map']}
    if len(set(targets.values())) != len(spec['map']):
        raise ValueError('Mapping must be one to one')
    left = []
    fields = []
    for shape in slide.shapes:
        if shape.shape_id not in targets:
            if shape.is_placeholder and shape.has_text_frame and not shape.text.strip():
                continue
            if not spec.get('omissions',{}).get(str(shape.shape_id)):
                left.append(shape.name)
            continue
        field = {'idx':targets.pop(shape.shape_id)}
        if shape.has_text_frame:
            field['paragraphs']=[{'text':p.text,'level':p.level} for p in shape.text_frame.paragraphs]
        elif shape.has_table:
            tab=shape.table
            if any(c.is_merge_origin or c.is_spanned for c in tab.iter_cells()):
                raise ValueError('Move merged-cell tables with the case Office editor')
            field['table']=[[c.text for c in row.cells] for row in tab.rows]
            field['column_ratios']=[c.width/sum(col.width for col in tab.columns) for c in tab.columns]
        elif hasattr(shape,'image'):
            img = shape.image
            path = tmp/f"image-{page['_ordinal']}-{shape.shape_id}.{img.ext}"
            path.write_bytes(img.blob)
            field.update(image=str(path),contain=True)
        else:
            raise ValueError('Transfer the native chart, table or group using the case Office editor: '+shape.name)
        fields.append(field)
    if targets or left:
        raise ValueError(f'Unresolved transfer targets or source shapes: {targets}, {left}')
    if 'notes' not in page and slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
        page['notes']=slide.notes_slide.notes_text_frame.text
    return fields


def render(deck, tmp):
    pdf = tmp/(deck.stem+'.pdf')
    office = shutil.which('soffice') or shutil.which('libreoffice')
    if office:
        subprocess.run([office,'-env:UserInstallation='+(tmp/'office-profile').as_uri(),'--headless','--convert-to','pdf','--outdir',str(tmp),str(deck)],check=True,timeout=150,capture_output=True)
        renderer = 'LibreOffice'
    elif sys.platform=='win32':
        command = "$ErrorActionPreference='Stop'; $app=New-Object -ComObject PowerPoint.Application; try { $doc=$app.Presentations.Open($env:SLIDE_RENDER_INPUT,-1,0,0); try { $doc.SaveAs($env:SLIDE_RENDER_PDF,32) } finally { $doc.Close() } } finally { if ($app.Presentations.Count -eq 0) { $app.Quit() } }"
        import os
        subprocess.run(['powershell','-NoProfile','-Command',command],env=dict(os.environ,SLIDE_RENDER_INPUT=str(deck),SLIDE_RENDER_PDF=str(pdf)),check=True,timeout=150,capture_output=True)
        renderer = 'Microsoft PowerPoint'
    else:
        raise RuntimeError('No Office renderer; keep the editable deck and report preview pending')
    return pdf, renderer


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ['job','root','output']:
        ap.add_argument(name,type=Path)
    a=ap.parse_args()
    root,out=a.root.resolve(),a.output.resolve()
    j=json.loads(a.job.read_text(encoding='utf-8'))
    refs={k:load_slide_ref(v,root) for k,v in j['evidence'].items()}
    base=local(root,j['base'])
    out.mkdir(parents=True,exist_ok=True)
    protected={base, a.job.resolve(),*(local(root,v['file']) for v in refs.values())}
    for p in j['pages']:
        if 'transfer' in p:
            protected.add(local(root,p['transfer']['file']))
    if any(p.parent==out for p in protected):
        raise ValueError('Keep destination separate from input materials')
    with tempfile.TemporaryDirectory(dir=out.parent) as name:
        tmp=Path(name)
        pages=[]
        for i,item in enumerate(j['pages'],1):
            p=dict(item,_ordinal=i)
            is_front = str(p.get('role', '')).lower() in {'title', 'cover', 'section'}
            if is_front and not p.get('claim', '').strip():
                p['claim'] = str(p.get('title') or p.get('subtitle') or 'Cover').strip()
            if not p.get('sources') or set(p['sources'])-refs.keys() or not p.get('claim','').strip():
                raise ValueError('Page needs a claim and verified evidence IDs')
            p['fields']=prepare_fields(p,refs,root,tmp)
            if 'transfer' in p:
                p['fields'].extend(transfer(p,base,root,tmp))
            idx_fields = [f['idx'] for f in p['fields'] if 'idx' in f]
            if len(set(idx_fields))!=len(idx_fields):
                raise ValueError('Duplicate destination placeholder')
            if 'qa' in p:
                for q in p['qa']:
                    if q['source'] not in p['sources']:
                        raise ValueError('Question answer has no cited source')
                p['notes']=p.get('notes','')+'\n'+'\n'.join(q['question']+' — '+q['answer'] for q in p['qa'])
            pages.append(p)
        spec=tmp/'plan.json'
        spec.write_text(json.dumps(dict(j,pages=pages),ensure_ascii=False),encoding='utf-8')
        native=tmp/'slides.pptx'
        subprocess.run([sys.executable,'-B',str(Path(__file__).with_name('deck.py')),str(base),str(spec),str(native)],check=True)
        record=json.loads(native.with_suffix('.sources.json').read_text(encoding='utf-8'))
        deck=Presentation(native)
        source_deck=Presentation(base)
        modified={p['page'] for p in pages if 'page' in p}
        protected_slides=[]
        if not record.get('base_slides_cleared'):
            from lxml import etree
            for i,old in enumerate(source_deck.slides,1):
                if i not in modified:
                    old_xml=etree.tostring(old._element,method='c14n')
                    new_xml=etree.tostring(deck.slides[i-1]._element,method='c14n')
                    if old_xml!=new_xml:
                        raise ValueError(f'Untargeted slide XML changed on page {i}')
                    protected_slides.append(i)
        for item,p in zip(record['pages'],pages):
            slide=deck.slides[item['page']-1]
            for edit in p.get('edits',[]):
                if 'cell' in edit:
                    original=source_deck.slides[item['page']-1]
                    table=next(s.table for s in slide.shapes if s.shape_id==edit['shape_id'])
                    before=next(s.table for s in original.shapes if s.shape_id==edit['shape_id'])
                    expected=before.cell(*edit['cell']).text
                    for change in p['edits']:
                        if change['shape_id']==edit['shape_id'] and change.get('cell')==edit['cell']:
                            expected=expected.replace(change['before'],change['after'],1)
                    if table.cell(*edit['cell']).text!=expected:
                        raise ValueError('Saved native table differs from requested cell edits')
            item.update(layout=slide.slide_layout.name, role=p.get('role'),transfer=p.get('transfer'),qa=p.get('qa',[]),edits=p.get('edits',[]))
            for fc in p.get('fact_checks', []):
                if 'row' in fc and 'column' in fc:
                    if not fact_in_table(slide, fc, fc['literal']):
                        raise ValueError(f"Table fact mismatch on page {item['page']}: {fc}")
                elif not fact_contains(slide_text := "\n".join(s.text_frame.text for s in slide.shapes if s.has_text_frame), fc['literal']):
                    raise ValueError(f"Slide fact mismatch on page {item['page']}: {fc['literal']}")
            if p.get('changes_from_data'):
                verify_changes(p, slide, refs, root)
            if 'notes' in p and normalize(slide.notes_slide.notes_text_frame.text)!=normalize(p['notes']):
                raise ValueError('Saved speaker notes differ')
            if p.get('notes'):
                body_txt = normalize(" ".join(s.text_frame.text for s in slide.shapes if s.has_text_frame))
                notes_txt = normalize(p['notes'])
                if len(notes_txt) >= 30 and notes_txt in body_txt:
                    record.setdefault('advisory_warnings', []).append(f"Page {item['page']}: speaker notes duplicate on-slide text verbatim; add spoken transitions or Q&A context.")
        audit=out/'slides.audit.json'
        record.update(case_id=j['case_id'],profile=PROFILE,evidence=refs,audience=j.get('audience'),unchanged_slide_xml=protected_slides,uncertainties=j.get('uncertainties',[]),preview_status='pending')
        if not any((out/name).exists() for name in (native.name,'slides.pdf',audit.name)):
            shutil.copyfile(native,out/native.name)
            audit.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
        pdf,renderer=render(native,tmp)
        with pymupdf.open(pdf) as doc:
            if len(doc)!=len(deck.slides):
                raise ValueError('Rendered slide count mismatch')
            for item,p in zip(record['pages'],pages):
                raw_text=doc[item['page']-1].get_text()
                text=normalize(raw_text)
                for token in p.get('required_labels',[]):
                    if not (fact_contains(raw_text, token) or normalize(token) in text):
                        raise ValueError(f'Missing rendered label on page {item["page"]}: {token}')
            scale = 150.0 / 72.0
            slide_png_paths = []
            for i,page in enumerate(doc,1):
                image=page.get_pixmap(matrix=pymupdf.Matrix(scale, scale),alpha=False)
                if Image.frombytes('RGB',(image.width,image.height),image.samples).convert('L').getextrema()[0] >= 250:
                    raise ValueError(f'Blank rendered slide {i}')
                p_out = tmp/f'slide-{i:03}.png'
                image.save(p_out)
                slide_png_paths.append(p_out)
        # Build visual contact sheet for whole-deck inspection
        contact_name = None
        if slide_png_paths:
            cols, thumb_w, pad, lbl_h = min(3, len(slide_png_paths)), 440, 16, 22
            thumbs = []
            for sp in slide_png_paths:
                with Image.open(sp) as im:
                    im_rgb = im.convert('RGB')
                    th = max(1, int(round(im_rgb.height * (thumb_w / max(1, im_rgb.width)))))
                    thumbs.append((sp.stem, im_rgb.resize((thumb_w, th), Image.Resampling.LANCZOS)))
            thumb_h = max(t.height for _, t in thumbs)
            rows = math.ceil(len(thumbs) / cols)
            sheet = Image.new('RGB', (cols * (thumb_w + pad) + pad, rows * (thumb_h + lbl_h + pad) + pad), (242, 245, 249))
            draw = ImageDraw.Draw(sheet)
            for idx_t, (tname, tim) in enumerate(thumbs):
                r_i, c_i = divmod(idx_t, cols)
                sx, sy = pad + c_i * (thumb_w + pad), pad + r_i * (thumb_h + lbl_h + pad)
                draw.rectangle([sx - 1, sy - 1, sx + tim.width, sy + tim.height], outline=(190, 200, 212), width=1)
                sheet.paste(tim, (sx, sy))
                draw.text((sx + 4, sy + tim.height + 4), f"Slide {idx_t + 1} ({tname})", fill=(35, 50, 68))
            contact_name = 'contact_sheet.png'
            sheet.save(tmp / contact_name)
        from render_review import review
        record['render_review']=review(pdf)
        record['previews']=sorted(file.name for file in tmp.glob('slide-*.png'))
        record['contact_sheet']=contact_name
        record['preview_dpi']=150
        record['excluded_previous_previews']=sorted(p.name for p in out.glob("slide-*.png") if p.name not in record["previews"])
        record['preview_sha256']={name:digest(tmp/name) for name in record['previews']}
        record.update(preview_status='rendered' ,renderer=renderer,pdf_sha256=digest(pdf))
        (tmp/audit.name).write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding="utf-8")
        deliverables = [native.name,pdf.name,*record["previews"],audit.name]
        if contact_name:
            deliverables.append(contact_name)
        for name in deliverables:
            (tmp/name).replace(out/name)


if __name__=='__main__':
    main()
