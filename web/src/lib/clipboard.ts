// Copying a line of text for the person (the Paket page's bank details and code message).
// A browser may refuse the clipboard (no permission, page not focused): the text stays on the
// page to copy by hand, so a refusal is just `false`, never an error shown.
export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    return false
  }
}
