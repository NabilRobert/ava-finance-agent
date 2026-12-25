// Larger text, as a browser's text size setting gives it (Samsung Internet's larger text,
// Android's font size): for the phone fit journey (support/phone.ts). Text sizes grow by the
// factor wherever the page sets them; boxes in px stay as they are. Each function runs in the
// page as an init script, so it sees only what it defines.

/** Every px font size in the page's stylesheets grows, with the custom properties a font size
 * is read from (`font-size: var(--label-size, 13px)`: the property and the fallback), and the
 * root size that rem and em follow. A stylesheet that arrives later (a lazy page's CSS) is
 * grown too, and so is an older one's property that only a newer sheet reads as a size. */
export function enlargeSheetText(factor: number): void {
  const grow = (value: string): string =>
    value.replace(/([\d.]+)px/g, (_px, size: string) => `${Number(size) * factor}px`)
  const isPx = (value: string): boolean => /^\s*[\d.]+px\s*$/.test(value)
  const seen = new WeakSet<CSSStyleSheet>()
  const sizeProperties = new Set<string>()
  const grownProperties = new WeakMap<CSSStyleRule, Set<string>>()
  const styleRules = function* (rules: CSSRuleList): Generator<CSSStyleRule> {
    for (const rule of Array.from(rules)) {
      if (rule instanceof CSSStyleRule) yield rule
      if (rule instanceof CSSGroupingRule) yield* styleRules(rule.cssRules) // @media, @layer, nesting
    }
  }
  const growFontSize = (rule: CSSStyleRule): void => {
    for (const [, name] of rule.style.fontSize.matchAll(/var\((--[\w-]+)/g)) sizeProperties.add(name)
    if (rule.style.fontSize.includes('px')) rule.style.fontSize = grow(rule.style.fontSize)
  }
  const growProperties = (rule: CSSStyleRule): void => {
    const grown = grownProperties.get(rule) ?? new Set<string>()
    grownProperties.set(rule, grown)
    for (const name of sizeProperties) {
      const value = rule.style.getPropertyValue(name)
      if (grown.has(name) || !isPx(value)) continue
      grown.add(name)
      rule.style.setProperty(name, grow(value))
    }
  }
  const growSheets = (): void => {
    document.documentElement.style.fontSize = `${100 * factor}%`
    const fresh = Array.from(document.styleSheets).filter((sheet) => !seen.has(sheet))
    if (fresh.length === 0) return
    for (const sheet of fresh) seen.add(sheet)
    for (const sheet of fresh) for (const rule of styleRules(sheet.cssRules)) growFontSize(rule)
    for (const sheet of Array.from(document.styleSheets))
      for (const rule of styleRules(sheet.cssRules)) growProperties(rule)
  }
  new MutationObserver(growSheets).observe(document, { childList: true, subtree: true })
  document.addEventListener('load', growSheets, true)
}

/** Font sizes the page sets in px on an element's own style (a fitted amount) grow too, when
 * the element is added and whenever the page sets a new size. */
export function enlargeInlineText(factor: number): void {
  const grownTo = new WeakMap<HTMLElement, string>() // what this script set, so it isn't grown twice
  const growInline = (node: Node): void => {
    if (!(node instanceof HTMLElement)) return
    const px = /^([\d.]+)px$/.exec(node.style.fontSize)
    if (!px || grownTo.get(node) === node.style.fontSize) return
    const larger = `${Number(px[1]) * factor}px`
    grownTo.set(node, larger)
    node.style.fontSize = larger
  }
  const growAdded = (records: MutationRecord[]): void => {
    for (const record of records) {
      growInline(record.target)
      for (const added of Array.from(record.addedNodes)) {
        growInline(added)
        if (added instanceof Element) added.querySelectorAll('[style]').forEach(growInline)
      }
    }
  }
  const watched = { childList: true, subtree: true, attributes: true, attributeFilter: ['style'] }
  new MutationObserver(growAdded).observe(document, watched)
}
