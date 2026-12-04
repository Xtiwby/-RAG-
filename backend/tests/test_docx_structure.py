import io
import zipfile
from pathlib import Path
from test_api import client,admin,application_lifespan,kb,upload,configured
from app import rag


def test_numeric_heading_styles_keep_table_headers_and_omit_toc(tmp_path):
    path=tmp_path/'requirements.docx'
    with zipfile.ZipFile(path,'w') as z:
        z.writestr('word/styles.xml','<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:style w:styleId="3"><w:name w:val="heading 2"/></w:style></w:styles>')
        z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:sdt><w:sdtContent><w:p><w:r><w:instrText>TOC</w:instrText><w:t>11.1 MVP验收场景20</w:t></w:r></w:p></w:sdtContent></w:sdt><w:p><w:pPr><w:pStyle w:val="3"/></w:pPr><w:r><w:t>11.1 MVP验收场景</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r><w:t>场景</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>验收步骤</w:t></w:r></w:p></w:tc></w:tr><w:tr><w:tc><w:p><w:r><w:t>AT-01</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>创建知识库并上传文档</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>')
    units=rag.parse_local(path,'docx')
    assert len(units)==1
    assert units[0]['section']=='11.1 MVP验收场景'
    assert '场景：AT-01 | 验收步骤：创建知识库并上传文档' in units[0]['text']
    assert '场景20' not in units[0]['text']


def test_named_document_query_retrieves_body_over_repeated_title(admin,configured):
    kid=kb(admin)
    wanted=upload(admin,kid,name='软件需求规格说明书_V1.6.txt',text='人员与分工信息维护：沿用封面成员；模块职责按项目组分工文档维护。')
    upload(admin,kid,name='README.txt',text='软件需求规格说明书下载链接。需求规格说明书是文档说明。')
    result=client.post('/api/search',headers=admin,json={'query':'需求规格说明书是怎么分工的','knowledge_base_ids':[kid],'mode':'keyword','rerank':False}).json()
    assert result['results'] and result['results'][0]['document_id']==wanted['id']
    assert '分工' in result['results'][0]['text']
