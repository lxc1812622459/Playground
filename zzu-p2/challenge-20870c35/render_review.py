"""Conservative PDF review. All distances are in points."""
import json,sys

def review(path):
    try:
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
    except ImportError:
        return dict(status='unavailable',reason='Install PyMuPDF')
    issues=[]
    with fitz.open(path) as doc:
        for n,page in enumerate(doc,1):
            bounds=page.rect * page.derotation_matrix
            def flag(kind,box,label):
                issues.append(dict(page=n,kind=kind,box=[round(x,1) for x in box],sample=label[:100]))
            spans=[]
            images=[(i,fitz.Rect(b)) for i,(kind,b,*_) in enumerate(page.get_bboxlog()) if kind=='fill-image']
            for s in page.get_texttrace():
                if s['type'] not in (0,1) or not s['opacity']:
                    continue
                chars=[c for c in s['chars'] if not chr(c[0]).isspace()]
                if not chars:
                    continue
                text=''.join(chr(c[0]) for c in chars)
                b=fitz.Rect(s['bbox'])
                if not b.get_area():
                    continue
                if any(c[0] in (0,65533) or c[1]==0 for c in chars):
                    flag('missing_glyph',b,text)
                if any((fitz.Rect(c[3]) & bounds).get_area()<.84*fitz.Rect(c[3]).get_area() for c in chars):
                    flag('outside_page',b,text)
                if any(i>s['seqno'] and any((r & fitz.Rect(c[3])).get_area()>.8*fitz.Rect(c[3]).get_area()>0 for c in chars) for i,r in images):
                    flag('possible_image_cover',b,text)
                spans.append((b,text,chars))
            if not spans:
                flag('no_searchable_text',bounds,'Check outlined or rasterized labels visually')
            active=[]
            for b,t,chars in sorted(spans,key=lambda x:x[0].y0):
                active=[a for a in active if a[0].y1>b.y0]
                for a,u,other in active:
                    if (a & b).get_area()<.18*min(a.get_area(),b.get_area()) or (a==b and t==u):
                        continue
                    if any((p & q).get_area()>.55*min(p.get_area(),q.get_area())>0 for p in map(fitz.Rect,[c[3] for c in chars]) for q in (fitz.Rect(c[3]) for c in other)):
                        flag('possible_text_overlap',a|b,u[:45]+' / '+t[:45])
                active.append((b,t,chars))
        return dict(status='review' if issues else 'no_flags',pages=len(doc),issues=issues)

if __name__=='__main__':
    print(json.dumps(review(sys.argv[1]),ensure_ascii=False,indent=2))
