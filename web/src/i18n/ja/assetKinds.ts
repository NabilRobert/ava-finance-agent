// Japanese, a person's own asset kinds (D61): the same keys as ../id/assetKinds.ts.
import type assetKindsId from '../id/assetKinds'

const assetKinds: typeof assetKindsId = {
  assetKinds: {
    title: '自分の資産の種類',
    none: 'まだ標準の種類だけです。「株式」「投資信託」など、自分のものを追加できます。',
    namePlaceholder: '例：株式',
    moveTo: '資産の移動先',
    new: '新しい種類',
    loadError: '資産の種類を読み込めませんでした。',
    loadErrorNote: '今は Yosan に接続できません。種類も資産も無事です。少ししてからもう一度お試しください。',
    problems: {
      gone: 'その種類はすでに削除されています。別の端末で削除されたのかもしれません。',
      bad_name: '先に種類の名前を入力してください（例：「株式」）。',
      name_taken: '同じ名前の種類がすでにあります。',
      name_is_fixed: 'その名前は Yosan の標準の種類です。',
      sensitive_number: 'その名前は口座番号やカード番号のようです。「株式」など別の名前にしてください。',
      unknown_colour: 'その色は Yosan の選択肢にありません。',
      unknown_icon: 'そのアイコンは Yosan の選択肢にありません。',
      too_many: '種類は上限まで作成済みです。',
      move_to_not_fitting: 'そこへは移動できません。同じ側の別の種類を選んでください。',
      kind_not_for_side: 'その種類は反対側のものです。こちら側の種類を選んでください。',
      unknown_kind: 'その種類はもうありません。別の種類を選んでください。',
    },
  },
}

export default assetKinds
