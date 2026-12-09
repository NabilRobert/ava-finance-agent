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
