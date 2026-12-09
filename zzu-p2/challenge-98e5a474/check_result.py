"""Check case_id, contract keys and declared files in the completed case result."""
import argparse
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def verify(schema,value,path):
    types={'object':dict,'array':list,'string':str,'number':(int,float),'integer':int,'boolean':bool,'null':type(None)}
    kind=schema.get('type')
    if isinstance(kind,str) and kind in types:
        if not isinstance(value,types[kind]) or kind in ('number','integer') and isinstance(value,bool):
            raise ValueError(f'{path} expected {kind}')
    if isinstance(value,dict):
        for field in schema.get('required',[]):
            if field not in value:
                raise ValueError(f'Missing {path}.{field}')
        for k,v in value.items():
            child=schema.get('properties',{}).get(k,{})
            if isinstance(child,dict):
                verify(child,v,path+'.'+k)
    if isinstance(value,list) and isinstance(schema.get('items'),dict):
        for i,v in enumerate(value):
            verify(schema['items'],v,f'{path}[{i}]')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('case',type=Path)
    ap.add_argument('result',type=Path)
    ap.add_argument('artifacts',nargs='+')
    a=ap.parse_args()
    case,result=read(a.case),read(a.result)
    if not case.get('case_id') or result.get('case_id')!=case['case_id']:
        raise ValueError('case_id missing or inconsistent')
    spec=case['output_contract']
    if isinstance(spec,dict) and ('properties' in spec or 'required' in spec):
        verify(spec,result,'result')
    elif isinstance(spec,dict):
        names=spec.get('fields',spec)
        if isinstance(names,dict):
            missing=set(names)-result.keys()
            if missing:
                raise ValueError(f'Missing contract keys {sorted(missing)}')
        elif isinstance(names,list) and all(isinstance(k,str) for k in names):
            if set(names)-result.keys():
                raise ValueError('Missing listed contract fields')
        else:
            raise ValueError('Inspect this contract representation manually')
    else:
        raise ValueError('Inspect this contract representation manually')
    root=a.result.resolve().parent
    for name in a.artifacts:
        file=(root/name).resolve()
        if not file.is_relative_to(root) or not file.is_file() or not file.stat().st_size:
            raise ValueError(f'Missing or invalid artifact: {name}')
    print('Checked case identity, recognized contract fields, and declared artifact files.')


if __name__=='__main__':
    main()
