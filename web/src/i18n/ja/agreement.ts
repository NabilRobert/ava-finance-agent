// Japanese, the words around the user agreement: the same keys as ../id/agreement.ts.
import type agreementId from '../id/agreement'

const agreement: typeof agreementId = {
  agreement: {
    kicker: 'はじめる前に',
    head: '利用規約とプライバシー',
    intro: 'これを読んで同意すると、Yosan があなたの記録を保管できるようになります。それまでは何も保管されません。',
    renewed: '利用規約が変わりました。Yosan を使い続けるには、新しいバージョンに同意してください。',
    // What each version changed, shown to someone already in Yosan who owes it.
    changes: {
      v11: 'バージョン11の新しい点：Yosan は有料のサービスになり、最初の1か月は無料です。バージョン11が有効になる前からアカウントがある場合は、支払わずに使い続けられます。あなたが選ぶユーザー名と、プランの料金を支払った場合はお支払いと振込の控えを保管します。メールアドレスがある場合は、お支払いとプランのお知らせにも使います。',
      v5: "バージョン5の新しい点：運営者にあなたの Telegram の名前と {'@'}ユーザー名が表示されます。今後、もう一度同意をお願いするのは大きな変更のときだけで、データを新しい方法で使う新機能（レシートの読み取りなど）は、オンにするまでオフのままです。",
      v4: 'バージョン4の新しい点：Yosan が記録を読み間違えたとき、運営者が修正することがあります（削除はしません）。修正は Telegram でお知らせします。',
    },
    version: 'バージョン{version}',
    // A short reading of the agreement (board Agreement), written for its version 11 (D139).
    // Drafts and learned names (D121, D126) aren't in it. A display aid, not the agreement. The full text
    // stays one tap away and is what's agreed to. Update both together, with SUMMARY_VERSION in AgreementScreen.vue.
    summary: {
      about: {
        title: 'Yosanとは',
        note: 'Telegram、WhatsApp、ウェブで送られた取引を記録し、それについての質問に答えます。回答はAIモデルが書きます。誰でも使える有料のサービスです。最初の1か月は無料で、その後は銀行振込で支払い、自動では更新されません。上限と料金はプランのページにあります。お支払いのないアカウントは、さらに3日たつと凍結され、その30日後に削除されます。バージョン11が有効になる前からあるアカウントは、支払う必要がありません。',
      },
      notAdvice: {
        title: 'Yosanでないもの',
        note: '金融・税務・法律の助言ではありません。Yosanは間違えることがあるので、数字を確かめてください。',
      },
      dontSend: {
        title: '送ってはいけないもの',
        note: 'パスワード、PIN、ワンタイムコード、カードや口座の完全な番号、身分証番号（NIK・KTP）、健康に関すること。',
      },
      kept: {
        title: 'Yosanが保存するもの',
        note: 'TelegramのIDと名前、またはWhatsAppのIDと電話番号（プランの連絡先として知らせた場合を除き、運営者に番号は見えません）、あなたが選ぶユーザー名、タイムゾーン、取引、暗号化したレシート写真、90日間のYosanとのチャット、メッセージごとにYosanが何をしたかの記録（書いた内容は含みません）。メールは登録に使うか追加した場合に保存し、サインインコード、歓迎メール1通、お支払いとプランのお知らせに使います。ウェブで登録して7日以内にチャットをつながないアカウントは削除されます。プランの料金を支払った場合は、お支払いと振込の控えを保存します。控えは運営者も見ることができ、可否が決まってから1年後に削除されます。問題があるときに運営者が連絡できるよう、連絡先の電話番号も保存します。送った報告は、対応から90日後まで保存します。パスワードはハッシュだけを保存します。データを売ったり広告に使ったりはしません。',
      },
      others: {
        title: 'ほかに扱う人',
        note: '質問と、カテゴリーがまだ分からない取引の名前は、AIモデルの提供者に送られます。メッセージはTelegramとWhatsApp（Meta運営。非公式の経路のため、WhatsAppが止めることがあります）が運びます。メールのコード、歓迎メール、お支払いとプランのお知らせはResendが送ります。Cloudflare Turnstileは、IPアドレスを使って、メールのコードを求めているのが人であることを確認します。写真やファイルは、レシート読み取りをオンにしない限り送られません。',
      },
      howLong: {
        title: '保存期間と削除の方法',
        note: '削除するまで保存します。/delete、「データを削除」、またはWhatsAppでHAPUS DATA。3日以内なら/undoで取り消せます。ブロックされたアカウントは7日後に削除され、再登録を防ぐためTelegram・WhatsApp・電話番号・メールの指紋だけが残ります。承認されたお支払いの記録は、ユーザー名と名前とともに、アカウントを削除したあとも含めて10年間保存します。無料の1か月を一度しか使えないようにするため、ID、電話番号、メールアドレスの鍵付き指紋も残ります。',
      },
    },
    readFull: '全文を読む',
    readSummary: '要約に戻る',
    accept: '同意する',
    decline: '同意しない',
    accepting: '保存中…',
    loading: '利用規約を開いています…',
    unavailable: '利用規約をまだ表示できません。しばらくしてからもう一度お試しください。',
    changed: '利用規約がたった今更新されました。下の新しいバージョンを読んでください。',
    declinedNewcomer: 'わかりました。何も保管していません。この規約に同意しないと Yosan は使えません。',
    declinedUser:
      'この規約に同意しないと Yosan は使えませんが、あなたのデータはそのまま残ります。いつでも読み直すか、データを削除できます。',
    backToSignIn: 'サインインに戻る',
    readAgain: 'もう一度読む',
    signOut: 'サインアウト',
    termsLink: '利用規約とプライバシー',
    openAva: 'Yosan を開く',
  },
}

export default agreement
