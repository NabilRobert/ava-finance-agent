"""The bot's lines in Indonesian, for a Telegram set to Indonesian (D41).

Casual "kamu", like the web app's Indonesian; the agreement keeps its formal "Anda".
"""

from bot.lines import Lines

ID = Lines(
    greeting="Hai, aku Yosan.",
    welcome=(
        'Tulis pengeluaranmu seperti cerita ke teman ("kopi 35rb"), '
        "kirim foto struk dengan keterangan, atau tanya soal uangmu.\n"
        "Kirim /web untuk memakai Yosan di browser.\n\n"
        "Jangan kirim PIN, kata sandi, atau nomor kartu."
    ),
    still_waiting="Kamu belum diverifikasi. Hubungi pemiliknya agar diverifikasi.",
    frozen=(
        "Akunmu sedang dihentikan sementara sesuai permintaanmu: Yosan tidak mencatat atau "
        "menjawab untukmu. Datamu tetap disimpan, dan kamu masih bisa melihat, mengunduh, "
        "atau menghapusnya."
    ),
    unfrozen="Akunmu tidak dihentikan lagi: Yosan kembali mencatat dan menjawab untukmu.",
    commands=(
        ("start", "Mulai, atau lihat sambutan lagi"),
        ("help", "Apa yang bisa kulakukan, dan perintah ini"),
        ("new", "Mulai topik baru saat bertanya"),
        ("web", "Tautan masuk untuk aplikasi web"),
        ("delete", "Hapus semua yang disimpan tentangmu"),
        ("undo", "Batalkan penghapusan dalam 3 hari"),
        ("summary", "Ringkasan harian nyala atau mati"),
    ),
    help_intro=(
        'Tulis pengeluaranmu seperti cerita ke teman ("kopi 35rb"), kirim foto struk '
        "dengan keterangan, atau tanya soal uangmu."
    ),
    slow_down="Banyak sekali sekaligus. Tunggu beberapa menit, lalu coba lagi.",
    other_language=(
        "Aku hanya bisa menjawab pertanyaan dalam bahasa Indonesia, Inggris, atau Jepang. "
        "Coba tanyakan lagi dalam salah satunya."
    ),
    signin_link=(
        "Ini link masuk ke Yosan di web. Buka link-nya, lalu tempel kode ini. Keduanya "
        "berlaku sekali, selama 5 menit. Pesan ini tidak bisa diteruskan: di perangkat lain, "
        "kirim /web dari sana.\n{link}\n\nKode: {code}"
    ),
    copy_code="Salin kode",
    join_requested=(
        "Permintaan bergabung terkirim. Kamu bisa memakainya begitu pemiliknya mengizinkan."
    ),
    connect_whatsapp_button="Hubungkan WhatsApp",
    whatsapp_code=(
        "Buka tautan ini di ponsel yang memakai WhatsApp-mu dan kirim pesannya:\n{link}\n\n"
        "Atau kirim HUBUNGKAN {code} ke nomor Yosan. "
        "Kodenya hanya bisa dipakai sekali, selama {minutes} menit."
    ),
    whatsapp_off="WhatsApp belum tersedia.",
    whatsapp_too="Yosan juga ada di WhatsApp, tanpa perlu menyimpan nomor: {link}",
    whatsapp_connect_first_help=(
        "Supaya memakai akun ini, hubungkan dulu: kirim /web lalu ketuk Hubungkan WhatsApp."
    ),
    whatsapp_connect_first_web="Supaya memakai akun ini, hubungkan dulu dengan tombol di bawah.",
    already_member="Kamu sudah minta bergabung ke usaha itu, atau sudah menjadi anggotanya.",
    invites_off=(
        "Usaha itu belum bisa menerima anggota baru. Catatan dan pertanyaanmu sendiri tetap "
        "jalan seperti biasa."
    ),
    invite_invalid="Tautan undangan itu sudah tidak berlaku. Minta yang baru ke pemilik usahanya.",
    sensitive=(
        "Itu seperti nomor kartu atau rekening, jadi tidak ada yang kusimpan. "
        "Hapus nomornya, lalu coba lagi."
    ),
    foreign_currency=(
        "Aku membaca rupiah, dan yen di catatan pribadimu (bukan catatan usaha), "
        "jadi itu tidak kusimpan."
    ),
    unclear_currency=(
        "Aku tidak yakin itu rupiah atau yen, jadi tidak kusimpan. "
        "Tulis Rp atau ¥ di sebelah jumlahnya."
    ),
    unreadable='Aku tidak yakin jumlahnya, jadi itu tidak kusimpan. Coba "kopi 35rb".',
    photo_needs_caption=(
        'Tambahkan keterangan seperti "struk indomaret 85rb" supaya aku tahu foto ini '
        "untuk catatan yang mana."
    ),
    choose_category="Kategori yang mana? Yosan akan mengingatnya lain kali.",
    ask_amount='Berapa jumlah yang benar? Misalnya "35rb", atau "1200" untuk catatan yen.',
    amount_not_read=(
        'Aku tidak bisa membacanya sebagai satu jumlah. Coba lagi, misalnya "35rb", '
        'atau "1200" untuk yen.'
    ),
    ask_name="Catatan ini mau dinamai apa?",
    bare_amount_question=(
        "{amount} untuk apa? Balas namanya, misalnya {name}. Lain kali bisa langsung: {example}"
    ),
    example_name="kopi",
    name_wait_cancelled="Oke, jumlah itu tidak kucatat.",
    name_not_read="Kirim namanya sebagai teks, paling banyak {max_chars} karakter.",
    draft_gone="Draf itu sudah tidak ada. Tulis catatannya lagi?",
    already_saved="Catatan itu sudah tersimpan.",
    already_discarded="Draf itu sudah ditolak, jadi tidak ada yang disimpan.",
    questions_tomorrow=(
        "Untuk hari ini aku sudah tidak bisa menjawab pertanyaan lagi. Tanya lagi besok ya; "
        "catatanmu tetap tersimpan."
    ),
    question_limit=(
        "Pertanyaan yang bisa kujawab untukmu sudah habis untuk sekarang, bisa lagi mulai "
        "{day}. Catatanmu tetap tersimpan, dan total seperti “bulan ini” tetap kujawab. "
        "Kirim “paket” untuk melihat paketmu dan pilihan paket lainnya."
    ),
    photo_limit=(
        "Catatannya tersimpan, tapi jatah foto struk bulan ini sudah habis, jadi fotonya "
        "tidak disimpan. Foto bisa lagi mulai {day}."
    ),
    answer_failed="Maaf, aku belum bisa menjawab itu sekarang. Coba lagi nanti ya.",
    provider_resting="Yosan sedang istirahat sebentar dari pertanyaan. Coba lagi nanti ya.",
    answer_cut=(
        "…dan masih ada lagi yang tidak muat dalam satu pesan. "
        "Tanyakan periode yang lebih pendek untuk melihat semuanya."
    ),
    answer_rated="Terima kasih, masukanmu tersimpan.",
    rating_failed="Masukan belum tersimpan. Coba lagi ya.",
    rating_gone="Jawaban ini sudah tidak bisa dinilai.",
    delete_question="Hapus semua yang disimpan Yosan tentangmu?",
    delete_note="Kamu bisa membatalkannya selama 3 hari.",
    delete_keeps_payments=(
        "Catatan pembayaran paketmu tetap disimpan 10 tahun untuk pembukuan. "
        "Foto bukti transfernya dihapus."
    ),
    delete_not_done="Tidak ada yang dihapus.",
    undone="Dibatalkan: datamu tetap ada.",
    nothing_to_undo="Tidak ada penghapusan yang bisa dibatalkan.",
    new_topic="Topik baru: aku menjawab dari sini tanpa pertanyaan sebelumnya.",
    deletion_pending=(
        "Yosan berhenti memakai datamu. Data akan dihapus setelah {day}.\n"
        "Kirim /undo untuk menyimpannya."
    ),
    spent="Pengeluaran",
    income="Pemasukan",
    save_question="Simpan?",
    which_amount="{name}: jumlah yang mana maksudmu?",
    saved_heading="Tersimpan",
    saved_with_photo_heading="Tersimpan dengan fotonya",
    photo_not_kept=(
        "Catatannya tersimpan, tapi fotonya tidak. "
        "Kamu bisa menambahkannya ke catatan ini di web (/web)."
    ),
    already_saved_heading="Sudah tersimpan",
    not_saved_heading="Tidak disimpan",
    date_pattern="{weekday}, {day} {month}",
    short_date_pattern="{day} {month}",
    short_date_with_year_pattern="{day} {month} {year}",
    entry_header="Catatan",
    date_header="Tanggal",
    amount_header="Jumlah",
    weekdays=("Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"),
    months=("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"),
    implied_rupiah="Dibaca sebagai rupiah dari cara kamu menulisnya; untuk yen, tulis ¥.",
    setup_language_question=(
        "Kamu sudah bisa pakai Yosan! Empat pertanyaan singkat dulu. Mau pakai bahasa apa?"
    ),
    home_currency_question=(
        'Kamu biasa belanja pakai mata uang apa? Jumlah tanpa tanda seperti "kopi 500" '
        "dibaca dalam mata uang ini. Kamu bisa mengubahnya nanti di halaman Akun."
    ),
    rupiah_button="Rupiah (Rp)",
    yen_button="Yen (¥)",
    setup_time_question=(
        "Ringkasan harian dikirim jam berapa? Jam lain bisa dipilih di halaman Akun."
    ),
    setup_off_button="Tanpa ringkasan",
    setup_zone_question="Kamu di zona waktu mana?",
    setup_later_button="Nanti saja",
    setup_done=(
        "Beres. Semua ini bisa diubah di halaman Akun. Sekarang tulis "
        'pengeluaranmu, misalnya "kopi 25rb".'
    ),
    setup_skipped=(
        "Oke: Yosan pakai pengaturan bawaan. Kamu bisa mengubahnya kapan saja di halaman Akun."
    ),
    save_button="✅ Simpan",
    amount_button="Ubah jumlah",
    category_button="Ubah kategori",
    name_button="Ubah nama",
    discard_button="Jangan simpan",
    delete_button="Hapus dataku",
    keep_button="Simpan saja",
    summary_yesterday="Kemarin",
    summary_today="Hari ini sejauh ini",
    summary_entries="Catatan",
    summary_top="Pengeluaran terbesar",
    summary_nothing='Belum ada yang dicatat. Tulis seperti cerita ke teman, misalnya "kopi 35rb".',
    summary_footer="/summary off untuk berhenti. Ubah jamnya di halaman Akun.",
    summary_off="Ringkasan harian mati. /summary on untuk menyalakannya lagi.",
    summary_on="Ringkasan harian nyala, setiap hari jam {time}. Ubah jamnya di halaman Akun.",
    summary_usage=(
        "/summary on atau /summary off: ringkasan harimu, setiap hari pada "
        "jam yang kamu pilih di halaman Akun."
    ),
    fix_heading='🛠 Admin memperbaiki catatan Anda "{name}":',
    fix_fields=(
        ("transaction_name", "nama"),
        ("amount_minor", "jumlah"),
        ("category", "kategori"),
        ("occurred_on", "tanggal"),
        ("occurred_time", "jam"),
    ),
)
