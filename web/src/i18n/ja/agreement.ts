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
      v5: "バージョン5の新しい点：運営者にあなたの Telegram の名前と {'@'}ユーザー名が表示されます。今後、もう一度同意をお願いするのは大きな変更のときだけで、データを新しい方法で使う新機能（レシートの読み取りなど）は、オンにするまでオフのままです。",
      v4: 'バージョン4の新しい点：Yosan が記録を読み間違えたとき、運営者が修正することがあります（削除はしません）。修正は Telegram でお知らせします。',
    },
    version: 'バージョン{version}',
    // A short reading of the agreement (board Agreement), written for its version 5 (true of 6): the full
    // text stays one tap away and is what's agreed to. Update both together.
    summary: {
      about: {
        title: 'Yosanとは',
        note: '送られた取引を記録し、それについての質問に答えます。回答はAIモデルが書きます。招待制の無料試用版です。',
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
        note: 'TelegramのIDと名前、タイムゾーン、取引、暗号化したレシート写真。運営者にはTelegramの名前が見えます。データを売ったり広告に使ったりはしません。',
      },
      others: {
        title: 'ほかに扱う人',
        note: '質問と、カテゴリーがまだ分からない取引の名前は、AIモデルの提供者に送られます。写真やファイルは、レシート読み取りをオンにしない限り送られません。',
      },
      howLong: {
        title: '保存期間と削除の方法',
        note: '削除するまで保存します。ボットに/deleteを送るか「データを削除」を選んでください。3日以内なら/undoで取り消せます。',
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
