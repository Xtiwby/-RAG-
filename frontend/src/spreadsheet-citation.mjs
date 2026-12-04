import { citationTextRanges } from './pdf-citation.js'

const compact = text => text.normalize('NFKC').replace(/[\s\u00ad\u200b\ufeff]/gu, '')

// Spreadsheet extraction separates cells with pipes; PDF text does not.
// Prefer the complete row, and only use a cell anchor if globally unique.
export function locateSpreadsheetCitation(pages, citation) {
  const cells = citation.split(' | ').map(cell => cell.trim()).filter(Boolean)
  const row = cells.join('')
  for (const [target, partial] of [[row, false], [cells[0], true]]) {
    if (!target) continue
    const normalized = compact(target)
    let occurrences = 0
    const matches = []
    pages.forEach((items, index) => {
      const text = compact(items.join(''))
      let offset = 0
      while ((offset = text.indexOf(normalized, offset)) !== -1) {
        occurrences++; offset += normalized.length
      }
      const result = citationTextRanges(items, target)
      if (result.ranges.length) matches.push({ page: index + 1, ranges: result.ranges, partial, target })
    })
    if (occurrences === 1 && matches.length === 1) return matches[0]
  }
  return null
}
