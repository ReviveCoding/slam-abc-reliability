from pathlib import Path
from io import BytesIO
import os, subprocess, re, json
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT=Path(__file__).resolve().parent
OUT=ROOT.parent
BUILD=OUT/'_build'
BUILD.mkdir(exist_ok=True)
STEM='SLAM_ABC_Comprehensive_Technical_Report_EN'

def fonts(style, name, size, bold=False):
    style.font.name=name
    style.font.size=Pt(size)
    style.font.bold=bold
    style.font.color.rgb=RGBColor(0,0,0)
    rpr=style.element.get_or_add_rPr()
    rf=rpr.find(qn('w:rFonts'))
    if rf is None:
        rf=OxmlElement('w:rFonts'); rpr.insert(0,rf)
    for key in ('ascii','hAnsi','eastAsia','cs'):
        rf.set(qn('w:'+key),name)

default_reference=subprocess.run(['pandoc','--print-default-data-file','reference.docx'],capture_output=True,check=True).stdout
ref=Document(BytesIO(default_reference))
for style in ref.styles:
    if re.fullmatch(r'Heading[1-9]',style.style_id):
        style.element.find(qn('w:name')).set(qn('w:val'),'heading '+style.style_id[-1])
    elif style.style_id=='Caption':
        style.element.find(qn('w:name')).set(qn('w:val'),'caption')
sec=ref.sections[0]
sec.page_width=Inches(8.5);sec.page_height=Inches(11)
sec.top_margin=Inches(.78);sec.bottom_margin=Inches(.78)
sec.left_margin=Inches(.85);sec.right_margin=Inches(.85)
sec.header_distance=Inches(.34);sec.footer_distance=Inches(.34)
sec.different_first_page_header_footer=True

for name in ('Normal','Body Text','First Paragraph','Compact'):
    if name not in ref.styles:
        ref.styles.add_style(name,1)
    s=ref.styles[name];fonts(s,'Liberation Serif',11)
    pf=s.paragraph_format;pf.space_before=Pt(0);pf.space_after=Pt(5)
    pf.line_spacing=1.08;pf.widow_control=True
    pf.keep_with_next=False
for name,size in [('Title',28),('Subtitle',18),('Heading 1',18),('Heading 2',13),('Heading 3',11.5),('Heading 4',11)]:
    s=ref.styles[name];fonts(s,'Liberation Sans',size,name.startswith('Heading'))
    pf=s.paragraph_format;pf.space_before=Pt(13 if name.startswith('Heading') else 4)
    pf.space_after=Pt(7);pf.keep_with_next=True
    pf.widow_control=True
    if name=='Heading 1':pf.page_break_before=True
ref.styles['Title'].paragraph_format.space_before=Pt(28)
ref.styles['Subtitle'].paragraph_format.space_after=Pt(16)
for name in ('Caption','Image Caption','Table Caption'):
    if name not in ref.styles:ref.styles.add_style(name,1)
    s=ref.styles[name];fonts(s,'Liberation Serif',9.8)
    s.paragraph_format.space_before=Pt(4);s.paragraph_format.space_after=Pt(9)
    s.paragraph_format.line_spacing=1.05
for name in ('Source Code','Verbatim Char'):
    if name not in ref.styles: ref.styles.add_style(name,1 if name=='Source Code' else 2)
    fonts(ref.styles[name],'Liberation Mono',8.6)
if 'Source Code' in ref.styles:
    ref.styles['Source Code'].paragraph_format.line_spacing=1.0
    ref.styles['Source Code'].paragraph_format.space_after=Pt(0)
for name in ('Header','Footer'):
    if name not in ref.styles:ref.styles.add_style(name,1)
    fonts(ref.styles[name],'Liberation Sans',9)
    ref.styles[name].paragraph_format.space_after=Pt(0)
    ref.styles[name].paragraph_format.tab_stops.clear_all()
if 'Hyperlink' not in ref.styles:ref.styles.add_style('Hyperlink',2)
ref.styles['Hyperlink'].font.color.rgb=RGBColor.from_string('214F75')
ref.styles['Hyperlink'].font.underline=False

