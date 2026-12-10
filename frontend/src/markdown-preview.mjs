import { Marked } from 'marked'
import { displayMath, inlineMath, mathSource, renderMath } from './math.mjs'

const escapeHtml = value => value.replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[char])

const displayPattern = new RegExp('^ {0,3}(?:' + displayMath.source + ')[ \\t]*(?:\\n|$)')
const inlinePattern = new RegExp('^(?:' + inlineMath.source + ')')

function mathExtension(name, level, pattern, startPattern) {
  const display = level === 'block'
  return {
    name,
    level,
    start(source) { return source.match(startPattern)?.index },
    tokenizer(source) {
      const match = source.match(pattern)
      const tex = mathSource(match, display)
      if (!tex) return
      return { type: name, raw: match[0], tex }
    },
    renderer({ raw, tex }) {
      // Keep the original TeX visible to citation matching until typesetting.
      const tag = display ? 'div' : 'span'
      return '<' + tag + ' data-rag-tex="' + escapeHtml(tex) + '">' +
        escapeHtml(raw.trim()) + '</' + tag + '>'
    },
  }
}

const markdown = new Marked({
  extensions: [
    mathExtension('displayMath', 'block', displayPattern, /^ {0,3}(?:\$\$|\\\[)/m),
    mathExtension('inlineMath', 'inline', inlinePattern, /\\\(|(?<!\$)\$(?!\$)/),
  ],
})

export function parseMarkdownPreview(source) {
  return markdown.parse(source)
}

export function typesetMarkdownMath(page) {
  for (const element of page.body.querySelectorAll('div[data-rag-tex],span[data-rag-tex]')) {
    const tex = element.getAttribute('data-rag-tex')
    element.removeAttribute('data-rag-tex')
    const displayMode = element.localName === 'div'
    const formula = renderMath(tex, displayMode)
    if (!formula) continue
    if (displayMode) element.classList.add('rag-math-block')
    // A formula is a single visual unit. Preserve any citation mark on it.
    if (element.querySelector('.rag-citation-mark')) {
      element.classList.add('rag-citation-mark')
      if (element.querySelector('#rag-citation-target')) element.id = 'rag-citation-target'
    }
    element.innerHTML = formula
  }
}
