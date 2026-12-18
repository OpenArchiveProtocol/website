import { readFileSync, writeFileSync, mkdirSync } from 'node:fs'
import MarkdownIt from 'markdown-it'
import katex from 'katex'
import highlight from 'highlight.js/lib/core'
import json from 'highlight.js/lib/languages/json'

highlight.registerLanguage('json', json)
const md = new MarkdownIt({
  highlight(code, lang) {
    return lang === 'json' ? highlight.highlight(code, { language: lang }).value : ''
  }
})
const escape = md.utils.escapeHtml
// Parse math before Markdown consumes TeX escapes. Fenced and inline code stay literal.
md.inline.ruler.before('escape', 'math', (state, silent) => {
  if (state.src[state.pos] !== '$') return false
  const delimiter = state.src.startsWith('$$', state.pos) ? '$$' : '$'
  const start = state.pos + delimiter.length
  const end = state.src.indexOf(delimiter, start)
  if (end <= start || end >= state.posMax) return false
  if (!silent) {
    const token = state.push('math', 'math', 0)
    token.content = state.src.slice(start, end)
    token.markup = delimiter
  }
  state.pos = end + delimiter.length
  return true
})
md.renderer.rules.math = (tokens, i) => {
  const displayMode = tokens[i].markup === '$$'
  // The spec uses literal null-byte notation inside TeX text.
  const tex = tokens[i].content.replaceAll('\\x00', '\\textbackslash{}x00')
  const rawMath = katex.renderToString(tex, { output: 'mathml', displayMode, strict: 'error' })
  // Strip KaTeX's embedded raw-TeX <annotation> node so browsers/readers without katex.css never render formulas twice.
  const math = rawMath
    .replace(/<annotation\b[^>]*>[\s\S]*?<\/annotation>/g, '')
    .replace(/<semantics>([\s\S]*?)<\/semantics>/g, '$1')
  return displayMode ? '<span class="equation" tabindex="0">' + math + '</span>' : math
}
md.renderer.rules.table_open = () => '<div class="table-scroll" tabindex="0"><table>\n'
md.renderer.rules.table_close = () => '</table></div>\n'

const draft = [
  ['drafts/v0.6/core', 'Core · v0.6'],
  ['drafts/v0.6/ipfs', 'IPFS'],
  ['drafts/v0.6/https', 'HTTPS'],
  ['drafts/v0.6/http-sync', 'HTTP sync'],
  ['drafts/v0.6/bitcoin', 'Bitcoin recovery'],
  ['drafts/v0.6/nostrface', 'NostrFace']
]
const baseline = [
  ['core', 'Core specification'],
  ['profiles/discovery/nostr', 'Nostr'],
  ['profiles/discovery/http-sync', 'HTTP sync'],
  ['profiles/distribution/bittorrent-canonical', 'BitTorrent'],
  ['profiles/distribution/blossom', 'Blossom'],
  ['profiles/anchoring/bitcoin-opreturn', 'Bitcoin anchors'],
  ['profiles/domains/ai-models', 'AI models'],
  ['profiles/domains/library', 'Digital libraries']
]
const docs = [...draft, ...baseline]
const repo = process.env.SPEC_GITHUB_REPO ?? 'OpenArchiveProtocol/spec'
if (repo && !/^[\w.-]+\/[\w.-]+$/.test(repo)) throw Error('Expected SPEC_GITHUB_REPO=owner/repo')
const template = readFileSync('reference.html', 'utf8')
const shell = template.replace(/<main\b[^>]*>[\s\S]*?<\/main>/, '<!-- document -->')
if (shell === template || /<main\b/.test(shell)) throw Error('Expected one main element in reference.html')

