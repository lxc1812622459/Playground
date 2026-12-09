"""Add source-linked annotations and check that drawn edges meet their endpoints."""
import math
import re
from figure import NS, element, label, evidence as describe


def expand(svg,plan,refs,profile,objects):
    by_id={e.get('id'):e for e in svg.iter() if e.get('id')}
    nodes={n['id']:n for n in plan['nodes']}
    width,height=plan.get('size',[1200,720])
    def anchor(p,box):
        x,y,w,h=box
        px,py=p
        return x-1<=px<=x+w+1 and y-1<=py<=y+h+1 and min(abs(px-x),abs(px-x-w),abs(py-y),abs(py-y-h))<=1
    for i,edge in enumerate(plan['edges'],1):
        group=by_id[f'edge-{i}']
        seq=group.find('{*}polyline').get('points')
        points=[tuple(map(float,p.split(','))) for p in seq.split()]
        if not anchor(points[0],nodes[edge['from']]['box']) or not anchor(points[-1],nodes[edge['to']]['box']):
            raise ValueError('Edge does not meet the declared endpoints: '+group.get('id'))
        group.set('data-relation',edge['kind'])
        group.set('data-evidence',edge['source'])
    for n in nodes.values():
        g=by_id[n['id']]
        g.set('data-evidence',n['source'])
        if profile=='pathway':
            g.set('data-entity-type',n['entity_type'])
            if n.get('panel'):
                g.set('data-panel',n['panel'])
            if n.get('compartment'):
                g.set('data-compartment',n['compartment'])
    for i,note in enumerate(plan.get('annotations',[]),1):
        ref=refs[note['source']]
        x,y=note['at']
        lines=note['lines']
        size=note.get('font_size',16)
        if not lines or not 8<=size<=64 or not 0<=x<width or not size<=y<=height-size*(len(lines)-1)*1.3:
            raise ValueError('Annotation outside canvas or empty')
        group=element(svg,'g',id=f'annotation-{i}',data_role=note['role'],data_evidence=note['source'])
        describe(group,note['source'])
        for j,line in enumerate(lines):
            label(group,x,y+j*size*1.25,line,size,id=f'annotation-{i}-line-{j+1}')
        for literal in note.get('source_literals',[]):
            if literal not in ref.get('quote','') or literal not in ' '.join(lines):
                raise ValueError('Annotation literal differs from source or displayed text')
        objects.append(dict(note,id=group.get('id')))
    for i,bar in enumerate(plan.get('scale_bars',[]),1):
        # Calibration applies only to an explicitly calibrated, uniformly scaled panel.
        ref=refs[bar['source']]
        x,y=bar['at']
        units=bar['units']
        span=bar['value']*bar['canvas_units_per_unit']
        if not all(math.isfinite(v) and v>0 for v in [bar['value'],bar['canvas_units_per_unit'],span]):
            raise ValueError('Scale calibration must be positive')
        if not (0<=x<=width-span and 22<=y<=height-4):
            raise ValueError('Scale outside figure')
        citation=ref.get('quote','')
        source_factor=bar.get('source_units_per_unit',bar['canvas_units_per_unit'])
        resize=bar.get('resize_ratio',1)
        numbers=[float(v) for v in re.findall(r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?',citation)]
        if not bar.get('calibration_note') or units not in citation or source_factor not in numbers:
            raise ValueError('Supply source units and explain the panel calibration')
        if source_factor<=0 or resize<=0 or not math.isclose(source_factor*resize,bar['canvas_units_per_unit']):
            raise ValueError('Scale calibration differs from source factor and resize ratio')
        group=element(svg,'g',id=f'scale-{i}',data_evidence=bar['source'])
        describe(group,bar['source']+' | '+bar['calibration_note'])
        element(group,'line',x1=x,y1=y,x2=x+span,y2=y,stroke='#182837',stroke_width=3)
        label(group,x+span/2,y-6,f"{bar['value']} {units}",14,text_anchor='middle')
        objects.append(dict(bar,id=group.get('id'),canvas_length=span))
