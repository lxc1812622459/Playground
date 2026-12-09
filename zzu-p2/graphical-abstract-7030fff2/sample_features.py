"""Extend the synthetic example with a profile-specific feature exercise."""
from pathlib import Path
from profile_name import PROFILE


def extend(root,job):
    if PROFILE in ('schematic','pathway','abstract'):
        plan=job['diagram']
        if PROFILE=='schematic':
            with (root/'source.txt').open('a',encoding='utf8') as f:
                f.write('\nSynthetic image calibration: 4 drawing units per mm.\n')
            job['evidence']['cal']={'file':'source.txt','locator':{'lines':[8,8]},'quote':'4 drawing units per mm'}
            plan['scale_bars']=[{'at':[55,315],'value':20,'units':'mm','canvas_units_per_unit':4,'source':'cal','calibration_note':'Synthetic calibrated region; 20 mm spans 80 drawing units.'}]
        elif PROFILE=='abstract':
            plan['size'][1]+=70
            plan['annotations']=[{'at':[45,370],'role':'conclusion','lines':['Group A retained 12 mg under the matched test.'],'source':'r6','source_literals':['12 mg']}]
        else:
            plan['nodes'][0]['entity_type']='cell state'
        return
    from pptx import Presentation
    from pptx.util import Inches
    p=job['pages'][0]
    p['facts']=[{'literal':'12 mg','source':'mass'}]
    if PROFILE=='talk':
        job['speaker_sheet']=True
        p['transition']='Next consider the boundary of this comparison.'
    elif PROFILE=='template':
        from pptx.enum.chart import XL_CHART_TYPE
        from pptx.chart.data import CategoryChartData
        source=Presentation(root/'original.pptx')
        slide=source.slides[0]
        data=CategoryChartData()
        data.categories=['A','B']
        data.add_series('Mass (mg)',[12,8])
        frame=slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(2), Inches(5), Inches(3),data)
        frame.chart.has_title=True
        frame.chart.chart_title.text_frame.text='Measured mass (mg)'
        p['layout']=[0,3]
        p['transfer']['map'].append({'shape_id':frame.shape_id,'idx':2})
        source.save(root/'original.pptx')
    elif PROFILE=='edit':
        source=Presentation(root/'original.pptx')
        shape=source.slides[0].shapes.add_table(1,2, Inches(1), Inches(5), Inches(4), Inches(.5))
        shape.table.cell(0,0).text='Sample A'
        shape.table.cell(0,1).text='21 mg'
        p['edits'].append({'shape_id':shape.shape_id,'cell':[0,1],'before':'21 mg','after':'12 mg'})
        source.save(root/'original.pptx')
