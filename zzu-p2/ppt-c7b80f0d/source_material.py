"""Locate evidence in supplied Office materials or list PDF text blocks with coordinates."""
import argparse
import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile


def office_excerpt(file,loc):
    if file.suffix.lower()=='.xlsx':
        from openpyxl import load_workbook
        if not re.fullmatch(r'[A-Z]{1,3}[1-9][0-9]{0,6}',loc['cell']):
            raise ValueError('Use one Excel cell address')
        book=load_workbook(file,read_only=True,data_only=True)
        try:
            value=book[loc['sheet']][loc['cell']].value
            if value is None:
                raise ValueError('Empty cell or formula without cached value')
            return str(value)
        finally:
            book.close()
    if file.suffix.lower()=='.docx':
        with ZipFile(file) as z:
            doc=ET.fromstring(z.read('word/document.xml'))
        body=doc.find('{*}body')
        if 'table' in loc:
            indices=[loc[k] for k in ('table','row','column')]
            if any(type(i)!=int or i<1 for i in indices):
                raise ValueError('Word table coordinates are one-based')
            tbl=body.findall('{*}tbl')[indices[0]-1]
            node=tbl.findall('{*}tr')[indices[1]-1].findall('{*}tc')[indices[2]-1]
        else:
            i=loc['paragraph']
            if type(i)!=int or i<1:
                raise ValueError('Word paragraph coordinates are one-based')
            node=body.findall('{*}p')[i-1]
        return ''.join(t.text or '' for t in node.iterfind('.//{*}t'))
    raise ValueError('Use an XLSX or DOCX primary source')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('pdf',type=Path)
    ap.add_argument('--find',action='append',default=[])
    ap.add_argument('--page',type=int)
    a=ap.parse_args()
    try:
        import pymupdf as pdf
    except ImportError:
        import fitz as pdf
    with pdf.open(a.pdf) as doc:
        numbers=range(1,len(doc)+1) if a.page is None else [a.page]
        for n in numbers:
            if not 1<=n<=len(doc):
                raise ValueError('PDF page out of bounds')
            for block in doc[n-1].get_text('blocks',sort=True):
                if block[6]!=0:
                    continue
                text=' '.join(block[4].split())
                if a.find and not any(term.casefold() in text.casefold() for term in a.find):
                    continue
                print(json.dumps({'page':n,'box_pt':list(block[:4]),'text':text},ensure_ascii=False))

if __name__=='__main__':
    main()
