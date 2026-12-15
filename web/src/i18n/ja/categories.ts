// Japanese, a person's own categories (D60): the same keys as ../id/categories.ts.
import type categoriesId from '../id/categories'

const categories: typeof categoriesId = {
  categories: {
    title: '自分のカテゴリー',
    count: '{n} / {max}',
    none: 'まだ標準のカテゴリーだけです。「コーヒー」「子どものおやつ」など、自分のものを追加できます。',
    name: '名前',
    namePlaceholder: '例：コーヒー',
    colour: '色',
    icon: 'アイコン',
    colours: { gold: 'ゴールド', teal: 'ティール', red: 'レッド', blue: 'ブルー', pink: 'ピンク', mint: 'ミント' },
    add: '{name}を追加',
    saveChange: '保存',
    edit: '{name}を変更',
    delete: '{name}を削除',
    moveTo: '記録の移動先',
    confirmDelete: '削除',
    quickSave: '追加',
    new: '新しいカテゴリー',
    problems: {
      gone: 'そのカテゴリーはすでに削除されています。別の端末で削除されたのかもしれません。',
      name_taken: '同じ名前のカテゴリーがすでにあります。',
      name_is_fixed: 'その名前は Yosan の標準カテゴリーです。',
      too_many: 'カテゴリーは上限まで作成済みです。',
      bad_name: '40文字までの名前をつけてください。',
      sensitive_number: 'その名前は口座番号やカード番号のようです。「コーヒー」など別の名前にしてください。',
      unknown_colour: 'その色は Yosan の選択肢にありません。',
      unknown_icon: 'そのアイコンは Yosan の選択肢にありません。',
      move_to_not_fitting: 'そこへは移動できません。同じ向きの別のカテゴリーを選んでください。',
    },
  },
}

export default categories
