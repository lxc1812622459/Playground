"""Render editable, source-traceable charts from CSV, TSV, or XLSX tables."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import is_color_like
from matplotlib.lines import Line2D


def number(row, field, line):
    try:
        value = float(row[field])
        if not isinstance(row[field], bool) and math.isfinite(value):
            return value
    except (KeyError, ValueError, TypeError):
        pass
    raise ValueError(f'Expected finite number at source row {line}, field {field}')


def rows(path, config, required):
    """Yield data and exact source coordinates without dropping missing rows."""
    if path.suffix.lower() == '.xlsx':
        from openpyxl import load_workbook

        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            sheet = workbook[config['sheet']]
            header_row = config.get('header_row', 1)
            stream = iter(sheet.iter_rows(min_row=header_row, values_only=True))
            fields = next(stream, ())
            selected = {value: index for index, value in enumerate(fields) if value in required}
            if selected.keys() != required or any(fields.count(field) != 1 for field in required):
                raise ValueError('Missing or duplicate mapped headers in XLSX sheet')
            for line, values in enumerate(stream, header_row + 1):
                if all(value is None for value in values):
                    continue
                yield line, {field: values[index] for field, index in selected.items()}
        finally:
            workbook.close()
        return
    delimiter = config.get('delimiter', '\t' if path.suffix.lower() == '.tsv' else ',')
    with path.open(encoding='utf-8-sig', newline='') as source:
        reader = csv.DictReader(source, delimiter=delimiter)
        fields = reader.fieldnames or []
        if len(fields) != len(set(fields)) or not required.issubset(fields):
            raise ValueError('Missing or duplicate headers in source table')
        for row in reader:
            if None in row:
                raise ValueError(f'Unexpected extra cells at source line {reader.line_num}')
            yield reader.line_num, row


def error_span(row, line, y, symmetric, bounds, mode):
    if bounds:
        low, high = (number(row, field, line) for field in bounds)
        lower, upper = (y-low, high-y) if mode == 'bounds' else (low, high)
    elif symmetric:
        lower = upper = number(row, symmetric, line)
    else:
        return None
    if not (0 <= lower < math.inf and 0 <= upper < math.inf):
        raise ValueError(f'Invalid uncertainty range at source row {line}')
    return lower, upper


def plot_panel(ax, table, config, panel):
    kind = config['kind']
    x_field, y_field = config['x'], config['y']
    category = config.get('x_categorical', kind == 'bar')
    group = config.get('series')
    error = config.get('error')
    bounds = config.get('error_fields')
    mode = config.get('error_mode', 'bounds')
    if kind not in {'line', 'scatter', 'bar'}:
        raise ValueError('kind must be line, scatter, or bar')
    if bounds is not None and (error or not isinstance(bounds, list) or len(bounds) != 2 or mode not in {'bounds', 'magnitudes'}):
        raise ValueError('Use either error or two error_fields with error_mode bounds or magnitudes')
    if (error or bounds) and not config.get('error_definition'):
        raise ValueError('error_definition is required when plotting error bars')
    if table.suffix.lower() not in {'.csv', '.tsv', '.xlsx'}:
        raise ValueError('Input table must be CSV, TSV or XLSX')
    count_field = config.get('sample_count')
    required = {f for f in [x_field, y_field, group, error, count_field, *(bounds or [])] if f}
    series, trace, labels = {}, [], {}
    for line, row in rows(table, config, required):
        if any(row[f] is None or not str(row[f]).strip() for f in required):
            raise ValueError(f'Missing mapped value at source row {line}')
        x_value = str(row[x_field]) if category else number(row, x_field, line)
        x = labels.setdefault(x_value, len(labels)) if category else x_value
        y = number(row, y_field, line)
        sample_count = number(row, count_field, line) if count_field else None
        if sample_count is not None and (sample_count < 1 or not sample_count.is_integer()):
            raise ValueError(f'Invalid sample count at source row {line}')
        name = str(row[group]) if group else None
        span = error_span(row, line, y, error, bounds, mode)
        series.setdefault(name, []).append((x, y, span, line, x_value, sample_count))
    if not series:
        raise ValueError('No data rows')
    order = config.get('series_order', list(series))
    if len(order) != len(series) or set(order) != set(series):
        raise ValueError('series_order must name every input series exactly once')
    if 'category_order' in config:
        order_x = config['category_order']
        if not category or len(order_x) != len(labels) or set(order_x) != set(labels):
            raise ValueError('category_order must name every categorical value exactly once')
        labels = {value: index for index, value in enumerate(order_x)}
        series = {key: [(labels[value], y, e, line, value, n) for _, y, e, line, value, n in entries] for key, entries in series.items()}
    colors = ['#205c91', '#af4c28', '#337053', '#784a88', '#584b2c']
    x_positions = sorted({entry[0] for entries in series.values() for entry in entries})
    spacing = min((b-a for a,b in zip(x_positions, x_positions[1:])), default=1)
    width = config.get('bar_width', .76 * spacing) / len(series)
    if kind == 'bar' and (not math.isfinite(width) or width <= 0 or len(series)*width > spacing):
        raise ValueError('Bar widths must be finite, positive and not cause neighboring category overlap')
    styles = config.get('series_styles', {})
    if set(styles) - set(series):
        raise ValueError('Configured series style has no corresponding source series')
    y_limits = config.get('ylim')
    extent = [(y-e[0], y+e[1]) if e else (y,y) for entries in series.values() for _,y,e,_,_,_ in entries]
    if config.get('yscale', 'linear') not in {'linear', 'log'}:
        raise ValueError('yscale must be linear or log')
    if config.get('yscale') == 'log':
        if kind == 'bar' or any(a <= 0 for a, _ in extent) or (y_limits and y_limits[0] <= 0):
            raise ValueError('Logarithmic y requires positive data and error endpoints and a non-bar chart')
        ax.set_yscale('log')
    if y_limits:
        lower, upper = y_limits
        if not lower < upper or any(a < lower or b > upper for a,b in extent) or (kind == 'bar' and not lower <= 0 <= upper):
            raise ValueError('Requested axis bounds cut off data, error bars or the bar baseline')
        ax.set_ylim(lower, upper)
    legend_handles = []
    prefix = f'{panel}-' if panel else ''
    for index, name in enumerate(order):
        entries = series[name]
        if kind == 'line' and not category:
            entries = sorted(entries, key=lambda item: item[0])
        x, y, e, lines, x_values, counts = zip(*entries)
        style = styles.get(name, {})
        color = style.get('color', colors[index % len(colors)])
        if not is_color_like(color):
            raise ValueError(f'Invalid series color for {name}')
        if kind == 'bar':
            if len(x) != len(set(x)):
                raise ValueError(f'Multiple observations per bar in series {name}')
            x = [v + (index - (len(series)-1)/2) * width for v in x]
            bars = ax.bar(x, y, width=width, color=color, label=name, hatch=style.get('hatch', ('', '//', '..', 'xx', '\\\\')[index % 5]))
            legend_handles.append(bars)
            for patch, line in zip(bars, lines):
                patch.set_gid(f'{prefix}row-{line}')
        else:
            marker = style.get('marker', ('o','s','^','D','v')[index % 5])
            line_style = style.get('line', ('-', '--', ':', '-.')[index % 4]) if kind == 'line' else 'none'
            legend_handles.append(Line2D([], [], color=color, marker=marker, linestyle=line_style, label=name))
            for xx, yy, line in zip(x, y, lines):
                point = ax.plot(xx, yy, linestyle='none', marker=marker, color=color)[0]
                point.set_gid(f'{prefix}row-{line}')
            if kind == 'line':
                ax.plot(x, y, color=color, linestyle=line_style, zorder=1)[0].set_gid(f'{prefix}series-{index+1}')
        for xx, yy, span, line, original_x, count in zip(x, y, e, lines, x_values, counts):
            error_ids = []
            if span:
                bars = ax.errorbar(xx, yy, yerr=[[span[0]], [span[1]]], fmt='none', ecolor=color if kind != 'bar' else '#263238', capsize=3, zorder=3)
                for component, artist in enumerate((*bars.lines[1], *bars.lines[2]), 1):
                    element_id = f'{prefix}row-{line}-error-{component}'
                    artist.set_gid(element_id)
                    error_ids.append(element_id)
            trace.append({'svg_element': f'{prefix}row-{line}', 'error_elements': error_ids, 'row': line, 'csv_line_end': line if table.suffix.lower() != '.xlsx' else None, 'sheet': config.get('sheet'), 'series': name, 'fields': {'x': x_field, 'y': y_field, 'series': group, 'error': bounds or error, 'sample_count': config.get('sample_count')}, 'x': original_x, 'y': yy, 'sample_count': count, 'error': span[0] if error else span, 'error_interval': [yy - span[0], yy + span[1]] if span else None})
    title = ' · '.join(text for text in (panel, config.get('title')) if text)
    ax.set(xlabel=config['xlabel'], ylabel=config['ylabel'], title=title)
    if category:
        ax.set_xticks(list(labels.values()), list(labels), rotation=config.get('x_rotation', 0))
    if group:
        ax.legend(handles=legend_handles, loc=config.get('legend_location', 'best'), frameon=False)
    ax.grid(axis='y', alpha=.2)
    ax.set_axisbelow(True)
    return trace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('table', type=Path)
    parser.add_argument('config', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding='utf-8'))
    panels = config.get('panels', [config])
    if not 1 <= len(panels) <= 12:
        parser.error('A figure requires between 1 and 12 panels')
    columns = config.get('columns', min(2, len(panels)))
    if not 1 <= columns <= len(panels):
        parser.error('Invalid panel column count')
    row_count = math.ceil(len(panels) / columns)
    matplotlib.rcParams.update({'svg.fonttype': 'none', 'pdf.fonttype': 42, 'font.family': config.get('font', 'DejaVu Sans'), 'axes.spines.top': False, 'axes.spines.right': False})
    fig, axes = plt.subplots(row_count, columns, squeeze=False, figsize=config.get('inches', [7 * columns, 4.5 * row_count]), layout='constrained')
    trace, maps, footnotes = [], [], []
    for index, (ax, panel_config) in enumerate(zip(axes.flat, panels)):
        panel = chr(ord('A')+index) if len(panels) > 1 else ''
        table = args.config.parent / panel_config['table'] if 'table' in panel_config else args.table
        marks = plot_panel(ax, table, panel_config, panel)
        trace.extend(marks)
        maps.append({'panel': panel or None, 'dataset': table.name, 'source_path': panel_config.get('table', table.name), 'sha256': hashlib.sha256(table.read_bytes()).hexdigest(), 'field_map': panel_config, 'marks': len(marks)})
        if panel_config.get('error_definition'):
            footnotes.append(f'{panel}: {panel_config["error_definition"]}' if panel else panel_config['error_definition'])
    for ax in list(axes.flat)[len(panels):]:
        fig.delaxes(ax)
    if len(panels) > 1 and config.get('title'):
        fig.suptitle(config['title'])
    if footnotes:
        fig.supxlabel('Error bars: ' + ' | '.join(footnotes), fontsize=9)
    args.output.mkdir(parents=True, exist_ok=True)
    for ext in ('svg', 'pdf', 'png'):
        fig.savefig(args.output / f'chart.{ext}', dpi=config.get('dpi', 300))
    plt.close(fig)
    provenance = {'panels': maps, 'field_map': config, 'marks': trace}
    if len(panels) == 1:
        provenance.update({key: maps[0][key] for key in ('dataset', 'sha256')})
    (args.output / 'chart-sources.json').write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
