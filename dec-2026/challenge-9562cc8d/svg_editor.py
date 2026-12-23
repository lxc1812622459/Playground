"""Source-preserving SVG inspector, surgical patcher, and before/after visual diff generator."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

from lxml import etree

SVG_NS = "http://www.w3.org/2000/svg"
SVG = f"{{{SVG_NS}}}"

STYLE_ATTRS = {
    "fill", "stroke", "stroke-width", "stroke-dasharray", "stroke-opacity",
    "fill-opacity", "opacity", "font-size", "font-family", "font-weight",
    "text-anchor", "visibility", "display",
}
GEOMETRY_ATTRS = {
    "x", "y", "dx", "dy", "transform", "d", "points",
    "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry",
    "width", "height", "viewBox",
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_svg(path: Path) -> etree._ElementTree:
    parser = etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True, remove_blank_text=False)
    tree = etree.parse(str(path), parser)
    root = tree.getroot()
    if root.tag != SVG + "svg":
        raise ValueError(f"Expected root <svg> in namespace {SVG_NS}, got {root.tag}")
    if tree.docinfo.internalDTD and tree.docinfo.internalDTD.entities():
        raise ValueError("Custom XML entities are disallowed for safety")
    return tree


def _split_css_declarations(style_str: str) -> list[tuple[str, str]]:
    """Parse CSS inline style string safely, respecting quoted strings and url(...)."""
    items: list[tuple[str, str]] = []
    buf: list[str] = []
    in_quote: str | None = None
    paren_depth = 0
    for ch in style_str:
        if in_quote:
            buf.append(ch)
            if ch == in_quote:
                in_quote = None
        elif ch in {"'", '"'}:
            in_quote = ch
            buf.append(ch)
        elif ch == "(":
            paren_depth += 1
            buf.append(ch)
        elif ch == ")" and paren_depth > 0:
            paren_depth -= 1
            buf.append(ch)
        elif ch == ";" and paren_depth == 0:
            part = "".join(buf).strip()
            buf = []
            if ":" in part:
                k, v = part.split(":", 1)
                items.append((k.strip(), v.strip()))
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if ":" in tail:
        k, v = tail.split(":", 1)
        items.append((k.strip(), v.strip()))
    return items


def _serialize_css(items: list[tuple[str, str]]) -> str:
    return "; ".join(f"{k}: {v}" for k, v in items)


def _get_full_text(el: etree._Element) -> str:
    return "".join(el.itertext())


def _set_text_preserving_tspan(el: etree._Element, before: str, after: str) -> None:
    current = _get_full_text(el)
    if current != before and current.strip() != before.strip():
        raise ValueError(f"Text precondition mismatch on id='{el.get('id')}': expected '{before}', found '{current}'")
    if current==after:
        return
    if not len(el):
        el.text=after
        return
    lines=after.split("\n")
    if len(lines)>1 and len(lines)==len(el) and not (el.text or "").strip() and all(
            child.tag==SVG+"tspan" and not len(child) and not (child.tail or "").strip()
            and ("dy" in child.attrib or "y" in child.attrib) for child in el):
        for child,line in zip(el,lines):
            child.text=line
        return
    # Keep text, tails, superscripts and nested style boundaries intact.
    runs=[]
    def collect(node):
        if node.text:
            runs.append((node,"text",node.text))
        for child in node:
            if isinstance(child.tag,str):
                collect(child)
            if child.tail:
                runs.append((child,"tail",child.tail))
    collect(el)
    if "".join(v for _,_,v in runs)!=current:
        raise ValueError("Ambiguous SVG text structure; select the child span by ID")
    start=0
    while start<min(len(current),len(after)) and current[start]==after[start]:
        start+=1
    end=len(current)
    stop=len(after)
    while end>start and stop>start and current[end-1]==after[stop-1]:
        end-=1
        stop-=1
    offset=0
    for node,attr,old in runs:
        if offset<=start and end<=offset+len(old):
            setattr(node,attr,old[:start-offset]+after[start:stop]+old[end-offset:])
            if _get_full_text(el)!=after:
                raise ValueError("Edited label failed round-trip")
            return
        offset+=len(old)
    raise ValueError("Edit crosses formatting boundaries; target separate tspan IDs")


def inspect_svg_file(path: Path) -> dict:
    tree = parse_svg(path)
    root = tree.getroot()
    elements = []
    layers = []
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        eid = el.get("id")
        if tag == "g" and eid:
            layers.append(eid)
        if eid or tag == "text":
            rec = {"tag": tag, "id": eid}
            if tag in {"text", "tspan"}:
                rec["text"] = _get_full_text(el)
            for attr in ("x", "y", "fill", "stroke", "font-size", "style", "transform"):
                if el.get(attr) is not None:
                    rec[attr] = el.get(attr)
            if tag == "text":
                rec["tspan_count"] = sum(1 for c in el if c.tag == SVG + "tspan")
            elements.append(rec)
    return {
        "file": str(path),
        "sha256": sha256_file(path),
        "width": root.get("width"),
        "height": root.get("height"),
        "viewBox": root.get("viewBox"),
        "layers": layers,
        "element_count": len(elements),
        "elements": elements[:200],
    }


def apply_patch(tree: etree._ElementTree, spec: dict, allow_geometry: bool = False) -> dict:
    """Apply surgical edits (changes, additions, removals) while preserving all untouched elements."""
    root = tree.getroot()
    preserve_ids = spec.get("preserve_ids", [])
    before_anchors = {}
    for pid in preserve_ids:
        matches = tree.xpath("//*[@id=$id]", id=pid)
        if len(matches) != 1:
            raise ValueError(f"Preserved anchor ID not uniquely found: {pid}")
        before_anchors[pid] = etree.tostring(matches[0], method="c14n")

    applied_changes = []
    seen = set()
    for ch in spec.get("changes", []):
        eid = ch["id"]
        field = ch["field"]
        if (eid, field) in seen:
            raise ValueError(f"Duplicate edit target: {eid}/{field}")
        seen.add((eid, field))
        matches = tree.xpath("//*[@id=$id]", id=eid)
        if len(matches) != 1:
            raise ValueError(f"Expected exactly 1 element with id='{eid}', found {len(matches)}")
        el = matches[0]
        if field == "text" and el.tag in {SVG + "text", SVG + "tspan"}:
            _set_text_preserving_tspan(el, ch["before"], ch["after"])
        elif field.startswith("style:"):
            prop = field[6:]
            if prop not in STYLE_ATTRS:
                raise ValueError(f"Unsupported style property: {prop}")
            decls = _split_css_declarations(el.get("style", ""))
            decl_map = dict(decls)
            actual = decl_map.get(prop, "")
            if actual != ch["before"]:
                raise ValueError(f"Style precondition mismatch on {eid}.{field}: expected '{ch['before']}', found '{actual}'")
            updated = False
            new_decls = []
            for k, v in decls:
                if k == prop:
                    new_decls.append((k, ch["after"]))
                    updated = True
                else:
                    new_decls.append((k, v))
            if not updated:
                new_decls.append((prop, ch["after"]))
            el.set("style", _serialize_css(new_decls))
        elif field in STYLE_ATTRS or (allow_geometry and field in GEOMETRY_ATTRS):
            actual = el.get(field)
            if actual != ch["before"]:
                raise ValueError(f"Attribute precondition mismatch on {eid}.{field}: expected '{ch['before']}', found '{actual}'")
            el.set(field, ch["after"])
        else:
            raise ValueError(f"Field '{field}' not permitted (use --allow-geometry for geometry fields)")
        applied_changes.append(ch)

    # Optional element additions into a clean dedicated overlay layer
    additions = spec.get("additions", [])
    if additions:
        overlay = etree.SubElement(root, SVG + "g", {"id": "edits-overlay"})
        for add in additions:
            tag = add["tag"]
            attrs = {k.replace("_", "-"): str(v) for k, v in add.get("attrs", {}).items()}
            if "id" in add:
                if tree.xpath("//*[@id=$id]", id=add["id"]):
                    raise ValueError(f"Addition ID already exists: {add['id']}")
                attrs["id"] = add["id"]
            node = etree.SubElement(overlay, SVG + tag, attrs)
            if "text" in add:
                node.text = str(add["text"])
            if add.get("source"):
                desc = etree.SubElement(node, SVG + "desc")
                desc.text = str(add["source"])

    # Optional removals by ID
    removed_ids = []
    for rid in spec.get("remove_ids", []):
        matches = tree.xpath("//*[@id=$id]", id=rid)
        if len(matches) != 1:
            raise ValueError(f"Expected 1 element to remove with id='{rid}', found {len(matches)}")
        parent = matches[0].getparent()
        if parent is not None:
            parent.remove(matches[0])
            removed_ids.append(rid)

    ids=tree.xpath("//@id")
    if len(set(ids))!=len(ids):
        raise ValueError("Duplicate SVG identifier after patch")
    # Verify untouched anchors remain byte-identical in C14N
    verified_anchors = []
    for pid, orig_c14n in before_anchors.items():
        matches = tree.xpath("//*[@id=$id]", id=pid)
        if len(matches) != 1 or etree.tostring(matches[0], method="c14n") != orig_c14n:
            raise ValueError(f"Preserved anchor '{pid}' was unexpectedly altered!")
        verified_anchors.append(pid)

    return {
        "applied_changes": applied_changes,
        "additions_count": len(additions),
        "removed_ids": removed_ids,
        "verified_preserved_ids": verified_anchors,
    }


def generate_visual_diff(before_png: Path, after_png: Path, out_png: Path) -> dict:
    """Create a side-by-side Before | After | Diff-Highlight inspection strip."""
    from PIL import Image, ImageChops, ImageDraw

    im1 = Image.open(before_png).convert("RGB")
    im2 = Image.open(after_png).convert("RGB")
    if im1.size != im2.size:
        im2_resized = im2.resize(im1.size, Image.Resampling.LANCZOS)
    else:
        im2_resized = im2

    diff = ImageChops.difference(im1, im2_resized)
    gray = diff.convert("L")
    changed_pixels = sum(1 for px in gray.getdata() if px > 8)
    total_pixels = gray.width * gray.height

    # Highlight changed pixels in vivid magenta over desaturated after-image
    highlight = im2_resized.convert("L").convert("RGB")
    h_px = highlight.load()
    g_px = gray.load()
    for y in range(gray.height):
        for x in range(gray.width):
            if g_px[x, y] > 8:
                h_px[x, y] = (220, 38, 127)

    w, h = im1.size
    header_h = 28
    strip = Image.new("RGB", (w * 3 + 20, h + header_h), (245, 247, 250))
    draw = ImageDraw.Draw(strip)
    strip.paste(im1, (0, header_h))
    strip.paste(im2_resized, (w + 10, header_h))
    strip.paste(highlight, (w * 2 + 20, header_h))
    draw.text((10, 6), "BEFORE", fill=(20, 35, 50))
    draw.text((w + 20, 6), "AFTER", fill=(20, 35, 50))
    draw.text((w * 2 + 30, 6), f"DIFF ({changed_pixels} px, {100.0 * changed_pixels / max(1, total_pixels):.2f}%)", fill=(180, 20, 90))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    strip.save(out_png)
    return {
        "diff_png": str(out_png),
        "changed_pixels": changed_pixels,
        "changed_ratio": round(changed_pixels / max(1, total_pixels), 6),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ins = sub.add_parser("inspect", help="Inspect an SVG structure, IDs, text, and styles")
    p_ins.add_argument("svg", type=Path)

    p_pat = sub.add_parser("patch", help="Apply source-preserving surgical edits to an SVG")
    p_pat.add_argument("source", type=Path)
    p_pat.add_argument("spec", type=Path, help="JSON edit specification")
    p_pat.add_argument("output", type=Path)
    p_pat.add_argument("--allow-geometry", action="store_true")
    p_pat.add_argument("--audit", type=Path, help="Optional path to save edit audit JSON")

    p_dif = sub.add_parser("diff", help="Create Before | After | Diff PNG comparison strip")
    p_dif.add_argument("before_png", type=Path)
    p_dif.add_argument("after_png", type=Path)
    p_dif.add_argument("out_png", type=Path)

    args = ap.parse_args()
    if args.cmd == "inspect":
        print(json.dumps(inspect_svg_file(args.svg), ensure_ascii=False, indent=2))
    elif args.cmd == "patch":
        if args.source.resolve() == args.output.resolve():
            ap.error("Output SVG must be distinct from input source SVG")
        spec = json.loads(args.spec.read_text(encoding="utf-8-sig"))
        tree = parse_svg(args.source)
        allow_geo = args.allow_geometry or bool(spec.get("allow_geometry", False))
        record = apply_patch(tree, spec, allow_geometry=allow_geo)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        tree.write(str(args.output), encoding="UTF-8", xml_declaration=True)
        record.update({
            "starting_svg": str(args.source),
            "output_svg": str(args.output),
            "original_sha256": sha256_file(args.source),
            "output_sha256": sha256_file(args.output),
        })
        audit_path = args.audit or args.output.with_suffix(".edit-audit.json")
        audit_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(record, ensure_ascii=False, indent=2))
    elif args.cmd == "diff":
        print(json.dumps(generate_visual_diff(args.before_png, args.after_png, args.out_png), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
