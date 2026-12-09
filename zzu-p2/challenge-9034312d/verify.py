"""Independently reopen all deliverables and test source-to-figure references."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET
from PIL import Image
try:
    import pymupdf as pdf
except ImportError:
    import fitz as pdf


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def checked(root, name):
    file = (root / name).resolve()
    if not file.is_relative_to(root.resolve()) or not file.is_file():
        raise ValueError('Missing file in supplied root: '+str(name))
    return file


def raw_rows(path, cfg):
    if path.suffix.lower()=='.xlsx':
        from openpyxl import load_workbook
        book=load_workbook(path,read_only=True,data_only=True)
        try:
            head=cfg.get('header_row',1)
            stream=iter(book[cfg['sheet']].iter_rows(min_row=head,values_only=True))
            fields=next(stream)
            return {i:dict(zip(fields,r)) for i,r in enumerate(stream,head+1) if any(v is not None for v in r)}
        finally:
            book.close()
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f,delimiter=cfg.get('delimiter','\t' if path.suffix.lower()=='.tsv' else ','))
        return {reader.line_num:r for r in reader}


def chart(record,root,ids):
    seen=set()
    marks={m['svg_element']:m for m in record['marks']}
    if len(marks)!=len(record['marks']):
        raise ValueError('Repeated mark in provenance')
    for p in record['panels']:
        cfg=p['field_map']
        file=checked(root,p.get('source_path',p['dataset']))
        if digest(file)!=p['sha256']:
            raise ValueError('Source hash mismatch')
        prefix=p['panel']+'-' if p['panel'] else ''
        rows=raw_rows(file,cfg)
        if len(rows)!=p['marks']:
            raise ValueError('Wrong number of data marks')
        for line,row in rows.items():
            key=f'{prefix}row-{line}'
            if key not in ids or key not in marks:
                raise ValueError('Missing data mark: '+key)
            mark=marks[key]
            value=float(row[cfg['y']])
            x=row[cfg['x']]
            if cfg.get('x_categorical',cfg['kind']=='bar'):
                same_x=str(x)==mark['x']
            else:
                same_x=float(x)==mark['x']
            if not same_x or mark['row']!=line or mark['y']!=value:
                raise ValueError('Mark differs from source row: '+key)
            if cfg.get('series') and str(row[cfg['series']])!=mark['series']:
                raise ValueError('Series mismatch: '+key)
            if cfg.get('sample_count') and float(row[cfg['sample_count']])!=mark['sample_count']:
                raise ValueError('Sample count mismatch: '+key)
            if cfg.get('error') or cfg.get('error_fields'):
                if cfg.get('error'):
                    err=float(row[cfg['error']])
                    low,high=value-err,value+err
                else:
                    low,high=[float(row[field]) for field in cfg['error_fields']]
                    if cfg.get('error_mode','bounds')=='magnitudes':
                        low,high=value-low,value+high
                if not all(math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-12) for a,b in zip((low,high),mark['error_interval'],strict=True)):
                    raise ValueError('Error limits mismatch: '+key)
                if not mark['error_elements'] or not set(mark['error_elements'])<=ids.keys():
                    raise ValueError('Missing error-bar element: '+key)
            seen.add(key)
    if seen!=marks.keys():
        raise ValueError('Unmatched marks')
    return len(seen)


def apparatus(record,root,ids,out):
    for name,sha in record['files'].items():
        if digest(checked(out,name))!=sha:
            raise ValueError('Output hash mismatch: '+name)
    for item in record['evidence'].values():
        if digest(checked(root,item['file']))!=item['sha256']:
            raise ValueError('Evidence source changed')
    items=record.get('elements',{})
    for group in items.values():
        for item in group:
            if item['id'] not in ids or item['source'] not in record['evidence']:
                raise ValueError('Missing element or evidence: '+item['id'])
    for edge in items.get('connections',[]):
        el=ids[edge['id']]
        for field in ('from','to'):
            if el.get('data-'+field)!=edge[field] or 'port-'+edge[field] not in ids:
                raise ValueError('Invalid SVG connection endpoint')
    if 'changes' in record:
        from svg_audit import parse,apply
        from lxml import etree
        src=checked(root,record['starting_svg'])
        if digest(src)!=record['original_sha256']:
            raise ValueError('Starting file differs')
        tree=parse(src)
        apply(tree,record['changes'],True)
        actual=parse(checked(out,next(k for k in record['files'] if k.endswith('.svg'))))
        if etree.tostring(tree,method='c14n')!=etree.tostring(actual,method='c14n'):
            raise ValueError('Unapproved edit')
    return sum(map(len,items.values())) or len(record.get('changes',[]))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ['record','sources','svg']:
        p.add_argument(n,type=Path)
    p.add_argument('--width-mm',type=float)
    p.add_argument('--dpi',type=float)
    p.add_argument('--label',action='append',default=[])
    a=p.parse_args()
    r=json.loads(a.record.read_text(encoding='utf-8-sig'))
    svg=a.svg
    xml=ET.parse(svg)
    elements=[e for e in xml.iter() if e.get('id')]
    ids={e.get('id'):e for e in elements}
    if len(ids)!=len(elements):
        raise ValueError('Duplicate SVG ID')
    count=chart(r,a.sources,ids) if 'panels' in r else apparatus(r,a.sources,ids,svg.parent)
    with pdf.open(svg.with_suffix('.pdf')) as doc, Image.open(svg.with_suffix('.png')) as im:
        if len(doc)!=1 or min(im.size)<2:
            raise ValueError('Invalid exports')
        page=doc[0]
        width,height=page.rect.width,page.rect.height
        if a.width_mm and abs(width*25.4/72-a.width_mm)>.25:
            raise ValueError('PDF width outside tolerance')
        if a.dpi and max(abs(im.width-width*a.dpi/72),abs(im.height-height*a.dpi/72))>2:
            raise ValueError('Unexpected export resolution')
        if im.convert('L').getextrema()[0]>=250:
            raise ValueError('Empty PNG')
        text=' '.join(page.get_text().split())
        for label in a.label:
            if ' '.join(label.split()) not in text:
                raise ValueError('Missing PDF label: '+label)
        print(json.dumps({'verified_items':count,'pdf_mm':[width*25.4/72,height*25.4/72],'png_pixels':im.size,'checked_labels':a.label},ensure_ascii=False))

if __name__=='__main__':
    main()
