"""Fit newly authored native fields within their placeholder."""
import math,unicodedata
from pptx.util import Pt
from pptx.enum.text import MSO_AUTO_SIZE,MSO_ANCHOR

def units(s):
    return sum(0 if unicodedata.combining(c) else 1.05 if unicodedata.east_asian_width(c) in 'WF' else .85 if c in 'MW@%' else .34 if c in ' il.:,1' else .59 for c in s)

def lines(text,width,size):
    count=0
    for para in str(text).replace('\v','\n').split('\n'):
        count+=1
        used=0
        for word in para.split(' '):
            if used and used+units(word)*size>width:
                used=0
                count+=1
            for char in word:
                w=units(char)*size
                if w>width:
                    return math.inf
                if used+w>width:
                    count+=1
                    used=0
                used+=w
            used+=size*.34
    return count

def sizes(f,hi,lo):
    opts=f.get('fit',{})
    hi,lo=opts.get('preferred_pt',hi),opts.get('min_pt',lo)
    if not 8<=lo<=hi<=120:
        raise ValueError('Require 8 <= min_pt <= preferred_pt <= 120')
    return range(hi,lo-1,-1)

def style(frame,size,bold=False):
    frame.word_wrap=True
    frame.auto_size=MSO_AUTO_SIZE.NONE
    for p in frame.paragraphs:
        p.space_before=p.space_after=Pt(0)
        p.line_spacing=1.0
        p.font.size=Pt(size)
        if bold:
            p.font.bold=True

def fit_text(shape,f):
    frame=shape.text_frame
    width=(shape.width-frame.margin_left-frame.margin_right)/12700
    height=(shape.height-frame.margin_top-frame.margin_bottom)/12700
    for size in sizes(f,32 if f['idx']==0 else 22,18 if f['idx']==0 else 14):
        if sum(lines(p.text,width-18*p.level-(0 if f['idx']==0 else 32),size)*size*1.28 for p in frame.paragraphs)<=height:
            style(frame,size)
            return dict(idx=f['idx'],font_pt=size)
    raise ValueError(f"Placeholder {f['idx']} cannot fit at minimum size. Split content across slides.")

def fit_table(table,shape,f):
    rows=f['table']
    weights=f.get('column_ratios')
    if weights is None:
        weights=[max(3,max(units(str(v)) for v in col))**.62 for col in zip(*rows)]
    if len(weights)!=len(rows[0]) or not all(math.isfinite(w) and w>0 for w in weights):
        raise ValueError('One positive finite weight per column required')
    widths=[round(shape.width*w/sum(weights)) for w in weights]
    widths[-1]+=shape.width-sum(widths)
    for col,w in zip(table.columns,widths):
        col.width=w
    for size in sizes(f,18,12):
        heights=[max(lines(v,w/12700-12,size)*size*1.32+8 for w,v in zip(widths,row)) for row in rows]
        if sum(heights)<=shape.height/12700:
            break
    else:
        raise ValueError(f"Table {f['idx']} exceeds placeholder. Split rows or supply column_ratios.")
    for r,h in enumerate(heights):
        table.rows[r].height=Pt(h)
        for c,value in enumerate(rows[r]):
            cell=table.cell(r,c)
            cell.text=str(value)
            cell.margin_left=cell.margin_right=Pt(5)
            cell.margin_top=cell.margin_bottom=Pt(3)
            cell.vertical_anchor=MSO_ANCHOR.MIDDLE
            style(cell.text_frame,size,r==0)
    return dict(idx=f['idx'],font_pt=size,column_widths_pt=[round(w/12700,1) for w in widths],row_heights_pt=heights)
