// Whether the page's own fonts are in, for a screen whose buttons sit under its words. Words
// drawn in a device's font can take a line more or less than in ours, so what is under them
// moves when ours arrive, and a finger already on its way misses (bug 301). No stand-in font
// fits every device, so such a screen shows its words at once and its buttons once this is true.
import { nextTick, onMounted, readonly, ref, type Ref } from 'vue'

// Fonts that take longer must not keep anyone out: the buttons show without them, and may then
// still move by a line. The same 3 seconds a browser waits before showing text in another font.
const LONGEST_FONT_WAIT_MS = 3_000

// One for the whole visit: once the fonts are in, a screen opened again shows at once.
const haveArrived = ref(false)

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

async function waitForFonts(): Promise<void> {
  await nextTick() // the screen's words are in the page
  void document.body.offsetHeight // laying them out is what starts their fonts loading
  // `ready` also comes when a font failed: nothing is left to wait for then either.
  await Promise.race([document.fonts?.ready, sleep(LONGEST_FONT_WAIT_MS)]) // ?. : jsdom has no fonts
  haveArrived.value = true
}

export function useFontsArrived(): Readonly<Ref<boolean>> {
  onMounted(() => {
    if (!haveArrived.value) void waitForFonts()
  })
  return readonly(haveArrived)
}
