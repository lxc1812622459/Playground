"""Render an evidence-linked apparatus or workflow diagram with exact port routing."""
import argparse
import json
import re
from itertools import combinations, pairwise
from pathlib import Path
import xml.etree.ElementTree as ET

from figure import NS, element, label
from routing import between

STYLES = {
    'material': ('#155974', '', 'Material flow'),
    'energy': ('#805523', '12 3', 'Energy transfer'),
    'signal': ('#8a4930', '9 5', 'Signal or control'),
    'sequence': ('#3f4562', '2 4', 'Step order'),
}
IDENTIFIER = re.compile('[A-Za-z][A-Za-z0-9_-]*\\Z')


def source(item):
    locator = item['source']
    if not isinstance(locator, str) or not locator.strip():
        raise ValueError('Every component, port and connection requires a source locator')
    return locator


def intersects(first, second):
    x, y, width, height = first
    X, Y, W, H = second
    return x < X+W and X < x+width and y < Y+H and Y < y+height


def port_point(box, port):
    x, y, width, height = box
    fraction = port.get('position', .5)
    if not 0 <= fraction <= 1:
        raise ValueError('Port position must be within its component side')
    return {
        'left': (x, y+height*fraction), 'right': (x+width, y+height*fraction),
        'top': (x+width*fraction, y), 'bottom': (x+width*fraction, y+height),
    }[port['side']]


def axis_segment_hits_box(start, end, box):
    x, y, w, h = box
    x1, y1 = start
    x2, y2 = end
    if x1 == x2:
        return x < x1 < x+w and max(y1,y2) > y and min(y1,y2) < y+h
    if y1 == y2:
        return y < y1 < y+h and max(x1,x2) > x and min(x1,x2) < x+w
    raise ValueError('Route bends must define horizontal or vertical segments')


def stroke_path(parent, points, color, dash):
    if not dash:
        element(parent, 'polyline', points=' '.join(f'{x:g},{y:g}' for x,y in points), fill='none', stroke=color, stroke_width=2.5)
        return
    painted, gap = map(float, dash.split())
    commands = []
    for (x1,y1), (x2,y2) in pairwise(points):
        length = abs(x2-x1)+abs(y2-y1)
        ux, uy = (x2-x1)/length, (y2-y1)/length
        offset = 0
        while offset < length:
            end = min(offset+painted,length)
            commands.append(f'M{x1+ux*offset:g} {y1+uy*offset:g} L{x1+ux*end:g} {y1+uy*end:g}')
            offset += painted+gap
    element(parent, 'path', d=' '.join(commands), fill='none', stroke=color, stroke_width=2.5)


