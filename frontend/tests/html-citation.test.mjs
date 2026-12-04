import test from 'node:test'
import assert from 'node:assert/strict'
import { htmlCitationRanges } from '../src/html-citation.mjs'
test('matches label and value across HTML elements',()=>{
 assert.deepEqual(htmlCitationRanges(['召回率 ','5.8%','精确率','79.2%'],['召回率 5.8%']),[
 {item:0,start:0,end:3},{item:1,start:0,end:4}])
})
test('uses full citation context to disambiguate repeated fields',()=>{
 const ranges=htmlCitationRanges(['动物','召回率','10%','植物','召回率','10%'],['召回率10%'],'植物召回率10%')
 assert.deepEqual(ranges.map(r=>r.item),[4,5])
})
test('does not guess when both quote and context are ambiguous',()=>{
 assert.deepEqual(htmlCitationRanges(['召回率10%','召回率10%'],['召回率10%']),[])
})
test('merges overlapping quotes and handles normalized full width text',()=>{
 const ranges=htmlCitationRanges(['召回率 ５.８％'],['召回率5.8%','5.8%'])
 assert.deepEqual(ranges,[{item:0,start:0,end:8}])
})
test('uses original chunk when no verification quotes are available',()=>{
 assert.equal(htmlCitationRanges(['源代码','重新分发'],[],'源代码重新分发').length,2)
 assert.deepEqual(htmlCitationRanges(['无关内容'],['找不到的文字']),[])
})
