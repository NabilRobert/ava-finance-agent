// English, WhatsApp on Account (D71, W3): connecting it with a one-use code, and
// disconnecting it. Telegram's /web button says the same in src/bot/lines_en.py.
export default {
  whatsapp: {
    title: 'WhatsApp',
    note: 'Record and ask from WhatsApp too. Yosan only replies there, never writes first.',
    connectedNote: 'Yosan answers your WhatsApp messages as it does on Telegram.',
    connect: 'Connect',
    open: 'Open WhatsApp',
    byHand: 'Or send {message} to {number}. The code works once, for {minutes} minutes.',
    scan: 'On a computer? Scan this with your phone camera to open WhatsApp.',
    qrLabel: 'QR code that opens WhatsApp with the code typed in',
    waiting: 'Then reply YA in WhatsApp. This page notices by itself.',
    connected: 'Connected',
    disconnect: 'Disconnect',
    disconnectQuestion: 'Disconnect WhatsApp? Yosan stops answering it. Your entries stay.',
  },
}
