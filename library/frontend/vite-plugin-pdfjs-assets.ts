import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'
import type { Connect, Plugin, PreviewServer, ViteDevServer } from 'vite'

const PDFJS_ASSET_DIRS = ['cmaps', 'standard_fonts', 'wasm', 'iccs'] as const

const MIME_TYPES: Record<string, string> = {
  '.bcmap': 'application/octet-stream',
  '.ttf': 'font/ttf',
  '.pfb': 'application/octet-stream',
  '.wasm': 'application/wasm',
  '.js': 'text/javascript',
  '.icc': 'application/vnd.iccprofile',
}

function pdfjsRoot() {
  const require = createRequire(import.meta.url)
  return path.dirname(require.resolve('pdfjs-dist/package.json'))
}

function isInside(parent: string, target: string) {
  const relative = path.relative(parent, target)
  return relative !== '' && !relative.startsWith('..') && !path.isAbsolute(relative)
}

function servePdfjsAssets(): Connect.NextHandleFunction {
  const root = pdfjsRoot()

  return (req, res, next) => {
    const rawUrl = req.url || ''
    const pathname = decodeURIComponent(rawUrl.split('?')[0] || '')
    const parts = pathname.split('/').filter(Boolean)
    const assetDir = parts[0]
    if (!assetDir || !PDFJS_ASSET_DIRS.includes(assetDir as (typeof PDFJS_ASSET_DIRS)[number])) {
      next()
      return
    }

    const filePath = path.resolve(root, ...parts)
    const allowedRoot = path.resolve(root, assetDir)
    if (!isInside(allowedRoot, filePath) || !fs.existsSync(filePath) || !fs.statSync(filePath).isFile()) {
      next()
      return
    }

    const ext = path.extname(filePath).toLowerCase()
    res.setHeader('Content-Type', MIME_TYPES[ext] || 'application/octet-stream')
    res.setHeader('Cache-Control', 'public, max-age=31536000, immutable')
    fs.createReadStream(filePath).pipe(res)
  }
}

function attachPdfjsAssets(server: ViteDevServer | PreviewServer) {
  server.middlewares.use('/pdfjs', servePdfjsAssets())
}

function copyDir(src: string, dest: string) {
  fs.mkdirSync(dest, { recursive: true })
  for (const entry of fs.readdirSync(src, { withFileTypes: true })) {
    const from = path.join(src, entry.name)
    const to = path.join(dest, entry.name)
    if (entry.isDirectory()) {
      copyDir(from, to)
    } else if (entry.isFile()) {
      fs.copyFileSync(from, to)
    }
  }
}

export function pdfjsAssetsPlugin(): Plugin {
  let outDir = 'dist'

  return {
    name: 'pdfjs-assets',
    configResolved(config) {
      outDir = path.resolve(config.root, config.build.outDir)
    },
    configureServer(server) {
      attachPdfjsAssets(server)
    },
    configurePreviewServer(server) {
      attachPdfjsAssets(server)
    },
    closeBundle() {
      const root = pdfjsRoot()
      for (const dir of PDFJS_ASSET_DIRS) {
        copyDir(path.join(root, dir), path.join(outDir, 'pdfjs', dir))
      }
    },
  }
}
