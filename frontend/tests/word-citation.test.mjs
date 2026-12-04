import test from 'node:test'
import assert from 'node:assert/strict'
import { locateWordCitation } from '../src/word-citation.mjs'

test('finds a Word quotation on a later page',()=>{
 const matches=locateWordCitation([['目录'],['模块职责按项目组分工文档维护']],['模块职责按项目组分工文档维护'])
 assert.deepEqual([...matches.keys()],[2])
 assert.equal(matches.get(2).partial,false)
})
test('highlights a quotation spanning two pages',()=>{
 const matches=locateWordCitation([['上传文档并'],['核对解析与版本']],['上传文档并核对解析与版本'])
 assert.deepEqual([...matches.keys()],[1,2])
})
test('does not choose a repeated heading from a table of contents',()=>{
 assert.equal(locateWordCitation([['MVP验收场景'],['MVP验收场景']],['MVP验收场景']).size,0)
})
test('falls back to substantial original table cell text without synthetic labels',()=>{
 const matches=locateWordCitation([['MVP验收场景'],['AT-01','创建知识库并上传文档']],[],
 '11.1 MVP验收场景\n场景：AT-01 | 验收步骤：创建知识库并上传文档')
 assert.ok(matches.get(2).ranges.length)
 assert.equal(matches.get(2).partial,true)
})
test('does not guess numbers or generic short cell values',()=>{
 assert.equal(locateWordCitation([['3','未知']],[], '总数：3 | 结果：通过').size,0)
})
