<script setup lang="ts">
// Whose entries the pages show: the person's own, or a business they belong to.
import { session, usableBusinesses } from '@/lib/session'
</script>

<template>
  <select
    v-if="usableBusinesses().length"
    v-model="session.businessId"
    class="rounded-xl border border-line bg-card px-3 py-1.5 text-sm"
    aria-label="Whose entries"
  >
    <option :value="null">My own</option>
    <option v-for="b in usableBusinesses()" :key="b.business_id" :value="b.business_id">{{ b.name }}</option>
  </select>
</template>
