// Indonesian, the bell (D142): its button, its panel, and the words of each notice kind,
// filled from the notice's values by lib/bell.ts (wordsValues): {length}, {ends_on},
// {frozen_on}, {deleted_on}, {returned_on}, {who}. Each kind's page is in lib/bell.ts: NOTICE_PAGES.
export default {
  bell: {
    label: 'Pemberitahuan',
    labelUnread: 'Pemberitahuan, {count} belum dibaca',
    title: 'Pemberitahuan',
    close: 'Tutup',
    empty: 'Belum ada pemberitahuan. Kabar soal paket dan pembayaranmu akan muncul di sini.',
    loadFailed: 'Pemberitahuan belum bisa dimuat. Coba lagi sebentar lagi.',
    someone: 'Seseorang', // a payer whose account is gone
    until: 'Sampai {date}', // when a maintenance announcement ends
    unread: 'Belum dibaca',
    open: 'Buka',
    release: {
      title: 'Yang baru di Yosan',
      note: 'Pembaruan {date}: lihat apa saja yang berubah.',
    },
    still_frozen: 'Akunmu dibekukan. Kalau belum dibayar, akunmu dihapus pada {deleted_on}.',
    kinds: {
      payment_approved: {
        title: 'Pembayaran disetujui',
        note: 'Pribadi {length} sudah disetujui. Buka Paket untuk melihat tanggalnya.',
      },
      payment_rejected: {
        title: 'Bukti pembayaran belum diterima',
        note: 'Buka Paket untuk melihat alasannya dan mengirim bukti lagi.',
      },
      payment_undone: {
        title: 'Pembayaran dibatalkan',
        note: 'Admin membatalkan pembayaranmu. Buka Paket untuk detailnya.',
      },
      payment_returned: {
        title: 'Uangmu sudah dikembalikan',
        note: 'Pengembalian uang untuk Pribadi {length} dikirim pada {returned_on}. Kadang perlu waktu sampai terlihat di rekeningmu.',
      },
      proof_waiting: {
        title: 'Bukti pembayaran menunggu',
        note: '{who} mengirim bukti untuk {length}. Periksa di Pembayaran.',
      },
      plan_ends_soon: {
        title: 'Masa pakaimu segera berakhir',
        note: 'Berlaku sampai {ends_on}. Kalau belum dibayar, akunmu dibekukan mulai {frozen_on} dan dihapus pada {deleted_on}.',
      },
      plan_ends_today: {
        title: 'Hari terakhir masa pakaimu',
        note: 'Berlaku sampai {ends_on}. Kalau belum dibayar, akunmu dibekukan mulai {frozen_on} dan dihapus pada {deleted_on}.',
      },
      plan_extra_day: {
        title: 'Masa pakaimu sudah berakhir',
        note: 'Berakhir {ends_on}. Kalau belum dibayar, akunmu dibekukan mulai {frozen_on} dan dihapus pada {deleted_on}.',
      },
      plan_freezes_tomorrow: {
        title: 'Akunmu dibekukan mulai {frozen_on}',
        note: 'Belum ada pembayaran. Kalau tetap belum dibayar, akun dan semua datanya dihapus pada {deleted_on}.',
      },
      plan_deletion_soon: {
        title: 'Akunmu dihapus pada {deleted_on}',
        note: 'Dibekukan sejak {frozen_on} karena belum dibayar. Bayar di Paket, atau unduh datamu di Akun.',
      },
      plan_started: {
        title: 'Pribadi-mu sudah aktif',
        note: 'Berlaku sampai {ends_on}. Selamat mencatat!',
      },
      plan_active_again: {
        title: 'Akunmu aktif lagi',
        note: 'Sudah aktif sekarang. Hari berbayarmu dari {first_day} sampai {ends_on}.',
      },
    },
  },
}
