import { parse } from 'acorn'

// Interpret data expressions only. Uploaded JavaScript never runs in the app
// or iframe: no eval, globals, property calls, assignments or constructors.
export function extractChartConfigs(source) {
  if (source.length > 256000) return []
  let tree
  try { tree = parse(source, { ecmaVersion: 2022 }) } catch { return [] }
  const env = Object.create(null), charts = []
  let budget = 50000
  const blocked = new Set(['__proto__', 'constructor', 'prototype'])
  function value(node, scope = env, depth = 0) {
    if (!node || depth > 30 || --budget < 0) throw Error('Expression limit')
    const read = n => value(n, scope, depth + 1)
    switch (node.type) {
      case 'Literal':
        if (node.regex || node.bigint) throw Error('Unsupported literal')
        return node.value
      case 'Identifier':
        if (!Object.hasOwn(scope,node.name)) throw Error('Unknown identifier')
        return scope[node.name]
      case 'ArrayExpression': return node.elements.map(n => n ? read(n) : null)
      case 'ObjectExpression': {
        const object = Object.create(null)
        for (const property of node.properties) {
          if (property.type === 'SpreadElement') {
            const spread = read(property.argument)
            for (const [key, item] of Object.entries(spread || {})) {
              if (blocked.has(key)) throw Error('Blocked property')
              object[key] = item
            }
            continue
          }
          if (property.type !== 'Property' || property.computed || property.method || property.kind !== 'init') throw Error('Unsupported property')
          const key = property.key.name ?? property.key.value
          if (blocked.has(String(key))) throw Error('Blocked property')
          object[key] = read(property.value)
        }
        return object
      }
      case 'ConditionalExpression': return read(node.test) ? read(node.consequent) : read(node.alternate)
      case 'UnaryExpression': {
        const v = read(node.argument)
        if (node.operator === '-') return -v
        if (node.operator === '+') return +v
        if (node.operator === '!') return !v
        throw Error('Unsupported operator')
      }
      case 'BinaryExpression': {
        const a=read(node.left), b=read(node.right)
        if (node.operator === '+') return a+b
        if (node.operator === '-') return a-b
        if (node.operator === '*') return a*b
        if (node.operator === '/') return a/b
        throw Error('Unsupported operator')
      }
      // Formatting callbacks are intentionally omitted from static previews.
      case 'ArrowFunctionExpression': case 'FunctionExpression': return undefined
      case 'MemberExpression': {
        const object = read(node.object)
        const key = node.computed ? read(node.property) : node.property.name
        if (blocked.has(String(key)) || !object || !Object.hasOwn(object,key)) throw Error('Unsupported member')
        return object[key]
      }
      case 'CallExpression': {
        if (node.callee.type !== 'Identifier') throw Error('No property calls')
        if (node.callee.name === 'matchMedia') return { matches: false }
        const fn = scope[node.callee.name]
        if (!fn || fn.type !== 'FunctionDeclaration' || fn.body.body.length !== 1 || fn.body.body[0].type !== 'ReturnStatement') throw Error('Unsupported function')
        const local = Object.assign(Object.create(null),scope)
        fn.params.forEach((p,i) => { if (p.type !== 'Identifier') throw Error('Invalid parameter'); local[p.name] = node.arguments[i] ? read(node.arguments[i]) : undefined })
        return value(fn.body.body[0].argument,local,depth+1)
      }
      default: throw Error('Not a data expression')
    }
  }
  for (const statement of tree.body) {
    try {
      if (statement.type === 'FunctionDeclaration') env[statement.id.name] = statement
      else if (statement.type === 'VariableDeclaration') {
        for (const declaration of statement.declarations) {
          if (declaration.id.type !== 'Identifier' || blocked.has(declaration.id.name)) throw Error('Invalid declaration')
          env[declaration.id.name] = value(declaration.init)
        }
      } else if (statement.type === 'ExpressionStatement') {
        const expression = statement.expression
        if (expression.type !== 'NewExpression' || expression.callee.name !== 'Chart' || expression.arguments.length !== 2) continue
        const target = expression.arguments[0]
        if (target.type !== 'CallExpression' || target.callee.type !== 'MemberExpression' || target.callee.object.name !== 'document' || target.callee.property.name !== 'getElementById' || target.arguments.length !== 1 || target.arguments[0].type !== 'Literal' || typeof target.arguments[0].value !== 'string') continue
        const config = JSON.parse(JSON.stringify(value(expression.arguments[1])))
        if (!['bar','line','pie','doughnut','radar','polarArea','scatter','bubble'].includes(config.type)) continue
        charts.push({ id: target.arguments[0].value, config })
        if (charts.length >= 32) break
      }
    } catch { /* Unsupported code remains inert; independently valid charts survive. */ }
  }
  return charts
}

export async function renderHtmlCharts(html) {
  const page = document.implementation.createHTMLDocument()
  page.documentElement.innerHTML = html
  const configs = [...page.querySelectorAll('script:not([src])')].flatMap(script => extractChartConfigs(script.textContent))
  if (!configs.length) return html
  const { default: Chart } = await import('chart.js/auto')
  for (const {id, config} of configs) {
    const target = page.getElementById(id)
    if (target?.tagName !== 'CANVAS') continue
    const canvas = document.createElement('canvas')
    canvas.width = 1000; canvas.height = 500
    let chart
    try {
      // Detached canvases have fixed dimensions and never require DOM scripts.
      config.options = { ...config.options, responsive: false, animation: false, devicePixelRatio: 1 }
      chart = new Chart(canvas, config)
      const img = page.createElement('img')
      img.src = canvas.toDataURL('image/png')
      img.alt = target.getAttribute('aria-label') || target.textContent || '原文图表'
      img.style.cssText = 'display:block;width:100%;height:100%;object-fit:contain'
      target.replaceWith(img)
    } catch { /* Preserve the original canvas fallback text. */ }
    finally { chart?.destroy() }
  }
  return '<!doctype html>' + page.documentElement.outerHTML
}
