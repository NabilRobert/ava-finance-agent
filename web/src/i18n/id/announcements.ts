// Indonesian, the admin's Pengumuman (D142): the list of announcements, the form that writes
// one in three languages, the preview of where it goes before Terbitkan, and Ava's refusals
// in words. Counts, dates and limits are parameters; a count with two forms is picked by the
// number given (Indonesian needs only one).
export default {
  announcements: {
    write: 'Tulis pengumuman',
    loadFailed: 'Pengumuman tidak bisa dimuat.',
    loadFailedNote: 'Tidak ada yang berubah. Coba lagi sebentar lagi.',
    empty: 'Belum ada pengumuman.',
    emptyNote: 'Pengumuman muncul di lonceng semua orang, dan yang besar juga dikirim lewat chat.',
    kinds: { small: 'Pembaruan kecil', big: 'Pembaruan besar', maintenance: 'Pemeliharaan' },
    kindNotes: {
      small: 'Hanya di lonceng.',
      big: 'Di lonceng, di Telegram saat itu juga, dan di WhatsApp bersama pesan berikutnya untuk orangnya.',
      maintenance: 'Seperti pembaruan besar, lalu selesai sendiri pada waktu yang kamu pilih.',
    },
    states: { draft: 'Draf', live: 'Tayang', ended: 'Selesai', taken_down: 'Diturunkan' },
    dates: {
      created: 'Dibuat {date}',
      published: 'Terbit {date}',
      endsAt: 'Selesai {date}',
      takenDown: 'Diturunkan {date}',
    },
    told: {
      telegram: 'Telegram: {sent} terkirim, {gone} tidak sampai, {waiting} menunggu',
      whatsapp: 'WhatsApp: {sent} terkirim, {waiting} menunggu pesan berikutnya',
    },
    actions: { edit: 'Ubah', preview: 'Pratinjau', delete: 'Hapus', takeDown: 'Turunkan' },
    confirm: {
      delete: 'Hapus draf ini?',
      deleteYes: 'Hapus',
      takeDown: 'Turunkan pengumuman ini?',
      takeDownYes: 'Turunkan',
      leavesBell: 'Pengumuman ini hilang dari lonceng semua orang.',
      dropsUnsent: 'Pesan chat yang belum terkirim dibatalkan.',
      sentStays: 'Pesan yang sudah terkirim tidak bisa ditarik kembali.',
    },
    form: {
      headingNew: 'Pengumuman baru',
      headingEdit: 'Ubah draf',
      kind: 'Jenis',
      endsAt: 'Selesai pada',
      endsAtNote: 'Menurut jam di perangkatmu.',
      endsAtMissing: 'Pilih kapan pemeliharaannya selesai.',
      sections: { id: 'Bahasa Indonesia', en: 'Bahasa Inggris (boleh kosong)', ja: 'Bahasa Jepang (boleh kosong)' },
      fallbackNotes: {
        id: 'Wajib. Teks ini dipakai kalau bahasa lain kosong.',
        en: 'Kalau kosong, pembaca bahasa Inggris mendapat teks bahasa Indonesia.',
        ja: 'Kalau kosong, pembaca bahasa Jepang mendapat teks bahasa Inggris, atau bahasa Indonesia kalau itu juga kosong.',
      },
      title: 'Judul',
      body: 'Isi',
      plainText: 'Teks biasa saja: judul satu baris, tanpa format.',
      count: '{n} / {limit}',
      problems: { empty: 'Wajib diisi.', too_long: 'Paling banyak {limit} karakter.' },
      save: 'Simpan draf',
    },
    preview: {
      heading: 'Pratinjau',
      readAs: 'Lihat sebagai pembaca',
      bell: 'Di lonceng',
      chat: 'Pesan di Telegram dan WhatsApp',
      where: 'Ke mana perginya',
      whereBell: 'Lonceng: semua orang yang membuka web.',
      whereTelegram: 'Telegram: {n} orang, saat itu juga.',
      whereWhatsApp: 'WhatsApp: {n} orang, bersama pesan berikutnya untuk mereka.',
      bellOnly: 'Tidak ada pesan chat: pembaruan kecil hanya di lonceng.',
      languages: 'Bahasa pembaca',
      languageRow: '{n} orang membaca {language}: mereka mendapat teks {shown}.',
      cantTakeBack:
        'Pesan chat yang sudah terkirim tidak bisa ditarik kembali. Kalau nanti diturunkan, pengumuman hanya hilang dari lonceng dan pesan yang belum terkirim dibatalkan.',
      publish: 'Terbitkan',
      back: 'Kembali',
    },
    languageNames: { id: 'bahasa Indonesia', en: 'bahasa Inggris', ja: 'bahasa Jepang' },
    refusals: {
      changed:
        'Pengumuman ini diubah sejak pratinjau dibuka, jadi pratinjaunya dimuat ulang. Periksa lagi, lalu terbitkan.',
      not_a_draft: 'Pengumuman ini sudah bukan draf lagi, jadi tidak bisa diubah, dihapus, atau diterbitkan.',
      plans_off: 'Paket belum aktif, jadi pengumuman belum bisa diterbitkan.',
      ends_at_past: 'Waktu selesainya sudah lewat. Ubah drafnya dan pilih waktu yang akan datang.',
      ends_at_required: 'Pemeliharaan butuh waktu selesai.',
      ends_at_not_allowed: 'Hanya pemeliharaan yang punya waktu selesai.',
      not_live: 'Pengumuman ini sudah tidak tayang, jadi daftarnya dimuat ulang.',
    },
    done: {
      saved: 'Draf disimpan.',
      published: 'Diterbitkan.',
      deleted: 'Draf dihapus.',
      takenDown: 'Diturunkan dari lonceng.',
    },
  },
}
