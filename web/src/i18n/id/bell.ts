// Indonesian, the bell (D142): its button, its panel, and the words of each notice kind,
// filled from the notice's values by lib/bell.ts (wordsValues): {length}, {ends_on},
// {gratis_on}, {returned_on}, {who}. Each kind's page is in lib/bell.ts: NOTICE_PAGES.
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
        title: 'Pribadi segera berakhir',
        note: 'Pribadi-mu berlaku sampai {ends_on}. Perpanjang di Paket kalau mau lanjut.',
      },
      plan_ends_today: {
        title: 'Hari terakhir Pribadi',
        note: 'Pribadi-mu berlaku sampai {ends_on}. Semua catatanmu tetap tersimpan.',
      },
      plan_ended: {
        title: 'Kamu sekarang memakai Gratis',
        note: 'Mulai {gratis_on} kamu memakai Gratis. Semua catatanmu tetap tersimpan.',
      },
    },
  },
}
