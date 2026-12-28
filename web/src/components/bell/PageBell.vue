<script setup lang="ts">
// The bell where a page header puts it (D142): BellButton with the bell's own state, so the
// app header, Home's hero, Proses Yosan's and Ask's phone headers show the same count and
// open the same panel (AppShell draws it). Nothing while the bell is off (plans off).
import { computed } from 'vue'
import { bell, openBell, unreadCount } from '@/lib/bell'
import BellButton from './BellButton.vue'

defineProps<{ onBrand?: boolean }>()
const count = computed(() => unreadCount())
</script>

<template>
  <BellButton v-if="bell.isOn" :count="count" :is-open="bell.isOpen" :on-brand="onBrand" @open="openBell" />
</template>
