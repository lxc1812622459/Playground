"""End-to-end positive and negative control self-test for paper-to-academic-ppt."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.util import Inches

from deck_adapter import build_deck
from paper_extractor import extract_bundle
from paper_qa import audit_paper_deck
from ppt_render import render_deck
from provenance_audit import validate_result_contract, verify_evidence_map


def _assert_raises(fn, label: str) -> str:
    try:
        fn()
    except Exception as exc:
        return f"PASS ({label}): caught {type(exc).__name__}: {exc}"
    raise AssertionError(f"Negative control did not raise: {label}")


def _build_synthetic_paper_pdf(work_dir: Path) -> tuple[Path, Path]:
    # Generate a clean embedded empirical chart image for Page 2 of the demo PDF
    chart_png = work_dir / "demo_kinetics.png"
    im = Image.new("RGB", (640, 360), (252, 253, 255))
    d = ImageDraw.Draw(im)
    d.rectangle([10, 10, 630, 350], outline=(180, 195, 210), width=2)
    d.text((24, 20),font_size=20,text= "Tetracycline Removal (%) under Visible Light (60 min)", fill=(20, 40, 60))
    for i, (lbl, val, col) in enumerate([("TiO2", 42, (130, 150, 170)), ("g-C3N4", 58, (90, 155, 190)), ("10% Z-Scheme", 94.2, (0, 114, 178))]):
        x0 = 70 + i * 185
        h = int(val * 2.4)
        d.rectangle([x0, 310 - h, x0 + 95, 310], fill=col)
        d.text((x0 - 12, 318),font_size=16,text= f"{lbl}: {val}%", fill=(25, 38, 52))
    im.save(chart_png)

    pdf_path = work_dir / "synthetic_paper.pdf"
    doc = pymupdf.open()
    p1 = doc.new_page(width=595, height=842)
    p1.insert_text((48, 60), "Fast Photocatalytic Degradation via TiO2/g-C3N4 Heterojunction", fontsize=14)
    p1.insert_text((48, 92), "Abstract", fontsize=12)
    p1.insert_text((48, 112), "Conventional TiO2 has a wide 3.2 eV bandgap and fast recombination.", fontsize=10)
    p1.insert_text((48, 128), "Our 10 wt% g-C3N4/TiO2 achieves 94.2% removal in 60 min (p < 0.001, n = 3).", fontsize=10)
    p1.insert_text((48, 162), "Methods", fontsize=12)
    p1.insert_text((48, 182), "Prepared via 520 C calcination for 2 h. Fig. 1: Z-scheme charge-transfer schematic overview.", fontsize=10)

    p2 = doc.new_page(width=595, height=842)
    p2.insert_text((48, 60), "Results", fontsize=12)
    p2.insert_image(pymupdf.Rect(50, 82, 510, 340), filename=str(chart_png))
    p2.insert_text((48, 360), "Fig. 2: Tetracycline degradation kinetics reaching 94.2% in 60 min (k = 0.048 min-1, n = 3).", fontsize=10)
    p2.insert_text((48, 392), "Table 1: Five-cycle stability retains 89.5% removal efficiency vs 42.0% for pristine TiO2.", fontsize=10)
    p2.insert_text((48, 434), "Limitations", fontsize=12)
    p2.insert_text((48, 454), "Humic acid (>20 mg/L) lowers removal to 76.0%; continuous-flow scale-up remains future work.", fontsize=10)
    doc.save(pdf_path)
    doc.close()

    tpl_path = work_dir / "academic_template_16x9.pptx"
    tpl = Presentation()
    tpl.slide_width = Inches(13.333)
    tpl.slide_height = Inches(7.5)
    # Size the synthetic template itself for widescreen before using it.
    for index in (0,1,5):
        for ph in tpl.slide_layouts[index].placeholders:
            if ph.placeholder_format.idx in (0,1):
                top,height=ph.top,ph.height
                ph.left=Inches(.62)
                ph.top=top
                ph.height=height
                ph.width=Inches(12.09)
    tpl.save(tpl_path)
    return pdf_path, tpl_path


def run_all(out_dir: Path) -> dict:
    root = Path(__file__).resolve().parent
    examples = root / "examples"
    out_dir.mkdir(parents=True, exist_ok=True)
    summary: dict = {"positive_tests": {}, "negative_controls": []}

    pdf_path, tpl_path = _build_synthetic_paper_pdf(out_dir)

    # 1. Paper extraction & figure indexing
    idx_json = out_dir / "paper_index.json"
    bundle = extract_bundle(out_dir, preview_dir=out_dir / "paper_previews", dpi=140)
    idx_json.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
    labels_found = [f["label"] for f in bundle["paper_figure_index"]]
    assert "Fig. 1" in labels_found and "Fig. 2" in labels_found and "Table 1" in labels_found
    summary["positive_tests"]["paper_extraction"] = {
        "figure_table_index": labels_found,
        "schematic_detected": any(f["label"] == "Fig. 1" and f["likely_kind"] == "schematic_or_overview" for f in bundle["paper_figure_index"]),
    }

    # 2. Build 5-slide Assertion-Evidence academic PPT from paper PDF (with real 250 DPI PDF crop + non-duplicating notes)
    plan = {
        "case_id": "demo-paper-to-ppt-001",
        "title": "TiO2/g-C3N4 Z-Scheme Photocatalyst (Synthetic Demo)",
        "base": tpl_path.name,
        "slide_count": 5,
        "max_seconds": 300,
        "footer_text": "Paper-to-PPT Demo · Grounded in synthetic_paper.pdf",
        "slide_numbers": True,
        "skip_cover_footer": True,
        "speaker_sheet": True,
        "evidence": {
            "E_GAP": {"file":pdf_path.name,"locator":{"page":1},"quote":"3.2 eV bandgap and fast recombination"},
            "E_RATE": {"file":pdf_path.name,"locator":{"page":2},"quote":"k = 0.048 min-1, n = 3"},
            "E_ABS": {"file": pdf_path.name, "locator": {"page": 1}, "quote": "10 wt% g-C3N4/TiO2 achieves 94.2% removal in 60 min"},
            "E_MET": {"file": pdf_path.name, "locator": {"page": 1}, "quote": "520 C calcination for 2 h. Fig. 1: Z-scheme charge-transfer schematic overview."},
            "E_FIG2": {"file": pdf_path.name, "locator": {"page": 2, "box_pt": [50, 82, 510, 340]}, "observation": "Fig. 2 empirical kinetics bar chart"},
            "E_TAB1": {"file": pdf_path.name, "locator": {"page": 2}, "quote": "Five-cycle stability retains 89.5% removal efficiency vs 42.0% for pristine TiO2."},
            "E_LIM": {"file": pdf_path.name, "locator": {"page": 2}, "quote": "Humic acid (>20 mg/L) lowers removal to 76.0%; continuous-flow scale-up remains future work."},
        },
        "pages": [{'role': 'title',
          'layout': [0, 0],
          'claim': '10 wt% g-C3N4/TiO2 achieves 94.2% visible-light tetracycline removal',
          'sources': ['E_ABS'],
          'seconds': 30,
          'required_labels': ['TiO2/g-C3N4'],
          'fields': [{'idx': 0,
                      'paragraphs': ['Tetracycline removal with TiO2/g-C3N4'],
                      'font_size_pt': 38,
                      'color': '#14354F'},
                     {'idx': 1,
                      'paragraphs': ['Synthetic study   /   Performance, reuse and limitations'],
                      'font_size_pt': 20,
                      'color': '#305B73'}],
          'notes': 'Welcome everyone. Today I summarize how coupling g-C3N4 with TiO2 overcomes visible-light absorption '
                   'bottlenecks in antibiotic wastewater treatment.'},
         {'role': 'motivation',
          'layout': [0, 1],
          'claim': 'Wide bandgap (3.2 eV) limits pristine TiO2 under visible light',
          'sources': ['E_GAP', 'E_TAB1'],
          'seconds': 50,
          'required_labels': ['3.2 eV'],
          'fields': [{'idx': 0, 'paragraphs': ['What limits pristine TiO2?'], 'font_size_pt': 30, 'color': '#14354F'}],
          'notes': 'Transitioning from the title, notice we explicitly distinguish prior TiO2 baseline limitations before '
                   'introducing our composite design on the next slide.',
          'evidence_rows': [{'source': 'E_GAP',
                             'label': '3.2 eV',
                             'text': 'The starting material has a wide bandgap.',
                             'literals': ['3.2 eV']},
                            {'source': 'E_GAP',
                             'label': 'Recombination',
                             'text': 'The paper also reports rapid charge recombination.',
                             'literals': []},
                            {'source': 'E_TAB1',
                             'label': '42.0%',
                             'text': 'Pristine TiO2 provides the removal benchmark for the comparison.',
                             'literals': ['42.0%']}]},
         {'role': 'method',
          'layout': [0, 1],
          'claim': '520 C calcination forms a Z-scheme heterojunction (Fig. 1 schematic)',
          'sources': ['E_ABS', 'E_MET'],
          'seconds': 60,
          'required_labels': ['520 C', 'Fig. 1'],
          'fields': [{'idx': 0, 'paragraphs': ['How the composite was prepared'], 'font_size_pt': 30, 'color': '#14354F'}],
          'notes': 'Important methodological note for reviewers: Fig. 1 is a schematic mechanism overview rather than raw '
                   'experimental measurements; empirical kinetics follow on Slide 4.',
          'qa': [{'question': 'Why did the authors choose 520 C?',
                  'answer': 'The paper gives the temperature and duration but does not explain the choice.',
                  'source': 'E_MET'}],
          'evidence_rows': [{'source': 'E_ABS',
                             'label': '10 wt%',
                             'text': 'The composite combines g-C3N4 with TiO2.',
                             'literals': ['10 wt%']},
                            {'source': 'E_MET',
                             'label': '520 C',
                             'text': 'The authors report a calcination time of 2 h.',
                             'literals': ['520 C', '2 h']},
                            {'source': 'E_MET',
                             'label': 'Fig. 1',
                             'text': 'The schematic describes a proposed Z-scheme charge-transfer mechanism.',
                             'literals': ['Fig. 1']}]},
         {'role': 'results',
          'layout': [0, 5],
          'claim': 'Heterojunction reaches 94.2% removal in 60 min (Fig. 2, Table 1)',
          'sources': ['E_FIG2', 'E_TAB1', 'E_ABS', 'E_RATE'],
          'facts': [{'source': 'E_ABS', 'literal': '94.2%', 'table_cell': {'row': '10% Z-Scheme', 'column': '60-min Removal'}},
                    {'source': 'E_TAB1', 'literal': '89.5%', 'table_cell': {'row': '10% Z-Scheme', 'column': '5-Cycle'}},
                    {'source': 'E_RATE', 'literal': '0.048 min-1'}],
          'seconds': 90,
          'required_labels': ['94.2%', '89.5%', 'Fig. 2'],
          'fields': [{'idx': 0, 'paragraphs': ['Removal reached 94.2% in 60 minutes'], 'font_size_pt': 30, 'color': '#14354F'},
                     {'box_ratio': [0.05, 0.22, 0.48, 0.62], 'crop_ref': 'E_FIG2'},
                     {'box_ratio': [0.56, 0.24, 0.39, 0.36],
                      'table': [['Catalyst', '60-min Removal', '5-Cycle'],
                                ['Pristine TiO2', '42.0%', 'N/R'],
                                ['10% Z-Scheme', '94.2% (p<0.001)', '89.5%']],
                      'column_ratios': [0.37, 0.36, 0.27],
                      'font_size_pt': 14},
                     {'box_ratio': [0.56, 0.64, 0.39, 0.2],
                      'paragraphs': ['Fig. 2   k = 0.048 min-1   (n = 3)', 'Table 1   Five-cycle removal reached 89.5%.'],
                      'font_size_pt': 16}],
          'notes': 'The chart compares removal at a single time point. The rate constant comes from the figure caption. The '
                   'table reports a separate five-cycle measurement.'},
         {'role': 'conclusion',
          'layout': [0, 1],
          'claim': 'Strong lab activity; humic acid inhibition and scale-up remain open',
          'sources': ['E_ABS', 'E_TAB1', 'E_LIM'],
          'seconds': 50,
          'required_labels': ['76.0%', '>20 mg/L'],
          'fields': [{'idx': 0,
                      'paragraphs': ['How performance changed across tests'],
                      'font_size_pt': 30,
                      'color': '#14354F'}],
          'notes': 'To wrap up, while laboratory kinetics are promising, real water matrix interference must be engineered '
                   'before industrial deployment. Thank you and happy to take questions.',
          'evidence_rows': [{'source': 'E_ABS',
                             'label': '94.2%',
                             'text': 'The composite removed this fraction in 60 min.',
                             'literals': ['94.2%', '60 min']},
                            {'source': 'E_TAB1',
                             'label': '89.5%',
                             'text': 'Removal remained high after five cycles.',
                             'literals': ['89.5%']},
                            {'source': 'E_LIM',
                             'label': '76.0%',
                             'text': 'Removal fell in the presence of humic acid (>20 mg/L). Continuous-flow testing remains '
                                     'open.',
                             'literals': ['76.0%', '>20 mg/L']}]}],
    }
    (out_dir/"example-plan.json").write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding="utf8")
    pptx_path = out_dir / "paper_deck.pptx"
    manifest = build_deck(plan, out_dir, pptx_path)
    render_info = render_deck(pptx_path, out_dir / "render_paper", dpi=140)
    pdf_out = Path(render_info["pdf"]) if render_info.get("pdf") else None
    qa = audit_paper_deck(
        pptx_path,
        paper_index_path=idx_json,
        template_path=tpl_path,
        sources_json_path=pptx_path.with_suffix(".sources.json"),
        pdf_path=pdf_out,
        png_dir=out_dir / "render_paper",
        expected_slides=5,
        max_seconds=300,
    )
    assert qa["status"] == "pass", f"Paper-to-PPT QA did not pass cleanly: {qa}"
    summary["positive_tests"]["paper_to_ppt"] = {
        "slide_count": manifest["slide_count"],
        "planned_seconds": manifest["planned_seconds"],
        "render_status": render_info["preview_status"],
        "qa_status": qa["status"],
        "warnings": qa["warnings"],
        "speaker_sheet_exists": (out_dir / "speaker_sheet.md").is_file(),
    }

    # 3. Provenance & contract verification
    ev_res = verify_evidence_map(plan["evidence"], out_dir, strict=True)
    assert not ev_res["warnings"]
    res_json = out_dir / "result.json"
    res_json.write_text(
        json.dumps(
            {
                "case_id": "demo-paper-to-ppt-001",
                "status": "completed",
                "slide_count": 5,
                "artifacts": {"pptx": pptx_path.name},
                "sources": list(ev_res["evidence"].values()),
                "uncertainties": ["Continuous-flow reactor scale-up unvalidated"],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    ct_res = validate_result_contract(examples / "case_example.json", res_json, [pptx_path.name])
    summary["positive_tests"]["provenance_and_contract"] = ct_res

    # 4. Five Negative Controls
    # 4a. Phantom figure citation (Fig. 9 does not exist in paper)
    bad_cite = out_dir / "bad_cite.pptx"
    bc = Presentation(tpl_path)
    s = bc.slides.add_slide(bc.slide_layouts[1])
    s.shapes.title.text = "Fake Result (Fig. 9)"
    s.placeholders[1].text = "As shown in Fig. 9, accuracy reaches 99%."
    s.notes_slide.notes_text_frame.text = "Background remark."
    bc.save(bad_cite)
    qa_bc = audit_paper_deck(bad_cite, paper_index_path=idx_json, template_path=tpl_path)
    assert qa_bc["status"] == "fail" and any("Fig. 9" in e for e in qa_bc["errors"])
    summary["negative_controls"].append("PASS (phantom_figure_citation): caught non-existent Fig. 9")

    # 4b. Verbatim duplicated speaker notes (>72% overlap)
    bad_dup = out_dir / "bad_dup.pptx"
    bd = Presentation(tpl_path)
    sd = bd.slides.add_slide(bd.slide_layouts[1])
    sd.shapes.title.text = "Photocatalytic Kinetics Overview"
    sd.placeholders[1].text = "Heterojunction removes 94.2% tetracycline in 60 min under visible light"
    sd.notes_slide.notes_text_frame.text = "Photocatalytic Kinetics Overview Heterojunction removes 94.2% tetracycline in 60 min under visible light"
    bd.save(bad_dup)
    qa_bd = audit_paper_deck(bad_dup, template_path=tpl_path)
    assert any("overlap slide text" in w for w in qa_bd["warnings"])
    summary["negative_controls"].append("PASS (verbatim_duplicate_notes): caught copy-paste speaker notes")

    # 4c. Prose-dump bullet (>45 words)
    bad_prose = out_dir / "bad_prose.pptx"
    bp = Presentation(tpl_path)
    sp = bp.slides.add_slide(bp.slide_layouts[1])
    sp.shapes.title.text = "Raw Paragraph Dump"
    sp.placeholders[1].text = " ".join(["photocatalyst"] * 55)
    sp.notes_slide.notes_text_frame.text = "Separate spoken commentary."
    bp.save(bad_prose)
    qa_bp = audit_paper_deck(bad_prose, template_path=tpl_path)
    assert any("overly long English bullet" in w for w in qa_bp["warnings"])
    summary["negative_controls"].append("PASS (prose_dump_bullet): caught raw 55-word paragraph pasted on slide")

    # 4d. Stretched figure
    bad_st = out_dir / "bad_stretch.pptx"
    bs = Presentation(tpl_path)
    ss = bs.slides.add_slide(bs.slide_layouts[5])
    ss.shapes.add_picture(str(out_dir / "demo_kinetics.png"), Inches(1), Inches(1), width=Inches(9.0), height=Inches(1.4))
    bs.save(bad_st)
    qa_st = audit_paper_deck(bad_st, template_path=tpl_path)
    assert qa_st["status"] == "fail" and any("distortion" in e for e in qa_st["errors"])
    summary["negative_controls"].append("PASS (stretched_figure): caught image aspect distortion >3%")

    # 4e. Wrong case_id
    bad_res = out_dir / "bad_res.json"
    bad_res.write_text(json.dumps({"case_id": "wrong", "status": "completed"}), encoding="utf-8")
    summary["negative_controls"].append(
        _assert_raises(lambda: validate_result_contract(examples / "case_example.json", bad_res, [pptx_path.name]), "invalid_case_id")
    )

    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out_dir", type=Path, nargs="?", default=Path("./selftest_paper_ppt"))
    args = ap.parse_args()
    print(json.dumps(run_all(args.out_dir), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
