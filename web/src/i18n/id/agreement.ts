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
      v11: 'Baru di versi 11: Yosan kini layanan berbayar, dengan bulan pertama gratis. Jika akun Anda sudah ada sebelum versi 11 berlaku, Anda tetap bisa memakai Yosan tanpa membayar. Yosan kini menyimpan username yang Anda pilih dan, jika Anda membayar paket, pembayaran dan bukti transfernya. Email Anda, jika ada, juga dipakai untuk kabar pembayaran dan pengingat paket.',
      v5: "Baru di versi 5: pengelola melihat nama Telegram dan {'@'}username Anda. Ke depan, Yosan hanya meminta persetujuan lagi untuk perubahan besar, dan fitur baru yang memakai data dengan cara baru (seperti membaca struk) mati sampai Anda menyalakannya.",
      v4: 'Baru di versi 4: jika Yosan salah membaca transaksi, pengelola boleh memperbaikinya (tidak pernah menghapusnya), dan Anda diberi tahu di Telegram.',
    },
    version: 'Versi {version}',
    // A short reading of the agreement (board Agreement), written for its version 11 (D139).
    // Drafts and learned names (D121, D126) aren't in it. A display aid, not the agreement. The full text
    // stays one tap away and is what's agreed to. Update both together, with SUMMARY_VERSION in AgreementScreen.vue.
    summary: {
      about: {
        title: 'Apa itu Yosan',
        note: 'Mencatat transaksi yang Anda kirim lewat Telegram, WhatsApp, atau web, dan menjawab pertanyaan tentangnya. Jawabannya ditulis oleh model AI. Layanan berbayar, terbuka untuk siapa pun: bulan pertama gratis, lalu dibayar dengan transfer dan tidak diperpanjang otomatis; batas dan harganya ada di halaman Paket. Akun yang belum dibayar dibekukan setelah 3 hari tambahan, lalu dihapus setelah 30 hari. Akun yang sudah ada sebelum versi 11 berlaku tidak perlu membayar.',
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
        note: 'ID dan nama Telegram, atau ID WhatsApp dan nomor telepon (pengelola tidak melihat nomornya, kecuali jika Anda memberikannya sebagai nomor kontak paket); username yang Anda pilih, zona waktu, transaksi, foto struk yang dienkripsi, dan obrolan Anda dengan Yosan selama 90 hari; catatan apa yang dilakukan Yosan dengan setiap pesan, tanpa isinya. Email jika Anda mendaftar dengannya atau menambahkannya, dipakai untuk kode masuk, satu email sambutan, kabar pembayaran, dan pengingat paket; akun web yang tidak menghubungkan chat dalam 7 hari dihapus. Jika Anda membayar paket: pembayarannya dan bukti transfernya, yang dilihat pengelola dan dihapus satu tahun setelah diputuskan, serta nomor kontak Anda, agar pengelola bisa menghubungi Anda jika ada masalah. Laporan yang Anda kirim, sampai 90 hari setelah ditangani. Kata sandi hanya sebagai hash. Tidak dijual dan tidak dipakai untuk iklan.',
      },
      others: {
        title: 'Siapa lagi yang menanganinya',
        note: 'Pertanyaan Anda, dan nama transaksi yang kategorinya belum diketahui, dikirim ke penyedia model AI. Telegram dan WhatsApp (milik Meta, lewat jalur tidak resmi yang bisa dihentikan WhatsApp) membawa pesan Anda. Resend mengirim kode email, email sambutan, kabar pembayaran, dan pengingat paket. Cloudflare Turnstile memeriksa, dengan alamat IP Anda, bahwa yang meminta kode email adalah manusia. Foto dan berkas tidak dikirim, kecuali Anda menyalakan pembacaan struk.',
      },
      howLong: {
        title: 'Berapa lama, dan cara menghapusnya',
        note: 'Sampai Anda menghapusnya: /delete, "Hapus dataku", atau HAPUS DATA di WhatsApp; ada 3 hari untuk /undo. Akun yang diblokir dihapus setelah 7 hari; sidik jari Telegram, WhatsApp, nomor telepon, dan email-nya tetap disimpan agar tidak bisa mendaftar lagi. Catatan pembayaran yang disetujui, dengan username dan nama Anda, disimpan 10 tahun, juga setelah akun dihapus. Sidik jari terkunci dari ID, nomor telepon, dan email Anda juga tetap disimpan, agar bulan gratis hanya bisa dipakai sekali.',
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
