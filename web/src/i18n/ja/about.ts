// Japanese, the About pages: the one inside the app (AboutPage) and the public one the
// sign-in email links to (PublicAboutPage). The same keys as ../id/about.ts, checked by its type.
import type aboutId from '../id/about'

const about: typeof aboutId = {
  about: {
    lead: 'Yosan は、チャットで書けるお金のノートです。友だちに話すように {example} と書けば、Yosan が記録します。いつでも質問すれば、あなた自身の記録から答えます。',
    leadShort: 'チャットで書けるお金のノート。{example} と書けば、Yosan が記録します。',
    versionShort: 'バージョン 1.0・2026年12月',
    how: 'しくみ',
    steps: {
      write: '書くか、レシートを送る',
      writeNote: 'Telegram でも WhatsApp でもウェブでも、ふだんの言葉で。',
      draft: 'Yosan が下書きを作る',
      draftNote: '名前、金額、カテゴリー、日付をそろえて、確認できる状態にします。',
      save: 'あなたが保存する',
      saveNote: '「保存」を押すまで、何も記録されません。',
    },
    promises: 'Yosan の約束',
    promise: {
      photos: '写真は AI に送りません',
      photosNote: 'レシートと PDF は添付ファイルとして保管されます。モデルが読むことはありません。',
      sources: '記録にもとづく回答と、その出どころ',
      sourcesNote: 'どの回答にも、使った記録が表示されます。',
      yours: 'あなたのデータは、あなたのもの',
      yoursNote: 'いつでも削除できます。すぐに使われなくなり、3日以内に消えます。',
    },
    madeBy: '作った人',
    maker: 'Fullstack AI Engineer', // a job title, the same in every language
    // The public About (PublicAboutPage), which the sign-in email links to.
    public: {
      question: 'Yosan とは？', // the page's kicker and the sign-in footer's link; the sign-in email's link uses the same words
      head: 'お金の記録のためのアシスタント',
      intro:
        'Yosan は Telegram、WhatsApp、ウェブで使えます。使ったお金や入ったお金を、友だちに話すように書くか、レシートを送ってください。いつでも質問すれば、あなた自身の記録から答えます。',
      signIn: 'サインイン',
    },
  },
}

export default about
