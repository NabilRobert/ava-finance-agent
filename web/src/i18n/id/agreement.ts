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
