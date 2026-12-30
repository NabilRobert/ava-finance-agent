<script setup lang="ts">
// "Butuh bantuan?" with Yosan's support email, a link that opens the person's own mail. The
// one place that words it, for the foot of the sign-in screens and the public About
// (WelcomeFooter), Paket and Account. `email` is /api/me's support_email; without one nothing
// shows. `namesLapor` adds the chats' "lapor", so only for someone signed in while reports are on.
import { computed } from 'vue'

const props = defineProps<{ email?: string | null; namesLapor?: boolean }>()
const mailto = computed(() => `mailto:${props.email ?? ''}`)
</script>

<template>
  <i18n-t
    v-if="email"
    :keypath="namesLapor ? 'support.withLapor' : 'support.emailOnly'"
    tag="p"
    class="m-0 text-[13px] leading-[1.45] text-muted"
    scope="global"
    data-test="help-contact"
  >
    <template #email
      ><a :href="mailto" class="font-semibold wrap-anywhere">{{ email }}</a></template
    >
  </i18n-t>
</template>
