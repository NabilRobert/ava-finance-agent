// 日本語、アカウントの WhatsApp (D71, W3)：1回きりのコードでつなぐ、と切る。
// Telegram の /web ボタンも src/bot/lines_ja.py で同じことを言う。
export default {
  whatsapp: {
    title: 'WhatsApp',
    note: 'WhatsApp からも記録や質問ができます。Yosan は返信するだけで、自分から送ることはありません。',
    connectedNote: 'Yosan は Telegram と同じように WhatsApp のメッセージに答えます。',
    connect: 'つなぐ',
    open: 'WhatsApp を開く',
    byHand: 'または {number} に {message} と送ってください。コードは{minutes}分間、1回だけ使えます。',
    scan: 'パソコンで見ていますか？スマホのカメラでこれを読み取るとWhatsAppが開きます。',
    qrLabel: 'コードが入力された状態でWhatsAppを開くQRコード',
    waiting: 'そのあと WhatsApp で YA と返信してください。このページは自動で気づきます。',
    connected: 'つながっています',
    disconnect: '切る',
    disconnectQuestion: 'WhatsApp を切りますか？ Yosan は答えなくなります。記録は残ります。',
  },
}
