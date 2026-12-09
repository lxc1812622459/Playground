"""Render an evidence-checked figure profile using native SVG groups."""
import math
import re
from xml.etree import ElementTree as ET

from figure import draw as build, element, label, evidence as describe
from profile_name import PROFILE


def rectangle(box, size):
    x, y, w, h = box
    if not all(math.isfinite(v) for v in box) or min(w, h) <= 0 or min(x, y) < 0 or x+w > size[0] or y+h > size[1]:
        raise ValueError(f'Box outside canvas: {box}')


def draw(job, evidence, target):
    plan = job['diagram']
    size = plan.get('size', [1200, 720])
    entities = {n['id']: n for n in plan['nodes']}
    groups = {p['label']:p for p in plan.get('panels', [])}
    objects = []
    for panel in groups.values():
        rectangle(panel['box'], size)
    for i, node in enumerate(plan['nodes']):
        rectangle(node['box'], size)
        x,y,w,h = node['box']
        for other in plan['nodes'][:i]:
            a,b,c,d = other['box']
            if x<a+c and a<x+w and y<b+d and b<y+h:
                raise ValueError('Overlapping entity boxes: '+node['id']+' / '+other['id'])
        if 'panel' in node:
            a,b,c,d = groups[node['panel']]['box']
            if x<a or y<b+26 or x+w>a+c or y+h>b+d:
                raise ValueError('Entity leaves its assigned panel: '+node['id'])
        if PROFILE == 'pathway' and not node.get('entity_type'):
            raise ValueError('Identify each entity type')
        objects.append(dict(node))
    styles = {'flow':'flow','activates':'flow','inhibits':'inhibits','association':'association','binding':'association','transport':'flow','modification':'flow','sequence':'flow'}
    for i, edge in enumerate(plan['edges'], 1):
        kind = edge['kind']
        if kind not in styles or edge['from'] not in entities or edge['to'] not in entities:
            raise ValueError('Unknown relation or endpoint')
        if kind in ('binding', 'transport', 'modification') and not edge.get('label'):
            raise ValueError('Label this relation explicitly')
        if edge.get('points') and (len(edge['points']) < 2 or any(not (0 <= a <= size[0] and 0 <= b <= size[1]) for a,b in edge['points'])):
            raise ValueError('Invalid waypoints')
        objects.append(dict(edge, id=f'edge-{i}'))
    if any(obj['source'] not in evidence for obj in objects):
        raise ValueError('Unresolved entity or relation source')
    root = build(dict(plan, edges=[dict(e,kind=styles[e['kind']]) for e in plan['edges']]))
    for group in root.findall('{*}g'):
        for i, item in enumerate(group.findall('{*}text'), 1):
            item.set('id',f"{group.get('id')}-label-{i}")
    for i, key in enumerate(plan.get('comparisons', []), 1):
        x,y,w,h = key['box']
        rectangle(key['box'], size)
        rows = key['rows']
        unit = key['unit']
        if not rows or not unit.strip() or h < 35+len(rows)*23 or w < 300:
            raise ValueError('Reserved quantitative panel too small or lacks units')
        group = element(root,'g',id=f'measure-{i}')
        label(group,x+8,y+17,key['label'],16,font_weight='bold')
        values = []
        for row in rows:
            val = float(row['value'])
            quote = evidence[row['source']].get('quote','')
            tokens = re.findall(r'(?<![\w.])[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?',quote)
            if not math.isfinite(val) or val < 0 or val not in map(float,tokens) or unit not in quote or row['label'] not in quote:
                raise ValueError('Cannot bind quantitative mark to label, value and unit in one source excerpt')
            values.append(val)
        high = max(values) or 1
        for j,(row,val) in enumerate(zip(rows,values)):
            cy = y+35+23*j
            g = element(group,'g',id=f'measure-{i}-{j+1}')
            describe(g, row['source'])
            label(g,x+8,cy,row['label'],14)
            element(g,'rect',x=x+w*.36,y=cy-10,width=(w*.40)*val/high,height=9,fill='#256375')
            label(g,x+w-8,cy,f"{row['value']} {unit}",14,text_anchor='end')
            objects.append(dict(row,id=g.get('id'),unit=unit,baseline=0))
    from annotations import expand
    expand(root,plan,evidence,PROFILE,objects)
    ids = [e.get('id') for e in root.iter() if e.get('id')]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate SVG IDs')
    ET.ElementTree(root).write(target,encoding='utf-8',xml_declaration=True)
    return {'profile':PROFILE, 'elements':objects}
