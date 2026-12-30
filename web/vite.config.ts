import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

// Inline JS and CSS into index.html: the build also opens over file://, with no Node needed to run it.
function inline(): Plugin {
  return {
    name: 'inline-assets',
    apply: 'build',
    enforce: 'post',
    generateBundle(_, bundle) {
      const html = bundle['index.html']
      if (!html || html.type !== 'asset') return
      let page = String(html.source)
      const scripts: string[] = []
      for (const [name, item] of Object.entries(bundle)) {
        if (item.type === 'chunk') {
          page = page.replace(new RegExp(`<script[^>]*src="[^"]*${item.fileName}"[^>]*></script>`), '')
          scripts.push(`<script type="module">${item.code.replaceAll('</script', '<\\/script')}</script>`)
          delete bundle[name]
        } else if (name.endsWith('.css')) {
          page = page.replace(new RegExp(`<link[^>]*href="[^"]*${item.fileName}"[^>]*>`),
            () => `<style>${String(item.source)}</style>`)
          delete bundle[name]
        }
      }
      html.source = page.replace('</body>', () => `${scripts.join('\n')}\n</body>`)
    },
  }
}

export default defineConfig({
  base: './',
  plugins: [react(), tailwindcss(), inline()],
  resolve: { alias: { '@': path.resolve(import.meta.dirname, 'src') } },
  server: { proxy: { '/api': 'http://127.0.0.1:8765' } },
  build: { modulePreload: false, chunkSizeWarningLimit: 800 },
})
