"""Build synthetic materials for the installed profile; no official case content."""
import json
import sys
from pathlib import Path
from profile_name import PROFILE


def slides(root,j):
    import pymupdf
    from pptx import Presentation
    blank=Presentation()
    blank.save(root/'template.pptx')
    claim='Sample A retained 12 mg'
    detail='Sample B retained 8 mg under the same test condition.'
    doc=pymupdf.open()
    page=doc.new_page(width=400,height=220)
    page.insert_text((25,35),claim+'. '+detail,fontsize=9)
    page.insert_text((35,80),'Fig. 1   Retained mass (mg)',fontsize=11)
    page.draw_rect((36,100,156,113),fill=(.16,.42,.5))
    page.draw_rect((36,130,116,143),fill=(.36,.51,.55))
    page.insert_text((167,111),'A  12 mg')
    page.insert_text((167,141),'B   8 mg')
    doc.save(root/'paper.pdf')
    doc.close()
    j.update(base='template.pptx',slide_count=1,max_seconds=60,audience='materials seminar')
    j['evidence']={'mass':{'file':'paper.pdf','locator':{'page':1},'quote':claim}}
    p=dict(layout=[0,1],role='finding',claim=claim,sources=['mass'],notes='State the test condition; generalization to other conditions requires data.',seconds=45,required_labels=[claim],fields=[{'idx':0,'paragraphs':[claim]},{'idx':1,'paragraphs':[detail]}])
    j['evidence']['comparison']={'file':'paper.pdf','locator':{'page':1},'quote':detail}
    p['sources'].append('comparison')
    if PROFILE=='paper':
        j['evidence']['figure']={'file':'paper.pdf','locator':{'page':1,'box_pt':[23,57,260,155]},'observation':'Two labelled bars for measured mass.'}
        p['sources'].append('figure')
        p['fields'][1]={'idx':1,'crop_ref':'figure'}
    if PROFILE=='talk':
        p['qa']=[{'question':'Which comparison was held constant?','answer':detail,'source':'comparison'}]
    if PROFILE in ('edit','template'):
        original=Presentation()
        slide=original.slides.add_slide(original.slide_layouts[1])
        title=slide.shapes.title
        line=title.text_frame.paragraphs[0]
        line.add_run().text='Sample A retained '
        line.add_run().text='12 mg' if PROFILE=='template' else '21 mg'
        slide.placeholders[1].text=detail
        slide.notes_slide.notes_text_frame.text='Paired comparison in the same test.'
        if PROFILE=='edit':
            from pptx.util import Inches
            tab=slide.shapes.add_table(1,2,Inches(1),Inches(4),Inches(5),Inches(.5))
            tab.table.cell(0,0).text='Sample A'
            tab.table.cell(0,1).text='21 mg'
        original.save(root/'original.pptx')
        p.pop('fields')
        p.pop('notes')
        if PROFILE=='edit':
            j['base']='original.pptx'
            p.pop('layout')
            p.update(page=1,edits=[dict(shape_id=title.shape_id,before='retained 21',after='retained 12')])
            p['edits'].append(dict(shape_id=tab.shape_id,cell=[0,1],before='21 mg',after='12 mg'))
        else:
            p['transfer']={'file':'original.pptx','page':1,'map':[{'shape_id':title.shape_id,'idx':0},{'shape_id':slide.placeholders[1].shape_id,'idx':1}]}
    j['pages']=[p]


def graphics(root,j):
    data={
      'pathway':('Leaf water exchange',['Guard cell turgor','Stomatal opening','Water loss'],['turgor supports opening','opening permits water loss'],['cell state','pore state','process']),
      'schematic':('Optical measurement',['Light source','Sample cell','Detector'],['illuminates','transmits light to'],['source','cell','detector']),
      'abstract':('Retained mass in a synthetic comparison',['Two samples','Matched test','Mass retained'],['compare','weigh'],['question','method','finding'])}
    title,names,relations,types=data[PROFILE]
    lines=names+[f'{names[i]} {v} {names[i+1]}.' for i,v in enumerate(relations)]+['Group A retained 12 mg.','Group B retained 8 mg.']
    (root/'source.txt').write_text('\n'.join(lines),encoding='utf-8')
    j.update(mode='create',stem='demo',export={'width_mm':150,'dpi':180,'required_labels':names})
    j['evidence']={f'r{i}':{'file':'source.txt','locator':{'lines':[i,i]},'quote':text} for i,text in enumerate(lines,1)}
    plan={'title':title,'size':[820,390],'nodes':[],'edges':[],'panels':[],'legend':['Arrows follow the documented direction.']}
    for i,name in enumerate(names):
        x=20+270*i
        group=(['Question','Approach','Observation'] if PROFILE=='abstract' else ['Input','Intermediate','Output'])[i]
        plan['panels'].append(dict(label=group,box=[x,70,236,110]))
        plan['nodes'].append(dict(id=f'n{i}',box=[x+8,110,220,54],panel=group,label=name,entity_type=types[i],source=f'r{i+1}'))
    for i,relation in enumerate(relations):
        plan['edges'].append({'from':f'n{i}','to':f'n{i+1}','source':f'r{i+4}','kind':'flow','label':relation,'label_at':[258+i*270,202 if i==0 else 231]})
    if PROFILE=='abstract':
        plan['comparisons']=[dict(box=[60,241,690,96],label='Retained mass after matched test',unit='mg',rows=[dict(label='Group A',value=12,source='r6'),dict(label='Group B',value=8,source='r7')])]
    j['diagram']=plan


if __name__=='__main__':
    root=Path(sys.argv[1])
    root.mkdir(parents=True,exist_ok=True)
    job={'case_id':'synthetic-'+PROFILE,'uncertainties':[]}
    if PROFILE in ('paper','edit','template','talk'):
        slides(root,job)
    else:
        graphics(root,job)
    (root/'job.json').write_text(json.dumps(job,ensure_ascii=False,indent=2),encoding='utf-8')
