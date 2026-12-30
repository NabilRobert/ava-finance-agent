// 日本語、アカウントの WhatsApp (D71, W3)：1回きりのコードでつなぐ、と切る。
// Telegram の /web ボタンも src/bot/lines_ja.py で同じことを言う。
export default {
  whatsapp: {
    // Where to write to Yosan, as a sentence goes on after it (whatsapp.ts: useChatNames)
    chats: { both: 'WhatsApp, Telegram', telegram: 'Telegram' },
    // WhatsApp as a web sign-up's first chat, under Connect Telegram (D87)
    firstChat: {
      body: 'WhatsAppのほうがよければ、代わりにつなげます。Yosanはそちらでは返信だけで、自分から送ることはありません。',
      connect: 'WhatsAppをつなぐ',
      doneHead: 'WhatsAppがつながりました',
      doneBody:
        'YosanはWhatsAppのメッセージに答えます。そちらでは自分から送らないので、毎日のまとめはその日の最初のメッセージと一緒に届きます。',
    },
    title: 'WhatsApp',
    note: 'WhatsApp からも記録や質問ができます。Yosan は返信するだけで、自分から送ることはありません。',
    connectedNote: 'Yosan が WhatsApp のメッセージに答えます。',
    onlyWayIn:
      'Yosan に入る唯一の方法なので、切断できません。番号が変わったときは、このアカウントを新しい番号に移せます。移動は、今つながっている WhatsApp が確認します。',
    onlyChat:
      'Yosan との唯一のチャットで、ログインがあるたびにここで知らせるため、切断できません。番号が変わったときは、このアカウントを新しい番号に移せます。移動は、今つながっている WhatsApp が確認します。',
    // 新しい番号が「番号を変更」に YA と返信したあと（bug 138）
    move: {
      waiting:
        'あと少しです。コードの期限内に、今つながっている WhatsApp から同じメッセージを送ってください。そのあとで、新しい番号に移ります。',
      lost: '前の番号がもう使えない場合は、Yosan の運営者に相談してください。',
      lostAsk: '前の番号がもう使えない場合は、Yosan の運営者に相談してください：{contact}',
    },
    changeNumber: '番号を変更',
    connect: 'つなぐ',
    open: 'WhatsApp を開く',
    byHand: 'または {number} に {message} と送ってください。コードは{minutes}分間、1回だけ使えます。',
    scan: 'パソコンで見ていますか？スマホのカメラでこれを読み取るとWhatsAppが開きます。',
    qrLabel: 'コードが入力された状態でWhatsAppを開くQRコード',
    // The code card's three steps, under Open WhatsApp
    steps: {
      open: '「WhatsApp を開く」をタップ。Yosan の番号を保存する必要はありません。',
      send: '送信を押してください。メッセージはもう入力されています。',
      reply: '{minutes}分以内にそのチャットで YA と返信してください。つながると、このページは自動で切り替わります。',
    },
    openChat: 'チャットを開く',
    // "Chat on WhatsApp" for someone new: the sign-in page and the public About
    chat: {
      button: 'WhatsApp でチャット',
      note: 'Yosan は初めてですか？WhatsApp であいさつすると、チャットで登録できます。登録済みなら「web」と送るとサインインのリンクが届きます。',
      // the sign-in page folds these steps under the button instead of the note; the last one
      // is the word the chat asks for (src/ava/parsing/typed_words.py)
      howToStart: '初めての方：始め方',
      steps: {
        open: '「{button}」をタップ。メッセージは入力済みです。',
        send: '送信を押す',
        agree: '概要を読んで「同意」と返信',
      },
      getLink: 'WhatsApp でリンクを受け取る',
      greeting: 'こんにちは Yosan',
    },
    connected: 'つながっています',
    disconnect: '切る',
    disconnectQuestion: 'WhatsApp を切りますか？ Yosan は答えなくなります。記録は残ります。',
  },
}
