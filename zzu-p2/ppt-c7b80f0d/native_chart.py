"""Transfer self-contained native PowerPoint charts, preserving the chart XML and workbook."""
from copy import deepcopy
from pathlib import Path
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.oxml.ns import qn
from pptx.opc.constants import RELATIONSHIP_TYPE as RT


def copy_chart(slide,slot,spec):
    deck=Presentation(Path(spec['file']))
    source=next(s for s in deck.slides[spec['page']-1].shapes if s.shape_id==spec['shape_id'])
    original=source.chart.part
    rels=list(original.rels.values())
    if len(rels)!=1 or rels[0].is_external or rels[0].reltype!=RT.PACKAGE:
        raise ValueError('Use native Office transfer for linked data or additional chart relationships')
    book=original.chart_workbook.xlsx_part
    if book is None:
        raise ValueError('Embedded chart workbook is missing')
    data=CategoryChartData()
    data.categories=['placeholder']
    data.add_series('placeholder',[1])
    frame=slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,slot.left,slot.top,slot.width,slot.height,data)
    part=frame.chart.part
    xml=deepcopy(original._element)
    ext=xml.find(qn('c:externalData'))
    if ext is None or ext.get(qn('r:id'))!=rels[0].rId:
        raise ValueError('Chart workbook relationship cannot be verified')
    ext.set(qn('r:id'),next(r.rId for r in part.rels.values() if r.reltype==RT.PACKAGE))
    part.chart_workbook.xlsx_part.blob=book.blob
    part._element=xml
    frame.name=source.name
    slot._element.getparent().remove(slot._element)