def render(plan):
    width, height = plan.get('size', [1060, 560])
    if not (400 <= width <= 3200 and 260 <= height <= 2400):
        raise ValueError('Canvas dimensions outside the supported range')
    components = {}
    ports = {}
    provenance = {'components': [], 'ports': [], 'connections': []}
    for item in plan['components']:
        key = item['id']
        if not IDENTIFIER.fullmatch(key) or key in components:
            raise ValueError(f'Invalid or duplicate component ID: {key}')
        x, y, w, h = item['box']
        if not (20 <= x < x+w <= width-20 and 66 <= y < y+h <= height-65 and w >= 75 and h >= 46):
            raise ValueError(f'Component outside available canvas or too small: {key}')
        components[key] = item
        provenance['components'].append({'id': f'component-{key}', 'source':source(item), 'label':item['label'], 'box':item['box']})
        for port in item.get('ports', []):
            address = f'{key}.{port["id"]}'
            if not IDENTIFIER.fullmatch(port['id']) or address in ports or port.get('direction') not in {'in','out','bidirectional'}:
                raise ValueError(f'Invalid or duplicate port: {address}')
            ports[address] = (port_point(item['box'], port), port, key)
            provenance['ports'].append({'id': f'port-{address}', 'source':source(port), 'side':port['side'], 'direction':port['direction'], 'coordinates':ports[address][0]})
    for first, second in combinations(components.values(), 2):
        if intersects(first['box'], second['box']):
            raise ValueError(f'Components overlap: {first["id"]}, {second["id"]}')

    root = ET.Element(f'{{{NS}}}svg', {'width':str(width), 'height':str(height), 'viewBox':f'0 0 {width} {height}', 'font-family':'Noto Sans, DejaVu Sans, sans-serif'})
    element(root, 'rect', width=width, height=height, fill='#fff')
    label(root, 22, 40, plan['title'], 26, font_weight='bold')
    used, connection_ids = set(), set()
    for edge in plan['connections']:
        key = edge['id']
        if not IDENTIFIER.fullmatch(key) or key in connection_ids:
            raise ValueError(f'Invalid or duplicate connection ID: {key}')
        connection_ids.add(key)
        start, origin, origin_key = ports[edge['from']]
        end, destination, destination_key = ports[edge['to']]
        if origin['direction'] == 'in' or destination['direction'] == 'out':
            raise ValueError(f'Connection runs against declared port directions: {key}')
        color, dash, _ = STYLES[edge['kind']]
        used.add(edge['kind'])
        via = edge.get('via', [])
        if edge.get('auto_route') and 'via' not in edge:
            via = between(start,end,origin['side'],destination['side'],[item['box'] for item in components.values()],(width,height))
        points = [start, *map(tuple, via), end]
        if any(not (15 <= x <= width-15 and 54 <= y <= height-59) for x,y in points):
            raise ValueError(f'Waypoint outside drawing area: {key}')
        for point, next_point in pairwise(points):
            if point == next_point or (point[0] != next_point[0] and point[1] != next_point[1]):
                raise ValueError(f'Invalid orthogonal segment: {key}')
            for item in components.values():
                if axis_segment_hits_box(point,next_point,item['box']):
                    raise ValueError(f'Connection {key} crosses component {item["id"]}')
        group = element(root, 'g', id=f'link-{key}', data_from=edge['from'], data_to=edge['to'], data_kind=edge['kind'])
        element(group, 'desc').text = source(edge)
        stroke_path(group, points, color, dash)
        x, y = end
        prev_x, prev_y = points[-2]
        distance = abs(x-prev_x)+abs(y-prev_y)
        ux,uy = (x-prev_x)/distance,(y-prev_y)/distance
        bx,by = x-11*ux,y-11*uy
        element(group, 'polygon', points=f'{x},{y} {bx-5*uy},{by+5*ux} {bx+5*uy},{by-5*ux}', fill=color)
        if edge.get('label'):
            tx, ty = edge['label_at']
            if not (30 <= tx <= width-30 and 58 <= ty <= height-60):
                raise ValueError(f'Connection label outside drawing area: {key}')
            label(group, tx, ty, edge['label'], 14, color, text_anchor='middle')
        provenance['connections'].append({'id':f'link-{key}', 'from':edge['from'], 'to':edge['to'], 'source':source(edge), 'kind':edge['kind'], 'route':points, 'label':edge.get('label')})
    for key, item in components.items():
        x,y,w,h = item['box']
        group = element(root, 'g', id=f'component-{key}')
        element(group, 'desc').text = source(item)
        element(group, 'rect', x=x, y=y, width=w, height=h, rx=9, fill='#eef5f8', stroke='#446679', stroke_width=1.6)
        lines = item['label'].split('\n')
        size = item.get('font_size', 17)
        if len(lines)*size*1.24 > h-11:
            raise ValueError(f'Label too tall for {key}')
        for index,line in enumerate(lines):
            label(group, x+w/2, y+h/2+(index-(len(lines)-1)/2)*size*1.24+size*.34, line, size, text_anchor='middle', id=f'label-{key}-{index+1}')
    for address, (point, port, _) in ports.items():
        group = element(root, 'g', id=f'port-{address}')
        element(group, 'desc').text = source(port)
        if port.get('visible', True):
            x,y = point
            element(group, 'circle', cx=x, cy=y, r=3.5, fill='#fff', stroke='#2a4d60', stroke_width=1.4)
    element(root,'line', x1=22, y1=height-49, x2=width-22, y2=height-49, stroke='#d3dfe8')
    legend = [(color, dash, plan.get('legend', {}).get(kind, name)) for kind, (color, dash, name) in STYLES.items() if kind in used]
    for index, (color,dash,name) in enumerate(legend):
        x = 26 + index*(width-52)/len(legend)
        stroke_path(root, [(x,height-24),(x+26,height-24)], color, dash)
        label(root,x+33,height-19,name,12,color)
    return root, provenance


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path)
    parser.add_argument('out',type=Path)
    args=parser.parse_args()
    root, data=render(json.loads(args.plan.read_text(encoding='utf-8')))
    args.out.parent.mkdir(parents=True,exist_ok=True)
    ET.ElementTree(root).write(args.out,encoding='utf-8',xml_declaration=True)
    args.out.with_suffix('.sources.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__ == '__main__':
    main()
