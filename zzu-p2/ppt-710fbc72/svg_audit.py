"""Apply or independently verify specified edits to an existing SVG."""
import argparse
import hashlib
import json
from pathlib import Path

from lxml import etree


SVG = '{http://www.w3.org/2000/svg}'
STYLE = {'fill', 'stroke', 'stroke-width', 'stroke-dasharray', 'opacity', 'font-size', 'font-family', 'font-weight'}
POSITION = {'x', 'y', 'dx', 'dy', 'transform', 'd', 'points', 'x1', 'y1', 'x2', 'y2', 'cx', 'cy', 'width', 'height'}


def parse(path):
    parser = etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True, remove_blank_text=False)
    tree = etree.parse(str(path), parser)
    if tree.getroot().tag != SVG + 'svg' or tree.docinfo.internalDTD and tree.docinfo.internalDTD.entities():
        raise ValueError('Expected SVG without custom XML entities')
    return tree


def apply(tree, changes, geometry):
    changed = set()
    for change in changes:
        key, field = change['id'], change['field']
        if (key, field) in changed:
            raise ValueError(f'Repeated change: {key}/{field}')
        changed.add((key, field))
        matches = tree.xpath('//*[@id=$id]', id=key)
        if len(matches) != 1:
            raise ValueError(f'Expected exactly one SVG element with ID {key}')
        item = matches[0]
        if field == 'text' and item.tag in {SVG + 'text', SVG + 'tspan'} and not len(item):
            if (item.text or '') != change['before']:
                raise ValueError(f'Old text does not match for {key}')
            item.text = change['after']
        elif field in STYLE or geometry and field in POSITION:
            if item.get(field) != change['before']:
                raise ValueError(f'Old {field} does not match for {key}')
            item.set(field, change['after'])
        elif field.startswith('style:') and field[6:] in STYLE:
            prop = field[6:]
            source_style = item.get('style', '')
            if any(c in source_style for c in ('(', '"', "'", '\\')) or any(c in change['after'] for c in (';', ':')):
                raise ValueError('Use a CSS-aware editor for complex style declarations')
            declarations = dict(part.strip().split(':', 1) for part in source_style.split(';') if part.strip())
            if declarations.get(prop, '').strip() != change['before']:
                raise ValueError(f'Old style {prop} does not match for {key}')
            declarations[prop] = change['after']
            item.set('style', ';'.join(f'{name}:{value}' for name, value in declarations.items()))
        else:
            raise ValueError(f'Unsupported or unapproved field: {field}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('changes', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--allow-geometry', action='store_true')
    args = parser.parse_args()
    if args.source.resolve() == args.candidate.resolve():
        parser.error('Use a distinct path for the edited SVG')
    changes = json.loads(args.changes.read_text(encoding='utf-8'))['changes']
    if not changes:
        parser.error('Supply at least one intended change')
    expected = parse(args.source)
    apply(expected, changes, args.allow_geometry)
    if args.apply:
        args.candidate.parent.mkdir(parents=True, exist_ok=True)
        expected.write(str(args.candidate), encoding='UTF-8', xml_declaration=True)
    actual = parse(args.candidate)
    if etree.tostring(expected, method='c14n', with_comments=True) != etree.tostring(actual, method='c14n', with_comments=True):
        raise ValueError('Candidate differs from the exact allowed changes')
    print(json.dumps({'status':'verified', 'input_sha256':hashlib.sha256(args.source.read_bytes()).hexdigest(), 'output_sha256':hashlib.sha256(args.candidate.read_bytes()).hexdigest(), 'verified_changes':changes}, ensure_ascii=False))


if __name__ == '__main__':
    main()
