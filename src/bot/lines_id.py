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
    waiting="Terima kasih! Kamu belum diverifikasi. Hubungi pemiliknya agar diverifikasi.",
    still_waiting="Kamu belum diverifikasi. Hubungi pemiliknya agar diverifikasi.",
    commands=(
        ("start", "Mulai, atau lihat sambutan lagi"),
        ("help", "Apa yang bisa kulakukan, dan perintah ini"),
        ("new", "Mulai topik baru saat bertanya"),
        ("web", "Tautan masuk untuk aplikasi web"),
        ("delete", "Hapus semua yang disimpan tentangmu"),
        ("undo", "Batalkan penghapusan dalam 3 hari"),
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
        "Ini tautan masuk ke aplikasi web Yosan. Hanya bisa dipakai sekali, selama 10 menit, "
        "dan memasukkan siapa pun yang membukanya, jadi jangan dibagikan:\n{link}"
    ),
    join_requested="Permintaan bergabung terkirim. Kamu bisa memakainya begitu disetujui.",
    already_member="Kamu sudah minta bergabung ke usaha itu, atau sudah menjadi anggotanya.",
    invite_invalid="Tautan undangan itu sudah tidak berlaku. Minta yang baru ke pemilik usahanya.",
    sensitive=(
        "Itu seperti nomor kartu atau rekening, jadi tidak ada yang kusimpan. "
        "Hapus nomornya, lalu coba lagi."
    ),
    foreign_currency="Untuk sekarang aku hanya bisa membaca rupiah, jadi itu tidak kusimpan.",
    unreadable='Aku tidak yakin jumlahnya, jadi itu tidak kusimpan. Coba "kopi 35rb".',
    photo_needs_caption=(
        'Tambahkan keterangan seperti "struk indomaret 85rb" supaya aku tahu foto ini '
        "untuk catatan yang mana."
    ),
    choose_category="Kategori yang mana? Yosan akan mengingatnya lain kali.",
    ask_amount='Berapa jumlah yang benar? Misalnya "35rb".',
    amount_not_read='Aku tidak bisa membacanya sebagai satu jumlah. Coba lagi, misalnya "35rb".',
    draft_gone="Draf itu sudah tidak ada. Tulis catatannya lagi?",
    already_saved="Catatan itu sudah tersimpan.",
    already_discarded="Draf itu sudah ditolak, jadi tidak ada yang disimpan.",
    answer_failed="Maaf, aku belum bisa menjawab itu sekarang. Coba lagi ya.",
    delete_question="Hapus semua yang disimpan Yosan tentangmu?",
    delete_note="Kamu bisa membatalkannya selama 3 hari.",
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
    already_saved_heading="Sudah tersimpan",
    not_saved_heading="Tidak disimpan",
    date_pattern="{weekday}, {day} {month}",
    weekdays=("Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"),
    months=("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"),
    save_button="✅ Simpan",
    amount_button="✏️ Jumlah",
    category_button="🏷️ Kategori",
    discard_button="✖ Jangan simpan",
    delete_button="Hapus dataku",
    keep_button="Simpan saja",
)
