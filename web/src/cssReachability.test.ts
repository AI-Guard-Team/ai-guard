/// <reference types="node" />
import { readdirSync, readFileSync } from 'node:fs'
import { beforeAll, describe, expect, it } from 'vitest'

// Sayfalar tembel yükleniyor; Vite her parçanın CSS'ini yalnızca o parça içe aktarıyorsa yüklüyor.
// Bir sayfa başka bir bileşenin CSS sınıfını (ör. breadcrumbs) kullanıp o CSS'i içe aktarmazsa,
// sayfa doğrudan açıldığında stil gelmiyor. Bu test her sayfanın kullandığı sınıfların CSS'inin
// ya ana kabukta ya da sayfanın kendi içe aktarma ağacında olduğunu denetler.

// Vitest web/ klasöründen çalışır (yerelde ve CI'da).
const SRC = `${process.cwd()}/src`.replace(/\\/g, '/').replace(/\/$/, '')
const code: Record<string, string> = {}
const css: Record<string, string> = {}

// Anahtarlar '/src/...' biçiminde; dosyalar diskten ham metin olarak okunuyor (Vitest CSS'i işlemediği için ?raw boş dönüyor).
function loadAll() {
  for (const entry of readdirSync(SRC, { recursive: true, withFileTypes: true })) {
    if (!entry.isFile()) continue
    const full = `${entry.parentPath.replace(/\\/g, '/')}/${entry.name}`
    const key = `/src${full.slice(SRC.length)}`
    if (/\.css$/.test(entry.name)) css[key] = readFileSync(full, 'utf8')
    else if (/\.tsx?$/.test(entry.name) && !/\.test\.tsx?$/.test(entry.name)) code[key] = readFileSync(full, 'utf8')
  }
}

function join(fromFile: string, spec: string): string {
  const parts = fromFile.split('/').slice(0, -1)
  for (const seg of spec.split('/')) {
    if (seg === '..') parts.pop()
    else if (seg !== '.') parts.push(seg)
  }
  return parts.join('/')
}

function resolve(fromFile: string, spec: string): string | null {
  if (!spec.startsWith('.')) return null
  const base = join(fromFile, spec)
  for (const candidate of [base, `${base}.tsx`, `${base}.ts`, `${base}/index.tsx`, `${base}/index.ts`]) {
    if (candidate in code || candidate in css) return candidate
  }
  return null
}

function dependencies(file: string): string[] {
  if (file in css) {
    return [...css[file].matchAll(/@import\s+['"](.+?)['"]/g)]
      .map((match) => resolve(file, match[1]))
      .filter((dep): dep is string => dep !== null)
  }
  const source = code[file].replace(/^\s*\/\/.*$/gm, '')
  const specs = [
    ...source.matchAll(/^\s*import\s+(?!type\s)[^;]*?from\s+'(.+?)'/gms),
    ...source.matchAll(/^\s*import\s+'(.+?)'/gm),
    ...source.matchAll(/^export\s+[^;]*?from\s+'(.+?)'/gm),
  ].map((match) => match[1])
  return specs.map((spec) => resolve(file, spec)).filter((dep): dep is string => dep !== null)
}

function closure(entry: string, seen = new Set<string>()): Set<string> {
  if (seen.has(entry)) return seen
  seen.add(entry)
  for (const dep of dependencies(entry)) closure(dep, seen)
  return seen
}

function definedClasses(files: Iterable<string>): Set<string> {
  const result = new Set<string>()
  for (const file of files) {
    if (!(file in css)) continue
    const text = css[file].replace(/\/\*[\s\S]*?\*\//g, '').replace(/url\([^)]*\)/g, '')
    for (const match of text.matchAll(/\.([a-zA-Z][\w-]*)/g)) result.add(match[1])
  }
  return result
}

function usedClasses(file: string): Set<string> {
  const result = new Set<string>()
  for (const match of code[file].matchAll(/className=(?:"([^"]+)"|\{`([^`]+)`\}|\{\s*'([^']+)')/g)) {
    const value = (match[1] ?? match[2] ?? match[3]).replace(/\$\{[^}]*\}/g, ' ')
    for (const token of value.split(/\s+/)) if (token) result.add(token)
  }
  return result
}


function missing(files: Set<string>, available: Set<string>, allClasses: Set<string>): string[] {
  const result: string[] = []
  for (const file of files) {
    if (!(file in code)) continue
    for (const name of usedClasses(file)) {
      if (allClasses.has(name) && !available.has(name)) result.push(`${file}: ${name}`)
    }
  }
  return result.sort()
}

describe('CSS erişilebilirliği', () => {
  let allClasses: Set<string>
  let eager: Set<string>
  let eagerClasses: Set<string>

  beforeAll(() => {
    loadAll()
    allClasses = definedClasses(Object.keys(css))
    eager = closure('/src/main.tsx')
    eagerClasses = definedClasses(eager)
  })

  it('kaynak ve CSS dosyaları okunur', () => {
    expect(code['/src/main.tsx']).toContain('createRoot')
    expect(allClasses.has('breadcrumbs')).toBe(true)
  })

  it('ana kabuk kullandığı sınıfların CSS’ini yükler', () => {
    expect(missing(eager, eagerClasses, allClasses)).toEqual([])
  })

  it('her sayfa doğrudan açıldığında kullandığı sınıfların CSS’i yüklenir', () => {
    const pages = [...code['/src/pageLoaders.ts'].matchAll(/import\('(.+?)'\)/g)].map(
      (match) => resolve('/src/pageLoaders.ts', match[1])!,
    )
    expect(pages.length).toBeGreaterThan(10)
    const problems = pages.flatMap((page) => {
      const files = closure(page)
      return missing(files, new Set([...eagerClasses, ...definedClasses(files)]), allClasses)
    })
    expect([...new Set(problems)]).toEqual([])
  })
})
