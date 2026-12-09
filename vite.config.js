import { defineConfig } from 'vite'
import { execSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const GITHUB_USER = 'AntonyPerez0'

// The footer prints the commit the page was built from.
const rev = () => {
  if (process.env.GITHUB_SHA) return process.env.GITHUB_SHA.slice(0, 7)
  try {
    return execSync('git rev-parse --short HEAD', { stdio: ['ignore', 'pipe', 'ignore'] }).toString().trim()
  } catch {
    return 'dev'
  }
}

const escape = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`)

// The Activity block names the latest push. It is looked up once at build time so visitors'
// browsers never call the rate-limited GitHub API. In CI the workflow's GITHUB_TOKEN raises
// the limit; it is only read here, in Node, and never reaches the page. If the lookup fails
// the line is left out and the build carries on.
let lastPushHtml
const lastPush = () => (lastPushHtml ??= (async () => {
  try {
    const headers = { accept: 'application/vnd.github+json', 'user-agent': 'portfolio-site-build' }
    if (process.env.GITHUB_TOKEN) headers.authorization = `Bearer ${process.env.GITHUB_TOKEN}`
    const res = await fetch(`https://api.github.com/users/${GITHUB_USER}/repos?sort=pushed&per_page=10&type=owner`, { headers, signal: AbortSignal.timeout(10_000) })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const repo = (await res.json()).find((r) => !r.fork && !r.private && r.name.toLowerCase() !== GITHUB_USER.toLowerCase())
    if (!repo || !/^https:\/\/github\.com\//.test(repo.html_url) || Number.isNaN(Date.parse(repo.pushed_at))) return ''
    const date = new Date(repo.pushed_at).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' })
    return `Last push to <a href="${escape(repo.html_url)}">${escape(repo.name)}</a>, <time datetime="${escape(repo.pushed_at)}">${escape(date)}</time>`
  } catch (err) {
    console.warn(`[last-push] left out: ${err.message}`)
    return ''
  }
})())

// Project screenshots in public/work/ keep their names, so each URL gets a hash of the file's
// bytes (?v=…). A changed image gets a new URL and can be cached for a long time.
const workDir = fileURLToPath(new URL('./public/work/', import.meta.url))
const versioned = (file) => `./work/${file}?v=${createHash('sha256').update(readFileSync(workDir + file)).digest('hex').slice(0, 10)}`

export default defineConfig({
  base: './',
  plugins: [{
    name: 'site-data',
    transformIndexHtml: {
      order: 'pre',
      handler: async (html) => html
        .replaceAll('%REV%', rev())
        .replaceAll('%LAST_PUSH%', await lastPush())
        .replace(/\.\/work\/([\w-]+\.webp)(?![\w.?-])/g, (_, file) => versioned(file))
    }
  }]
})
