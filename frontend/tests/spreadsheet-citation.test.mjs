import test from 'node:test'
import assert from 'node:assert/strict'
import { locateSpreadsheetCitation } from '../src/spreadsheet-citation.mjs'

test('locates a complete spreadsheet row across PDF text items and pages', () => {
  const match = locateSpreadsheetCitation([['姓名','状态'], ['陈','墨霏','是','男','请假']], '陈墨霏 | 是 | 男 | 请假')
  assert.equal(match.page, 2)
  assert.equal(match.partial, false)
  assert.equal(match.ranges.length, 5)
})
test('normalizes line wrapping and full width characters', () => {
  const match = locateSpreadsheetCitation([['同学Ａ','\n','请 假']], '同学A | 请假')
  assert.equal(match.page, 1)
  assert.equal(match.partial, false)
})
test('only highlights a globally unique row anchor when cells split across pages', () => {
  const match = locateSpreadsheetCitation([['陈墨霏','是','男'], ['请假']], '陈墨霏 | 是 | 男 | 请假')
  assert.equal(match.page, 1)
  assert.equal(match.partial, true)
  assert.equal(match.target, '陈墨霏')
})
test('refuses ambiguous repeated names across sheets', () => {
  assert.equal(locateSpreadsheetCitation([['陈墨霏'], ['陈墨霏']], '陈墨霏 | 请假'), null)
})
test('refuses repeated rows even on the same page', () => {
  assert.equal(locateSpreadsheetCitation([['甲请假','甲请假']], '甲 | 请假'), null)
})
test('does not highlight generic status text in another row', () => {
  assert.equal(locateSpreadsheetCitation([['其他同学','请假']], '陈墨霏 | 请假'), null)
})
test('empty citation has no match', () => {
  assert.equal(locateSpreadsheetCitation([['测试']], ''), null)
})
