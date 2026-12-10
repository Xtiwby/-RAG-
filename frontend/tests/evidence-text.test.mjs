import assert from 'node:assert/strict'
import test from 'node:test'
import { evidenceBlocks } from '../src/evidence-text.mjs'

const citations = [{ document_id: 1, chunk_id: 7 }]
const parse = content => evidenceBlocks(content, citations, '', true)
const parts = content => parse(content).flatMap(block => block.parts)

test('renders stacked fractions in inline and multiline formulas with adjacent citations', () => {
  const blocks = parse([
    String.raw`## **行内 $\frac{a}{b}$**[1]`,
    '\\[',
    'x=\\frac{1}{\\sqrt{2}}',
    '\\][1]',
  ].join('\n'))
  assert.equal(blocks.length, 2)
  assert.equal(blocks[0].tag, 'h4')
  const [inline, display] = blocks.map(block => block.parts.find(part => part.html))
  assert.equal(inline.bold, true)
  assert.equal(inline.display, false)
  assert.match(inline.html, /<mfrac><mi>a<\/mi><mi>b<\/mi><\/mfrac>/)
  assert.equal(display.display, true)
  assert.match(display.html, /<mfrac><mn>1<\/mn><msqrt><mn>2<\/mn><\/msqrt><\/mfrac>/)
  assert.deepEqual(blocks.map(block => block.parts.find(part => part.source)?.number), [1, 1])
})

test('renders legacy bare fractions with nested groups and leaves slash text intact', () => {
  const content = String.raw`旧答案：\frac{1}{\sqrt{x+1}}。路径 /api/search，日期 10/12。`
  const [fraction] = parts(content).filter(part => part.html)
  assert.match(fraction.html, /<mfrac>.*<msqrt>/)
  assert.ok(parts(content).some(part => part.text?.includes('/api/search，日期 10/12')))
})

test('preserves plain text for invalid or partial math, code, and HTML', () => {
  for (const content of [
    String.raw`尚未完成 \(\frac{1}{`,
    String.raw`非法公式 $\frac{1}{2}+\unknown$`,
    '`$\\frac{1}{2}$`',
    '~~~tex\n\\frac{1}{2}\n~~~',
    '<img src=x onerror=alert(1)>',
  ]) {
    const result = parts(content)
    assert.ok(result.every(part => !part.html))
    assert.equal(parse(content).map(block => block.parts.map(part => part.text).join('')).join('\n'), content)
  }
})

test('treats square brackets inside math as formula text and keeps real references clickable', () => {
  const result = parts(String.raw`$$\frac{\text{[1]}}{x}$$[1]`)
  assert.equal(result.filter(part => part.html).length, 1)
  assert.equal(result.filter(part => part.source).length, 1)
})
