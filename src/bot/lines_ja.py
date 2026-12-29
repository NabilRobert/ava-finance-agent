"""The bot's lines in Japanese, for a Telegram set to Japanese (D41). Polite form."""

from bot.lines import Lines

JA = Lines(
    greeting="こんにちは、Yosan です。",
    welcome=(
        "使ったお金を友だちに話すように書く（「kopi 35rb」）か、"
        "レシートの写真に説明を付けて送るか、お金のことを質問してください。\n"
        "/web を送ると、ブラウザで Yosan を使えます。\n\n"
        "PIN、パスワード、カード番号は送らないでください。"
    ),
    still_waiting="まだ確認が済んでいません。確認してもらうよう運営者に連絡してください。",
    frozen=(
        "ご希望により、アカウントを一時停止しています。停止中、Yosan はあなたのために記録したり"
        "答えたりしません。データは保管されており、見る・ダウンロードする・削除することはできます。"
    ),
    unfrozen="アカウントの一時停止を終了しました。Yosan はまた記録したり答えたりします。",
    commands=(
        ("start", "はじめる、またはあいさつをもう一度見る"),
        ("help", "できることと、このコマンド一覧"),
        ("new", "質問の話題を新しくする"),
        ("web", "ウェブアプリのサインインリンク"),
        ("delete", "あなたについて保管しているものをすべて削除"),
        ("undo", "3日以内なら削除を取り消す"),
        ("summary", "日次まとめのオン・オフ"),
    ),
    help_intro=(
        "使ったお金を友だちに話すように書く（「kopi 35rb」）か、レシートの写真に説明を付けて"
        "送るか、お金のことを質問してください。"
    ),
    slow_down="一度にたくさん届きました。数分おいてからもう一度お試しください。",
    other_language=(
        "日本語、英語、インドネシア語の質問にだけお答えできます。"
        "いずれかの言語でもう一度聞いてください。"
    ),
    signin_link=(
        "Yosan ウェブ版のログインリンクです。リンクを開いて、このコードを貼り付けてください。"
        "どちらも1回だけ、5分間有効です。このメッセージは転送できません。別の端末では、"
        "そこから /web を送ってください。\n{link}\n\nコード：{code}"
    ),
    copy_code="コードをコピー",
    join_requested="事業への参加を申し込みました。オーナーが承認すると使えます。",
    connect_whatsapp_button="WhatsApp をつなぐ",
    whatsapp_code=(
        "WhatsApp を使っているスマホでこのリンクを開き、メッセージを送ってください：\n{link}\n\n"
        "または Yosan の番号に HUBUNGKAN {code} と送ってください。"
        "コードは{minutes}分間、1回だけ使えます。"
    ),
    whatsapp_off="WhatsApp はまだ使えません。",
    whatsapp_too="Yosan は WhatsApp にもいます。番号を保存しなくても開けます：{link}",
    whatsapp_connect_first_help=(
        "このアカウントで使うには、先につないでください："
        "/web を送って「WhatsApp をつなぐ」をタップします。"
    ),
    whatsapp_connect_first_web="このアカウントで使うには、先に下のボタンでつないでください。",
    already_member="その事業にはすでに参加を申し込んでいるか、参加しています。",
    invites_off="その事業はまだ新しいメンバーを受け付けていません。ご自身の記録や質問はいつもどおり使えます。",
    invite_invalid="その招待リンクはもう使えません。事業のオーナーに新しいリンクをもらってください。",
    sensitive="カード番号か口座番号のようなので、何も保存しませんでした。番号を外してもう一度お試しください。",
    foreign_currency=(
        "読めるのはルピアと、個人の記録の円だけです（事業の記録では円は使えません）。"
        "そのため保存しませんでした。"
    ),
    unclear_currency=(
        "ルピアか円か分からなかったので、保存しませんでした。金額の横に Rp か ¥ を書いてください。"
    ),
    unreadable=(
        "金額を確かに読み取れなかったので、保存しませんでした。"
        "「kopi 35rb」のように書いてみてください。"
    ),
    photo_needs_caption=(
        "どの記録の写真かわかるように、「struk indomaret 85rb」のような説明を付けてください。"
    ),
    choose_category="どのカテゴリーにしますか？次からは Yosan が覚えておきます。",
    ask_amount="正しい金額はいくらですか？例：「35rb」、円の記録なら「1200」",
    amount_not_read=(
        "1つの金額として読み取れませんでした。もう一度どうぞ。例：「35rb」、円なら「1200」"
    ),
    ask_name="この記録の名前は何にしますか？",
    bare_amount_question=(
        "{amount}は何に使いましたか？名前を返信してください（例：{name}）。"
        "次からは一度に書けます：{example}"
    ),
    example_name="コーヒー",
    name_wait_cancelled="わかりました。その金額は記録しません。",
    name_not_read="名前を{max_chars}文字以内のテキストで送ってください。",
    draft_gone="その下書きはもうありません。もう一度書きますか？",
    already_saved="その記録はすでに保存されています。",
    already_discarded="その下書きはすでに取り消されたので、何も保存されていません。",
    questions_tomorrow="今日お答えできる質問はここまでです。また明日お聞きください。記録はこれまでどおり保存できます。",
    question_limit=(
        "いまお答えできる質問はここまでです。{day}からまたお答えします。"
        "記録はこれまでどおり保存でき、「今月」のような合計はお答えします。"
        "「プラン」と送ると、いまのプランとほかのプランを確認できます。"
    ),
    photo_limit=(
        "記録は保存しましたが、今月のレシート写真の上限に達したため、写真は保存していません。"
        "{day}からまた保存できます。"
    ),
    answer_failed="申し訳ありません。いまは答えられませんでした。後でもう一度お試しください。",
    provider_resting="Yosan は質問への回答を少しお休みしています。後でもう一度お試しください。",
    answer_cut="…1つのメッセージに収まらないため、残りは省きました。期間を短くして聞くと全部見られます。",
    answer_rated="ありがとうございます。フィードバックを保存しました。",
    rating_failed="フィードバックを保存できませんでした。もう一度お試しください。",
    rating_gone="この回答はもう評価できません。",
    delete_question="Yosan があなたについて保管しているものをすべて削除しますか？",
    delete_note="3日以内なら取り消せます。",
    delete_keeps_payments=(
        "プランのお支払いの記録は、帳簿のため10年間保管します。振込の証明の写真は削除します。"
    ),
    delete_not_done="何も削除しませんでした。",
    undone="取り消しました。データはそのまま残ります。",
    nothing_to_undo="取り消す削除はありません。",
    new_topic="新しい話題です。ここからは、前の質問を使わずに答えます。",
    deletion_pending=(
        "Yosan はあなたのデータを使うのをやめました。{day}以降に削除されます。\n"
        "残すには /undo を送ってください。"
    ),
    spent="支出",
    income="収入",
    save_question="保存しますか？",
    which_amount="{name}：どの金額ですか？",
    saved_heading="保存しました",
    saved_with_photo_heading="写真付きで保存しました",
    photo_not_kept=(
        "記録は保存しましたが、写真は保存できませんでした。ウェブ（/web）でこの記録に追加できます。"
    ),
    already_saved_heading="保存済み",
    not_saved_heading="保存しませんでした",
    date_pattern="{month}月{day}日({weekday})",
    short_date_pattern="{month}/{day}",  # all narrow characters, so the columns stay exact
    short_date_with_year_pattern="{year}/{month}/{day}",
    entry_header="項目",
    date_header="日付",
    amount_header="金額",
    weekdays=("月", "火", "水", "木", "金", "土", "日"),
    months=("1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"),
    implied_rupiah="書き方からルピアとして読みました。円なら ¥ を付けてください。",
    setup_language_question=(
        "Yosan を使えるようになりました！まず4つだけ質問します。何語で話しましょうか？"
    ),
    home_currency_question=(
        "普段使う通貨はどちらですか？「kopi 500」のような記号なしの金額はこの通貨で読みます。"
        "あとでアカウントページから変更できます。"
    ),
    rupiah_button="ルピア (Rp)",
    yen_button="円 (¥)",
    setup_time_question="毎日のまとめは何時に送りますか？ほかの時刻はアカウントページで選べます。",
    setup_off_button="まとめなし",
    setup_zone_question="どのタイムゾーンにいますか？",
    setup_later_button="あとで",
    setup_done=(
        "設定できました。アカウントページでいつでも変更できます。さっそく「kopi "
        "25rb」のように使ったお金を書いてください。"
    ),
    setup_skipped=(
        "わかりました。Yosan は初期設定のままです。アカウントページでいつでも変更できます。"
    ),
    save_button="✅ 保存",
    amount_button="金額を変更",
    category_button="カテゴリーを変更",
    name_button="名前を変更",
    discard_button="保存しない",
    delete_button="データを削除",
    keep_button="残す",
    summary_yesterday="昨日",
    summary_today="今日これまで",
    summary_entries="件数",
    summary_top="支出の多い項目",
    summary_nothing="記録はありません。友だちに話すように書いてください（例：「kopi 35rb」）。",
    summary_footer="/summary off で停止します。時刻はアカウントページで変更できます。",
    summary_off="日次まとめをオフにしました。/summary on で再開します。",
    summary_on="日次まとめをオンにしました。毎日{time}に届きます。時刻はアカウントページで変更できます。",
    summary_usage=(
        "/summary on または /summary off："
        "アカウントページで選んだ時刻に、毎日1日のまとめを送ります。"
    ),
    fix_heading="🛠 管理者があなたの記録「{name}」を修正しました：",
    fix_fields=(
        ("transaction_name", "名前"),
        ("amount_minor", "金額"),
        ("category", "カテゴリ"),
        ("occurred_on", "日付"),
        ("occurred_time", "時刻"),
    ),
)
