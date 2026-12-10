import { displayMath, inlineMath, mathSource, renderMath } from './math.mjs'

const displayPattern = new RegExp('^(?:' + displayMath.source + ')')
const inlinePattern = new RegExp('^(?:' + inlineMath.source + ')')

function fractionEnd(text, start) {
  let index = start
  for (let group = 0; group < 2; group++) {
    index += /^[ \t]*/.exec(text.slice(index))[0].length
    if (text[index++] !== '{') return
    let depth = 1
    while (depth && index < text.length) {
      const char = text[index++]
      if (char === '\\') index++
      else if (char === '{') depth++
      else if (char === '}') depth--
    }
    if (depth) return
  }
  return index
}

function protectMath(content, marker, formulas) {
  // Skip fenced and inline code, as well as escaped backslashes and dollar signs.
  const starts = /^ {0,3}([`~])\1{2,}[^\n]*(?:\n[\s\S]*?(?:^ {0,3}\1{3,}[ \t]*(?=\n|$)|(?![\s\S]))|$)|(?<!`)(`+)(?!`)[^\n]*?(?<!`)\2(?!`)|\\\\|\\\$|\\[\[(]|\$+|\\[dt]?frac\b/gm
  let text = '', offset = 0
  for (let candidate; (candidate = starts.exec(content));) {
    const [opening] = candidate
    const display = opening === '$$' || opening === '\\['
    let tex, end
    if (display || opening === '$' || opening === '\\(') {
      const match = (display ? displayPattern : inlinePattern).exec(content.slice(candidate.index))
      tex = mathSource(match, display)
      if (tex) end = candidate.index + match[0].length
    } else if (/^\\[dt]?frac$/.test(opening)) {
      end = fractionEnd(content, starts.lastIndex)
      if (end) tex = content.slice(candidate.index, end)
    }
    if (!tex) continue
    starts.lastIndex = end
    const html = renderMath(tex, display)
    if (!html) continue
    text += content.slice(offset, candidate.index) + marker + formulas.length + marker
    formulas.push({ html, display })
    offset = end
  }
  return text + content.slice(offset)
}

export function evidenceBlocks(content, citations = [], highlight = '', withMath = false) {
  const formulas = []
  // Keep formulas opaque while interpreting headings, bold text and citations.
  let marker = '\0'
  while (content.includes(marker)) marker += '\0'
  const text = withMath ? protectMath(content, marker, formulas) : content
  const partsPattern = new RegExp('(\\[\\d+\\]|' + marker + '\\d+' + marker + ')', 'g')
  return text.split('\n').map(line => {
    const heading = /^(#{1,6})\s+(.+)$/.exec(line)
    const body = heading ? heading[2] : line
    const parts = body.split(/(\*\*[^*]+\*\*)/g).flatMap(segment => {
      const bold = segment.startsWith('**') && segment.endsWith('**')
      const value = bold ? segment.slice(2, -2) : segment
      return value.split(partsPattern).map(part => {
        if (part.startsWith(marker)) {
          return { ...formulas[Number(part.slice(marker.length, -marker.length))], bold }
        }
        const number = Number(/^\[(\d+)\]$/.exec(part)?.[1])
        return { text: part, bold, number, source: citations[number - 1] }
      })
    })
    return {
      tag: heading ? 'h' + Math.min(6, heading[1].length + 2) : 'div',
      highlight: !!highlight && line.includes(highlight),
      parts,
    }
  })
}
