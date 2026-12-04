import io
from PIL import Image
from test_api import client, admin, application_lifespan, kb, create_member
from app import image_highlights as h, rag, store


def line(text, top=0):
    return {'text':text,'left':.1,'top':top,'width':.8,'height':.1}


def test_matches_wrapped_quote_without_marking_other_text():
    lines=[line('重排序阶段的内容',.1),line('与后续说明',.2),line('无关内容',.3)]
    boxes=h.match_lines(lines,['重排序阶段的内容 与后续说明'])
    assert [b['top'] for b in boxes] == [.1,.2]
    assert h.match_lines([line('重复内容'),line('重复内容')],['重复内容']) == []
    assert h.match_lines(lines,['不存在的引文']) == []


def test_coordinates_cache_is_local_and_reused(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    source=tmp_path/'source.png'
    Image.new('RGB',(100,200),'white').save(source)
    calls=[]
    def engine(path):
        calls.append(1)
        return [([[10,20],[90,20],[90,40],[10,40]],'重排序阶段的内容',.99)], None
    monkeypatch.setattr(h.ocr,'local_engine',lambda:engine)
    doc={'path':str(source),'file_type':'png','storage_backend':'local'}
    first=h.lines_for(doc)
    assert h.lines_for(doc)==first and len(calls)==1
    box=first['lines'][0]
    assert box['left']==.1 and box['top']==.1 and box['height']==.1


def test_image_endpoint_checks_access_and_quote_scope(admin,monkeypatch):
    kid=kb(admin)
    buffer=io.BytesIO();Image.new('RGB',(100,200),'white').save(buffer,format='PNG')
    response=client.post('/api/documents',headers=admin,data={'knowledge_base_id':kid},files={'file':('image.png',buffer.getvalue())})
    assert response.status_code==201
    did=response.json()['id']
    rag.index_units(did,[{'page':1,'section':'图片','text':'重排序阶段的内容，与后续说明。'}])
    chunk=store.one('SELECT id FROM chunks WHERE document_id=?',(did,))['id']
    monkeypatch.setattr(h,'lines_for',lambda doc:{'width':100,'height':200,'lines':[line('重排序阶段的内容')]})
    url=f'/api/documents/{did}/image-highlights'
    payload={'chunk_id':chunk,'quotes':['重排序阶段的内容']}
    _, other=create_member(admin)
    assert client.post(url,headers=other,json=payload).status_code==403
    assert client.post(url,json=payload).status_code==401
    assert client.post(url,headers=admin,json={**payload,'chunk_id':chunk+999}).status_code==404
    assert client.post(url,headers=admin,json={**payload,'quotes':['伪造文字']}).status_code==422
    result=client.post(url,headers=admin,json=payload)
    assert result.status_code==200 and len(result.json()['boxes'])==1
