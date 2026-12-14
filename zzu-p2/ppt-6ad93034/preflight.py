"""Offline preflight for local deliverables; no edits to materials or output."""
from pathlib import Path
import json,hashlib,math,re,zipfile
from xml.etree import ElementTree as ET

def load(path):
    def unique(pairs):
        obj={}
        for key,value in pairs:
            if key in obj:
                raise ValueError(f"Duplicate JSON field: {key}")
            obj[key]=value
        return obj
    def finite(token):
        n=float(token)
        if not math.isfinite(n):
            raise ValueError(f"Invalid number: {token}")
        return n
    return json.loads(path.read_text('utf-8-sig'),object_pairs_hook=unique,parse_constant=finite,parse_float=finite)

def check(schema,v,path,review):
    if isinstance(schema,bool):
        if not schema: raise ValueError(f"{path}: forbidden")
        return
    if not isinstance(schema,dict):
        raise ValueError(f"{path}: invalid schema")
    supported={'type','enum','const','required','properties','additionalProperties','items','minItems','maxItems','minLength','maxLength','minimum','maximum','uniqueItems','description','title','$schema','default','examples'}
    review.update(f"{path}: {k}" for k in schema.keys()-supported)
    def fail(key):
        raise ValueError(f"{path}: violates {key} {schema.get(key)}")
    types={'object':dict,'array':list,'string':str,'number':(float,int),'integer':int,'boolean':bool,'null':type(None)}
    kinds=schema.get('type')
    if kinds is not None:
        if isinstance(kinds,str): kinds=[kinds]
        if not any(k in types and isinstance(v,types[k]) and not (k in ('integer','number') and isinstance(v,bool)) for k in kinds):fail('type')
    def same(a,b):
        return a==b and isinstance(a,bool)==isinstance(b,bool)
    if 'enum' in schema and not any(same(v,x) for x in schema['enum']):fail('enum')
    if 'const' in schema and not same(v,schema['const']):fail('const')
    if isinstance(v,dict):
        for key in schema.get('required',[]):
            if key not in v:raise ValueError(f"Missing {path}.{key}")
        props=schema.get('properties',{})
        for k,x in v.items():
            sub=props.get(k,True if 'patternProperties' in schema else schema.get('additionalProperties',True))
            check(sub,x,path+'.'+k,review)
    elif isinstance(v,(list,str)):
        suffix='Items' if isinstance(v,list) else 'Length'
        if len(v)<schema.get('min'+suffix,0):fail('min'+suffix)
        if len(v)>schema.get('max'+suffix,math.inf):fail('max'+suffix)
        if isinstance(v,list):
            if schema.get('uniqueItems') and len({json.dumps(x,sort_keys=True) for x in v})!=len(v):fail('uniqueItems')
            if 'items' in schema and not isinstance(schema['items'],list):
                for i,x in enumerate(v):check(schema['items'],x,f'{path}[{i}]',review)
            elif 'items' in schema:review.add(path+' tuple items')
    elif type(v) in (int,float):
        if v<schema.get('minimum',-math.inf):fail('minimum')
        if v>schema.get('maximum',math.inf):fail('maximum')

def declared(obj,review,role=''):
    if isinstance(obj,str):
        if not obj.strip(): raise ValueError('Empty artifact path')
        yield role,obj
    elif isinstance(obj,list):
        for entry in obj:yield from declared(entry,review,role)
    elif isinstance(obj,dict):
        fields=[k for k in ('path','file','filename','relative_path') if k in obj and isinstance(obj[k],str)]
        if fields:
            yield role,obj[fields[0]]
        else:
            for k,x in obj.items():yield from declared(x,review,k)
    else:review.add('Check artifact field '+role)

