"""Template-faithful academic PPT adapter, builder, and surgical editor with batch consistency."""
from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from font_utils import best_slide_fonts, contains_cjk, discover_fonts, estimate_wrapped_lines
from native_chart import copy_native_chart
from template_inspector import EMU_PER_INCH, EMU_PER_PT, _extract_theme

try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _hex_to_rgb(hex_color: str, default: tuple[int, int, int] = (31, 78, 121)) -> RGBColor:
    s = (hex_color or "").strip().lstrip("#")
    if len(s) == 6:
        try:
            return RGBColor(int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
        except ValueError:
            pass
    return RGBColor(*default)


def _set_run_fonts(run, latin_font: str | None, cjk_font: str | None) -> None:
    if latin_font:
        run.font.name = latin_font
    if cjk_font:
        rPr = run._r.get_or_add_rPr()
        ea = rPr.find(qn("a:ea"))
        if ea is None:
            ea = etree.SubElement(rPr, qn("a:ea"))
        ea.set("typeface", cjk_font)


def _adaptive_font_size(paragraphs: list[dict], box_w_emu: int, box_h_emu: int, target_pt: float, min_pt: float = 11.0, bold: bool = False) -> tuple[float, bool]:
    """Scale font size down gently within [min_pt, target_pt] to avoid overflow without crushing legibility."""
    w_pt = max(60.0, (box_w_emu / EMU_PER_PT) - 14.0)
    h_pt = max(24.0, (box_h_emu / EMU_PER_PT) - 10.0)
    size = target_pt
    while size >= min_pt:
        total_h = 0.0
        for p in paragraphs:
            txt = p["text"] if isinstance(p, dict) else str(p)
            lvl = p.get("level", 0) if isinstance(p, dict) else 0
            indent_pt = lvl * 18.0
            lines = estimate_wrapped_lines(txt, max(40.0, w_pt - indent_pt), size, bold=bold)
            total_h += lines * (size * 1.28) + 4.5
        if total_h <= h_pt:
            return round(size, 1), False
        size -= 1.0
    return round(min_pt, 1), True


def _write_paragraphs(
    text_frame,
    paragraphs: list,
    box_w_emu: int,
    box_h_emu: int,
    target_pt: float | None,
    min_pt: float,
    latin_font: str | None,
    cjk_font: str | None,
    bold: bool = False,
    color_rgb: RGBColor | None = None,
) -> dict:
    text_frame.word_wrap = True
    text_frame.clear()
    norm_paras = [{"text": p, "level": 0} if isinstance(p, str) else dict(p) for p in paragraphs]
    chosen_pt = target_pt
    overflow = False
    if target_pt is not None:
        chosen_pt, overflow = _adaptive_font_size(norm_paras, box_w_emu, box_h_emu, target_pt, min_pt=min_pt, bold=bold)

    for idx, item in enumerate(norm_paras):
        p = text_frame.paragraphs[0] if idx == 0 else text_frame.add_paragraph()
        p.level = int(item.get("level", 0))
        if item.get("align") == "center":
            p.alignment = PP_ALIGN.CENTER
        elif item.get("align") == "right":
            p.alignment = PP_ALIGN.RIGHT
        p.space_after = Pt(float(item.get("space_after_pt", 5)))
        run = p.add_run()
        run.text = str(item.get("text", ""))
        if chosen_pt is not None:
            run.font.size = Pt(float(item.get("font_size_pt", chosen_pt)))
        if bold or item.get("bold"):
            run.font.bold = True
        if color_rgb is not None:
            run.font.color.rgb = color_rgb
        elif item.get("color"):
            run.font.color.rgb = _hex_to_rgb(item["color"])
        _set_run_fonts(run, latin_font, cjk_font)
    return {"font_size_pt": chosen_pt, "overflow_warning": overflow}


def _place_image_contained(slide, img_path: Path, box: tuple[int, int, int, int], placeholder=None) -> dict:
    """Insert an image strictly preserving native aspect ratio (zero stretching)."""
    left, top, width, height = box
    with Image.open(img_path) as im:
        iw, ih = im.size
    scale = min(width / max(1, iw), height / max(1, ih))
    w, h = max(1, round(iw * scale)), max(1, round(ih * scale))
    px = left + (width - w) // 2
    py = top + (height - h) // 2
    if placeholder is not None and hasattr(placeholder, "insert_picture"):
        pic = placeholder.insert_picture(str(img_path))
        pic.left, pic.top, pic.width, pic.height = px, py, w, h
        pic.crop_left = pic.crop_right = pic.crop_top = pic.crop_bottom = 0
    else:
        if placeholder is not None:
            parent = placeholder._element.getparent()
            if parent is not None:
                parent.remove(placeholder._element)
        slide.shapes.add_picture(str(img_path), px, py, w, h)
    return {"image": img_path.name, "native_px": [iw, ih], "box_in": [round(px / EMU_PER_INCH, 2), round(py / EMU_PER_INCH, 2), round(w / EMU_PER_INCH, 2), round(h / EMU_PER_INCH, 2)]}


def _add_styled_table(
    slide,
    rows: list[list],
    box: tuple[int, int, int, int],
    accent_rgb: RGBColor,
    latin_font: str | None,
    cjk_font: str | None,
    column_ratios: list[float] | None = None,
    merges: list[list[int]] | None = None,
    font_pt: float = 11.5,
    placeholder=None,
) -> None:
    if not rows or not rows[0] or any(len(r) != len(rows[0]) for r in rows):
        raise ValueError("Table requires non-empty rectangular rows")
    left, top, width, height = box
    if placeholder is not None:
        parent = placeholder._element.getparent()
        if parent is not None:
            parent.remove(placeholder._element)
    tbl_shape = slide.shapes.add_table(len(rows), len(rows[0]), left, top, width, height)
    tbl = tbl_shape.table
    if column_ratios and len(column_ratios) == len(rows[0]):
        total_r = sum(column_ratios) or 1.0
        for col, ratio in zip(tbl.columns, column_ratios):
            col.width = round(width * (ratio / total_r))

    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx, c_idx)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            if r_idx == 0:
                cell.fill.fore_color.rgb = accent_rgb
            elif r_idx % 2 == 1:
                cell.fill.fore_color.rgb = RGBColor(246, 249, 252)
            else:
                cell.fill.fore_color.rgb = RGBColor(255, 255, 255)
            tf = cell.text_frame
            tf.word_wrap = True
            tf.clear()
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER if r_idx == 0 else PP_ALIGN.LEFT
            run = p.add_run()
            run.text = str(val)
            run.font.size = Pt(font_pt)
            run.font.bold = (r_idx == 0)
            run.font.color.rgb = RGBColor(255, 255, 255) if r_idx == 0 else RGBColor(28, 42, 56)
            _set_run_fonts(run, latin_font, cjk_font)

    for m in merges or []:
        r0, c0, r1, c1 = m
        tbl.cell(r0, c0).merge(tbl.cell(r1, c1))


