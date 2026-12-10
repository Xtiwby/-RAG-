import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { parseMarkdownPreview } from '../src/markdown-preview.mjs'
import { renderMath } from '../src/math.mjs'

test('recognizes inline and display math while retaining TeX for citation matching', () => {
  const source = readFileSync(new URL('../../docs/09_示例资料/数学公式检索样例.md', import.meta.url), 'utf8')
  const html = parseMarkdownPreview(source)
  assert.match(html, /<span data-rag-tex="ax\^2\+bx\+c=0">\$ax\^2\+bx\+c=0\$<\/span>/)
  assert.match(html, /<span data-rag-tex="P=UI">\\\(P=UI\\\)<\/span>/)
  assert.match(html, /<div data-rag-tex="x=\\frac[^"]+">\$\$\nx=\\frac/)
  assert.match(html, /<div data-rag-tex="s\^2=\\frac[^"]+">\\\[\ns\^2=\\frac/)
})

test('keeps code, escaped dollar signs, and ordinary prices as text', () => {
  const html = parseMarkdownPreview([
    '代码：`$x_i$`',
    '',
    '~~~markdown',
    '$$',
    'x^2',
    '$$',
    '~~~',
    '',
    '转义 \\$x\\$，价格 $5 和 $10。',
    '',
    '未闭合 $x_i',
  ].join('\n'))
  assert.doesNotMatch(html, /data-rag-tex/)
  assert.match(html, /<code>\$x_i\$<\/code>/)
  assert.match(html, /\$5 和 \$10/)
})

test('produces native MathML and prevents TeX from adding external links', () => {
  const formula = renderMath('\\frac{x_i}{\\sqrt{y}}', true)
  assert.match(formula, /<math\b[^>]+display="block"/)
  assert.match(formula, /<mfrac>.*<msub>.*<msqrt>/)
  const inline = renderMath('\\href{https://example.com}{x}', false)
  assert.match(inline, /<math\b/)
  assert.doesNotMatch(inline, /<a\b|\bhref="/)
})
