// Japanese, the admin's Pengumuman: the same keys as ../id/announcements.ts, checked by its type.
import type announcementsId from '../id/announcements'

const announcements: typeof announcementsId = {
  announcements: {
    write: 'お知らせを書く',
    loadFailed: 'お知らせを読み込めませんでした。',
    loadFailedNote: '何も変わっていません。少ししてからもう一度お試しください。',
    empty: 'お知らせはまだありません。',
    emptyNote: 'お知らせは全員のベルに表示され、大きなものはチャットでも送られます。',
    kinds: { small: '小さな更新', big: '大きな更新', maintenance: 'メンテナンス' },
    kindNotes: {
      small: 'ベルにだけ表示されます。',
      big: 'ベルに表示し、Telegram ではすぐに、WhatsApp では次のメッセージと一緒に送ります。',
      maintenance: '大きな更新と同じで、選んだ時刻に自動で終わります。',
    },
    states: { draft: '下書き', live: '公開中', ended: '終了', taken_down: '取り下げ済み' },
    dates: {
      created: '作成 {date}',
      published: '公開 {date}',
      endsAt: '終了 {date}',
      takenDown: '取り下げ {date}',
    },
    told: {
      telegram: 'Telegram：送信 {sent}、届かず {gone}、待機 {waiting}',
      whatsapp: 'WhatsApp：送信 {sent}、次のメッセージ待ち {waiting}',
    },
    actions: { edit: '編集', preview: 'プレビュー', delete: '削除', takeDown: '取り下げる' },
    confirm: {
      delete: 'この下書きを削除しますか？',
      deleteYes: '削除',
      takeDown: 'このお知らせを取り下げますか？',
      takeDownYes: '取り下げる',
      leavesBell: '全員のベルから消えます。',
      dropsUnsent: 'まだ送られていないチャットのメッセージは取りやめます。',
      sentStays: '送信済みのメッセージは取り消せません。',
    },
    form: {
      headingNew: '新しいお知らせ',
      headingEdit: '下書きを編集',
      kind: '種類',
      endsAt: '終了時刻',
      endsAtNote: 'この端末の時計で。',
      endsAtMissing: 'メンテナンスの終了時刻を選んでください。',
      sections: { id: 'インドネシア語', en: '英語（空欄でも可）', ja: '日本語（空欄でも可）' },
      fallbackNotes: {
        id: '必須です。ほかの言語が空欄のときはこの文面を使います。',
        en: '空欄なら、英語の読者にはインドネシア語の文面が届きます。',
        ja: '空欄なら、日本語の読者には英語の文面が届きます。英語も空欄ならインドネシア語です。',
      },
      title: 'タイトル',
      body: '本文',
      plainText: 'テキストのみ：タイトルは1行、書式なし。',
      count: '{n} / {limit}',
      problems: { empty: '入力してください。', too_long: '{limit}文字までです。' },
      save: '下書きを保存',
    },
    preview: {
      heading: 'プレビュー',
      readAs: '読者の言語で見る',
      bell: 'ベルでの表示',
      chat: 'Telegram と WhatsApp のメッセージ',
      until: '{date}まで',
      where: '届く先',
      whereBell: 'ベル：Web を開く全員。',
      whereTelegram: 'Telegram：{n}人、すぐに。',
      whereWhatsApp: 'WhatsApp：{n}人、次のメッセージと一緒に。',
      bellOnly: 'チャットのメッセージはありません：小さな更新はベルだけです。',
      languages: '読者の言語',
      languageRow: '{language}の読者 {n}人：{shown}の文面が届きます。',
      cantTakeBack:
        '送信済みのチャットのメッセージは取り消せません。あとで取り下げても、ベルから消えて未送信のメッセージが取りやめになるだけです。',
      publish: '公開する',
      back: '戻る',
    },
    languageNames: { id: 'インドネシア語', en: '英語', ja: '日本語' },
    refusals: {
      changed:
        'プレビューを開いた後にこのお知らせが編集されたため、プレビューを読み込み直しました。確認してから公開してください。',
      not_a_draft: 'このお知らせはもう下書きではないため、編集・削除・公開はできません。',
      plans_off: 'プランがまだ始まっていないため、お知らせは公開できません。',
      ends_at_past: '終了時刻が過ぎています。下書きを編集して、これからの時刻を選んでください。',
      ends_at_required: 'メンテナンスには終了時刻が必要です。',
      ends_at_not_allowed: '終了時刻があるのはメンテナンスだけです。',
      not_live: 'このお知らせはもう公開中ではないため、一覧を読み込み直しました。',
    },
    done: {
      saved: '下書きを保存しました。',
      published: '公開しました。',
      deleted: '下書きを削除しました。',
      takenDown: 'ベルから取り下げました。',
    },
  },
}

export default announcements