header=sec.header.paragraphs[0]
header.text='SLAM-ABC Reliability'
header.add_run('\tComprehensive Technical Report')
header.paragraph_format.tab_stops.add_tab_stop(Inches(6.8),WD_TAB_ALIGNMENT.RIGHT)
footer=sec.footer.paragraphs[0]
footer.paragraph_format.tab_stops.add_tab_stop(Inches(6.8),WD_TAB_ALIGNMENT.RIGHT)
footer.text='30 November 2026\t'
fld=OxmlElement('w:fldSimple');fld.set(qn('w:instr'),'PAGE')
rr=OxmlElement('w:r');tt=OxmlElement('w:t');tt.text='1';rr.append(tt);fld.append(rr);footer._p.append(fld)

refpath=BUILD/'report_reference.docx';ref.save(refpath)
cmd=['pandoc',str(OUT/(STEM+'.md')),'-f','markdown+tex_math_single_backslash',
     '--standalone','--reference-doc='+str(refpath),'--resource-path='+str(OUT),
     '-o',str(OUT/(STEM+'.docx'))]
proc=subprocess.run(cmd,capture_output=True,text=True)
if proc.returncode:raise RuntimeError(proc.stderr)
(BUILD/'pandoc_conversion.log').write_text(proc.stderr)

doc=Document(OUT/(STEM+'.docx'))
doc.core_properties.title='SLAM-ABC Reliability'
doc.core_properties.subject='Comprehensive Technical Report'
doc.core_properties.author=''
doc.core_properties.last_modified_by=''
doc.core_properties.comments=''
doc.core_properties.keywords='visual odometry; reliability; pose estimation; observation correction; risk; reproducibility'
doc.core_properties.language='en-US'

# Request normal field updates when the editable document is opened.
settings=doc.settings.element
uf=settings.find(qn('w:updateFields'))
if uf is None:uf=OxmlElement('w:updateFields');settings.append(uf)
uf.set(qn('w:val'),'true')

table_widths=[]
for table in doc.tables:
    headers=[c.text for c in table.rows[0].cells]
    cols=len(headers)
    if headers[0]=='Symbol or name': widths=[1.55,5.25]
    elif headers[0]=='Contribution':widths=[1.3,2.45,3.05]
    elif headers[0]=='Identifier suffix':widths=[1.50,.75,.75,1.38,1.22,1.2]
    elif headers[0]=='Candidate':widths=[1.05,1.50,4.25]
    elif headers[0]=='Layer':widths=[1.1,3.2,2.5]
    elif headers[0]=='Quantity':widths=[1.25,2.55,3.0]
    elif headers[0]=='Stored method' and cols==7:widths=[1.8,.84,.84,.88,.81,.81,.82]
    elif headers[0]=='Stored method' and cols==6:widths=[1.8,1,1,1.05,1.05,.9]
    elif headers[0]=='Requirement':widths=[1.62,1.28,1.48,1.48,.94]
    elif headers[0]=='Design':widths=[.65,1.4,.8,.8,1.45,1.7]
    elif headers[0]=='Design and horizon':widths=[1.2,1.25,1.35,1.5,1.5]
    elif headers[0]=='Metric' and cols==4:widths=[2.3,1.5,1.5,1.5]
    elif headers[0]=='Metric' and cols==3:widths=[3.4,1.7,1.7]
    elif headers[0]=='Recording' and cols==7:widths=[1.6,.95,.95,.95,.8,.8,.75]
    elif headers[0]=='Setting':widths=[1.8,5]
    elif headers[0]=='Component' and cols==2:widths=[2.3,4.5]
    elif cols==3:widths=[1.35,2.7,2.75]
    elif cols==4:widths=[2.0,1.6,1.6,1.6]
    elif cols==6:widths=[1.7,1.02,1.02,1.02,1.02,1.02]
    elif cols==7:widths=[1.7,.85,.85,.85,.85,.85,.85]
    else:widths=[6.8/cols]*cols
    assert len(widths)==cols,(headers,widths)
    scale=6.8/sum(widths);widths=[x*scale for x in widths]
    table.autofit=False;table.alignment=WD_TABLE_ALIGNMENT.CENTER
    for j,c in enumerate(table.columns):c.width=Inches(widths[j])
    pr=table._tbl.tblPr
    borders=pr.find(qn('w:tblBorders'))
    if borders is None:borders=OxmlElement('w:tblBorders');pr.append(borders)
    for edge in ('top','left','bottom','right','insideH','insideV'):
        el=OxmlElement('w:'+edge);el.set(qn('w:val'),'single');el.set(qn('w:sz'),'4');el.set(qn('w:color'),'C5CCD1');borders.append(el)
    margins=OxmlElement('w:tblCellMar')
    for edge in ('top','left','bottom','right'):
        x=OxmlElement('w:'+edge);x.set(qn('w:w'),'70' if edge in ('top','bottom') else '75');x.set(qn('w:type'),'dxa');margins.append(x)
    pr.append(margins)
    for ri,row in enumerate(table.rows):
        rp=row._tr.get_or_add_trPr()
        no_split=OxmlElement('w:cantSplit');rp.append(no_split)
        if ri==0:
            rep=OxmlElement('w:tblHeader');rp.append(rep)
        for j,cell in enumerate(row.cells):
            cell.width=Inches(widths[j]);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            if ri==0:
                sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'E7EDF1');cell._tc.get_or_add_tcPr().append(sh)
            for p in cell.paragraphs:
                p.style=doc.styles['Normal']
                pf=p.paragraph_format;pf.space_before=Pt(0);pf.space_after=Pt(2)
                pf.line_spacing=1.03;pf.keep_with_next=(ri==0);pf.widow_control=True
                for r in p.runs:
                    r.font.name='Liberation Sans';r.font.size=Pt(9.2 if cols>=6 else 9.8)
                    r.font.color.rgb=RGBColor(0,0,0);r.font.bold=(ri==0)
                # Hyperlink and math runs are retained; set their ordinary text size too.
                for rp2 in p._p.xpath('.//w:rPr'):
                    sz=rp2.find(qn('w:sz'))
                    if sz is None:sz=OxmlElement('w:sz');rp2.append(sz)
                    sz.set(qn('w:val'),str(round((9.2 if cols>=6 else 9.8)*2)))
    table_widths.append({'header':headers,'widths_inches':widths,'rows':len(table.rows)})

