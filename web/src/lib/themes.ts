// The themes' token files (theme-<name>.css). MOT is built into the main stylesheet as the
// fallback. DUN, DDO and FF4 (the default, preferences.ts: DEFAULT_STYLE) load when shown
// (FF4's sparkling stars alone are about 100 kB), so a browser downloads only the theme it
// shows. main.ts loads it before the app appears, so it never flashes MOT first.
import type { Style } from './preferences'

const LOADERS: Record<Exclude<Style, 'mot'>, () => Promise<unknown>> = {
  dun: () => import('../theme-dun.css'),
  ddo: () => import('../theme-ddo.css'),
  ff4: () => import('../theme-ff4.css'),
}

export async function loadStyle(style: Style): Promise<void> {
  if (style !== 'mot') await LOADERS[style]()
}
