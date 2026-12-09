"""Apply a scoped SVG edit, and export PNG and PDF from the saved revision."""
import argparse
import hashlib
import json
import math
import shutil
import tempfile
from pathlib import Path
from lxml import etree
from svg_audit import parse, apply
try:
    import pymupdf as pdf
except ImportError:
    import fitz as pdf


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for n in ('original','plan','output'):
        ap.add_argument(n,type=Path)
    a=ap.parse_args()
    j=json.loads(a.plan.read_text(encoding='utf8'))
    if not j.get('changes') or not j.get('case_id'):
        raise ValueError('Supply case ID and requested changes')
    if not all(c.get('source','').strip() for c in j['changes']):
        raise ValueError('Every change needs a work order or source locator')
    mm,dpi=j['width_mm'],j['dpi']
    if not math.isfinite(mm) or not 0<mm<=1500 or not 36<=dpi<=1200:
        raise ValueError('Invalid export size')
    out=a.output.resolve()
    if any((out/n).resolve() in {a.original.resolve(),a.plan.resolve()} for n in ['edited.svg','edited.png','edited.pdf','edit-log.json']):
        raise ValueError('Separate source and edited files')
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as folder:
        tmp=Path(folder)
        tree=parse(a.original)
        apply(tree,j['changes'],j.get('allow_geometry',False))
        svg=tmp/'edited.svg'
        tree.write(str(svg),encoding='UTF-8',xml_declaration=True)
        if etree.tostring(tree,method='c14n')!=etree.tostring(parse(svg),method='c14n'):
            raise ValueError('Round-trip changed SVG')
        with pdf.open(svg) as source, pdf.open('pdf',source.convert_to_pdf()) as vector, pdf.open() as dest:
            rect=vector[0].rect
            w=mm*72/25.4
            h=w*rect.height/rect.width
            if w*h*(dpi/72)**2>60_000_000:
                raise ValueError('Oversized preview')
            p=dest.new_page(width=w,height=h)
            p.show_pdf_page(p.rect,vector,0)
            dest.save(tmp/'edited.pdf')
        with pdf.open(tmp/'edited.pdf') as f:
            text=' '.join(f[0].get_text().split())
            for label in j.get('required_labels',[]):
                if ' '.join(label.split()) not in text:
                    raise ValueError('Required label missing from the export: '+label)
            pix=f[0].get_pixmap(dpi=dpi,alpha=False)
            if min(pix.samples)>=250:
                raise ValueError('Blank output')
            pix.save(tmp/'edited.png')
        files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in tmp.iterdir()}
        log=dict(j,source=a.original.name,source_sha256=hashlib.sha256(a.original.read_bytes()).hexdigest(),outputs=files)
        (tmp/'edit-log.json').write_text(json.dumps(log,ensure_ascii=False,indent=2),encoding='utf8')
        for path in tmp.iterdir():
            shutil.copyfile(path,out/path.name)

if __name__=='__main__':
    main()