contents=False
for p in doc.paragraphs:
    tx=p.text.strip()
    if tx=='Contents' and p.style.name=='Heading 1':contents=True;continue
    if tx=='Notation and terminology' and p.style.name=='Heading 1':contents=False
    if contents and tx:
        p.paragraph_format.space_after=Pt(6)
        p.paragraph_format.line_spacing=1.05
        p.paragraph_format.tab_stops.add_tab_stop(Inches(6.8),WD_TAB_ALIGNMENT.RIGHT)
        links=p._p.xpath('./w:hyperlink')
        if links:
            anchor=links[0].get(qn('w:anchor'))
            if anchor:
                p.add_run('\t')
                field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGEREF '+anchor+' \\h')
                rr=OxmlElement('w:r');tt=OxmlElement('w:t');tt.text='1';rr.append(tt);field.append(rr);p._p.append(field)
    if tx.startswith('Table ') and re.match(r'Table [A-Z0-9]+\.\d+\.',tx):
        p.style=doc.styles['Caption'];p.paragraph_format.keep_with_next=True
    elif re.match(r'Figure \d+\.',tx):
        p.style=doc.styles['Caption'];p.paragraph_format.keep_with_next=False
    if p._p.xpath('.//w:drawing'):
        p.alignment=WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_with_next=True
        p.paragraph_format.space_before=Pt(10)
        p.paragraph_format.space_after=Pt(0)
    if re.fullmatch('[0-9a-f]{64}',tx):
        for r in p.runs:r.font.name='Liberation Mono';r.font.size=Pt(8.4)
    if p.style.name.startswith('Heading 3'):
        # Compact evidence entries and seed subheadings.
        p.paragraph_format.space_before=Pt(9)
        p.paragraph_format.space_after=Pt(4)
    if p.style.name=='Source Code':
        p.paragraph_format.left_indent=Inches(.08)
        p.paragraph_format.right_indent=Inches(.06)
        p.paragraph_format.keep_with_next=False
        shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'F4F6F7');p._p.get_or_add_pPr().append(shade)

doc.save(OUT/(STEM+'.docx'))
(BUILD/'document_build.json').write_text(json.dumps({'tables':table_widths,'docx_path':str(OUT/(STEM+'.docx')),
    'pandoc_warnings':proc.stderr,'page_inches':[8.5,11],'body_font':'Liberation Serif','body_font_pt':11,
    'scientific_experiments_run':False,'generated_files_previewed':False},indent=2)+'\n')
print(json.dumps({'docx':str(OUT/(STEM+'.docx')),'tables':len(doc.tables),
                  'images':len(doc.inline_shapes),'pandoc_warning_chars':len(proc.stderr)}))
