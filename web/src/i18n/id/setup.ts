// Pengaturan pertama setelah disetujui (D43): satu layar, setiap pilihan tetap berupa tombol.
export default {
  setup: {
    steps: { label: 'Langkah', signIn: 'Masuk', terms: 'Ketentuan', setup: 'Atur Yosan' },
    kicker: 'Kamu sudah masuk',
    head: 'Atur Yosan',
    intro: 'Empat pilihan singkat. Semuanya bisa diubah nanti di halaman Akun.',
    language: 'Bahasa',
    currency: 'Mata uang belanja',
    currencyNote: 'Jumlah tanpa tanda seperti "kopi 500" dibaca dalam mata uang ini.',
    currencies: { IDR: 'Rupiah (Rp)', JPY: 'Yen (¥)' },
    summary: 'Ringkasan harian',
    summaryStates: { on: 'Nyala', off: 'Mati' },
    summaryTime: 'Jam',
    timeZone: 'Zona waktu',
    zones: { WIB: 'WIB', WITA: 'WITA', WIT: 'WIT', JST: 'JST' },
    save: 'Simpan',
    saving: 'Menyimpan…',
    later: 'Nanti saja',
  },
}
