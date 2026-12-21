<script setup lang="ts">
// Cloudflare Turnstile's check before an email code is sent (D74). Usually invisible: it
// shows a box only when Cloudflare wants the person to act. The token is good for one
// request, so the page calls `reset()` after each send and waits for the next `token`.
// `null` means there is no good token now (it expired, or the check failed). Under it, the
// boards' quiet line says who protects the form.
import { ShieldCheck } from 'lucide-vue-next'
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { loadTurnstile, type TurnstileApi } from '@/lib/turnstile'

const props = defineProps<{ siteKey: string }>()
const emit = defineEmits<{ token: [token: string | null]; failed: [] }>()
const { locale } = useI18n()
const slot = ref<HTMLElement | null>(null)
let api: TurnstileApi | null = null
let widgetId: string | null = null

onMounted(async () => {
  try {
    api = await loadTurnstile()
  } catch {
    emit('failed')
    return
  }
  if (!slot.value) return // the form closed while the script loaded
  widgetId = api.render(slot.value, {
    sitekey: props.siteKey,
    callback: (token) => emit('token', token),
    'expired-callback': () => emit('token', null),
    'error-callback': () => {
      emit('token', null)
      emit('failed')
    },
    appearance: 'interaction-only',
    language: locale.value,
  })
})

onBeforeUnmount(() => {
  if (api && widgetId) api.remove(widgetId)
})

function reset(): void {
  emit('token', null)
  if (api && widgetId) api.reset(widgetId)
}

defineExpose({ reset })
</script>

<template>
  <div class="flex flex-col gap-2">
    <div ref="slot" data-test="turnstile" />
    <span class="flex items-start gap-2 text-[13px] leading-[1.45] text-muted">
      <ShieldCheck class="mt-px size-[15px] shrink-0" aria-hidden="true" />{{ $t('email.start.turnstile') }}
    </span>
  </div>
</template>
