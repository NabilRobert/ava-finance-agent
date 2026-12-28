// A picked file shown in the page before it is sent (the Paket page's proof check): its object
// URL lives only while the file is shown. It is freed when another file replaces it, when it
// is cleared (sent or cancelled) and when the component that holds it goes away, so a page
// that picks many files never keeps their bytes in memory.
import { computed, onScopeDispose, shallowRef } from 'vue'

const PDF_TYPE = 'application/pdf'

export function useFilePreview() {
  const file = shallowRef<File | null>(null)
  const url = shallowRef('')
  const isPdf = computed(() => file.value?.type === PDF_TYPE)

  function clear(): void {
    if (url.value) URL.revokeObjectURL(url.value)
    url.value = ''
    file.value = null
  }

  function show(picked: File): void {
    clear()
    file.value = picked
    url.value = URL.createObjectURL(picked)
  }

  onScopeDispose(clear)
  return { file, url, isPdf, show, clear }
}
