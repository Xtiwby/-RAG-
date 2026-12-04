const normalize = text => text.normalize('NFKC').replace(/[\s\u00ad\u200b\ufeff]/gu, '')
const unique = (source, target) => {
  const start = target ? source.indexOf(target) : -1
  return start >= 0 && source.indexOf(target,start+1) < 0 ? start : -1
}

export function htmlCitationRanges(items, quotes, context = '') {
  let source = ''
  const positions = []
  items.forEach((text,item) => {
    let offset = 0
    for (const char of text) {
      const value = normalize(char)
      source += value
      for (let i=0;i<value.length;i++) positions.push({item,start:offset,end:offset+char.length})
      offset += char.length
    }
  })
  const scope = normalize(context), scopeStart = unique(source,scope)
  const ranges = []
  for (const quote of quotes.length ? quotes : [context]) {
    const target = normalize(quote)
    let start = unique(source,target)
    if (start < 0 && scopeStart >= 0) {
      const relative = unique(scope,target)
      if (relative >= 0) start = scopeStart+relative
    }
    if (start < 0 || !target) continue
    for (let i=start;i<start+target.length;i++) ranges.push(positions[i])
  }
  const merged = []
  for (const range of ranges.sort((a,b)=>a.item-b.item||a.start-b.start)) {
    const last = merged.at(-1)
    if (last?.item === range.item && (last.end >= range.start || !items[range.item].slice(last.end,range.start).trim())) last.end = Math.max(last.end,range.end)
    else merged.push({...range})
  }
  return merged
}

export function highlightHtmlCitation(page,quotes,context) {
  page.querySelectorAll('[id="rag-citation-target"]').forEach(element=>element.removeAttribute('id'))
  const walker = page.createTreeWalker(page.body, 4)
  const nodes = []
  while (walker.nextNode()) {
    const node=walker.currentNode
    if (!node.parentElement.closest('script,style,noscript,template,head') && node.textContent.trim()) nodes.push(node)
  }
  const ranges = htmlCitationRanges(nodes.map(node=>node.textContent),quotes,context)
  let first = true
  for (let item=0;item<nodes.length;item++) {
    const selected = ranges.filter(range=>range.item===item)
    if (!selected.length) continue
    const node=nodes[item], fragment=page.createDocumentFragment()
    let offset=0
    for (const {start,end} of selected) {
      fragment.append(page.createTextNode(node.textContent.slice(offset,start)))
      const mark=page.createElement('mark')
      mark.className='rag-citation-mark'
      if (first) { mark.id='rag-citation-target'; first=false }
      mark.textContent=node.textContent.slice(start,end)
      fragment.append(mark);offset=end
    }
    fragment.append(page.createTextNode(node.textContent.slice(offset)))
    node.replaceWith(fragment)
  }
  return ranges.length
}
