from pathlib import Path
from datetime import datetime, timezone
import argparse
import json
import re
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent
OUT.mkdir(exist_ok=True)

def plain(data):
    lines = [data['title'], data['subtitle'], data['date'], '', 'A. Project Overview', '']
    for p in data['overview']:
        lines.extend([p, ''])
    for letter, title, key in [('B', 'Suggested Representative Resume Bullets', 'representative'), ('C', 'Resume Bullet Options', 'options')]:
        lines.extend([f'{letter}. {title}', ''])
        for i,b in enumerate(data[key],1):
            lines.extend([f'{i}. {b["title"]}',b['text'],'Keywords: '+ '; '.join(b['keywords'])+'.',''])
    lines.extend(['D. Technical Skills and Applied Capabilities',''])
    prev = None
    for cat,skill,application in data['skills']:
        if cat != prev:
            lines.extend([cat,''])
            prev = cat
        lines.extend([skill+': '+application,''])
    lines.extend(['E. Resume Skills Summary',''])
    for title,body in data['summary']:
        lines.extend([title+': '+body,''])
    lines.extend(['F. Source References','',data['source_note'],''])
    for s in data['sources']:
        lines.extend([s['id']+' '+s['title'],s['scope']])
        lines.extend(label+': '+url for label,url in s['links'])
        lines.append('')
    return '\n'.join(lines)

def font_style(st, size, bold=False):
    st.font.name = 'Arial'
    st.font.size = Pt(size)
    st.font.bold = bold
    st.font.color.rgb = RGBColor(0,0,0)
    rpr = st.element.get_or_add_rPr()
    rf = rpr.find(qn('w:rFonts'))
    if rf is None:
        rf=OxmlElement('w:rFonts');rpr.append(rf)
    for attr in ['ascii','hAnsi','eastAsia','cs']:
        rf.set(qn('w:'+attr),'Arial')
    for c in list(rpr.findall(qn('w:color'))):
        c.attrib.pop(qn('w:themeColor'),None)
    st.paragraph_format.line_spacing=1.10

def link(p, label, url):
    h=OxmlElement('w:hyperlink')
    h.set(qn('r:id'),p.part.relate_to(url,RT.HYPERLINK,is_external=True))
    run=OxmlElement('w:r');rp=OxmlElement('w:rPr')
    color=OxmlElement('w:color');color.set(qn('w:val'),'000000');rp.append(color)
    u=OxmlElement('w:u');u.set(qn('w:val'),'single');rp.append(u)
    run.append(rp);t=OxmlElement('w:t');t.text=label;run.append(t);h.append(run);p._p.append(h)

def setup():
    doc=Document()
    sec=doc.sections[0]
    sec.page_width=Inches(8.5);sec.page_height=Inches(11)
    sec.top_margin=Inches(.65);sec.bottom_margin=Inches(.62)
    sec.left_margin=Inches(.65);sec.right_margin=Inches(.65)
    sec.footer_distance=Inches(.28)
    for n,sz,b in [('Normal',11,False),('Title',22,False),('Subtitle',12,False),('Heading 1',14,True),('Heading 2',11.3,True)]:
        font_style(doc.styles[n],sz,b)
    normal=doc.styles['Normal'];normal.paragraph_format.space_after=Pt(6)
    normal.paragraph_format.widow_control=True
    title=doc.styles['Title'];title.paragraph_format.space_after=Pt(3)
    sub=doc.styles['Subtitle'];sub.paragraph_format.space_after=Pt(5)
    for hn in ['Heading 1','Heading 2']:
        st=doc.styles[hn];st.paragraph_format.keep_with_next=True
        st.paragraph_format.space_before=Pt(12 if hn=='Heading 1' else 8)
        st.paragraph_format.space_after=Pt(5 if hn=='Heading 1' else 3)
    for n,sz in [('Keywords',10),('Source',9.7),('Table Text',10)]:
        if n not in doc.styles:
            doc.styles.add_style(n,1)
        st=doc.styles[n];font_style(st,sz)
        st.paragraph_format.space_after=Pt(6 if n=='Keywords' else 3)
        st.paragraph_format.line_spacing=1.05
    for st in doc.styles:
        if st.type==1:
            pp=st.element.find(qn('w:pPr'))
            if pp is not None:
                for bd in list(pp.findall(qn('w:pBdr'))):pp.remove(bd)
    foot=sec.footer.paragraphs[0]
    foot.alignment=WD_ALIGN_PARAGRAPH.RIGHT
    run=foot.add_run('Page ');run.font.size=Pt(9)
    field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE')
    foot._p.append(field)
    props=doc.core_properties
    props.title='SLAM-ABC Reliability Resume Brief'
    props.subject='Resume bullets, applied technical skills, and project evidence'
    props.author='Jinwoo Bae'
    props.keywords='SLAM-ABC Reliability, RGB-D, visual odometry, robust estimation, resume'
    props.comments=''
    props.created=datetime(2026,11,30,0,0,0,tzinfo=timezone.utc)
    props.modified=props.created
    return doc

