import { htmlCitationRanges } from './html-citation.mjs'

// Word has flow-based citations, so locate text against all converted pages.
// Matching across the page boundary preserves highlights for split paragraphs.
export function locateWordCitation(pages, quotes = [], context = '') {
  const items = [], locations = []
  pages.forEach((page,index)=>page.forEach((text,item)=>{items.push(text);locations.push({page:index+1,item})}))
  const targets=quotes.length ? quotes : [context]
  let ranges=htmlCitationRanges(items,targets,context), partial=false
  if (!ranges.length) {
    // Indexed table labels may be repeated for readability, but not appear
    // beside every cell in Word. Match substantial verbatim cell text only.
    const parts=targets.flatMap(text=>text.split(/\r?\n| \| /).flatMap(line=>{
      const cell=line.replace(/^[^：:]{1,30}[：:]\s*/, '')
      return [line, ...(cell!==line ? [cell] : [])]
    })).map(text=>text.trim()).filter(text=>text.replace(/\s/g,'').length>=6)
    ranges=htmlCitationRanges(items,[...new Set(parts)],context);partial=true
  }
  const matches=new Map()
  for (const range of ranges) {
    const location=locations[range.item]
    if (!matches.has(location.page)) matches.set(location.page,{ranges:[],partial})
    matches.get(location.page).ranges.push({...range,item:location.item})
  }
  return matches
}
