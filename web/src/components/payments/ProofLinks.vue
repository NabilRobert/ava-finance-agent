<script setup lang="ts">
// The proofs of one payment as buttons, for the admin's Pembayaran and the person's own
// Riwayat pembayaran (D135, D136): "Foto 1", "PDF 2 (diunduh)". A photo opens in a new tab and
// a PDF downloads: Ava sends both with a receipt's safe headers, so neither can run anything
// in the page. Each page gives where its proofs are (`base`), as the admin's and the person's
// routes differ. With none, it says so, and says when they were removed after their year.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { isPhotoProof, type Proof } from '@/lib/payments'

const props = defineProps<{
  proofs: Proof[]
  base: string // ".../proofs", which each proof's id follows
  removed?: boolean // some were sent, and are gone since their year is over
}>()
const { t } = useI18n()
const links = computed(() =>
  props.proofs.map((proof, index) => ({
    id: proof.proof_id,
    url: `${props.base}/${proof.proof_id}`,
    label: t(isPhotoProof(proof) ? 'payments.proofPhoto' : 'payments.proofPdf', { n: index + 1 }),
  })),
)
</script>

<template>
  <span v-if="links.length === 0" class="text-sm text-muted" data-test="proofs-none">{{
    $t(removed ? 'payments.proofsRemoved' : 'payments.noProof')
  }}</span>
  <div v-else class="flex flex-wrap gap-2">
    <a
      v-for="link in links"
      :key="link.id"
      :href="link.url"
      target="_blank"
      rel="noopener noreferrer"
      class="btn btn-quiet btn-sm"
      data-test="payment-proof"
      >{{ link.label }}</a
    >
  </div>
</template>
