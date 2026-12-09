"""Build editable SVGs or apply checked, bounded edits to an existing SVG."""
import argparse
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

NS = 'http://www.w3.org/2000/svg'
ET.register_namespace('', NS)


def element(parent, tag, **attributes):
    return ET.SubElement(parent, f'{{{NS}}}{tag}', {k.replace('_', '-'): str(v) for k, v in attributes.items()})


def label(parent, x, y, text, size=18, color='#182837', **attributes):
    item = element(parent, 'text', x=x, y=y, fill=color, font_size=size, **attributes)
    item.text = text
    return item


def evidence(parent, source):
    if not isinstance(source, str) or not source.strip():
        raise ValueError('Supply a concrete source locator for each scientific item')
    element(parent, 'desc').text = source


def draw(plan):
    width, height = plan.get('size', [1200, 720])
    if not (300 <= width <= 4000 and 240 <= height <= 4000):
        raise ValueError('Invalid canvas dimensions')
    root = ET.Element(f'{{{NS}}}svg', width=str(width), height=str(height), viewBox=f'0 0 {width} {height}', attrib={'font-family': 'Noto Sans, DejaVu Sans, sans-serif'})
    element(root, 'rect', width=width, height=height, fill='#ffffff')
    label(root, 34, 43, plan['title'], 26, font_weight='bold')
    for panel in plan.get('panels', []):
        x, y, w, h = panel['box']
        element(root, 'rect', x=x, y=y, width=w, height=h, rx=9, stroke='#c8d4dc', fill='#f7fafc')
        label(root, x + 14, y + 23, panel['label'], 15, font_weight='bold')
    nodes = {item['id']: item for item in plan['nodes']}
    if len(nodes) != len(plan['nodes']) or any(key.startswith('edge-') for key in nodes):
        raise ValueError('Node IDs must be unique and cannot start with edge-')
    for node in nodes.values():
        x, y, w, h = node['box']
        if x < 0 or y < 58 or w <= 0 or h <= 0 or x + w > width or y + h > height:
            raise ValueError(f'Node outside content area: {node["id"]}')
    for index, edge in enumerate(plan['edges'], 1):
        origin, destination = nodes[edge['from']]['box'], nodes[edge['to']]['box']
        x, y, w, h = origin
        X, Y, W, H = destination
        dx, dy = X + W / 2 - x - w / 2, Y + H / 2 - y - h / 2
        if not (dx or dy) and not edge.get('points'):
            raise ValueError('A loop requires explicit waypoints')
        if abs(dx) / w >= abs(dy) / h:
            start, end = (x+w, y+h/2), (X, Y+H/2)
            if dx < 0:
                start, end = (x, y+h/2), (X+W, Y+H/2)
        else:
            start, end = (x+w/2, y+h), (X+W/2, Y)
            if dy < 0:
                start, end = (x+w/2, y), (X+W/2, Y+H)
        points = edge.get('points') or [start, end]
        group = element(root, 'g', id=f'edge-{index}', data_from=edge['from'], data_to=edge['to'])
        evidence(group, edge['source'])
        kind = edge.get('kind', 'flow')
        attrs = {}
        if edge.get('uncertain') or kind == 'association':
            attrs['stroke_dasharray'] = '7 5'
        element(group, 'polyline', points=' '.join(f'{a},{b}' for a,b in points), fill='none', stroke='#36576b', stroke_width=2, **attrs)
        if kind != 'association':
            end_x, end_y = points[-1]
            prev_x, prev_y = next((px, py) for px, py in reversed(points[:-1]) if (px, py) != (end_x, end_y))
            length = math.hypot(end_x-prev_x, end_y-prev_y)
            ux, uy = (end_x-prev_x)/length, (end_y-prev_y)/length
            offset = 3 if kind == 'inhibits' else 12
            bx, by = end_x-ux*offset, end_y-uy*offset
            left, right = (bx-uy*5, by+ux*5), (bx+uy*5, by-ux*5)
            if kind == 'inhibits':
                element(group, 'line', x1=left[0], y1=left[1], x2=right[0], y2=right[1], stroke='#36576b', stroke_width=3)
            else:
                element(group, 'polygon', points=f'{end_x},{end_y} {left[0]},{left[1]} {right[0]},{right[1]}', fill='#36576b')
        if edge.get('label'):
            lx, ly = edge.get('label_at', [(points[0][0] + points[-1][0])/2, (points[0][1] + points[-1][1])/2 - 8])
            label(group, lx, ly, edge['label'], 15, text_anchor='middle')
    for key, node in nodes.items():
        x, y, w, h = node['box']
        group = element(root, 'g', id=key)
        evidence(group, node['source'])
        element(group, 'rect', x=x, y=y, width=w, height=h, rx=7, fill=node.get('fill', '#e2eff3'), stroke='#5d7a89', stroke_width=1.3)
        lines = node['label'].split('\n')
        size = node.get('font_size', 17)
        if len(lines)*size*1.25 > h - 8:
            raise ValueError(f'Text exceeds node height: {key}')
        for i, line in enumerate(lines):
            label(group, x+w/2, y+h/2+size*.34+(i-(len(lines)-1)/2)*size*1.25, line, size, text_anchor='middle')
    for i, line in enumerate(plan.get('legend', [])):
        label(root, 34, height - 22 - (len(plan['legend'])-1-i)*18, line, 14)
    return root


def edit(svg, changes):
    tree = ET.parse(svg, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True)))
    root = tree.getroot()
    index = {}
    for item in root.iter():
        if item.get('id'):
            index.setdefault(item.get('id'), []).append(item)
    for change in changes:
        matches = index.get(change['id'], [])
        if len(matches) != 1:
            raise ValueError(f'Expected one element matching {change["id"]}')
        item = matches[0]
        if change['field'] == 'text' and not len(item) and item.tag in {f'{{{NS}}}text', f'{{{NS}}}tspan'}:
            if (item.text or '') != change['before']:
                raise ValueError('Text precondition failed')
            item.text = change['after']
        elif change['field'] in {'fill', 'stroke', 'stroke-width', 'font-size', 'x', 'y', 'transform', 'd', 'points'}:
            field = change['field']
            if item.get(field) != change['before']:
                raise ValueError(f'Attribute precondition failed: {field}')
            item.set(field, change['after'])
        else:
            raise ValueError('Unsupported edit; use a source-aware editor for this change')
    return root


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--edit', type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text(encoding='utf-8'))
    if args.edit and args.edit.resolve() == args.output.resolve():
        parser.error('Write edits to a separate file')
    root = edit(args.edit, plan['changes']) if args.edit else draw(plan)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(args.output, encoding='utf-8', xml_declaration=True)


if __name__ == '__main__':
    main()