def _replace_run_text(shape, old: str, new: str) -> None:
    if not old or not hasattr(shape, "text_frame"):
        raise ValueError("Surgical text edit requires a non-empty 'before' string and text frame")
    hits = []
    for para in shape.text_frame.paragraphs:
        runs = list(para.runs)
        full = "".join(r.text for r in runs)
        pos = full.find(old)
        if pos >= 0:
            if full.find(old, pos + 1) >= 0:
                raise ValueError(f"Ambiguous multiple occurrences of '{old}' in one paragraph")
            hits.append((runs, pos))
    if len(hits) != 1:
        raise ValueError(f"Expected exactly 1 occurrence of '{old}', found {len(hits)}")
    runs, start = hits[0]
    cursor = 0
    for run in runs:
        txt = run.text
        end = cursor + len(txt)
        if end > start and cursor < start + len(old):
            prefix = txt[: max(0, start - cursor)]
            suffix = txt[max(0, start + len(old) - cursor) :]
            run.text = prefix + (new if cursor <= start else "") + suffix
        cursor = end


def _resolve_box(slide, prs, field: dict) -> tuple[tuple[int, int, int, int], object | None]:
    """Resolve destination box from placeholder idx OR normalized/inch rect `[x, y, w, h]`."""
    if "idx" in field:
        ph = None
        for candidate in slide.placeholders:
            if candidate.placeholder_format.idx == field["idx"]:
                ph = candidate
                break
        if ph is not None:
            return (ph.left, ph.top, ph.width, ph.height), ph
        if "box_in" not in field and "box_ratio" not in field:
            raise ValueError(f"Missing template placeholder {field['idx']}")
    if "box_in" in field:
        x, y, w, h = field["box_in"]
        return (int(Inches(x)), int(Inches(y)), int(Inches(w)), int(Inches(h))), None
    if "box_ratio" in field:
        rx, ry, rw, rh = field["box_ratio"]
        return (
            round(prs.slide_width * rx),
            round(prs.slide_height * ry),
            round(prs.slide_width * rw),
            round(prs.slide_height * rh),
        ), None
    # Safe content fallback inside standard margins
    return (
        round(prs.slide_width * 0.06),
        round(prs.slide_height * 0.20),
        round(prs.slide_width * 0.88),
        round(prs.slide_height * 0.68),
    ), None


