"""Expand a cited evidence layout into editable text boxes inside the chosen body slot."""
from fact_check import contains
from provenance_audit import verify_evidence_entry
from font_utils import estimate_wrapped_lines

def expand(page,prs,slide,refs,root,accent):
    rows=page.get('evidence_rows')
    fields=list(page.get('fields',[]))
    if rows is None:
        return fields,[]
    if 'page' in page or 'transfer' in page or not 1<=len(rows)<=5:
        raise ValueError('Use 1 to 5 evidence rows on a new, unpopulated slide')
    idx=page.get('body_idx',1)
    ph=next((p for p in slide.placeholders if p.placeholder_format.idx==idx),None)
    if ph is None or not ph.has_text_frame or ph.text or 'TITLE' in str(ph.placeholder_format.type):
        raise ValueError('Select a free body placeholder for evidence_rows')
    if any(f.get('idx')!=0 for f in fields):
        raise ValueError('Combine evidence_rows with a title only, or use explicit fields')
    sw,sh=prs.slide_width,prs.slide_height
    left,top,width,height=ph.left/sw,ph.top/sh,ph.width/sw,min(ph.height/sh,.90-ph.top/sh)
    if not (0<=left and 0<=top and width>0 and left+width<=1.001 and height>0):
        raise ValueError('Invalid evidence body geometry')
    color='#'+str(accent)
    if sum(n*w for n,w in zip(accent,(.2126,.7152,.0722)))>155:color='#184A6A'
    rule='#19354B'
    sources=page.get('sources',[])
    verified=[]
    for i,row in enumerate(rows):
        key=row['source']
        if key not in sources or key not in refs:
            raise ValueError(f'Row {i+1}: missing page citation {key}')
        ref=refs[key]
        rec=verify_evidence_entry(ref,root,strict=True)
        if rec.get('check')!='locator_and_quote_matched':
            raise ValueError(f'Row {i+1}: supply a verifiable text excerpt for {key}')
        label,body=row['label'].strip(),row['text'].strip()
        if not label or not body:raise ValueError('Each row needs a label and text')
        for value in row.get('literals',[]):
            if not contains(ref['quote'],value) or not any(contains(t,value) for t in (label,body)):
                raise ValueError(f'Row {i+1}: check literal {value} against {key}')
        loc=ref['locator']
        cite=str(ref.get("short_name",key))
        if 'page' in loc: cite+=f"   /   p. {loc['page']}"
        elif 'lines' in loc: cite+='   /   L'+'–'.join(dict.fromkeys(str(t) for t in loc['lines']))
        elif 'cell' in loc: cite+=f"   /   {loc['cell']}"
        verified.append(dict(row=i+1,source=key,file=ref['file'],locator=loc,sha256=rec['sha256'],label=label,text=body,cite=cite,literals=row.get('literals',[])))
    gap=.018
    label_w=.265*width
    detail_w=width-label_w-gap
    slot_h=height/len(rows)
    cite_h=30*12700/sh
    def lines(t,w,size,bold):
        return estimate_wrapped_lines(t,(w*sw/12700-16)*.91,size,bold=bold)
    for size in range(24,14,-1):
        measures=[]
        for v in verified:
            n=lines(v['label'],label_w,size+1,True)
            m=lines(v['text'],detail_w,size,False)
            measures.append((max(n*(size+1),m*size)*1.32+17)*12700/sh)
        if all(h+cite_h+.008<=slot_h for h in measures):break
    else:
        raise ValueError('Evidence rows exceed available space. Shorten or split the slide.')
    def field(x,y,w,h,t,pt,c,bold):
        return dict(box_ratio=[x,y,w,h],paragraphs=[dict(text=t,space_after_pt=0)],font_size_pt=pt,min_font_pt=pt,bold=bold,color=c)
    for i,(v,h) in enumerate(zip(verified,measures)):
        y=top+i*slot_h+(slot_h-h-cite_h)/2
        if lines(v['cite'],label_w,12,False)>1:raise ValueError('Use shorter evidence IDs')
        label_h=(lines(v['label'],label_w,size+1,True)*(size+1)*1.32+12)*12700/sh
        fields.extend([field(left,y,label_w,label_h,v['label'],size+1,color,True),
                       field(left,y+label_h,label_w,cite_h,v['cite'],12,'#48647C',False),
                       field(left+label_w+gap,y,detail_w,h+cite_h,v['text'],size,rule,False)])
        v["body_pt"]=size
        for key,f in zip(("label","cite","text"),fields[-3:]):
            f["_evidence_shape"]=f"SourceRow-{i+1}-{key}"
    slide.shapes._spTree.remove(ph._element)
    return fields,verified

def verify_saved_rows(slide,rows):
    for row in rows:
        for key in ("label","cite","text"):
            name=f"SourceRow-{row['row']}-{key}"
            hits=[s for s in slide.shapes if s.name==name]
            if len(hits)!=1 or hits[0].text!=row[key]:
                raise ValueError(f"Changed or missing evidence field: {name}")


def verify_changes(page,slide,refs,root):
    """Check explicit two-value changes. Never infer an unstated baseline."""
    from decimal import Decimal,ROUND_HALF_UP
    import re
    output=[]
    for c in page.get("changes_from_data",[]):
        nums=[]
        units=[]
        for operand in (c["before"],c["after"]):
            key=operand["source"]
            raw=operand["literal"].strip()
            if key not in page["sources"] or key not in refs:
                raise ValueError("Missing source for change calculation")
            ref=refs[key]
            rec=verify_evidence_entry(ref,root,strict=True)
            if rec["check"]!="locator_and_quote_matched" or not contains(ref["quote"],raw):
                raise ValueError("Change input not supported by cited excerpt")
            match=re.fullmatch(r"([+−-]?\d+(?:\.\d+)?)\s*([^0-9\s].*)?",raw)
            if not match:
                raise ValueError("Use a signed decimal and explicit unit")
            units.append(match.group(2) or "")
            nums.append(Decimal(match.group(1).replace("−","-")))
        if units[0]!=units[1]:
            raise ValueError("Change units differ")
        a,b=nums
        kind=c["kind"]
        if kind=="percentage_points" and units[0]=="%":
            val=b-a
            suffix=" 个百分点" if c.get("lang")=="zh" else " percentage points"
        elif kind=="relative_percent" and a>0:
            val=(b-a)*100/a
            suffix="%"
        else:
            raise ValueError("Check change type, units and positive relative baseline")
        decimals=c.get("decimals",1)
        if type(decimals)!=int or not 0<=decimals<=8:
            raise ValueError("Invalid change precision")
        literal=str(val.quantize(Decimal(1).scaleb(-decimals),rounding=ROUND_HALF_UP))+suffix
        if not any(contains(s.text,literal) for s in slide.shapes if s.has_text_frame):
            raise ValueError("Calculated change absent or mislabeled: "+literal)
        output.append(dict(c,verified_literal=literal))
    return output
