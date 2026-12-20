# Agreement draft: WhatsApp clauses for the next version (D87, with D75)

**Status: draft, not live.** Nothing here reaches people until the next agreement version
is written as `src/ava/agreement/texts/v7.*.md` with a line in `VERSIONS`. That version
also carries D75's Email clause, which is sign-in's to write. Before it opens it needs:

- a lawyer's reading of the Indonesian, which is the binding text;
- a native Japanese reader for the Japanese.

Until then WhatsApp stays switched off in production (`COMPOSE_PROFILES` without
`whatsapp`), and email sign-up stays off (`EMAIL_SIGNIN_ON`), so neither is reachable.

## What v6 says that WhatsApp makes wrong

| v6 says | Why it's wrong once WhatsApp is on |
|---|---|
| "on Telegram and on the web" (opening line) | WhatsApp is a third way in (D69) |
| "Yosan does not ask for or keep your phone number" | the number is kept when WhatsApp gives it (D71) |
| "Telegram carries your messages" (the only carrier named) | WhatsApp, run by Meta, carries them too |
| (no rule for an email account with no chat) | the 7-day deletion now counts WhatsApp as a chat (D78, D87) |

## Proposed text

Each clause replaces or joins the v6 line named above it.

### Opening line (replaces "on Telegram and on the web")

- **id:** Yosan adalah pembantu catatan keuanganmu, di Telegram, WhatsApp dan web.
- **en:** Yosan is a helper for your money records, on Telegram, WhatsApp and the web.
- **ja:** Yosanは、Telegram、WhatsApp、Webで使えるお金の記録の手伝いです。

### What Yosan keeps (a new item; replaces "does not ask for or keep your phone number")

- **id:** **Jika kamu menghubungkan WhatsApp:** ID akun WhatsApp-mu dan, jika WhatsApp
  memberikannya, nomor teleponmu, untuk mengenali pesanmu. Operator tidak pernah melihat
  nomormu. Yosan hanya membalas di WhatsApp dan tidak pernah menulis duluan. Memutuskan
  WhatsApp menghapus keduanya.
- **en:** **If you connect WhatsApp:** your WhatsApp account id and, when WhatsApp gives it,
  your phone number, to recognise your messages. The operator never sees your number. Yosan
  only replies on WhatsApp and never writes first. Disconnecting WhatsApp deletes both.
- **ja:** **WhatsAppをつなぐ場合：** メッセージを見分けるために、WhatsAppのアカウントIDと、
  WhatsAppが渡す場合は電話番号を保存します。運営者が番号を見ることはありません。
  YosanはWhatsAppでは返信だけで、自分から送ることはありません。WhatsAppの接続を解除すると、
  どちらも削除されます。

### Who carries your messages (joins the Telegram item)

- **id:** **WhatsApp** membawa pesanmu dengan nomor Yosan, sesuai kebijakan privasi
  WhatsApp sendiri. WhatsApp dijalankan oleh Meta, di luar Indonesia.
- **en:** **WhatsApp** carries your messages with Yosan's number, under WhatsApp's own
  privacy policy. WhatsApp is run by Meta, outside Indonesia.
- **ja:** **WhatsApp**は、WhatsApp自身のプライバシーポリシーのもとで、Yosanの番号との
  メッセージを運びます。WhatsAppはインドネシア国外のMetaが運営しています。

### An email account with no chat (joins D75's Email clause)

- **id:** Akun yang dibuka dengan email dan tidak pernah menghubungkan chat (Telegram atau
  WhatsApp) dihapus 7 hari setelah dibuka atau terakhir menyetujui perjanjian ini.
- **en:** An account opened with an email that never connects a chat (Telegram or WhatsApp)
  is deleted 7 days after it was opened or last accepted this agreement.
- **ja:** メールで作られ、チャット（TelegramまたはWhatsApp）を一度もつながなかったアカウントは、
  作成またはこの同意の最後の承認から7日後に削除されます。

## Notes for the lawyer

- **The route to WhatsApp is unofficial.** Yosan links its own number as a WhatsApp Web
  device through WAHA, a self-hosted gateway, not through Meta's paid Business API (D69,
  D70). WhatsApp's terms may not allow this, and the number can be banned; D70 keeps a
  spare and a ban plan. Should the agreement say so, and in what words?
- **A new recipient and a new kind of data.** D49 says these need fresh acceptance. D75
  chose no re-accept for email, with Telegram-first people opting in when they connect
  one (D51). The same pattern would fit here: WhatsApp is opt-in, and a person accepts
  the WhatsApp clause when they connect it. Whether that is enough is the lawyer's call.
- **Data leaving Indonesia.** Meta runs WhatsApp outside Indonesia. The message passes
  through WhatsApp's servers end to end encrypted, but Yosan's gateway reads it on the
  operator's server, as the bot reads Telegram messages.
