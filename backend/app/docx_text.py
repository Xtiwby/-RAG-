"""Read Word body order, heading styles and table relationships."""
import re
import zipfile
from xml.etree import ElementTree as ET

NS={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
W='{'+NS['w']+'}'

def extract(path,progress=None):
    with zipfile.ZipFile(path) as archive:
        root=ET.fromstring(archive.read('word/document.xml'))
        styles=ET.fromstring(archive.read('word/styles.xml')) if 'word/styles.xml' in archive.namelist() else None
    headings=set()
    if styles is not None:
        for style in styles.findall('w:style',NS):
            name=style.find('w:name',NS)
            label=name.get(W+'val','') if name is not None else ''
            outline=style.find('w:pPr/w:outlineLvl',NS)
            if re.search(r'^heading|^标题',label,re.I) or (outline is not None and int(outline.get(W+'val','9'))<9):
                headings.add(style.get(W+'styleId'))
    def text(element):
        return ''.join(n.text or '' for n in element.iter(W+'t')).strip()
    units=[];section='正文';buffer=[]
    def flush():
        if buffer:
            units.append({'page':None,'section':section,'text':section+'\n'+'\n'.join(buffer)})
            buffer.clear()
    def add(value):
        if not value:return
        if sum(map(len,buffer))+len(value)>600:flush()
        buffer.append(value)
    def walk(element):
        for child in element:
            if child.tag==W+'sdt':
                # A Word table of contents repeats headings without evidence.
                if any('TOC' in (n.text or '') for n in child.iter(W+'instrText')) or child.find('.//w:docPartGallery',NS) is not None:continue
                yield from walk(child)
            elif child.tag in {W+'p',W+'tbl'}:yield child
            elif child.tag==W+'sdtContent':yield from walk(child)
    blocks=list(walk(root.find('w:body',NS)))
    for index,block in enumerate(blocks,1):
        if progress:progress(index,len(blocks))
        if block.tag==W+'p':
            value=text(block);style=block.find('w:pPr/w:pStyle',NS)
            sid=style.get(W+'val','') if style is not None else ''
            if value and (sid in headings or re.search(r'heading|标题',sid,re.I)):
                flush();section=value
            else:add(value)
        else:
            flush()
            rows=[[ '\n'.join(text(p) for p in cell.findall('w:p',NS)).strip() for cell in row.findall('w:tc',NS)] for row in block.findall('w:tr',NS)]
            if not rows:continue
            header=rows[0]
            for row in rows[1:] if len(rows)>1 else rows:
                add(' | '.join(f'{header[i]}：{value}' if len(rows)>1 and i<len(header) and header[i] else value for i,value in enumerate(row)))
            flush()
    flush()
    return units