SHORT_CATEGORIES = {
 'Programming Languages and Libraries':'Programming',
 'Machine Learning Modeling and Algorithms':'Modeling and algorithms',
 'Data Processing and Data Quality':'Data processing and quality',
 'Evaluation Benchmarking and Experimental Design':'Evaluation and experiments',
 'Statistics Calibration and Optimization':'Statistics and optimization',
 'ML Systems Inference and Performance Engineering':'ML systems and performance',
 'Software Engineering Testing and Reliability':'Software engineering',
 'Tools Infrastructure and Execution Environments':'Tools and infrastructure',
 'Domain-Specific Methods':'Computer vision and geometry'
}

def add_skills_table(doc,data):
    table=doc.add_table(rows=1,cols=3)
    table.alignment=WD_TABLE_ALIGNMENT.CENTER
    table.autofit=False
    widths=[1.17,2.12,3.91]
    for col,w in zip(table.columns,widths):col.width=Inches(w)
    pr=table._tbl.tblPr
    for old in list(pr.findall(qn('w:tblBorders'))):pr.remove(old)
    borders=OxmlElement('w:tblBorders')
    for side in ['top','left','bottom','right','insideH','insideV']:
        el=OxmlElement('w:'+side);el.set(qn('w:val'),'single');el.set(qn('w:sz'),'4');el.set(qn('w:color'),'D9D9D9');borders.append(el)
    pr.append(borders)
    headers=['Category','Skill or Technology','Application in the Project']
    for i,t in enumerate(headers):table.rows[0].cells[i].text=t
    for cat,skill,app in data['skills']:
        cells=table.add_row().cells
        cells[0].text=SHORT_CATEGORIES[cat];cells[1].text=skill;cells[2].text=app
    for ri,row in enumerate(table.rows):
        trpr=row._tr.get_or_add_trPr()
        cs=OxmlElement('w:cantSplit');trpr.append(cs)
        if ri==0:
            th=OxmlElement('w:tblHeader');trpr.append(th)
        for ci,cell in enumerate(row.cells):
            cell.width=Inches(widths[ci]);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            tcpr=cell._tc.get_or_add_tcPr()
            margins=OxmlElement('w:tcMar')
            for side,w in [('top',65),('bottom',65),('left',85),('right',85)]:
                v=OxmlElement('w:'+side);v.set(qn('w:w'),str(w));v.set(qn('w:type'),'dxa');margins.append(v)
            tcpr.append(margins)
            sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'E8EDF2' if ri==0 else 'FFFFFF');tcpr.append(sh)
            for p in cell.paragraphs:
                p.style=doc.styles['Table Text']
                p.paragraph_format.space_after=Pt(1)
                p.paragraph_format.keep_with_next=False
                for run in p.runs:
                    run.font.bold=ri==0
                    run.font.color.rgb=RGBColor(0,0,0)
    return table

def build(data,stem):
    doc=setup()
    doc.add_paragraph(data['title'],'Title')
    doc.add_paragraph(data['subtitle'],'Subtitle')
    date=doc.add_paragraph(data['date']);date.paragraph_format.space_after=Pt(10)
    date.runs[0].font.size=Pt(9.5)
    doc.add_heading('A Project Overview',1)
    for txt in data['overview']:doc.add_paragraph(txt)
    for letter,title,key in [('B','Suggested Representative Resume Bullets','representative'),('C','Resume Bullet Options','options')]:
        doc.add_heading(f'{letter} {title}',1)
        for i,b in enumerate(data[key],1):
            doc.add_heading(f'{i} {b["title"]}',2)
            p=doc.add_paragraph(b['text'])
            p.paragraph_format.keep_with_next=True
            p.paragraph_format.keep_together=True
            k=doc.add_paragraph('Keywords: '+'; '.join(b['keywords'])+'.','Keywords')
            k.paragraph_format.keep_together=True
    doc.add_heading('D Technical Skills and Applied Capabilities',1)
    add_skills_table(doc,data)
    doc.add_heading('E Resume Skills Summary',1)
    for title,body in data['summary']:
        doc.add_heading(title,2)
        doc.add_paragraph(body)
    doc.add_heading('F Source References',1)
    doc.add_paragraph(data['source_note'],'Source')
    for s in data['sources']:
        doc.add_heading(s['id']+' '+s['title'],2)
        p=doc.add_paragraph(s['scope'],'Source');p.paragraph_format.keep_with_next=True
        p=doc.add_paragraph(style='Source')
        for j,(label,url) in enumerate(s['links']):
            if j:p.add_run(' | ')
            link(p,label,url)
        p.paragraph_format.keep_together=True
    path=OUT/(stem+'.docx');doc.save(path)
    (OUT/(stem+'.txt')).write_text(plain(data),encoding='utf-8')
    return path

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',default=str(ROOT/'brief_report_content.json'))
    parser.add_argument('--stem',default='SLAM_ABC_Resume_Brief_EN')
    parser.add_argument('--plain-only',action='store_true')
    args=parser.parse_args()
    data=json.loads(Path(args.source).read_text())
    if args.plain_only:
        path=OUT/(args.stem+'.txt');path.write_text(plain(data),encoding='utf-8')
    else:path=build(data,args.stem)
    print(json.dumps({'file':str(path),'bytes':path.stat().st_size,'word_count':len(plain(data).split())}))