def _crop_pdf_figure(pdf_path: Path, page_no: int, box_pt: list[float], out_png: Path, dpi: int = 250) -> Path:
    if pymupdf is None:
        raise RuntimeError("PyMuPDF is required to crop PDF figures")
    with pymupdf.open(pdf_path) as doc:
        page = doc[int(page_no) - 1]
        rect = pymupdf.Rect(box_pt)
        if rect.is_empty or not page.rect.contains(rect):
            raise ValueError(f"Invalid PDF crop box {box_pt} on page {page_no}")
        pix = page.get_pixmap(clip=rect, dpi=dpi, alpha=False)
        pix.save(out_png)
    return out_png


def _auto_map_source_slide(src_slide, target_slide, prs) -> tuple[list[dict], list[dict]]:
    """Heuristically map source slide shapes onto target layout placeholders by role."""
    phs = list(target_slide.placeholders)
    title_ph = next((p for p in phs if "TITLE" in str(p.placeholder_format.type) and "SUBTITLE" not in str(p.placeholder_format.type)), None)
    sub_ph = next((p for p in phs if "SUBTITLE" in str(p.placeholder_format.type)), None)
    reserved_idx = {p.placeholder_format.idx for p in (title_ph, sub_ph) if p is not None}
    body_phs = [p for p in phs if p.placeholder_format.idx not in reserved_idx and "FOOTER" not in str(p.placeholder_format.type) and "SLIDE_NUMBER" not in str(p.placeholder_format.type) and "DATE" not in str(p.placeholder_format.type)]
    body_phs.sort(key=lambda p: (p.left, p.top))

    mapping = []
    omissions = []
    used_idx = set()


    sorted_shapes = sorted(src_slide.shapes, key=lambda s: (s.top, s.left))
    for sh in sorted_shapes:
        if sh.has_text_frame and not sh.text.strip():
            continue
        is_title = sh.is_placeholder and "TITLE" in str(sh.placeholder_format.type) and "SUBTITLE" not in str(sh.placeholder_format.type)
        is_sub = sh.is_placeholder and "SUBTITLE" in str(sh.placeholder_format.type)
        is_footer = sh.is_placeholder and any(k in str(sh.placeholder_format.type) for k in ("FOOTER", "SLIDE_NUMBER", "DATE"))
        if is_footer:
            omissions.append({"shape_id": sh.shape_id, "name": sh.name, "reason": "replaced_by_target_template_footer"})
            continue

        if is_title and title_ph is not None and title_ph.placeholder_format.idx not in used_idx:
            mapping.append({"shape_id": sh.shape_id, "idx": title_ph.placeholder_format.idx})
            used_idx.add(title_ph.placeholder_format.idx)
        elif is_sub and sub_ph is not None and sub_ph.placeholder_format.idx not in used_idx:
            mapping.append({"shape_id": sh.shape_id, "idx": sub_ph.placeholder_format.idx})
            used_idx.add(sub_ph.placeholder_format.idx)
        elif (sh.has_text_frame or sh.has_table or sh.has_chart or hasattr(sh, "image")):
            mapping.append({"shape_id": sh.shape_id})
        else:
            omissions.append({"shape_id": sh.shape_id, "name": sh.name, "reason": "decorative_non_content_shape"})
    pending=[m for m in mapping if "idx" not in m]
    if len(pending)<=len(body_phs):
        for m,ph in zip(pending,body_phs):
            m["idx"]=ph.placeholder_format.idx
    elif pending:
        # Split each content slot separately, leaving master gutters intact.
        slots=[(ph.left,ph.top,ph.width,ph.height) for ph in body_phs]
        if not slots:
            top=max([prs.slide_height*.2]+[ph.top+ph.height+Inches(.12) for ph in phs if ph.placeholder_format.idx in used_idx])
            slots=[(.06*prs.slide_width,top,.88*prs.slide_width,.9*prs.slide_height-top)]
        offset=0
        for k,(x,y,w,h) in enumerate(slots):
            count=len(pending)//len(slots)+int(k<len(pending)%len(slots))
            if count==1 and body_phs:
                pending[offset]["idx"]=body_phs[k].placeholder_format.idx
                offset+=1
                continue
            gap=Inches(.16)
            options=[]
            for cols in range(1,count+1):
                rows=(count+cols-1)//cols
                cw=(w-gap*(cols-1))/cols
                ch=(h-gap*(rows-1))/rows
                if cw>=Inches(1.65) and ch>=Inches(.9):
                    options.append((min(cw/1.6,ch),cols,cw,ch))
            if not options:
                # Relax grid floor before failing so dense slides still render cleanly for visual review
                for cols in range(1, count + 1):
                    rows = (count + cols - 1) // cols
                    cw = (w - gap * (cols - 1)) / cols
                    ch = (h - gap * (rows - 1)) / rows
                    if cw >= Inches(1.1) and ch >= Inches(0.55):
                        options.append((min(cw / 1.6, ch), cols, cw, ch))
                if options:
                    omissions.append({"shape_id": "auto_grid", "name": f"{count}_objects", "reason": "dense_auto_grid_relaxed_floor"})
            if not options:
                raise ValueError("Insufficient template space. Split content or specify transfer.map")
            _,cols,cw,ch=max(options)
            shapes={sh.shape_id:sh for sh in src_slide.shapes}
            objects=[shapes[m["shape_id"]] for m in pending[offset:offset+count]]
            captions=(count==2*cols and all(sh.has_text_frame and len(sh.text)<=38 and "\n" not in sh.text for sh in objects[:cols])
                      and all(hasattr(sh,"image") or sh.has_chart for sh in objects[cols:]))
            for j,m in enumerate(pending[offset:offset+count]):
                m["box_ratio"]=[(x+j%cols*(cw+gap))/prs.slide_width,(y+j//cols*(ch+gap))/prs.slide_height,cw/prs.slide_width,ch/prs.slide_height]
                if captions:
                    cap=min(ch,Inches(.68))
                    if j<cols:
                        m["caption"]=True
                        m["box_ratio"][1]=(y+Inches(.10))/prs.slide_height
                        m["box_ratio"][3]=(cap-Inches(.10))/prs.slide_height
                    else:
                        m["box_ratio"][1]=(y+cap+gap)/prs.slide_height
                        m["box_ratio"][3]=(h-cap-gap)/prs.slide_height
            offset+=count
    return mapping, omissions


def _extract_table_with_merges(table) -> tuple[list[list[str]], list[float], list[list[int]]]:
    rows = [[c.text for c in r.cells] for r in table.rows]
    total_w = sum(col.width for col in table.columns) or 1
    ratios = [col.width / total_w for col in table.columns]
    merges = []
    for r_idx in range(len(table.rows)):
        for c_idx in range(len(table.columns)):
            cell = table.cell(r_idx, c_idx)
            if cell.is_merge_origin:
                merges.append([r_idx, c_idx, r_idx + cell.span_height - 1, c_idx + cell.span_width - 1])
    return rows, ratios, merges


def _apply_footer_and_numbers(prs: Presentation, footer_text: str | None, slide_numbers: bool, skip_cover: bool, latin_font: str, cjk_font: str, muted_rgb: RGBColor) -> None:
    total = len(prs.slides)
    for idx, slide in enumerate(prs.slides, start=1):
        if skip_cover and idx == 1:
            continue
        footer_ph = next((p for p in slide.placeholders if "FOOTER" in str(p.placeholder_format.type)), None)
        num_ph = next((p for p in slide.placeholders if "SLIDE_NUMBER" in str(p.placeholder_format.type)), None)

        if footer_text:
            if footer_ph is not None and footer_ph.has_text_frame:
                _write_paragraphs(footer_ph.text_frame, [footer_text], footer_ph.width, footer_ph.height, 10.0, 9.5, latin_font, cjk_font, color_rgb=muted_rgb)
            else:
                tb = slide.shapes.add_textbox(round(prs.slide_width * 0.05), round(prs.slide_height * 0.93), round(prs.slide_width * 0.72), round(prs.slide_height * 0.05))
                tb.name = "TemplateFooter"
                _write_paragraphs(tb.text_frame, [footer_text], tb.width, tb.height, 10.0, 9.5, latin_font, cjk_font, color_rgb=muted_rgb)

        if slide_numbers:
            label = f"{idx} / {total}"
            if num_ph is not None and num_ph.has_text_frame:
                _write_paragraphs(num_ph.text_frame, [{"text": label, "align": "right"}], num_ph.width, num_ph.height, 10.0, 9.5, latin_font, cjk_font, color_rgb=muted_rgb)
            else:
                tb = slide.shapes.add_textbox(round(prs.slide_width * 0.84), round(prs.slide_height * 0.93), round(prs.slide_width * 0.11), round(prs.slide_height * 0.05))
                tb.name = "TemplateSlideNumber"
                _write_paragraphs(tb.text_frame, [{"text": label, "align": "right"}], tb.width, tb.height, 10.0, 9.5, latin_font, cjk_font, color_rgb=muted_rgb)


def _clear_slides(prs: Presentation) -> int:
    sld_ids = prs.slides._sldIdLst
    removed = 0
    for sld in list(sld_ids):
        prs.part.drop_rel(sld.rId)
        sld_ids.remove(sld)
        removed += 1
    return removed


def _cleanup_empty_placeholders(slide) -> int:
    removed = 0
    for ph in list(slide.placeholders):
        ptype = str(ph.placeholder_format.type)
        if any(k in ptype for k in ("FOOTER", "SLIDE_NUMBER", "DATE")):
            continue
        if ph.has_text_frame and not ph.text_frame.text.strip():
            parent = ph._element.getparent()
            if parent is not None:
                parent.remove(ph._element)
                removed += 1
    return removed


def build_deck(plan: dict, material_root: Path, output_pptx: Path) -> dict:
    base_rel = plan.get("base")
    base_slides_cleared = 0
    if base_rel:
        base_path = (material_root / base_rel).resolve()
        if not base_path.is_file():
            raise ValueError(f"Base template/deck not found: {base_rel}")
        prs = Presentation(base_path)
        has_page_edits = any("page" in p for p in plan.get("pages", []))
        should_clear = bool(plan.get("clear_base_slides")) or (
            not plan.get("keep_base_slides")
            and len(prs.slides) > 0
            and not has_page_edits
            and (
                "template" in base_path.name.lower()
                or ("slide_count" in plan and int(plan["slide_count"]) == len(plan.get("pages", [])))
            )
        )
        if should_clear:
            base_slides_cleared = _clear_slides(prs)
            orig_slide_xml = []
        else:
            orig_slide_xml = [etree.tostring(s._element, method="c14n") for s in prs.slides]
        base_sha = sha256_file(base_path)
    else:
        prs = Presentation()
        prs.slide_width = Inches(13.333)
        prs.slide_height = Inches(7.5)
        orig_slide_xml = []
        base_sha = None

    # Extract target template theme colors & fonts
    theme = _extract_theme(prs.slide_masters[0]) if prs.slide_masters else {"colors": {}, "fonts": {}}
    accent_hex = plan.get("accent_color") or theme["colors"].get("accent1") or "#1F4E79"
    accent_rgb = _hex_to_rgb(accent_hex)
    muted_rgb = RGBColor(95, 112, 128)

    needs_cjk = contains_cjk(json.dumps(plan, ensure_ascii=False))
    font_info = discover_fonts()
    installed_low = {f.lower() for f in (font_info.get("latin", []) + font_info.get("cjk", []))}
    rec_latin, rec_cjk = best_slide_fonts(needs_cjk=needs_cjk)
    theme_latin = theme["fonts"].get("minor", {}).get("latin")
    theme_cjk = theme["fonts"].get("minor", {}).get("ea")
    font_substitutions: list[dict] = []
    strict_theme = bool(plan.get("strict_theme_font", False))

    if plan.get("latin_font"):
        latin_font = plan["latin_font"]
    elif theme_latin and (strict_theme or not installed_low or theme_latin.lower() in installed_low):
        latin_font = theme_latin
    else:
        latin_font = rec_latin
        if theme_latin and theme_latin.lower() != latin_font.lower():
            font_substitutions.append({"role": "latin", "requested": theme_latin, "applied": latin_font, "reason": "not_installed_locally"})

    if plan.get("cjk_font"):
        cjk_font = plan["cjk_font"]
    elif theme_cjk and (strict_theme or not installed_low or theme_cjk.lower() in installed_low):
        cjk_font = theme_cjk
    else:
        cjk_font = rec_cjk
        if theme_cjk and theme_cjk.lower() != cjk_font.lower():
            font_substitutions.append({"role": "cjk", "requested": theme_cjk, "applied": cjk_font, "reason": "not_installed_locally"})

    evidence_map = plan.get("evidence", {})
    warnings: list[str] = []
    page_records: list[dict] = []
    modified_existing_pages: set[int] = set()

    with tempfile.TemporaryDirectory() as tmp_str:
        tmp = Path(tmp_str)
        for ordinal, page_spec in enumerate(plan.get("pages", []), start=1):
            sources = page_spec.get("sources", [])
            if not sources or not all(isinstance(s, str) and s.strip() for s in sources):
                raise ValueError(f"Page {ordinal} must declare non-empty source locators")

            # Determine target slide (edit existing OR add from target template master/layout)
            if "page" in page_spec:
                pno = int(page_spec["page"])
                if not (1 <= pno <= len(prs.slides)):
                    raise ValueError(f"Existing slide number out of range: {pno}")
                slide = prs.slides[pno - 1]
                modified_existing_pages.add(pno)
                for ed in page_spec.get("edits", []):
                    shape = next((s for s in slide.shapes if s.shape_id == ed["shape_id"]), None)
                    if shape is None:
                        raise ValueError(f"Page {pno}: shape_id {ed['shape_id']} not found")
                    if "cell" in ed:
                        r, c = ed["cell"]
                        cell = shape.table.cell(r, c)
                        if cell.is_spanned:
                            raise ValueError("Edit merged table cells at their merge origin")
                        _replace_run_text(cell, ed["before"], ed["after"])
                    else:
                        _replace_run_text(shape, ed["before"], ed["after"])
            else:
                m_idx, l_idx = page_spec.get("layout", [0, 1])
                layout = prs.slide_masters[m_idx].slide_layouts[l_idx]
                slide = prs.slides.add_slide(layout)
                pno = len(prs.slides)

            omissions_log = []
            map_list = []
            # Optional migration from a source .pptx slide
            if "transfer" in page_spec:
                tr = page_spec["transfer"]
                src_path = (material_root / tr["file"]).resolve()
                src_prs = Presentation(src_path)
                src_pno = int(tr["page"])
                if not 1 <= src_pno <= len(src_prs.slides):
                    raise ValueError("Invalid transfer page")
                src_slide = src_prs.slides[src_pno - 1]

                if tr.get("map"):
                    map_list = tr["map"]
                    mapped_ids = {m["shape_id"] for m in map_list}
                    explicit_omits = tr.get("omissions", {})
                    for sh in src_slide.shapes:
                        if sh.shape_id not in mapped_ids:
                            omissions_log.append({
                                "shape_id": sh.shape_id,
                                "name": sh.name,
                                "reason": explicit_omits.get(str(sh.shape_id), "unmapped_decorative_or_replaced"),
                            })
                else:
                    map_list, omissions_log = _auto_map_source_slide(src_slide, slide, prs)

                indices=[m["idx"] for m in map_list if "idx" in m]
                if len(indices)!=len(set(indices)):
                    raise ValueError("Duplicate transfer placeholder")
                for m in map_list:
                    sh = next((s for s in src_slide.shapes if s.shape_id == m["shape_id"]), None)
                    if sh is None:
                        raise ValueError(f"Transfer source shape_id={m['shape_id']} missing on source page {src_pno}")
                    box, ph = _resolve_box(slide, prs, m)
                    if sh.has_chart:
                        copy_native_chart(slide, box, {"file": str(src_path), "page": src_pno, "shape_id": sh.shape_id}, remove_slot=ph)
                    elif sh.has_table:
                        rows, ratios, merges = _extract_table_with_merges(sh.table)
                        _add_styled_table(slide, rows, box, accent_rgb, latin_font, cjk_font, ratios, merges, placeholder=ph)
                    elif hasattr(sh, "image"):
                        img = sh.image
                        tmp_img = tmp / f"tr-{ordinal}-{sh.shape_id}.{img.ext}"
                        tmp_img.write_bytes(img.blob)
                        _place_image_contained(slide, tmp_img, box, placeholder=ph)
                    elif sh.has_text_frame:
                        paras = [{"text": p.text, "level": p.level} for p in sh.text_frame.paragraphs if p.text.strip()]
                        is_title_slot = ph is not None and "TITLE" in str(ph.placeholder_format.type) and "SUBTITLE" not in str(ph.placeholder_format.type)
                        target_pt = 24.0 if is_title_slot else 14.5
                        if m.get("caption"):
                            for para in paras:
                                para.update(bold=True,align="center",space_after_pt=0)
                        min_pt = 16.0 if is_title_slot else 11.0
                        tf = ph.text_frame if (ph is not None and ph.has_text_frame) else slide.shapes.add_textbox(*box).text_frame
                        res = _write_paragraphs(tf, paras, box[2], box[3], target_pt, min_pt, latin_font, cjk_font, bold=is_title_slot)
                        if res["overflow_warning"]:
                            warnings.append(f"Slide {pno}: transferred text from shape {sh.shape_id} approaches capacity at {min_pt}pt")

                if "notes" not in page_spec and src_slide.has_notes_slide and src_slide.notes_slide.notes_text_frame is not None:
                    page_spec = {**page_spec, "notes": src_slide.notes_slide.notes_text_frame.text}

            # Populate explicit fields on slide
            for f_idx, field in enumerate(page_spec.get("fields", [])):
                box, ph = _resolve_box(slide, prs, field)
                if "native_chart" in field:
                    spec = dict(field["native_chart"])
                    spec["file"] = str((material_root / spec["file"]).resolve())
                    copy_native_chart(slide, box, spec, remove_slot=ph)
                elif "table" in field:
                    _add_styled_table(
                        slide,
                        field["table"],
                        box,
                        accent_rgb,
                        latin_font,
                        cjk_font,
                        column_ratios=field.get("column_ratios"),
                        merges=field.get("merges"),
                        font_pt=float(field.get("font_size_pt", 11.5)),
                        placeholder=ph,
                    )
                elif "images" in field:
                    # Multi-figure side-by-side grid without stretching
                    imgs = field["images"]
                    n = len(imgs)
                    gap = int(Inches(0.18))
                    cell_w = max(1, (box[2] - gap * max(0, n - 1)) // max(1, n))
                    if ph is not None:
                        parent = ph._element.getparent()
                        if parent is not None:
                            parent.remove(ph._element)
                    for i_img, spec in enumerate(imgs):
                        cx = box[0] + i_img * (cell_w + gap)
                        cap_h = int(Inches(0.35)) if spec.get("caption") else 0
                        if "crop_ref" in spec:
                            ref = evidence_map[spec["crop_ref"]]
                            crop_png = tmp / f"crop-{ordinal}-{f_idx}-{i_img}.png"
                            _crop_pdf_figure((material_root / ref["file"]).resolve(), ref["locator"]["page"], ref["locator"]["box_pt"], crop_png)
                            img_path = crop_png
                        else:
                            img_path = (material_root / spec["image"]).resolve()
                        _place_image_contained(slide, img_path, (cx, box[1], cell_w, max(1, box[3] - cap_h)))
                        if spec.get("caption"):
                            cap_tb = slide.shapes.add_textbox(cx, box[1] + box[3] - cap_h, cell_w, cap_h)
                            _write_paragraphs(cap_tb.text_frame, [{"text": spec["caption"], "align": "center"}], cell_w, cap_h, 10.5, 9.5, latin_font, cjk_font, color_rgb=muted_rgb)
                elif "crop_ref" in field:
                    ref = evidence_map[field["crop_ref"]]
                    crop_png = tmp / f"crop-{ordinal}-{f_idx}.png"
                    _crop_pdf_figure((material_root / ref["file"]).resolve(), ref["locator"]["page"], ref["locator"]["box_pt"], crop_png)
                    _place_image_contained(slide, crop_png, box, placeholder=ph)
                elif "image" in field:
                    img_path = (material_root / field["image"]).resolve()
                    _place_image_contained(slide, img_path, box, placeholder=ph)
                elif "paragraphs" in field:
                    is_title_slot = ph is not None and "TITLE" in str(ph.placeholder_format.type) and "SUBTITLE" not in str(ph.placeholder_format.type)
                    target_pt = float(field.get("font_size_pt", 24.0 if is_title_slot else 14.5))
                    min_pt = float(field.get("min_font_pt", 16.0 if is_title_slot else 11.0))
                    tf = ph.text_frame if (ph is not None and ph.has_text_frame) else slide.shapes.add_textbox(*box).text_frame
                    res = _write_paragraphs(
                        tf,
                        field["paragraphs"],
                        box[2],
                        box[3],
                        target_pt,
                        min_pt,
                        latin_font,
                        cjk_font,
                        bold=bool(field.get("bold", is_title_slot)),
                        color_rgb=_hex_to_rgb(field["color"]) if field.get("color") else None,
                    )
                    if res["overflow_warning"]:
                        warnings.append(f"Slide {pno}: field {f_idx} reached min readable font {min_pt}pt; consider tightening copy or splitting slide")

            # Speaker notes + Q&A
            notes_parts = []
            if page_spec.get("notes"):
                notes_parts.append(str(page_spec["notes"]).strip())
            for qa in page_spec.get("qa", []):
                notes_parts.append(f"Q: {qa['question']}\nA: {qa['answer']} [{qa.get('source', '')}]")
            if notes_parts:
                ntf = slide.notes_slide.notes_text_frame
                if ntf is not None:
                    ntf.text = "\n\n".join(notes_parts)

            if "page" not in page_spec:
                _cleanup_empty_placeholders(slide)

            page_records.append({
                "page": pno,
                "role": page_spec.get("role", "content"),
                "layout": slide.slide_layout.name,
                "claim": page_spec.get("claim", ""),
                "sources": sources,
                "seconds": page_spec.get("seconds"),
                "omissions": omissions_log,
                "resolved_map": map_list,
                "required_labels": page_spec.get("required_labels", []),
            })

    # Enforce slide_count and time budget constraints if specified
    if "slide_count" in plan and len(prs.slides) != int(plan["slide_count"]):
        raise ValueError(f"Expected slide_count={plan['slide_count']}, got {len(prs.slides)}")
    durations = [r["seconds"] for r in page_records if r["seconds"] is not None]
    if any((not isinstance(t, (int, float)) or t <= 0) for t in durations):
        raise ValueError("Slide durations must be positive numbers")
    if "max_seconds" in plan and sum(durations) > float(plan["max_seconds"]):
        raise ValueError(f"Planned duration {sum(durations)}s exceeds max_seconds={plan['max_seconds']}s")

    # Apply deck-wide footer & slide numbering consistency if requested
    if plan.get("footer_text") or plan.get("slide_numbers"):
        _apply_footer_and_numbers(
            prs,
            footer_text=plan.get("footer_text"),
            slide_numbers=bool(plan.get("slide_numbers", False)),
            skip_cover=bool(plan.get("skip_cover_footer", True)),
            latin_font=latin_font,
            cjk_font=cjk_font,
            muted_rgb=muted_rgb,
        )

    # Verify untouched original slides stayed XML-identical when doing surgical edits without deck-wide footer edits
    untouched_verified = []
    if orig_slide_xml and not (plan.get("footer_text") or plan.get("slide_numbers")):
        for idx, old_xml in enumerate(orig_slide_xml, start=1):
            if idx not in modified_existing_pages:
                new_xml = etree.tostring(prs.slides[idx - 1]._element, method="c14n")
                if old_xml != new_xml:
                    raise ValueError(f"Untargeted slide {idx} XML unexpectedly changed during surgical edit")
                untouched_verified.append(idx)

    output_pptx.parent.mkdir(parents=True, exist_ok=True)
    prs.save(output_pptx)
    reopened = Presentation(output_pptx)
    if len(reopened.slides) != len(prs.slides):
        raise ValueError("Saved PPTX failed round-trip slide count check")

    # Optional speaker sheet markdown
    if plan.get("speaker_sheet"):
        elapsed = 0
        md_lines = [f"# Speaker Sheet — {plan.get('title', output_pptx.stem)}", ""]
        for rec in page_records:
            sec = rec.get("seconds") or 0
            timing = f" ({elapsed}s–{elapsed + sec}s)" if sec else ""
            elapsed += sec
            slide = reopened.slides[rec["page"] - 1]
            notes = slide.notes_slide.notes_text_frame.text.strip() if (slide.has_notes_slide and slide.notes_slide.notes_text_frame) else ""
            md_lines.append(f"## Slide {rec['page']}: {rec['claim']}{timing}")
            md_lines.append(f"- **Layout**: `{rec['layout']}` | **Role**: `{rec['role']}` | **Sources**: {', '.join(rec['sources'])}")
            if notes:
                md_lines.append(f"\n{notes}\n")
            md_lines.append("")
        output_pptx.with_name("speaker_sheet.md").write_text("\n".join(md_lines), encoding="utf-8")

    manifest = {
        "case_id": plan.get("case_id", ""),
        "base": base_rel,
        "base_sha256": base_sha,
        "base_slides_cleared": base_slides_cleared,
        "output": output_pptx.name,
        "output_sha256": sha256_file(output_pptx),
        "slide_count": len(reopened.slides),
        "slide_size_in": [round(reopened.slide_width / EMU_PER_INCH, 3), round(reopened.slide_height / EMU_PER_INCH, 3)],
        "theme_detected": theme,
        "fonts_applied": {"latin": latin_font, "cjk": cjk_font},
        "font_substitutions": font_substitutions,
        "planned_seconds": sum(durations),
        "untouched_slides_verified": untouched_verified,
        "pages": page_records,
        "uncertainties": plan.get("uncertainties", []),
        "warnings": warnings,
    }
    output_pptx.with_suffix(".sources.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plan", type=Path, help="Slide adaptation/creation JSON plan")
    ap.add_argument("material_root", type=Path, help="Root directory of input materials & templates")
    ap.add_argument("output_pptx", type=Path, help="Destination .pptx path")
    args = ap.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    res = build_deck(plan, args.material_root, args.output_pptx)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
