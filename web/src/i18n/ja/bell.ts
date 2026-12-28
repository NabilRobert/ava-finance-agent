// Japanese, the bell: the same keys as ../id/bell.ts, checked by its type.
import type bellId from '../id/bell'

const bell: typeof bellId = {
  bell: {
    label: 'お知らせ',
    labelUnread: 'お知らせ、未読 {count} 件',
    title: 'お知らせ',
    close: '閉じる',
    empty: 'お知らせはまだありません。プランやお支払いのお知らせがここに表示されます。',
    loadFailed: 'お知らせを読み込めませんでした。しばらくしてからもう一度お試しください。',
    someone: '誰か', // a payer whose account is gone
    until: '{date}まで', // when a maintenance announcement ends
    unread: '未読',
    open: '開く',
    release: {
      title: 'Yosan の新機能',
      note: '{date} の更新：変わったところを見る。',
    },
    kinds: {
      payment_approved: {
        title: 'お支払いが承認されました',
        note: 'Pribadi {length}が承認されました。日付はプランで確認できます。',
      },
      payment_rejected: {
        title: '支払い証明が受け付けられませんでした',
        note: 'プランで理由を確認し、もう一度証明を送ってください。',
      },
      payment_undone: {
        title: 'お支払いが取り消されました',
        note: '管理者がお支払いを取り消しました。詳しくはプランで。',
      },
      payment_returned: {
        title: '返金を送りました',
        note: 'Pribadi {length}の返金を {returned_on} に送りました。口座に反映されるまで時間がかかることがあります。',
      },
      proof_waiting: {
        title: '支払い証明が届いています',
        note: '{who} から {length}分の証明が届きました。お支払いで確認してください。',
      },
      plan_ends_soon: {
        title: 'Pribadi がまもなく終了します',
        note: 'Pribadi は {ends_on} までです。続けるにはプランで延長してください。',
      },
      plan_ends_today: {
        title: 'Pribadi の最終日',
        note: 'Pribadi は {ends_on} までです。記録はすべて残ります。',
      },
      plan_ended: {
        title: 'Gratis になりました',
        note: '{gratis_on} から Gratis です。記録はすべて残ります。',
      },
    },
  },
}

export default bell
