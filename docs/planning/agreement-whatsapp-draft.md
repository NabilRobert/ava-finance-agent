# Agreement draft: WhatsApp clauses and blocked accounts for the next version (D89-D91)

**Status: draft, not live, waiting for the lawyer.** Nothing here reaches people until the
next agreement version is written as `src/ava/agreement/texts/v7.*.md`, with a line in
`VERSIONS`. Before that it needs:

- a lawyer's reading of the Indonesian, which is the binding text;
- a native Japanese reader for the Japanese;
- Arthur's OK to publish a new version.

Until then the `whatsapp` profile stays off in production (`COMPOSE_PROFILES`), so nobody
can sign up in the chat. It also waits for a deploy with log rotation.

## How v7 is accepted (D90)

v7 goes in `VERSIONS` with `needs_acceptance=False`. It is announced to everyone, and
Telegram and web users aren't asked to accept it again, since they give Yosan no WhatsApp
data. The WhatsApp clauses below are accepted separately, as an opt-in notice, by
someone starting on WhatsApp:
- a stranger, with "setuju" under the chat's summary, together with the agreement;
- someone connecting an account, with "ya" under the connect question, which shows them.

Each acceptance is recorded with the clauses' version and the time. Nothing WhatsApp-specific
(the id, the phone) is kept before it. The chat's own summary of the agreement
(`src/whatsapp/sign_up_lines.py`) goes to the lawyer with this draft.

## What v6 says that WhatsApp makes wrong

