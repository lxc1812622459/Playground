"""Transfer self-contained native PowerPoint charts preserving editable chart XML and embedded Excel workbook."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn


def copy_native_chart(slide, box: tuple[int, int, int, int], spec: dict, remove_slot=None) -> str:
    """Copy an embedded Excel-backed PowerPoint chart into `slide` at `box` (left, top, width, height)."""
    deck = Presentation(Path(spec["file"]))
    page_idx = int(spec["page"]) - 1
    if not (0 <= page_idx < len(deck.slides)):
        raise ValueError(f"Chart source slide out of range: {spec['page']}")
    source = next(
        (s for s in deck.slides[page_idx].shapes if s.shape_id == spec["shape_id"]),
        None,
    )
    if source is None or not source.has_chart:
        raise ValueError(f"No native chart found at page {spec['page']} shape_id={spec['shape_id']}")

    original = source.chart.part
    rels = list(original.rels.values())
    pkg_rels = [r for r in rels if (not r.is_external) and r.reltype == RT.PACKAGE]
    if len(pkg_rels) != 1:
        raise ValueError("Chart uses external linked data or non-standard relationships; migrate with native Office")

    book = original.chart_workbook.xlsx_part
    if book is None:
        raise ValueError("Embedded chart Excel workbook is missing")

    left, top, width, height = box
    seed = CategoryChartData()
    seed.categories = ["placeholder"]
    seed.add_series("placeholder", [1])
    frame = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, left, top, width, height, seed)

    part = frame.chart.part
    xml = deepcopy(original._element)
    ext = xml.find(qn("c:externalData"))
    if ext is None or ext.get(qn("r:id")) != pkg_rels[0].rId:
        raise ValueError("Chart workbook r:id relationship could not be matched cleanly")
    dest_rel = next(r.rId for r in part.rels.values() if r.reltype == RT.PACKAGE)
    ext.set(qn("r:id"), dest_rel)
    part.chart_workbook.xlsx_part.blob = book.blob
    part._element = xml
    frame.name = source.name

    if remove_slot is not None:
        parent = remove_slot._element.getparent()
        if parent is not None:
            parent.remove(remove_slot._element)
    return frame.name
