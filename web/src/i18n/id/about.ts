// Indonesian, the About pages: the one inside the app (AboutPage) and the public one the
// sign-in email links to (PublicAboutPage).
export default {
  about: {
    lead: 'Yosan adalah buku catatan uang yang kamu isi lewat chat. Tulis seperti cerita ke teman, {example}, dan Yosan mencatatnya. Tanya kapan saja, Yosan menjawab dari catatanmu sendiri.',
    leadShort: 'Buku catatan uang yang kamu isi lewat chat. Tulis {example}, Yosan yang mencatat.',
    versionShort: 'Versi 1.0 · Desember 2026',
    how: 'Cara kerja',
    steps: {
      write: 'Tulis atau kirim struk',
      writeNote: 'Di Telegram, WhatsApp, atau web, dengan kata-katamu sendiri.',
      draft: 'Yosan menyiapkan draf',
      draftNote: 'Nama, jumlah, kategori dan tanggal, siap dicek.',
      save: 'Kamu yang menyimpan',
      saveNote: 'Tidak ada yang tercatat sebelum kamu tekan Simpan.',
    },
    promises: 'Janji Yosan',
    promise: {
      photos: 'Foto tidak pernah dikirim ke AI',
      photosNote: 'Struk dan PDF disimpan sebagai lampiran. Isinya tidak dibaca model.',
      sources: 'Jawaban dari catatanmu, dengan sumbernya',
      sourcesNote: 'Setiap jawaban menunjukkan catatan yang dipakai.',
      yours: 'Datamu, kamu yang pegang',
      yoursNote: 'Hapus kapan saja: langsung berhenti dipakai, terhapus dalam 3 hari.',
    },
    madeBy: 'Dibuat oleh',
    maker: 'Fullstack AI Engineer', // a job title, the same in every language
    // The public About (PublicAboutPage), which the sign-in email links to.
    public: {
      question: 'Apa itu Yosan?', // the page's kicker and the sign-in footer's link; the sign-in email's link uses the same words
      head: 'Pembantu catatan keuanganmu',
      intro:
        'Yosan ada di Telegram, WhatsApp, dan web. Ceritakan pengeluaran atau pemasukanmu seperti cerita ke teman, atau kirim struk. Tanya kapan saja, Yosan menjawab dari catatanmu sendiri.',
      signIn: 'Masuk',
    },
  },
}
