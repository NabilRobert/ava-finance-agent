// Receipts kept with entries (D18, D32): attaching one, its address for <img> and
// downloads, replacing and deleting it, and how it reads ("Foto · 1,2 MB").
import { deleteJson, postForm } from './api'
import { LOCALES, type Lang } from './preferences'
import type { Entry, Receipt } from './types'

const BYTES_PER_KB = 1024
const BYTES_PER_MB = BYTES_PER_KB * 1024

export function isPhoto(receipt: Receipt): boolean {
  return receipt.media_type.startsWith('image/')
}

// The translation key naming what the receipt is: a photo or a PDF.
export function kindKey(receipt: Receipt): string {
  return isPhoto(receipt) ? 'receipt.photo' : 'receipt.pdf'
}

// The receipt's address on the web back end; the session cookie authorises it.
export function receiptUrl(receipt: Receipt, businessId: string | null, download = false): string {
  const query = new URLSearchParams()
  if (businessId) query.set('business_id', businessId)
  if (download) query.set('download', 'true')
  const search = query.toString()
  return `/api/attachments/${receipt.attachment_id}${search ? `?${search}` : ''}`
}

export function fileSize(bytes: number, lang: Lang): string {
  const locale = LOCALES[lang]
  if (bytes >= BYTES_PER_MB) {
    const megabytes = new Intl.NumberFormat(locale, { maximumFractionDigits: 1 }).format(bytes / BYTES_PER_MB)
    return `${megabytes} MB`
  }
  return `${Math.max(1, Math.round(bytes / BYTES_PER_KB))} KB`
}

export async function attachReceipt(entry: Entry, file: File, businessId: string | null): Promise<void> {
  const form = new FormData()
  form.append('entry', JSON.stringify({ ...entry, receipts: undefined, business_id: businessId }))
  form.append('file', file)
  await postForm('/api/attachments', form)
}

export async function deleteReceipt(receipt: Receipt, businessId: string | null): Promise<void> {
  await deleteJson(`/api/attachments/${receipt.attachment_id}`, { business_id: businessId })
}

// "Ganti": the new file first, so a refused one leaves the old receipt in place.
export async function replaceReceipt(entry: Entry, old: Receipt, file: File, businessId: string | null): Promise<void> {
  await attachReceipt(entry, file, businessId)
  await deleteReceipt(old, businessId)
}

export const MAX_RECEIPTS = 5 // per entry (src/ava/files.py: MAX_FILES_PER_ENTRY)
export const MAX_RECEIPT_BYTES = 10 * 1024 * 1024 // per file (src/ava/files.py: MAX_FILE_BYTES)

export interface PickedFiles {
  files: File[]
  // What was left out and why, as a message key: 'receipt.tooBig' or 'receipt.tooMany'.
  problem: '' | 'receipt.tooBig' | 'receipt.tooMany'
}

// The picked files an entry can still take: none over 10 MB, and five in all.
export function withinLimits(picked: File[], alreadyKept: number): PickedFiles {
  const small = picked.filter((file) => file.size <= MAX_RECEIPT_BYTES)
  const room = Math.max(0, MAX_RECEIPTS - alreadyKept)
  const files = small.slice(0, room)
  if (small.length < picked.length) return { files, problem: 'receipt.tooBig' }
  return { files, problem: files.length < small.length ? 'receipt.tooMany' : '' }
}

// One after another, so the server counts each against the entry's five.
export async function attachReceipts(entry: Entry, files: File[], businessId: string | null): Promise<void> {
  for (const file of files) await attachReceipt(entry, file, businessId)
}
