// English, WhatsApp on Account (D71, W3): connecting it with a one-use code, and
// disconnecting it. Telegram's /web button says the same in src/bot/lines_en.py.
export default {
  whatsapp: {
    // Where to write to Yosan, as a sentence goes on after it (whatsapp.ts: useChatNames)
    chats: { both: 'WhatsApp, Telegram', telegram: 'Telegram' },
    // WhatsApp as a web sign-up's first chat, under Connect Telegram (D87)
    firstChat: {
      body: 'Rather use WhatsApp? Connect it instead. Yosan only replies there, never writes first.',
      connect: 'Connect WhatsApp',
      doneHead: 'WhatsApp is connected',
      doneBody:
        'Yosan answers your WhatsApp messages. It never writes first there, so your daily summary comes with your first message of the day.',
    },
    title: 'WhatsApp',
    note: 'Record and ask from WhatsApp too. Yosan only replies there, never writes first.',
    connectedNote: 'Yosan answers your WhatsApp messages.',
    onlyWayIn:
      'It’s your only way into Yosan, so it can’t be disconnected. Changed your number? Move this account to it: the WhatsApp connected now confirms the move.',
    onlyChat:
      'It’s your only chat with Yosan, where you hear of every sign-in, so it can’t be disconnected. Changed your number? Move this account to it: the WhatsApp connected now confirms the move.',
    // A new number said YA to "Change number" (bug 138)
    move: {
      waiting:
        'Almost done: now send the same message from the WhatsApp connected now, before the code runs out. Only then does the new number take over.',
      lost: 'Lost that number? Ask Yosan’s operator for help.',
      lostAsk: 'Lost that number? Ask Yosan’s operator for help: {contact}',
    },
    changeNumber: 'Change number',
    connect: 'Connect',
    open: 'Open WhatsApp',
    byHand: 'Or send {message} to {number}. The code works once, for {minutes} minutes.',
    scan: 'On a computer? Scan this with your phone camera to open WhatsApp.',
    qrLabel: 'QR code that opens WhatsApp with the code typed in',
    // The code card's three steps, under Open WhatsApp
    steps: {
      open: "Tap Open WhatsApp. No need to save Yosan's number.",
      send: 'Press Send. The message is already typed in.',
      reply: "Reply YA in that chat within {minutes} minutes. This page changes by itself once you're connected.",
    },
    openChat: 'Open chat',
    // "Chat on WhatsApp" for someone new: the sign-in page and the public About
    chat: {
      button: 'Chat on WhatsApp',
      note: 'New to Yosan? Say hi on WhatsApp and sign up in the chat. Already there? Send “web” for a sign-in link.',
      // the sign-in page folds these steps under the button instead of the note; the last one
      // is the word the chat asks for (src/ava/parsing/typed_words.py)
      howToStart: 'New to Yosan? How to start',
      steps: {
        open: 'Tap {button}. The message is already typed in.',
        send: 'Press Send',
        agree: 'Read the summary, then reply AGREE',
      },
      getLink: 'Get a link on WhatsApp',
      greeting: 'Hi Yosan',
    },
    connected: 'Connected',
    disconnect: 'Disconnect',
    disconnectQuestion: 'Disconnect WhatsApp? Yosan stops answering it. Your entries stay.',
  },
}
