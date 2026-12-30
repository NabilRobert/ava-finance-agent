// Bahasa Indonesia, daftar orang dan alat pengaman admin (D91; AdminPage.vue,
// ApprovedPeople.vue, PersonActions.vue). {days} dan {blockDays} dari masa tenggang Ava.
export default {
  adminPeople: {
    heading: 'Orang ({n})',
    filter: 'Tampilkan',
    filters: { all: 'Semua', active: 'Aktif', blocked: 'Diblokir', deleting: 'Sedang dihapus' },
    noneShown: 'Tidak ada orang di sini.',
    blocked: 'Diblokir',
    deletedAfter: 'Data dihapus setelah {when}',
    theyAsked: 'Mereka sendiri yang meminta ini: hanya mereka yang bisa membatalkannya.',
    actionsFor: 'Tindakan untuk {who}',
    actions: {
      block: 'Blokir',
      unblock: 'Buka blokir',
      delete: 'Hapus data',
      sooner: 'Hapus lebih cepat',
      undo: 'Batalkan penghapusan',
      freeze: 'Bekukan',
      unfreeze: 'Cairkan',
      testUser: 'Jadikan test user',
      endTestUser: 'Akhiri status test user',
    },
    confirm: {
      block:
        'Blokir {who}? Akunnya langsung ditutup dan datanya dihapus setelah {blockDays} hari kecuali Anda membuka blokirnya. Mereka tidak diberi tahu.',
      unblock: 'Buka blokir {who}? Akunnya dibuka lagi dan penghapusannya dibatalkan.',
      delete:
        'Hapus data {who}? Yosan langsung berhenti memakainya dan menghapusnya setelah {days} hari. Anda bisa membatalkannya sebelum itu.',
      sooner:
        'Hapus data {who} lebih cepat? Data dihapus setelah {days} hari. Membuka blokir tetap menyimpannya sampai saat itu.',
      undo: 'Simpan data {who}? Penghapusannya dibatalkan.',
      freeze:
        'Bekukan akun {who} sesuai permintaannya? Yosan berhenti mencatat dan menjawab untuknya sampai Anda mencairkannya. Datanya tetap disimpan, dan ia diberi tahu.',
      unfreeze: 'Cairkan akun {who}? Yosan kembali mencatat dan menjawab untuknya, dan ia diberi tahu.',
      testUser:
        'Jadikan {who} test user? Yosan gratis untuknya, dan akunnya tidak dibekukan atau dihapus karena belum dibayar.',
      endTestUser:
        'Akhiri status test user {who}? Setelah itu ia harus membayar seperti yang lain. Kalau bulan gratisnya sudah lewat, akunnya bisa langsung dibekukan.',
    },
    typeToConfirm: 'Ketik {word} untuk memastikan',
    frozen: 'Dibekukan',
    frozenSince: 'Dibekukan sejak {when}',
    unpaid: 'Belum bayar', // D160: their own freeze, not the one above
    unpaidSince: 'Dibekukan karena belum dibayar sejak {when}',
    unpaidDeletedOn: 'Dibekukan karena belum dibayar sejak {when}, dihapus pada {deleted}',
    testUser: 'Test user',
    reason: 'Alasan (hanya Anda yang melihat)',
    reasonTooLong: 'Alasan paling banyak {max} karakter',
  },
  // Said on both cards below.
  fingerprintList: {
    loading: 'Menghitung…',
    label: 'ID Telegram, nomor (dengan 62…), ID WhatsApp atau email',
    remove: 'Hapus dari daftar',
  },
  blockedList: {
    title: 'Daftar blokir',
    count: '{n} akun terblokir yang sudah dihapus tidak bisa mendaftar lagi.',
    note: 'Isinya sidik jari, jadi tidak bisa ditampilkan: ketik ID atau email-nya agar akun itu bisa mendaftar lagi.',
    removed: 'Dihapus: akun itu bisa mendaftar lagi.',
    noMatch: 'Tidak ada yang cocok dengan ID atau email itu.',
  },
  freeMonthList: {
    title: 'Daftar bulan gratis',
    count: '{n} identitas sudah memakai bulan gratisnya.',
    note: 'Isinya sidik jari, jadi tidak bisa ditampilkan: ketik ID, nomor, atau email-nya agar orang itu mendapat bulan gratis lagi. Kalau ia belum punya akun, hanya yang diketik yang dihapus.',
    removed: 'Dihapus dari daftar.',
    until: 'Dihapus: bulan gratisnya sekarang sampai {date}.',
    over: 'Dihapus dari daftar, tetapi bulan gratisnya sudah lewat pada {date}. Kalau perlu, jadikan orang itu test user.',
    canSignUp: 'Dihapus: kalau orang itu mendaftar, ia mendapat bulan gratis.',
    paid: 'Dihapus dari daftar. Orang itu sudah membayar, jadi hari berbayarnya tetap.',
    noMatch: 'Tidak ada yang cocok dengan ID, nomor, atau email itu.',
  },
}
