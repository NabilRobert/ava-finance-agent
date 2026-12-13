// Indonesian, the words around the user agreement (D35). The agreement itself is Yosan's
// text (src/ava/agreement/texts/), in the formal "Anda"; these words keep the app's "kamu".
export default {
  agreement: {
    kicker: 'Sebelum mulai',
    head: 'Ketentuan & privasi',
    intro: 'Baca dulu, lalu setujui agar Yosan bisa menyimpan catatanmu. Sebelum itu, tidak ada yang disimpan.',
    renewed: 'Ketentuannya diperbarui. Setujui versi terbaru untuk lanjut memakai Yosan.',
    // What each version changed, shown to someone already in Yosan who owes it.
    changes: {
      v5: "Baru di versi 5: pengelola melihat nama Telegram dan {'@'}username Anda. Ke depan, Yosan hanya meminta persetujuan lagi untuk perubahan besar, dan fitur baru yang memakai data dengan cara baru (seperti membaca struk) mati sampai Anda menyalakannya.",
      v4: 'Baru di versi 4: jika Yosan salah membaca transaksi, pengelola boleh memperbaikinya (tidak pernah menghapusnya), dan Anda diberi tahu di Telegram.',
    },
    version: 'Versi {version}',
    // A short reading of the agreement (board Agreement), written for its version 5 (true of 6): the full
    // text stays one tap away and is what's agreed to. Update both together.
    summary: {
      about: {
        title: 'Apa itu Yosan',
        note: 'Mencatat transaksi yang Anda kirim dan menjawab pertanyaan tentangnya. Jawabannya ditulis oleh model AI. Uji coba gratis, khusus undangan.',
      },
      notAdvice: {
        title: 'Apa yang bukan Yosan',
        note: 'Bukan nasihat keuangan, pajak, atau hukum. Yosan bisa keliru, jadi periksa angkanya.',
      },
      dontSend: {
        title: 'Yang tidak boleh dikirim',
        note: 'Kata sandi, PIN, OTP, nomor kartu atau rekening lengkap, NIK atau KTP, atau urusan kesehatan.',
      },
      kept: {
        title: 'Apa yang disimpan Yosan',
        note: 'ID dan nama Telegram, zona waktu, transaksi, dan foto struk yang dienkripsi. Pengelola melihat nama Telegram Anda. Data Anda tidak dijual dan tidak dipakai untuk iklan.',
      },
      others: {
        title: 'Siapa lagi yang menanganinya',
        note: 'Pertanyaan Anda, dan nama transaksi yang kategorinya belum diketahui, dikirim ke penyedia model AI. Foto dan berkas tidak dikirim, kecuali Anda menyalakan pembacaan struk.',
      },
      howLong: {
        title: 'Berapa lama, dan cara menghapusnya',
        note: 'Sampai Anda menghapusnya. Kirim /delete ke bot atau pilih "Hapus dataku"; ada 3 hari untuk membatalkan dengan /undo.',
      },
    },
    readFull: 'Baca teks lengkap',
    readSummary: 'Kembali ke ringkasan',
    accept: 'Saya setuju',
    decline: 'Tidak setuju',
    accepting: 'Menyimpan…',
    loading: 'Membuka ketentuan…',
    unavailable: 'Ketentuannya belum bisa ditampilkan. Coba lagi nanti.',
    changed: 'Ketentuannya baru saja diperbarui. Baca versi terbaru di bawah.',
    declinedNewcomer: 'Tidak apa-apa. Tidak ada yang disimpan. Yosan tidak bisa dipakai tanpa persetujuan ini.',
    declinedUser:
      'Yosan tidak bisa dipakai tanpa persetujuan ini, tapi datamu tetap tersimpan. Baca lagi kapan saja, atau hapus datamu.',
    backToSignIn: 'Kembali ke halaman masuk',
    readAgain: 'Baca lagi',
    signOut: 'Keluar',
    termsLink: 'Ketentuan & privasi',
    openAva: 'Buka Yosan',
  },
}