def inspect_file(path,review):
    ext=path.suffix.lower()
    info={}
    if ext=='.pptx':
        from pptx import Presentation
        with zipfile.ZipFile(path) as z:
            if z.testzip():raise ValueError('PPTX archive CRC error')
        deck=Presentation(path)
        info['slides']=len(deck.slides)
        for page in deck.slides:
            for shape in page.shapes:
                if shape.shape_type==13: _=shape.image.blob
    elif ext=='.pdf':
        try:import pymupdf as fitz
        except ImportError:import fitz
        with fitz.open(path) as doc:
            if not doc.is_pdf or doc.needs_pass or not len(doc):raise ValueError('Unreadable PDF')
            if doc.is_repaired:review.add(path.name+' repaired by PDF reader')
            info['pages']=len(doc)
            for page in doc:
                if page.rect.is_empty:raise ValueError('Invalid PDF page size')
                page.get_pixmap(matrix=fitz.Matrix(64/page.rect.width,64/page.rect.height))
    elif ext in {'.png','.jpg','.jpeg','.webp'}:
        from PIL import Image
        with Image.open(path) as im:
            if im.format!={'.png':'PNG','.jpeg':'JPEG','.jpg':'JPEG','.webp':'WEBP'}[ext]:raise ValueError('Image extension mismatch')
            info['size']=list(im.size)
            im.verify()
        with Image.open(path) as im:im.load()
    elif ext=='.svg':
        svg=ET.parse(path).getroot()
        if svg.tag.split('}')[-1]!='svg':raise ValueError('Invalid SVG root')
        ids=[el.get('id') for el in svg.iter() if el.get('id')]
        if len(ids)!=len(set(ids)):raise ValueError('Duplicate SVG id')
        for el in svg.iter():
            if el.tag.split('}')[-1]=='image':
                link=el.get('href',el.get('{http://www.w3.org/1999/xlink}href',''))
                if not link.startswith(('data:','#')):review.add(path.name+' linked image '+link[:120])
    elif ext=='.json':load(path)
    elif ext in {'.md','.txt','.csv','.tsv'}:
        if not path.read_bytes().strip():raise ValueError('Blank text')
    else:review.add(path.name+' content not inspected')
    return info

def validate_result_contract(case_path,result_path,artifacts=None):
    case,result=load(case_path),load(result_path)
    cid=case.get("case_id")
    if not cid or result.get("case_id")!=cid:raise ValueError("case_id mismatch")
    review=set()
    spec=case.get("output_contract")
    if isinstance(spec,dict) and ('properties' in spec or 'required' in spec or spec.get('type')=='object'):
        check(spec,result,'result',review)
        mode='json_schema'
    else:
        names=spec.get('fields',spec) if isinstance(spec,dict) else spec
        if isinstance(names,(dict,list)) and all(isinstance(n,str) for n in names):
            missing=set(names)-result.keys()
            if missing:raise ValueError(f'Missing output_contract fields: {sorted(missing)}')
            mode='field_dict' if isinstance(names,dict) else 'field_list'
            review.add('Field presence only; check types and constraints')
        else:
            mode='manual_review_required'
            review.add('Review work order manually')
    root=result_path.resolve().parent
    files={}
    formats={'pptx','pdf','png','svg','jpg','jpeg','webp','csv','tsv','md','txt','json'}
    for role,rel in [*declared(result.get('artifacts',{}),review),*(('',n) for n in artifacts or [])]:
        f=(root/rel).resolve()
        if not f.is_relative_to(root) or not f.is_file() or f==result_path.resolve() or not f.stat().st_size:
            raise ValueError(f'Missing, empty or invalid output artifact: {rel}')
        if role.lower() in formats and f.suffix.lower()!='.'+role.lower():
            raise ValueError(f'{role} artifact has wrong extension: {rel}')
        if rel in files:continue
        try:info=inspect_file(f,review)
        except ImportError as e:
            review.add(f'{rel}: missing reader {e.name}')
            info={}
        except Exception as e:raise ValueError(f'{rel}: {e}') from e
        if 'slides' in info and 'slide_count' in result and role.lower()=='pptx' and info['slides']!=result['slide_count']:
            raise ValueError(f'{rel}: slide_count mismatch')
        digest=hashlib.sha256()
        with f.open('rb') as stream:
            for block in iter(lambda:stream.read(1048576),b''):digest.update(block)
        files[rel]=dict(info,bytes=f.stat().st_size,sha256=digest.hexdigest())
    if not files:review.add('No artifact files checked')
    return dict(status='review' if review else 'valid',case_id=cid,contract_mode=mode,checked_artifacts=files,manual_review=sorted(review))

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('case',type=Path)
    ap.add_argument('result',type=Path)
    ap.add_argument('artifacts',nargs='*')
    a=ap.parse_args()
    print(json.dumps(validate_result_contract(a.case,a.result,a.artifacts),indent=2,ensure_ascii=False))
