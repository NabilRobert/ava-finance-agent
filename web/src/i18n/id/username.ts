// Username Yosan (D144): dipilih sendiri, wajib, terlihat oleh pemiliknya dan admin (v11).
export default {
  username: {
    kicker: 'Kamu sudah masuk',
    head: 'Pilih Username Yosan\u2011mu', // a non-breaking hyphen: never "Yosan-" over "mu"
    intro:
      'Kamu sendiri yang memilihnya. Username ini terlihat olehmu dan oleh admin Yosan, misalnya saat memeriksa pembayaranmu. Bisa diganti nanti di Akun.',
    label: 'Username Yosan',
    hint: '{min}–{max} karakter: huruf kecil, angka, titik atau garis bawah, diawali huruf.',
    checking: 'Memeriksa…',
    free: 'Tersedia',
    own: 'Ini username-mu',
    taken: 'Sudah dipakai.', // the link after it offers a free one
    tooMany: 'Terlalu sering dicoba. Tunggu sebentar, lalu coba lagi.', // the web's 30 a minute were used (bug 186)
    useSuggestion: 'Pakai {suggestion}',
    problems: {
      too_short: 'Terlalu pendek: paling sedikit {min} karakter.',
      too_long: 'Terlalu panjang: paling banyak {max} karakter.',
      not_a_letter_first: 'Awali dengan huruf.',
      bad_characters: 'Hanya huruf kecil, angka, titik dan garis bawah.',
      refused: 'Username ini tidak bisa dipakai. Coba yang lain.',
    },
    save: 'Simpan dan lanjut',
    saving: 'Menyimpan…',
    signOut: 'Keluar',
  },
}
