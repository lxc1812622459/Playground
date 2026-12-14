"""Programmatic positive and negative control self-test for academic-ppt-template-adapter."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches, Pt

from deck_adapter import build_deck
from font_utils import best_slide_fonts, discover_fonts
from ppt_qa import audit_deck
from ppt_render import render_deck
from provenance_audit import validate_result_contract, verify_evidence_map
from source_inspector import inspect_directory
from template_inspector import inspect_pptx


def _assert_raises(fn, label: str) -> str:
    try:
        fn()
    except Exception as exc:
        return f"PASS ({label}): caught {type(exc).__name__}: {exc}"
    raise AssertionError(f"Negative control did not raise: {label}")


def _make_demo_chart_png(path: Path, title: str, accent: tuple[int, int, int]) -> None:
    im = Image.new("RGB", (800, 480), (250, 252, 255))
    draw = ImageDraw.Draw(im)
    draw.rectangle([10, 10, 790, 470], outline=(190, 205, 220), width=2)
    draw.text((28, 22), title, fill=(20, 40, 60))
    bars = [("Neat", 210), ("MMM-10", 340), ("MMM-15", 480)]
    for idx, (lbl, val) in enumerate(bars):
        x0 = 110 + idx * 210
        h = int(val * 0.65)
        draw.rectangle([x0, 410 - h, x0 + 110, 410], fill=accent)
        draw.text((x0 + 25, 420), f"{lbl}: {val}", fill=(30, 45, 60))
    im.save(path)


def _create_synthetic_template_and_source(work_dir: Path) -> tuple[Path, Path, Path, Path]:
    # 1. Target 16:9 Academic Template (no slides, clean master layouts)
    tpl_path = work_dir / "target_template_16x9.pptx"
    tpl = Presentation()
    tpl.slide_width = Inches(13.333)
    tpl.slide_height = Inches(7.5)
    tpl.save(tpl_path)

    # 2. Sample figures
    fig1 = work_dir / "fig_perm.png"
    fig2 = work_dir / "fig_sel.png"
    _make_demo_chart_png(fig1, "Fig. 2a: CO2 Permeability (Barrer)", (0, 114, 178))
    _make_demo_chart_png(fig2, "Fig. 2b: CO2/N2 Selectivity", (0, 158, 115))

    # 3. Legacy 4:3 Starting Deck with text, image, merged table, native Excel chart, and notes
    src_path = work_dir / "legacy_4x3_deck.pptx"
    src = Presentation()
    src.slide_width = Inches(10.0)
    src.slide_height = Inches(7.5)

    # Slide 1: Cover
    s1 = src.slides.add_slide(src.slide_layouts[0])
    s1.shapes.title.text = "CO2 Membrane Separation Study"
    s1.placeholders[1].text = "Synthetic 4:3 Legacy Deck for Migration Test"
    s1.notes_slide.notes_text_frame.text = "Introduce the motivation for CO2 membrane separation."

    # Slide 2: Text + Image
    s2 = src.slides.add_slide(src.slide_layouts[1])
    s2.shapes.title.text = "Experimental Method & Permeability"
    tf = s2.placeholders[1].text_frame
    tf.text = "Synthesized MMM-15 with 15 wt% MOF filler at 80 °C"
    p2 = tf.add_paragraph()
    p2.text = "Tested at 0.5 MPa (15% CO2 / 85% N2)"
    p2.level = 1
    s2.shapes.add_picture(str(fig1), Inches(5.3), Inches(2.0), width=Inches(4.2))
    s2.notes_slide.notes_text_frame.text = "Highlight casting temperature 80 C and mixed gas condition."

    # Slide 3: Merged Table + Embedded Native Chart
    s3 = src.slides.add_slide(src.slide_layouts[5])
    s3.shapes.title.text = "Quantitative Benchmark (Table 1)"
    t_shape = s3.shapes.add_table(3, 3, Inches(0.6), Inches(1.8), Inches(4.5), Inches(2.2))
    tbl = t_shape.table
    tbl.cell(0, 0).text = "Membrane"
    tbl.cell(0, 1).text = "CO2 Perm (Barrer)"
    tbl.cell(0, 2).text = "Selectivity"
    tbl.cell(1, 0).text = "Neat Polymer"
    tbl.cell(1, 1).text = "210"
    tbl.cell(1, 2).text = "28.0"
    tbl.cell(2, 0).text = "MMM-15"
    tbl.cell(2, 1).text = "480"
    tbl.cell(2, 2).text = "42.5"
    # Add self-contained native chart with embedded Excel workbook
    cdata = CategoryChartData()
    cdata.categories = ["Neat", "MMM-15"]
    cdata.add_series("CO2 Permeability", (210, 480))
    s3.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(5.3), Inches(1.8), Inches(4.2), Inches(3.8), cdata)
    s3.notes_slide.notes_text_frame.text = "MMM-15 doubles permeability while improving selectivity to 42.5."

    src.save(src_path)
    return tpl_path, src_path, fig1, fig2


def run_all(out_dir: Path) -> dict:
    root = Path(__file__).resolve().parent
    examples = root / "examples"
    out_dir.mkdir(parents=True, exist_ok=True)
    summary: dict = {"positive_tests": {}, "negative_controls": []}

    # 0. Font discovery & template/source inspection
    fonts = discover_fonts()
    latin, cjk = best_slide_fonts(needs_cjk=True)
    summary["positive_tests"]["font_discovery"] = {"method": fonts["method"], "latin": latin, "cjk": cjk}

    tpl_path, src_path, fig1, fig2 = _create_synthetic_template_and_source(out_dir)
    # Copy text example into out_dir so material_root contains all demo inputs cleanly
    src_txt = out_dir / "source_paper_example.txt"
    src_txt.write_text((examples / "source_paper_example.txt").read_text(encoding="utf-8"), encoding="utf-8")

    tpl_info = inspect_pptx(tpl_path)
    src_info = inspect_pptx(src_path)
    assert tpl_info["aspect_ratio"] == "16:9" and src_info["aspect_ratio"] == "4:3"
    inv = inspect_directory(out_dir)
    summary["positive_tests"]["inspection"] = {
        "template_aspect": tpl_info["aspect_ratio"],
        "source_aspect": src_info["aspect_ratio"],
        "files_inventoried": len(inv["files"]),
    }

    # 1. Positive Test 1: 4:3 -> 16:9 full deck migration preserving image, table, native chart, notes & footer
    mig_plan = {
        "case_id": "demo-ppt-adapt-001",
        "title": "Migrated 16:9 Academic Deck",
        "base": tpl_path.name,
        "slide_count": 3,
        "max_seconds": 300,
        "footer_text": "Synthetic Academic Seminar — Template Migration Demo",
        "slide_numbers": True,
        "skip_cover_footer": True,
        "speaker_sheet": True,
        "pages": [
            {
                "role": "title",
                "layout": [0, 0],
                "claim": "Cover adapted from 4:3 to 16:9 template",
                "sources": ["E1"],
                "seconds": 30,
                "required_labels": ["CO2 Membrane Separation"],
                "transfer": {"file": src_path.name, "page": 1},
            },
            {
                "role": "method",
                "layout": [0, 3],
                "claim": "MMM-15 synthesis and permeability figure migrated cleanly",
                "sources": ["E2"],
                "seconds": 90,
                "required_labels": ["MMM-15", "80 °C"],
                "transfer": {"file": src_path.name, "page": 2},
            },
            {
                "role": "results",
                "layout": [0, 3],
                "claim": "Benchmark table and embedded native Excel chart preserved",
                "sources": ["E3"],
                "seconds": 90,
                "required_labels": ["480", "42.5"],
                "transfer": {"file": src_path.name, "page": 3},
            },
        ],
    }
    migrated_pptx = out_dir / "migrated_16x9.pptx"
    mig_manifest = build_deck(mig_plan, out_dir, migrated_pptx)
    mig_render = render_deck(migrated_pptx, out_dir / "render_migrated", dpi=140)
    mig_pdf = Path(mig_render["pdf"]) if mig_render.get("pdf") else None
    mig_qa = audit_deck(
        migrated_pptx,
        template_path=tpl_path,
        pdf_path=mig_pdf,
        png_dir=out_dir / "render_migrated",
        expected_slides=3,
        required_labels_by_page={1: ["CO2 Membrane Separation"], 2: ["MMM-15"], 3: ["480", "42.5"]},
    )
    assert mig_qa["status"] != "fail", f"Migrated deck QA failed: {mig_qa}"
    # Verify native chart survived inside migrated slide 3
    reopened_mig = Presentation(migrated_pptx)
    assert any(s.has_chart for s in reopened_mig.slides[2].shapes), "Native embedded chart lost during migration"
    summary["positive_tests"]["migration_4x3_to_16x9"] = {
        "slide_count": mig_manifest["slide_count"],
        "native_chart_preserved": True,
        "render_status": mig_render["preview_status"],
        "qa_status": mig_qa["status"],
        "warnings": mig_qa["warnings"],
    }

    # 2. Positive Test 2: Paper-to-Template creation (Chinese + multi-figure side-by-side + themed table)
    create_plan = {
        "case_id": "demo-ppt-adapt-001",
        "title": "高选择性 CO2 分离膜学术汇报（合成演示）",
        "base": tpl_path.name,
        "slide_count": 4,
        "max_seconds": 360,
        "footer_text": "学术模板适配演示 · 证据可溯源",
        "slide_numbers": True,
        "skip_cover_footer": True,
        "pages": [
            {
                "role": "title",
                "layout": [0, 0],
                "claim": "高选择性 CO2 捕集膜分离研究",
                "sources": ["E1"],
                "seconds": 30,
                "fields": [
                    {"idx": 0, "paragraphs": ["高选择性 CO2 捕集膜分离研究"]},
                    {"idx": 1, "paragraphs": ["合成演示稿 · 16:9 模板母版继承与批量一致化"]},
                ],
                "notes": "开场交代 CO2 捕集背景与膜分离研究问题。",
            },
            {
                "role": "method",
                "layout": [0, 1],
                "claim": "15 wt% MOF 混合基质膜制备工艺与条件",
                "sources": ["E2"],
                "seconds": 90,
                "fields": [
                    {"idx": 0, "paragraphs": ["一、研究问题与 MMM-15 制备条件"]},
                    {
                        "idx": 1,
                        "paragraphs": [
                            {"text": "传统胺吸收再生能耗高达 3.6 GJ/tCO2，亟需低能耗膜分离方案", "level": 0},
                            {"text": "制备条件：15 wt% MOF 填料，80 °C 浇铸成膜", "level": 0},
                            {"text": "测试工况：0.5 MPa 混合气（15% CO2 / 85% N2），n=3 独立批次", "level": 1},
                        ],
                    },
                ],
                "notes": "重点说明 3.6 GJ/tCO2 能耗痛点与 80 °C 制膜条件。",
            },
            {
                "role": "results",
                "layout": [0, 5],
                "claim": "双图等比并排展示渗透率与选择性同步突破",
                "sources": ["E3"],
                "seconds": 120,
                "fields": [
                    {"idx": 0, "paragraphs": ["二、关键性能对比（Fig. 2a & Fig. 2b）"]},
                    {
                        "box_ratio": [0.06, 0.22, 0.88, 0.64],
                        "images": [
                            {"image": fig1.name, "caption": "Fig. 2a CO2 渗透率（480 Barrer，来源：Table 1）"},
                            {"image": fig2.name, "caption": "Fig. 2b CO2/N2 选择性（42.5，来源：Table 1）"},
                        ],
                    },
                ],
                "notes": "左右等比呈现双图，无拉伸畸变，图注与原文编号一致。",
            },
            {
                "role": "conclusion",
                "layout": [0, 5],
                "claim": "性能汇总表与长期塑化局限性说明",
                "sources": ["E3", "E4"],
                "seconds": 90,
                "fields": [
                    {"idx": 0, "paragraphs": ["三、性能汇总与研究限制"]},
                    {
                        "box_ratio": [0.06, 0.22, 0.88, 0.36],
                        "table": [
                            ["膜材料", "CO2 渗透率 (Barrer)", "CO2/N2 选择性", "测试批次"],
                            ["纯聚合物基膜", "210", "28.0", "n=3"],
                            ["MMM-15 (15 wt% MOF)", "480", "42.5", "n=3"],
                        ],
                        "column_ratios": [0.34, 0.26, 0.24, 0.16],
                    },
                    {
                        "box_ratio": [0.06, 0.62, 0.88, 0.24],
                        "paragraphs": [
                            "结论：MMM-15 同步提升渗透率（+129%）与选择性（+52%）。",
                            "限制（诚实披露）：超过 500 h 湿气工况下的长期塑化行为仍待中试验证。",
                        ],
                    },
                ],
                "notes": "总结核心结论并诚实披露 500 h 长期塑化限制。",
            },
        ],
    }
    created_pptx = out_dir / "created_cjk_16x9.pptx"
    build_deck(create_plan, out_dir, created_pptx)
    create_qa = audit_deck(created_pptx, template_path=tpl_path, expected_slides=4)
    assert create_qa["status"] != "fail", f"Created CJK deck QA failed: {create_qa}"
    summary["positive_tests"]["paper_to_template_cjk"] = {
        "slide_count": 4,
        "qa_status": create_qa["status"],
        "warnings": create_qa["warnings"],
    }

    # 3. Positive Test 3: Surgical in-place edit preserving untouched slides XML C14N
    target_shape = next(s for s in Presentation(created_pptx).slides[1].shapes if s.has_text_frame and "3.6 GJ/tCO2" in s.text)
    edit_plan = {
        "case_id": "demo-ppt-adapt-001",
        "base": created_pptx.name,
        "pages": [
            {
                "page": 2,
                "claim": "Surgical numeric annotation update on slide 2",
                "sources": ["E1"],
                "edits": [{"shape_id": target_shape.shape_id, "before": "3.6 GJ/tCO2", "after": "3.6 GJ/tCO2 (amine baseline)"}],
            }
        ],
    }
    edited_pptx = out_dir / "edited_surgical.pptx"
    ed_manifest = build_deck(edit_plan, out_dir, edited_pptx)
    assert set(ed_manifest["untouched_slides_verified"]) == {1, 3, 4}
    summary["positive_tests"]["surgical_edit"] = {"untouched_slides_verified": ed_manifest["untouched_slides_verified"]}

    # 4. Evidence & output_contract check
    ev_map = {
        "E1": {"file": "source_paper_example.txt", "locator": {"lines": [2, 3]}, "quote": "3.6 GJ/tCO2"},
        "E2": {"file": src_path.name, "locator": {"page": 2}, "quote": "15 wt% MOF filler"},
    }
    ev_res = verify_evidence_map(ev_map, out_dir, strict=True)
    assert not ev_res["warnings"]

    res_json = out_dir / "result.json"
    res_json.write_text(
        json.dumps(
            {
                "case_id": "demo-ppt-adapt-001",
                "status": "completed",
                "slide_count": 3,
                "artifacts": {"pptx": migrated_pptx.name},
                "sources": list(ev_res["evidence"].values()),
                "uncertainties": ["Long-term plasticization beyond 500 h not yet validated"],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    ct_res = validate_result_contract(examples / "case_example.json", res_json, [migrated_pptx.name])
    summary["positive_tests"]["provenance_and_contract"] = ct_res

    # 5. Negative Controls (5 distinct failure modes)
    # 5a. Stretched image (>3% aspect distortion)
    bad_stretch = out_dir / "bad_stretch.pptx"
    bs = Presentation(tpl_path)
    bs_s = bs.slides.add_slide(bs.slide_layouts[5])
    bs_s.shapes.add_picture(str(fig1), Inches(1), Inches(1), width=Inches(8.0), height=Inches(1.5))
    bs.save(bad_stretch)
    qa_st = audit_deck(bad_stretch, template_path=tpl_path)
    assert qa_st["status"] == "fail" and any("distortion" in e for e in qa_st["errors"])
    summary["negative_controls"].append("PASS (image_stretch_distortion): caught stretched image >3%")

    # 5b. Unreadable crushed font (<9pt)
    bad_font = out_dir / "bad_font.pptx"
    bf = Presentation(tpl_path)
    bf_s = bf.slides.add_slide(bf.slide_layouts[5])
    tb = bf_s.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(2))
    r = tb.text_frame.paragraphs[0].add_run()
    r.text = "Crushed unreadable paragraph text"
    r.font.size = Pt(7.5)
    bf.save(bad_font)
    qa_bf = audit_deck(bad_font, template_path=tpl_path)
    assert qa_bf["status"] == "fail" and any("unreadable font" in e for e in qa_bf["errors"])
    summary["negative_controls"].append("PASS (unreadable_font_floor): caught 7.5pt crushed text")

    # 5c. Wrong aspect ratio vs target template (4:3 deck audited against 16:9 template)
    qa_ar = audit_deck(src_path, template_path=tpl_path)
    assert qa_ar["status"] == "fail" and any("do not match template" in e for e in qa_ar["errors"])
    summary["negative_controls"].append("PASS (aspect_ratio_mismatch): caught 4:3 vs 16:9 mismatch")

    # 5d. Strict broken quote
    summary["negative_controls"].append(
        _assert_raises(
            lambda: verify_evidence_map(
                {"BAD": {"file": "source_paper_example.txt", "locator": {"lines": [2, 3]}, "quote": "FAKE_NUMBER_999"}},
                out_dir,
                strict=True,
            ),
            "strict_broken_quote",
        )
    )

    # 5e. Wrong case_id in result.json
    bad_res = out_dir / "bad_result.json"
    bad_res.write_text(json.dumps({"case_id": "wrong-case", "status": "completed"}), encoding="utf-8")
    summary["negative_controls"].append(
        _assert_raises(
            lambda: validate_result_contract(examples / "case_example.json", bad_res, [migrated_pptx.name]),
            "invalid_case_id_contract",
        )
    )

    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out_dir", type=Path, nargs="?", default=Path("./selftest_ppt"))
    args = ap.parse_args()
    print(json.dumps(run_all(args.out_dir), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