| v6 says | Why it's wrong once WhatsApp is on |
|---|---|
| "on Telegram and on the web" (opening line) | WhatsApp is a third way in (D69) |
| "Yosan does not ask for or keep your phone number" | the number is kept when WhatsApp gives it (D71) |
| "Telegram carries your messages" (the only carrier named) | WhatsApp, run by Meta, carries them too |
| accepting by tapping Accept on Telegram or the web | a stranger accepts by typing "setuju" in the WhatsApp chat (D89) |
| "send /delete to the bot or use Delete my data" | a WhatsApp-only person sends "HAPUS DATA" |
| "Yosan tells you on Telegram" (the admin's fixes) | a WhatsApp-only person is told with their next reply there |

## Proposed text

Each clause replaces or joins the v6 line named above it.

### Opening line

- **id:** Yosan adalah pembantu catatan keuanganmu, di Telegram, WhatsApp dan web.
- **en:** Yosan is a helper for your money records, on Telegram, WhatsApp and the web.
- **ja:** Yosanは、Telegram、WhatsApp、Webで使えるお金の記録の手伝いです。

### Accepting (a new sentence where v6 says how the agreement is accepted)

- **id:** Kamu menyetujui perjanjian ini dengan menekan Setuju di Telegram atau web, atau
  dengan membalas SETUJU di chat WhatsApp Yosan. Ketentuan khusus WhatsApp di bawah berlaku
  hanya jika kamu memakai WhatsApp, dan kamu menyetujuinya saat mulai memakainya: dengan
  SETUJU, atau dengan YA saat menghubungkan akunmu.
- **en:** You accept this agreement by tapping Accept on Telegram or the web, or by replying
  SETUJU in Yosan's WhatsApp chat. The WhatsApp clauses below apply only if you use
  WhatsApp, and you accept them when you start: with SETUJU, or with YA when you connect
  your account.
- **ja:** この規約には、TelegramかWebで「同意する」を押すか、YosanのWhatsAppチャットで
  SETUJUと返信することで同意します。下のWhatsAppに関する条項はWhatsAppを使う場合にだけ
  適用され、使い始めるときに同意します（SETUJU、またはアカウントをつなぐときのYA）。

### What Yosan keeps (replaces "does not ask for or keep your phone number")

- **id:** **Jika kamu memakai WhatsApp:** ID akun WhatsApp-mu dan, jika WhatsApp
  memberikannya, nomor teleponmu, untuk mengenali pesanmu. Nama profil WhatsApp-mu tidak
  disimpan. Operator tidak pernah melihat nomormu. Yosan hanya membalas di WhatsApp dan
  tidak pernah menulis duluan.
- **en:** **If you use WhatsApp:** your WhatsApp account id and, when WhatsApp gives it,
  your phone number, to recognise your messages. Your WhatsApp profile name isn't kept. The
  operator never sees your number. Yosan only replies on WhatsApp and never writes first.
- **ja:** **WhatsAppを使う場合：** メッセージを見分けるために、WhatsAppのアカウントIDと、
  WhatsAppが渡す場合は電話番号を保存します。WhatsAppのプロフィール名は保存しません。
  運営者が番号を見ることはありません。YosanはWhatsAppでは返信だけで、自分から送ることは
  ありません。

### Who carries your messages (joins the Telegram item)

- **id:** **WhatsApp** membawa pesanmu dengan nomor Yosan, sesuai kebijakan privasi
  WhatsApp sendiri. WhatsApp dijalankan oleh Meta, di luar Indonesia. Yosan tersambung ke
  WhatsApp lewat jalur tidak resmi, jadi WhatsApp bisa menghentikannya tanpa pemberitahuan.
- **en:** **WhatsApp** carries your messages with Yosan's number, under WhatsApp's own
  privacy policy. WhatsApp is run by Meta, outside Indonesia. Yosan reaches WhatsApp
  through an unofficial gateway, so WhatsApp may stop it without warning.
- **ja:** **WhatsApp**は、WhatsApp自身のプライバシーポリシーのもとで、Yosanの番号との
  メッセージを運びます。WhatsAppはインドネシア国外のMetaが運営しています。Yosanは
  非公式の経路でWhatsAppにつないでいるため、WhatsAppが予告なく止めることがあります。

### Deleting (joins "send /delete to the bot")

- **id:** … atau kirim HAPUS DATA di WhatsApp.
- **en:** … or send HAPUS DATA on WhatsApp.
- **ja:** …、またはWhatsAppでHAPUS DATAと送ってください。

### Fixes by the operator (replaces "Yosan tells you on Telegram")

- **id:** Yosan memberitahumu di Telegram, atau bersama balasan berikutnya di WhatsApp jika
  kamu hanya memakai WhatsApp.
- **en:** Yosan tells you on Telegram, or with its next reply on WhatsApp if WhatsApp is the
  only chat you use.
- **ja:** YosanはTelegramで、WhatsAppだけを使っている場合はWhatsAppの次の返信でお知らせします。

### Blocked accounts (D91; joins "How long, and how to delete it", for everyone)

**For the lawyer, not published.** This applies to every person, not only WhatsApp's.

- **id:** Jika operator memblokir akunmu karena penyalahgunaan, akunmu langsung ditutup dan
  datamu dihapus 7 hari kemudian, kecuali blokirnya dibuka sebelum itu. Selama itu /undo
  tidak berlaku. Setelah datamu dihapus, Yosan tetap menyimpan sidik jari terkunci (hash)
  dari ID Telegram, ID WhatsApp, dan nomor teleponmu, tanpa nama dan tanpa data lain, agar
  akun yang sama tidak bisa mendaftar lagi. Operator bisa menghapusnya kapan saja.
- **en:** If the operator blocks your account for abuse, it shuts at once and your data is
  deleted 7 days later, unless the block is lifted before then. During those days /undo
  doesn't work. After the deletion, Yosan keeps a keyed fingerprint (a hash) of your
  Telegram id, WhatsApp id and phone number, with no name and nothing else, so the same
  account can't sign up again. The operator can remove it at any time.
- **ja:** 運営者が不正利用を理由にあなたのアカウントをブロックした場合、アカウントはすぐに閉じられ、
  それまでにブロックが解除されない限り、7日後にデータが削除されます。その間 /undo は使えません。
  削除後もYosanは、同じアカウントが再登録できないよう、Telegram ID、WhatsApp ID、電話番号の
  鍵付き指紋（ハッシュ）だけを、名前やほかのデータなしで保管します。運営者はいつでもこれを消せます。

## Notes for the lawyer

- **The route to WhatsApp is unofficial.** Yosan links its own number as a WhatsApp Web
  device through WAHA, a self-hosted gateway, not through Meta's paid Business API (D69,
  D70). WhatsApp's terms may not allow this, and the number can be banned. If it is,
  people who signed up in the chat have no other way in until they learn a new number.
  Yosan can't tell them, since it never writes first and keeps no email for them. Should
  the agreement say so, and in what words?
- **Accepting by a typed word.** A stranger reads a summary in the chat, with a link to the
  full text on the web's Terms page, and accepts by typing "setuju" or "ya". Telegram uses
  an Accept button under the same kind of summary. Is a typed word enough?
- **A new kind of data and a new recipient.** D49 says these need fresh acceptance. D90's
  answer: only people who use WhatsApp give that data, so only they accept the WhatsApp
  clauses, when they start (SETUJU or the connect YA). Everyone else is told of v7 but not
  asked. Is that enough, or must everyone accept v7?
- **Data leaving Indonesia.** Meta runs WhatsApp outside Indonesia. Messages pass through
  WhatsApp's servers end to end encrypted, and Yosan's gateway reads them on the operator's
  server, as the bot reads Telegram messages.
- **Blocked accounts' fingerprints (D91).** After a blocked person is deleted, Yosan keeps
  keyed hashes of their chat identifiers so they can't sign up again. No name and no Yosan
  id are kept, but the hash still singles out one Telegram account or phone, so it is
  likely still personal data under UU PDP. It is kept with no end date until the operator
  removes it. Is "preventing abuse" a lawful basis without consent, and must the text give
  a period? It applies to everyone, not only WhatsApp people. D49 asks for fresh acceptance
  for a new data use: does a clause that only touches people blocked for abuse need it?
  v6 also promises 3 days to change your mind with /undo, which a blocked person doesn't get.
