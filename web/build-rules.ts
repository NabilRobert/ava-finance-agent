// Rules for the production build, kept out of vite.config.ts so a test can import them
// without loading the whole config.

// Fonts are always served as files, never inlined as data: URLs. The page's security
// policy (src/web/app.py) allows fonts only from 'self', and fontsource's smallest subsets
// fall under Vite's 4 KB inline limit, so they were inlined and then blocked.
const FONT_FILE = /\.(woff2?|ttf|otf)$/

export function keepFontsAsFiles(filePath: string): false | undefined {
  return FONT_FILE.test(filePath) ? false : undefined
}
