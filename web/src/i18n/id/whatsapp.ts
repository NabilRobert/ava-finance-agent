// Bahasa Indonesia, WhatsApp di Akun (D71, W3): menghubungkannya dengan kode sekali pakai,
// dan memutuskannya. Tombol /web di Telegram mengatakan hal yang sama di src/bot/lines_id.py.
export default {
  whatsapp: {
    // Where to write to Yosan, as a sentence goes on after it (whatsapp.ts: useChatNames)
    chats: { both: 'WhatsApp, Telegram', telegram: 'Telegram' },
    // WhatsApp as a web sign-up's first chat, under Connect Telegram (D87)
    firstChat: {
      body: 'Lebih suka WhatsApp? Hubungkan itu saja. Yosan hanya membalas di sana, tidak pernah menulis duluan.',
      connect: 'Hubungkan WhatsApp',
      doneHead: 'WhatsApp terhubung',
      doneBody:
        'Yosan menjawab pesan WhatsApp-mu. Yosan tidak pernah menulis duluan di sana, jadi ringkasan harianmu datang bersama pesan pertamamu hari itu.',
    },
    title: 'WhatsApp',
    note: 'Catat dan tanya lewat WhatsApp juga. Yosan hanya membalas di sana, tidak pernah mengirim duluan.',
    connectedNote: 'Yosan menjawab pesan WhatsApp-mu.',
    onlyWayIn:
      'Ini satu-satunya jalan masukmu ke Yosan, jadi tidak bisa diputuskan. Ganti nomor? Pindahkan akun ini ke nomor barumu: WhatsApp yang terhubung sekarang mengonfirmasi pindahnya.',
    onlyChat:
      'Ini satu-satunya chat-mu dengan Yosan, tempat kamu diberi tahu setiap kali ada yang masuk, jadi tidak bisa diputuskan. Ganti nomor? Pindahkan akun ini ke nomor barumu: WhatsApp yang terhubung sekarang mengonfirmasi pindahnya.',
    // Nomor baru sudah membalas YA untuk "Ganti nomor" (bug 138)
    move: {
      waiting:
        'Hampir selesai: sekarang kirim pesan yang sama dari WhatsApp yang terhubung sekarang, sebelum kodenya habis. Baru setelah itu nomor baru mengambil alih.',
      lost: 'Nomor lama sudah tidak ada? Minta bantuan pengelola Yosan.',
      lostAsk: 'Nomor lama sudah tidak ada? Minta bantuan pengelola Yosan: {contact}',
    },
    changeNumber: 'Ganti nomor',
    connect: 'Hubungkan',
    open: 'Buka WhatsApp',
    byHand: 'Atau kirim {message} ke {number}. Kodenya hanya bisa dipakai sekali, selama {minutes} menit.',
    scan: 'Di komputer? Pindai ini dengan kamera ponsel untuk membuka WhatsApp.',
    qrLabel: 'Kode QR yang membuka WhatsApp dengan kodenya sudah terketik',
    // The code card's three steps, under Open WhatsApp
    steps: {
      open: 'Ketuk Buka WhatsApp. Tak perlu menyimpan nomor Yosan.',
      send: 'Tekan Kirim. Pesannya sudah terketik.',
      reply: 'Balas YA di chat itu dalam {minutes} menit. Halaman ini berubah sendiri setelah terhubung.',
    },
    openChat: 'Buka chat',
    // "Chat on WhatsApp" for someone new: the sign-in page and the public About
    chat: {
      button: 'Chat di WhatsApp',
      note: 'Baru di Yosan? Sapa Yosan di WhatsApp dan daftar di chat. Sudah punya akun? Kirim “web” untuk tautan masuk.',
      // the sign-in page folds these steps under the button instead of the note; the last one
      // is the word the chat asks for (src/ava/parsing/typed_words.py)
      howToStart: 'Baru di Yosan? Cara mulai',
      steps: {
        open: 'Ketuk {button}. Pesannya sudah terketik.',
        send: 'Tekan Kirim',
        agree: 'Baca ringkasannya, lalu balas SETUJU',
      },
      getLink: 'Minta tautan di WhatsApp',
      greeting: 'Halo Yosan',
    },
    connected: 'Terhubung',
    disconnect: 'Putuskan',
    disconnectQuestion: 'Putuskan WhatsApp? Yosan berhenti menjawabnya. Catatanmu tetap ada.',
  },
}
