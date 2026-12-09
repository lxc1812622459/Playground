"""Read back native slides, verify requested facts and write a speaker sheet when requested."""
import json
from pathlib import Path
from pptx import Presentation
from evidence import normalize


def readback(job,record,pages,native,doc):
    deck=Presentation(native)
    lines=[]
    elapsed=0
    for p,item in zip(pages,record['pages'],strict=True):
        number=item['page']
        slide=deck.slides[number-1]
        text=normalize(doc[number-1].get_text())
        notes=(slide.notes_slide.notes_text_frame.text if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None else '')
        facts=[]
        for fact in p.get('facts',[]):
            key=fact['source']
            literal=normalize(fact['literal'])
            if key not in p['sources'] or not literal:
                raise ValueError('Every checked fact needs a page evidence key and literal')
            ref=record['evidence'][key]
            if literal not in normalize(ref.get('quote','')) or literal not in text:
                raise ValueError(f'Page {number}: fact missing from source excerpt or rendered page: {literal}')
            facts.append(dict(source=key,literal=literal))
        refs=[]
        for key in p['sources']:
            r=record['evidence'][key]
            refs.append({'key':key,'file':r['file'],'locator':r['locator']})
        seconds=p.get('seconds') or 0
        item.update(facts_checked=facts,source_locations=refs,notes=notes,start_second=elapsed,end_second=elapsed+seconds)
        elapsed+=seconds
        lines.append(f"## {number}. {p['claim']}")
        if seconds:
            lines.append(f"{item['start_second']}–{elapsed} s")
        if p.get('role'):
            lines.append(p['role'])
        if notes:
            lines.append(notes)
        if p.get('transition'):
            lines.append(p['transition'])
        lines.extend(f"{r['key']} · {r['file']} · {json.dumps(r['locator'],ensure_ascii=False)}" for r in refs)
        lines.append('')
    record['planned_seconds']=elapsed
    record['timed_pages']=sum(bool(p.get('seconds')) for p in pages)
    if job.get('speaker_sheet'):
        return '\n\n'.join(lines)
