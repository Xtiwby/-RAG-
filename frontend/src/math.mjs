import katex from 'katex'

export const displayMath = /\$\$((?:\\[\s\S]|[^\\$]|\$(?!\$))*?)\$\$|\\\[((?:\\\\|[^\\]|\\(?!\]))*?)\\\]/
export const inlineMath = /\$(?![$\s])((?:\\[^\n]|[^\\$\n])+?)\$(?![\d$])|\\\(((?:\\\\|[^\\\n]|\\(?![)\n]))*?)\\\)/

export function mathSource(match, display) {
  const tex = match?.[1] ?? match?.[2]
  if (!tex?.trim() || (!display && match[1] && /\s$/.test(tex))) return
  return tex.trim()
}

export function renderMath(tex, displayMode) {
  try {
    return katex.renderToString(tex, { output: 'mathml', displayMode, trust: false })
  } catch (error) {
    if (!(error instanceof katex.ParseError)) throw error
    return null
  }
}