for (const [path, name] of docs) {
  const dir = 'spec/' + path
  const root = '../'.repeat(dir.split('/').length)
  const source = readFileSync(dir + '.md', 'utf8')
  const profile = source.match(/\*\*Profile ID:\*\* `([^`]+)`/)[1]
  const statusMatch = source.match(/\*\*Status:\*\* (.+)/)
  const status = statusMatch ? statusMatch[1].replaceAll('`', '').trim() : 'Working Draft · v0.6-draft.4'
  const tokens = md.parse(source, {})
  const toc = []
  const ids = new Set()
  for (const [i, token] of tokens.entries()) {
    if (token.type !== 'heading_open') continue
    const inline = tokens[i + 1]
    const text = inline.children.map(t => t.content).join('')
    const id = text.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')
    if (!id || ids.has(id)) throw Error('Invalid heading ID in ' + path + ': ' + id)
    ids.add(id)
    token.attrSet('id', id)
    if (token.tag === 'h2') toc.push(`<a href="#${id}">${escape(text)}</a>`)
    if (token.tag !== 'h1') {
      const link = new token.constructor('html_inline', '', 0)
      link.content = ` <a class="anchor" href="#${id}" aria-label="Link to ${escape(text)}">#</a>`
      inline.children.push(link)
    }
  }
  const content = md.renderer.render(tokens, md.options, {})
  const draftPage = path.startsWith('drafts/')
  const group = items => items.map(([slug, label]) =>
    `<a href="${root}spec/${slug}/index.html"${path === slug ? ' aria-current="page"' : ''}>${label}</a>`
  ).join('\n')
  const sidebar = `<small>Working Draft</small>${group(draft)}<small>Core &amp; Profiles</small>${group(baseline)}`
  const sections = toc.join('\n')
  const github = repo ? `<a href="https://github.com/${repo}/blob/main/${path}.md">View source</a>
    <a href="https://github.com/${repo}/edit/main/${path}.md">Edit on GitHub</a>` : ''
  const page = `<main id="content" class="reader">
  <nav class="rail" aria-label="Documents">${sidebar}</nav>
  <article>
    <div class="doc-meta"><span class="status">${escape(status)} · ${escape(profile)}</span>
      <div class="sources"><a href="${root}${dir}.md">Raw Markdown</a>
      <a href="${root}spec-v0.6.zip" download>Source ZIP</a>${github}</div>
    </div>
    <details class="mobile-docs"><summary>All documents</summary>${sidebar}</details>
    <details class="mobile-toc"><summary>On this page</summary>${sections}</details>
${draftPage ? '' : `<p><a href="${root}spec/drafts/v0.6/core/index.html">Read the v0.6 Distribution &amp; Recovery delta →</a></p>`}
    ${content}
    <a href="#top">Back to top ↑</a>
  </article>
  <nav class="rail toc" aria-label="On this page"><small>On this page</small>${sections}</nav>
</main>`
  const pageTitle = `${name} · ${escape(profile)} · OAP`
  const pageDesc = `${name} · ${escape(profile)} · ${escape(status)} of the Open Archive Protocol.`
  const html = shell.replace(/<body\b[^>]*>/, '<body class="docs" id="top">')
    .replace(/<title>.*?<\/title>/, `<title>${pageTitle}</title>`)
    .replace(/<meta name="description".*?>/, `<meta name="description" content="${pageDesc}">`)
    .replace(/<meta property="og:title".*?>/, `<meta property="og:title" content="${pageTitle}">`)
    .replace(/<meta property="og:description".*?>/, `<meta property="og:description" content="${pageDesc}">`)
    .replace(/<meta name="twitter:title".*?>/, `<meta name="twitter:title" content="${pageTitle}">`)
    .replace(/<meta name="twitter:description".*?>/, `<meta name="twitter:description" content="${pageDesc}">`)
    .replace(/(href|src)="(?![#/]|[a-z]+:)/gi, (_, attr) => attr + '="' + root)
    .replace('<!-- document -->', () => page)
  mkdirSync(dir, { recursive: true })
  writeFileSync(dir + '/index.html', html)
}
