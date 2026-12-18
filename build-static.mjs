// Stage only the public site. Never serve the project root or its dependencies.
import { copyFileSync, existsSync, lstatSync, mkdirSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { execFileSync } from 'node:child_process'

const target = 'dist'
const marker = '.oap-build'
if (existsSync(target)) {
  if (lstatSync(target).isSymbolicLink() || !existsSync(join(target, marker))) {
    throw new Error('Refusing to replace an unmanaged dist directory')
  }
  rmSync(target, {recursive: true})
}
mkdirSync(target)
writeFileSync(join(target, marker), '')
writeFileSync(join(target, '.assetsignore'), marker + '\n')
const files = execFileSync('git', ['ls-files', '-z', '--', 'fonts', 'schemas', 'spec'], {encoding:'utf8'})
  .split('\0').filter(file => /\.(woff2|txt|html|json|md)$/.test(file) || file === 'spec/LICENSE')
files.push('index.html', 'ecosystem.html', 'reference.html', 'start.html', 'oap/index.html',
  'mark.svg', 'folio.jpg', 'og.jpg', 'assets/oap-logo.png', 'style.css', '.well-known/nostr.json',
  'LICENSE', 'oap-go.zip', 'spec.zip', 'spec-v0.6.zip', '_headers')
for (const file of files) {
  if (!lstatSync(file).isFile()) throw new Error('Expected a regular file at ' + file)
  const output = join(target, file)
  mkdirSync(dirname(output), {recursive: true})
  copyFileSync(file, output)
}
console.log('Staged', files.length, 'public files including _headers')
