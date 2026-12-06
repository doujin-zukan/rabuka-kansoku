# ラブカ買取＆販売価格観測所 構築STATUS

サイト名：「ラブカ買取＆販売価格観測所」（2026-12-05確定）
置き場所：rabuka.kurousagi-investor.com（サブドメイン作成済み・SSL有効、静的生成、デプロイ未実施）

## マイルストーン到達点（2026-12-05夜）

- [x] 1. 収集器＋SQLite DB＋初回スナップショット＋名寄せ品質検証
  - ただしカードラボは下記ブロッカーにより初回取得未完。PRICE BASEは取得完了
- [x] 2. 静的生成 → site-build/dist/（399ページ＋404、リンク切れ0）
- [x] 3. 日次パイプライン案（下記。デプロイ自体は未実施）

## ⚠️ ブロッカー：カードラボへの直接アクセスが403

- このVMからのcurlはカードラボ（www.c-labo-online.jp）の全パス（robots.txt含む）で403 Forbidden（openresty）。通常ブラウザ相当のヘッダでも回避不可。IPベースのブロックとみられる。
- 調査（research-shops.md）はbrowser.openの本文取得で確認したもので、「実スクレイパーでの取得可否は未検証」と明記されていた。その未検証部分がNGだった。
- browser.open経由では取得可能（3,091件・52ページ表示を確認）。駿河屋もこのVMからは接続不可。
- 収集器は取得経路を差し替え可能に実装済み：
  - `collect.py clabo` … 直接取得（現状403で失敗記録）
  - `collect.py clabo --clabo-from-dir DIR` … 別経路で取得したHTML/テキスト群を取り込み（解析器は実テキスト形式サンプルで検証済み。特価品・BOX除外、型番正規化、弾名抽出が動作）
- 残る判断：日次収集をどの経路で回すか（下記パイプライン案）

### 再試行記録（2026-12-05 21:06 JST、後任）

- 親が前任の失敗直後に同VMから curl で一覧ページ（`-A "Mozilla/5.0"`、num=5）と robots.txt（素のcurl）の両方で200を確認したため、恒常IPブロックではない可能性を検証する再試行を実施
- 結果：2方式とも1ページ目で403 Forbidden、取得0件で停止（叩き続けていない）
  1. Python urllib、Chrome相当UA＋Accept/Accept-Languageヘッダ、num=120&page=1 → 403
  2. curl、同じUA＋Accept系ヘッダ、num=120&page=1 → 403
- 親の200との差分候補：UA文字列（素の "Mozilla/5.0" か Chrome完全UAか）、Accept系ヘッダの有無、num値、試行時刻（レート制限の時間窓）。切り分けの追加プローブは指示により未実施
- 収集器は改修済み：ページ間隔4秒、生HTMLを data/raw/clabo/<日付>/ に保存、403時は途中停止して取得済み分だけ保存し runs テーブルに BLOCKED 記録。curlバックエンド（fetch_curl）も実装済みだが上記のとおり現状は403
- 次の切り分け候補（親判断）：時間を置いて親の200条件そのまま（素UA・num=5）で単発確認／GitHub Actions IPでの到達検証（案A）／ブラウザ経由取得＋--clabo-from-dir 取り込み（案B）

## 初回スナップショット（2026-12-05、PRICE BASE買取目安）

- 取得402件 → 型番名寄せ後401種、価格記録377件（価格表示なし24件）
- レアリティ分布：SECE 53 / SEC 50 / P+ 47 / AR 46 / PE+ 35 / LLE 35 / SECL 34 / L 29 / RE 16 / CL 16 / PP 14 / RM 13 / P 7 / PE 3 / DUO 2 / SRL 1
  - RE/CL/RMは調査に無かったレアリティ。型番末尾を正として取り込み済み
- 価格帯：300円〜425,000円（最高：優木せつ菜【SECE】PL!N-BP5-E07-SECE 425,000円）
- 弾の同定は型番の商品コード（bp1〜bp8等）から行う。PRICE BASEのセクション名は旧弾が「Anniversary 2026」に混入するなど弾と一致しないため、表示用弾名は商品コード→固定マップで引く
- 公開ページ対象：上位レアリティ集合（SECS/SEC+/SECE/SECL/LLE/SEC/PE+/P+/AR/PP/DUO/SRL/RE/CL/RM）∪ 現在価格5,000円以上 ＝ 362種。L/P/PE低価格39種はデータのみ保持し個別ページなし

## 生成物（site-build/dist/、2.2MB）

- トップ / 高額ランキング / 弾別20 / レアリティ別13 / カード個別362 / 検索 / about ＝ 399ページ＋404、sitemap.xml（399 URL）、robots.txt、style.css
- デザイン：白基調、カード型一覧、弾・レアリティのチップラベル、暖色アクセント（#f59e0b）、スマホ対応、画像なし
- カード個別：販売価格・買取目安・買い時判定カード、価格推移SVGグラフ＋変化点テーブル（日数加重平均・最安・最高）、出典リンク
- 買い時判定：観測14日未満は「観測中」。以降は史上最安との距離で5段階（最安圏5%以内／まずまず6〜15%／様子見16〜30%／高値圏31%〜＋観測中）。ベースは販売価格優先、無ければ買取目安と明記
- 検索：公開対象362種のJSON埋め込み、名前・型番・レアリティ・弾で絞り込み
- 検証：内部リンク切れ0、代表ページのタイトル・価格・判定表示を確認

## 実装ファイル

- scripts/collect.py … 収集器（Python標準ライブラリのみ）。pricebase直接取得／clabo直接取得／claboファイル取り込み。価格は変化した日だけ記録（price, stock組の変化で記録）、cards.last_seenは毎回更新
- scripts/generate_site.mjs … 生成器（Node標準＋node:sqlite、依存なし）
- data/kansoku.db … SQLite（cards / prices / runs）

## 日次パイプライン案（提案、未実施）

前提の制約：
- このVMからはカードラボ・駿河屋に到達できない（403／接続不可）。PRICE BASEは到達できる
- デプロイ先はXserverのサブドメイン rabuka.kurousagi-investor.com（未作成）。静的ファイル配置はFTPかファイルマネージャー

案A（推奨）：GitHub Actions一括
1. まず検証ジョブを1回回し、GitHub ActionsのIPからカードラボに到達できるか確認する（通れば主データが日次で取れる）
2. 通れば：Actionsで毎日 collect.py all → generate_site.mjs → FTPでXserverへデプロイ。DBはリポジトリにコミットして持ち回る（リョナ観測所と同方式）
3. FTPパスワードは社長がGitHub Secretsに直接登録する（平文を僕が受け取らない）。サブドメイン作成とFTPアカウント用意は社長のスマホブラウザ経由で僕が実施可能
4. カードラボがActionsでも403なら案Bへ

案B：VM cron＋ブラウザ取り込み
1. PRICE BASEはこのVMのcronで日次収集＋生成（確実に回る）
2. カードラボは親のブラウザタスクで週1回程度テキスト取得し、--clabo-from-dir で取り込む（運用コスト高、販売価格の鮮度は週次）
3. デプロイは生成物を親経由でXserverへ（FTP情報の扱いは案Aと同じ論点）

共通：
- 収集は1日1回、ページ間隔2秒、通常User-Agent、サイト内に出典明記（実装済み）
- 買い時判定は観測14日後（2026-12-19頃）から自動で表示開始
- AdSense：本家ドメイン傘下のため審査なしで掲載可。広告コード設置はデプロイ時にレイアウトへ追加する

## デプロイ用パッケージ（2026-12-05後任）

- 生成を再実行し検証済み：399ページ＋404、内部リンク3,272本・切れ0、トップ／ランキング／弾別／カード個別の表示正常（販売価格は「— 取得調整中」、買取目安は表示）
- site-build/dist.zip 作成済み（821,865バイト、805ファイル、dist/ プレフィックス付き。展開先ドキュメントルート直下に中身を置く）

## 残課題

1. カードラボ取得経路の確定（上記再試行でも403。案A検証か親条件での単発確認が先決）。決まるまで販売価格は全ページ「—」表示
2. デプロイ方式の確定（サブドメインは作成済み。FTP情報の登録は社長作業）
3. フルコンプ買取表のAJAX特定（買取側の本命候補、実ブラウザ調査が必要）
4. PRICE BASE価格が実際に日次で動くかは運用開始後に履歴で検証
5. 新弾（2026-12-19 PBサンシャイン!! DUO）発売時の収録確認

## フェーズ2：みんなのポケカ相場（pokeca-chart.com）のラブカ版（2026-12-05 社長指定）
参考サイトの機能をラブカ版として取り込む：
- 指数：ラブカ価格指数（上位カード群の指数推移）
- 比較：カード同士の価格推移を重ねて比較（クライアントJS）
- マイリスト：ウォッチリスト（localStorage）
- 高騰・下落トレンド：値上がり／値下がりランキング（履歴が貯まってから有効）
- BOX相場：未開封BOX価格の観測（カードラボのBOX商品を別枠で収集）
- デザイン：ダッシュボード感のある清潔な見た目に寄せる
鑑定（PSA）はラブカに文化が無いため対象外。

## TTP再編：みんなのポケカ相場型への作り直し（2026-12-05夜、実施済み）

社長指示「TTP（徹底的にパクれ）」により、構造・機能・レイアウトを参考サイト型に全面再編。
ロゴ・画像・文章の転載はなし（自前の文言とデータで実装）。

### ページ構成（915ページ＋404＋旧/search/リダイレクト、sitemap 915 URL、内部リンク20,377本・切れ0）
- `/` トップ：ヒーロー＋統計タイル（収録844種／本日の価格記録3,174件／ラブカ指数／BOX15種／観測日数）＋高騰・下落トレンド（前日比）＋高額ランキング＋新着収録＋BOX相場＋弾/レアリティ導線
- `/all-card/` カード一覧：検索・弾/レアリティ絞り込み・価格/変動率/名前ソート（クライアントJS、60件ずつ追加表示）
- `/chart-index/` ラブカ指数＋構成銘柄表、`/chart-index/about/` 指数の定義・計算方法
- `/box/` 未開封BOX・デッキ一覧、`/box/chart-index/` BOX指数、`/box/<code>/` 個別15ページ
- `/compare/` 比較：最大4種、指数化/実価格切替、URLパラメータ共有（?c=型番,型番）
- `/mylist/` マイリスト：localStorage（キー rabuka-mylist）、カード/BOX両対応、詳細ページから追加/解除
- `/card/<slug>/` 個別844ページ：販売/買取チャート重ね描画、統計（最安/最高/加重平均/7日/30日変動）、買い時判定、マイリスト/比較ボタン
- `/ranking/` 高額ランキング、`/pack/` 弾別28、`/rarity/` レアリティ別16（既存URL維持）
- `/about/` `/privacy/` `/contact/` 新規。旧 `/search/` は `/all-card/` へリダイレクト
- ナビ：ホーム/カード一覧/指数/比較/マイリスト＋通常/BOXモード切替、スマホはボトムナビ
- デザイン：白基調ダッシュボード、変動バッジ（高騰=赤▲／下落=青▼）、スパークライン、画像なし
- クライアントデータは assets/cards-data.js（844種＋BOX15種の履歴込み）、共通処理 assets/app.js

### 指数の定義
- ラブカ指数：基準日2026-12-05の販売価格上位100種を固定バスケット、各銘柄の価格比（当日/基準日）の単純平均×100。基準日=100
- BOX指数：未開封BOX・デッキ全15種で同様
- 定義は /chart-index/about/ に明記。銘柄入れ替えは節目で告知して見直す想定

### BOXデータ
- 保存済み生HTML（data/raw/clabo/2026-12-05/）から15件抽出・取り込み済み（BOX 10種：ブースターパック各弾＋プレミアムブースター、デッキ5種：スタートデッキ3＋Anniversaryデッキ2）
- 収集器に parse_clabo_boxes_html を追加し、日次収集（直接/ファイル取り込み両方）で boxes テーブル＋prices(source=clabo-box) に記録。キーは店舗商品ID（box-<id>）。在庫は在庫数/在庫なし/受付中(null)
- 書籍・サプライは除外

### 収集器の是正
- fetch_curl を実証済み条件（素UA "Mozilla/5.0"・追加ヘッダなし）に変更、ページ間隔4秒→7秒
- runs の同日再実行で stored が減らないよう MAX 保持に変更（再取り込みで「本日の価格記録」が392件に化けた件の是正。記録自体も2782へ復旧済み）

### 検証
- 内部リンク切れ0、インラインJS・assets JSの構文チェックOK
- 2日目シミュレーション（前日価格を擬似投入したコピー環境）で高騰ランキング・前日比バッジ・指数変動（98.00 ▼-2.0%）の有効化を確認。初日は「観測開始」表示で崩れない
- site-build/rabuka-site.zip 更新済み（2,373,913バイト、1,841ファイル、プレフィックスなし）。dist/ 8.7MB

### 残課題
1. デプロイ（親が実施）。日次パイプライン確定（案A/Bは上記参照。直接取得は素UA・7秒間隔で通る実証あり）
2. 高騰/下落・変動バッジは履歴2日目（2026-12-06の収集）から実データで有効化。買い時判定は2026-12-19頃から
3. カード一覧は公開対象844種のみ（低レア含む全2,782種の個別ページは作らない方針を維持）
4. お問い合わせはフォームなし（個人情報非取得の明記のみ）。窓口が必要なら社長判断
5. AdSense広告コード設置はデプロイ時（レイアウトへの追加箇所は未実装）
6. フルコンプ買取表のAJAX特定（買取側の本命候補、実ブラウザ調査が必要）

## デプロイ状況（2026-12-05 21:53）
- rabuka専用FTPアカウント rabuka@kurousagi-investor.com 作成済み（接続先＝rabukaドキュメントルート、パスワードは社長設定＋Secure Vault保存済み）
- パネルの「管理」リンクからパスワードなしでファイルマネージャー入場可能（実証済み）
- Mac経由アップロードはファイル選択パネルまで到達後、Macオフラインで中断（サーバー側未変更）
- クラウドブラウザ経由は保存済みログイン照合がパネル用 phm03509 に寄り使用不可（誤ログインなし）
- 次手：Mac復帰後にパネル「管理」から配置再開、またはFTPパスワードをGitHub Secretsへ登録して日次パイプライン自動化
- サブドメインは反映待ち表示（21:53時点「無効なURLです」）
- 【公開完了 2026-12-05 22:12】Mac経由でデプロイ完了。https://rabuka.kurousagi-investor.com/ HTTP 200、主要ページ（all-card/chart-index/box/compare/mylist）全て200確認。展開はサブフォルダ仕様のため中身を直下へ移行済み、zip削除済み
- 残：AdSenseサブドメイン登録＋広告コード設置、日次パイプライン（GitHub SecretsへFTPパスワード登録→Actions自動化）、Search Console登録

## 日次パイプライン構築（2026-12-05 22:20、リポジトリ作成待ち）
- ワークフロー `.github/workflows/daily.yml` 作成済み：毎日04:30 JST（cron 30 19 * * * UTC）＋workflow_dispatch。収集（失敗しても前回データで生成・デプロイ継続、失敗はステップサマリとコミットメッセージに記録）→生成→FTP差分同期→DBダンプ＋マニフェストをコミット
- `scripts/deploy_ftp.py`：ハッシュマニフェスト（data/deploy-manifest.json）比較で変更分のみ転送、FTPS（FTP_TLS=0で平文切替）、.user.ini/default_page.png は保護。マニフェストは公開済み内容で初期化済み（初回は広告追加分917ファイルが転送対象）
- DBはバイナリではなく `data/kansoku.sql` テキストダンプで持ち回る（push-filesがUTF-8前提のため）。`scripts/db_io.py restore/dump`、往復一致検証済み（cards 2783/prices 3174/boxes 15/runs 3）
- AdSense：ユニット rabuka-top を生成器の既定値として組み込み済み（headにローダー、main冒頭にユニット。全レイアウトページ＝トップ/カード一覧/カード個別/指数/BOX等に表示）。環境変数 ADSENSE_CODE / ADSENSE_SLOT_HTML で上書き、"none"で無効化。ads.txt も生成物に含む。サブドメインは親ドメイン登録でカバー済みのため追加登録不要
- **ブロッカー：GitHubリポジトリ作成が403**（create_repository: Resource not accessible by integration）。リョナ観測所 eroge-zukan はprivateのため、rabuka-kansoku もprivate想定

### 社長にやってもらうこと
1. GitHub（doujin-zukan）で private リポジトリ `rabuka-kansoku` を作成（README付きで初期化）。MuseのGitHub Appのアクセス対象リポジトリに rabuka-kansoku を追加
2. リポジトリの Settings → Secrets and variables → Actions に登録：
   - `FTP_HOST` = `sv17044.xserver.jp`
   - `FTP_USER` = `rabuka@kurousagi-investor.com`
   - `FTP_PASSWORD` = rabuka専用FTPアカウントのパスワード（社長設定分）
   - AdSense用Secretsは不要（コード既定組み込み済み）
3. 登録後：こちらで全ファイルpush → Actionsの daily-update を手動実行（workflow_dispatch）して初回確認（Actions IPでカードラボ収集が通るか／FTPデプロイ／広告表示／DBコミット）
- 【2026-12-05 22:27】ワークフローを除く8ファイルを doujin-zukan/rabuka-kansoku main へpush成功（commit b61f889272e2fa50c63bab3b273a33a42dfb8451、全blob SHAローカル一致）。daily.yml含むpushの403は workflows 権限不足が原因と切り分け確定。daily.yml は別経路で投入予定

## カード画像表示の追加（2026-12-06、実施中）
- 社長指示「みんなのポケカ相場みたいにカードの画像表示しないと」を受けて実施
- 方針：カードラボ一覧HTMLの各ブロック内 `global_photo async_image_box` の data-src を型番に紐付け、cards/boxes に image_url 列を追加。生成器でサムネイル表示（外部URL参照・lazy読込）
- 事前確認：保存済み raw HTML 26ページ全3,091ブロックに画像あり。カード行2,789件・BOX15件すべてに画像対応付け可能（1ブロック=1商品で多行ブロックなし）
- リモート同期：Actions初回実行のコミット c584f3a（daily update 2026-12-06 collect=OK）を取り込み済み。ローカルDBはリモート最新（cards 2783 / prices 3176 / runs 6）に restore 済み。push直前にHEAD再確認し、進んでいたら再同期してから反映する
- 実施完了（ローカル）：collect.py に image_url 収集（parse_clabo_html/boxes、SCHEMA＋migrate、store/store_boxes 反映）を追加。backfill_images.py で保存済み raw HTML から再スクレイプなしでバックフィル：cards 2,782/2,783、公開対象 843/844（99.9%）、boxes 15/15。未付与の1件 PL!S-BP5-021-SEC は買取表のみ掲載でカードラボ販売一覧に無いため画像なし（プレースホルダ表示。今後一覧に載れば自動で付く）
- generate_site.mjs：cardHtml/boxHtml にサムネイル（左配置＋名前・価格）、個別ページに大きめ画像、/ranking/ に小サムネイル、cards-data.js に img を追加し /all-card/・/mylist/・/compare/（チップ＋表）でも表示。loading="lazy"、無画像は無地プレースホルダ。フッター等の「カード画像は掲載していません」を参照表示の文言へ更新
- 検証：再生成915ページ、内部リンク20,377本・切れ0、インラインJS構文OK、画像URLスポットチェック200（当サイトリファラ・JPEG）

## 日次パイプライン初回手動実行の確認（2026-12-06 07:50、run 47577235458）
- 実行：daily-update #2、2026-12-06 07:30 JST 手動実行、所要16m24s。全体ステータス **Failure**
- 成功ステップ：DB復元、価格収集（cardlabo＋PRICE BASE＋BOX、7s）、サイト生成、FTP差分デプロイ（16m6s）
- 失敗ステップ：Dump DB and commit changes。ローカルコミット 64a185a（daily update 2026-12-06 collect=OK、kansoku.sql 5,986行/697,380バイト）を作成したが push が `! [rejected] main -> main (fetch first)` で拒否。原因：実行中の 07:39 に be250f4（カード画像表示の実装）が main へ push され、Actions側のチェックアウトが古くなったため
- 影響：サイト自体は更新済み（トップ「2026-12-05開始、現在2日分です」、ランキングに前日比バッジ有り＝12-06分データ反映）。AdSenseコード確認済み（adsbygoogle、ca-pub-9549524315892885、トップ200）
- 未反映：今回の実行の `data/kansoku.sql` ダンプ（64a185a）はリモートに無い。リポジトリの kansoku.sql 最終更新は c584f3a（2026-12-06 05:19、github-actions[bot]、前回の日次更新）。ただし c584f3a 時点で既に12-06分価格は記録済み（prices 3,176）のため、実データの欠落はほぼ無い見込み
- 次の手：①ワークフローに push 前の `git pull --rebase`（または fetch＋rebase）を追加して競合を自己解消させる。②手動実行とコードpushを同時に行わない運用にする。③次回 04:30 の定期実行で kansoku.sql が正常にコミットされるか確認する。④ついでに Node.js 16 非推奨の警告（daily-update.yml）も対応検討

## 画像表示の push 完了・パイプライン競合の記録（2026-12-06 07:56）
- コード push 完了：commit be250f4（scripts/collect.py・generate_site.mjs・backfill_images.py、blob SHA全一致確認済み）
- DBダンプ push 完了：commit 6319feed（data/kansoku.sql＋data/deploy-manifest.json、blob SHA全一致確認済み）。これでリモートmainは「新コード＋image_url入りダンプ」の整合状態
- 【競合の記録】初回パイプライン実行 run 47577235458（07:30手動実行）は収集・生成・FTPデプロイ・広告表示まで成功したが、最終ステップの git push が `[rejected] main -> main (fetch first)` で失敗。原因は実行中に私のコードpush（be250f4、07:39）がmainを先に進めたため。競合の原因側は私のpush。runのDBコミットは未反映のため、runが収集した12-06分の価格変化（少数）はリポジトリのダンプに無いが、次回収集で変化分として再記録される（変化記録方式のため自己回復。データ損失ではない）
- 現行サイトの状態：公開中のサイトは run #2 のデプロイ分（旧コード＝画像なし・広告あり・12-06データ）なので、画像表示は次回Actions実行（手動dispatchまたは明朝04:30）で反映される

### daily.yml 修正案（未適用・Web UI経由で親が反映。ワークフローはAPI push不可のため）
- 目的：実行中に外部pushでmainが進んでも、runのDBコミットが [rejected] で落ちないようにする
- 変更箇所：`.github/workflows/daily.yml` の「Dump DB and commit changes」ステップ。`git commit` の直後、`git push` の前に `git pull --rebase origin main` を入れる。私のpushは scripts/* のみで、runが触るのは data/kansoku.sql / data/deploy-manifest.json の2ファイルだけなので、通常はrebaseが素通しする
- 競合時（同じ2ファイルを両方が変更）のフォールバック案：rebaseをabortし `git reset --hard origin/main` → kansoku.dbを削除して最新ダンプからrestore → collect・generate・deploy・dumpを再実行 → 再コミット → 再度 pull --rebase → push。※再実行時はこのステップにも FTP_HOST/FTP_USER/FTP_PASSWORD のenvが必要（現状はDeployステップにしか無い）
- 提案する差し替え後のステップ全文：
```yaml
      - name: Dump DB and commit changes
        if: always()
        env:
          COLLECT_STATUS: ${{ steps.collect.outputs.collect_status }}
          FTP_HOST: ${{ secrets.FTP_HOST }}
          FTP_USER: ${{ secrets.FTP_USER }}
          FTP_PASSWORD: ${{ secrets.FTP_PASSWORD }}
        run: |
          python3 scripts/db_io.py dump
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git add data/kansoku.sql data/deploy-manifest.json
          if git diff --cached --quiet; then
            echo "no changes to commit"
          else
            git commit -m "daily update $(TZ=Asia/Tokyo date +%F) collect=${COLLECT_STATUS:-unknown}"
            # 実行中に外部からmainへpushがあった場合に備え、rebaseしてからpushする
            # （2026-12-06 run #2 はこの手順が無く [rejected] で失敗）。
            if git pull --rebase origin main; then
              git push
            else
              git rebase --abort
              git fetch origin
              git reset --hard origin/main
              rm -f data/kansoku.db
              python3 scripts/db_io.py restore
              python3 scripts/collect.py all
              node scripts/generate_site.mjs
              python3 scripts/deploy_ftp.py
              python3 scripts/db_io.py dump
              git add data/kansoku.sql data/deploy-manifest.json
              if git diff --cached --quiet; then
                echo "no changes to commit (after retry)"
              else
                git commit -m "daily update $(TZ=Asia/Tokyo date +%F) collect=${COLLECT_STATUS:-unknown} (retry)"
                git pull --rebase origin main
                git push
              fi
            fi
          fi
```
- 注意：再実行ブランチは未検証。適用前に親がWeb UIで daily.yml を直接編集し、次回dispatchで動作確認すること。concurrency（daily-updateグループ・cancel-in-progress: false）は既にあり、Actions同士の同時実行は直列化済み。競合の相手は常に「Actions外からのpush」（今回のような手動push）である点も併せて周知する

## トップページ表示順の改善（2026-12-06 08:22 社長指摘→実施）
- 社長指摘：「みんなのポケカ相場はトップページで既に画像表示されてる。ラブカ観測所はクリックしないと表示されない」。実測では画像は高額ランキングから表示されていたが、トップ上部はヒーロー→統計→高騰（プレースホルダ文）→下落（同）→高額ランキングの順で第一印象が文字だけだった
- 変更（scripts/generate_site.mjs のみ）：トップの並びを ヒーロー→統計タイル→高額ランキング（販売価格）→高騰トレンド→下落トレンド→新着→BOX へ変更。あわせてトップの高額ランキングのサムネイルを 54px→80px幅（新クラス .thumb-l、80×113px）に拡大（cardHtml に thumbCls 引数を追加し、このセクションだけ thumb-l を使用）
- ローカル検証：再生成915ページ。トップHTMLの h2 出現順＝高額(2070)＜高騰(13234)＜下落(13342)＜新着(13431)＜BOX(20486)、最初の img は高額セクション内（pos 2153）、thumb-l は12件、style.css に .thumb-l 定義あり
- push：commit ebd04b546c6091074b9b80cbce22de2c0d029ef6（scripts/generate_site.mjs のみ、blob SHA c0d80e5b… がローカルと一致）。push直前のリモートHEADは a59423f（run #3 = 47580591913 の daily update コミット、08:22:54 JST）で、run #3 は既に完了していたため競合なし。DBは触っていない
- 反映：この変更は次回Actions実行（親がdispatch、または明朝04:30定期実行）で公開サイトに反映される

## 価格変化「2件」の検証（2026-12-06、社長確認依頼）

### 判定：価格が変わったのは「2件」ではない。実際は価格変化0件＋記録漏れあり
- GitHub main 最新 data/kansoku.sql（run #3 コミット a59423f 以降）を restore して確認：prices は 12-05=3,174件（clabo 2,782＋clabo-box 15＋pricebase 377）、12-06=2件（claboのみ）。ローカルDBと一致。
- 12-06の2件はどちらも価格据え置きの「在庫のみ変化」：PL!-PR-023-PR（1,280円、在庫2→0）、PL!-PR-028-PR（480円、在庫3→2）。store() は (price, stock) の組が変わると記録する仕様のため行が作られた。
- 独立検証（同日朝、全26ページ再収集 2,789行/2,782種、12-05最新価格と突合）：**販売価格が変わったカードは0件**、BOXも0件、PRICE BASE買取も0件。在庫のみ変化は65件（うち記録済み2件、未記録63件）。新規・消失コードなし。

### 記録漏れの原因：収集が1ページ目しか回っていなかった
- 12-06のActions実行（run #2〜#4）の runs 記録：clabo fetched=67（カード67＋BOX5のみ）。
- 原因は collect_clabo_direct の総件数パース：`re.search(r"([\d,]+)\s*件", first)` が、総件数表示ではなく表示件数セレクタの `<option value="60">60件</option>` に先にマッチし、total=60 → pages=1 と誤算していた。12-05の初回収集は別経路（--clabo-from-dir、全26ページ取得済みHTML）だったため踏まなかった、直接収集経路の潜在バグ。
- このため 12-06 はページ2〜26の在庫変化63件を取りこぼした（価格変化は元々0件なので価格データの欠落はない）。

### collect.py 修正案（実装・pushは親判断後）
1. 総件数依存をやめる：ページ1のページネーションリンクから最大ページ数を取る、または「取得行が0／1ページ目と同一内容」になるまでページを進める方式に変更する。
2. runs.fetched が前日比で激減した場合にステップサマリへ警告を出す（再発検知）。
3. 修正後の初回実行で、取りこぼした在庫変化63件はその日のレコードとして自動で記録される（価格は不変のため、価格系列への影響なし）。
- 検証ファイル：verify-20261206/（remote_kansoku.sql、remote.db、raw/ 全26ページ、recollected_full.json、comparison.json、pricebase_now.json）

## 日次パイプライン run #3 の正式確認（2026-12-06 08:35 定期チェックジョブ）

### run 47580591913（daily-update #3）— Success
- 実行：2026-12-06 08:06 JST 手動dispatch、所要16m31s、対象コミット fd4c857（pull --rebase 対策入りの daily.yml）
- 全ステップ成功。**最終ステップ「Dump DB and commit changes」は今度は成功（2s）**：kansoku.sql ダンプ 5,986行／1,034,901バイト、コミット a59423f（`daily update 2026-12-06 collect=OK`、data/kansoku.sql＋data/deploy-manifest.json、921 insertions／920 deletions）を main へ push 済み。pull --rebase 対策が機能した（`Current branch main is up to date.`）
- run #2 の失敗原因（実行中の外部pushによる [rejected]）は今回発生せず。ただし今回の実行中は外部pushが無かったため、pull --rebase の競合解消パス自体が走ったわけではない点は留意（フォールバックの再実行ブランチは引き続き未検証）
- 収集サマリ：pricebase fetched=402 unique=401 stored=0、clabo page 1/1 rows=67 boxes=5 total=60、clabo-box fetched=5 stored=0、collect=OK
- 注意点（失敗ではない）：Node.js 20 非推奨の警告1件（checkout/setup-node が Node 24 で強制実行）。daily.yml の対応検討は残課題のまま
- **収集の不完全さ**：clabo は page 1/1（67行）のみで、前述の総件数パースバグ（total=60 誤算）によりページ2〜26を回っていない。run #3 時点では未修正のため、12-06分の在庫変化63件の取りこぼしは run #3 では解消されていない（価格変化は0件のため価格データの欠落なし）

### run 47582321800（daily-update #4）— Success（#3 より後の追加確認）
- 実行：2026-12-06 08:25 JST 手動dispatch、所要25s、対象コミット ebd04b5（トップ並び替え変更）
- 全ステップ成功。Deploy ログ：local=923 upload=2 delete=0。Dump DB：コミット 8eafb03（1 file changed、2 insertions／2 deletions）
- **トップの並び替え変更をデプロイしたのは run #4**（run #3 は ebd04b5 より前の fd4c857 が対象のため含まず）

### 公開サイトのカード画像表示（2026-12-06 08:35、curl確認）
- トップ https://rabuka.kurousagi-investor.com/：HTTP 200、c-labo-online.jp の img タグ26件（高額ランキング12件が thumb-l 80×113px）。h2順＝高額ランキング→高騰→下落→新着→BOX で、08:22の並び替え変更が反映済み（run #4 のデプロイ分）。最初の img は高額セクション内（pos 2153）。「2026-12-05開始、現在2日分です」表示
- /all-card/：HTTP 200。HTML直書きの img はテンプレート1件のみで、実画像はクライアントJS描画。assets/cards-data.js（HTTP 200、395,770バイト）に c-labo 画像URL 858件（`"img":"https://www.c-labo-online.jp/..."`）を確認。JS経由で画像表示される構成
- 結論：カード画像表示はトップ・/all-card/ とも公開反映済み

## TTPギャップ分析＋複数ショップ調査（2026-12-06、調査のみ・実装は親判断後）
- 成果物：research-multishop-20261206.md（pokeca-chart全棚卸し／現行とのギャップ表22項目／ショップ調査17件／設計案／実装優先順）
- 最大のギャップはカード詳細の「購入・在庫情報」（ショップ×状態×最安値×外部リンク、在庫なし行も表示）が無いこと。現行は販売1店＋買取2源を価格カードで出すのみ。逆に買い時判定・記録テーブル・出典明記は当サイトが先行
- pokeca-chartの相場の本体はフリマの状態別取引価格で、ショップ価格は「買える場所」の案内という位置付け。当サイトはショップ価格の記録が主軸で、構造はパクってもデータの顔ぶれはラブカの実在ソースで埋めるのが結論
- ショップ調査の要点：販売の第2ソース本命はトレカプラザ55通販店（カラーミー、2026-04にラブカシングル開始、型番突合可の見込み・件数は要実地確認）。カードラッシュ・晴れる屋はラブカ取扱なし、遊々亭はヴァイス/Reバースのみでラブカなし
- DMMマイカ（旧Mycalinks）：ラブカ対応あり。相場はメルカリ実売ベース＋ECモールに複数ショップ販売価格＋価格推移と、データの質は最上位候補。ただし公開Web/APIが無く機械取得の経路がないため実装対象外（将来の第一候補＋相場照合リファレンスとしてウォッチ）
- スニーカーダンクはラブカのカードマスタ・状態区分があるが出品がほぼ無い（ブランド全体4件）。フルコンプ買取はAJAX特定が引き続き鍵
- 実装優先順（提案）：①購入・在庫情報セクション（既存3ソースで）→②ほかのショップで探すチップ→③トレカプラザ55収集→④チャート期間切替＋在庫バー→⑤比較の合計チャート→⑥フルコンプAJAX→⑦BOX比較/マイリスト→⑧PWA
- カードン スポット調査（2026-12-06）：データ源としては不採用を確定。販売は通販掲載が初期弾カテゴリのみ・新着6件中シングルは管理番号付き一点物が少数で系列化できず（note評価「通販はほぼ動いておらず高レアのみ」は現在も妥当）、買取（cardonbuy.jp）はLINE一括査定のみで価格表・検索なし、X買取表は画像投稿で高レア・発売時のみ。「ほかのショップで探す」リンク先（ラブカ専用ページ固定リンク）としては採用可。詳細は research-multishop-20261206.md のカードン節

## DMMマイカ ウェブ版 調査（2026-12-06、社長指示）
- 結論：**現時点ではデータ源として使えない**。2026-07リリースのウェブ版（myca.dmm.com）は公式発表で「ECモールのみ」と明記され、相場・価格推移・販売/買取履歴はアプリ版限定。観測所が欲しい実売相場はウェブ版に画面自体が無く、Manus方式（ブラウザで開いて読む）でも開けない。Manusが使えたのは公式API公開があったためで、マイカには公開API自体が無い点が決定的に違う
- ウェブ版で取れる可能性があるのはECモール出品価格のみ（既存の販売ソースと重なりが大きく優先度低）。未ログイン閲覧可否・ラブカ出品件数・型番表示・規約のスクレイピング条項は、当環境から myca.dmm.com に直接アクセスできず未確認。社長のブラウザで未ログイン閲覧と型番表示の2点が確認できればEC価格の②可否は確定する
- 位置付けは据え置き（将来の第一候補＋相場照合リファレンス）。ウォッチ観点：ウェブ版への相場機能追加／公式API／未ログイン閲覧範囲。詳細は research-multishop-20261206.md のDMMマイカ節（2026-12-06追加）

## メルカリ実売 調査（2026-12-06、社長指示）
- 結論：**方法はあるが、自動収集は規約で不可**。メルカリWebの売り切れ検索（status=sold_out）は未ログインで開け、型番フル表記検索は精度ほぼ100%（優木せつ菜 SECE でヒット1件・¥133,333、説明文も検索対象）。一方「ラブカ＋名前＋レアリティ」検索は120件中 SECE 単品が3件程度と名寄せ精度が低く、フィルタ設計が必須
- 規約（一次確認）：利用規約第8条が取り込むガイド「その他、不適切と判断される行為」に「提供インターフェイスとは別の手法でのアクセス」「事前の書面許可なくサービス外で商業目的に情報を利用」が明記。収益化した公開サイトの日次自動収集は正面から抵触するリスクが高く、対象を絞っても性質は変わらない。robots.txt は /search を禁止していないが規約とは別問題。相場用の公開APIもなし
- 未確定点：本文取得では SOLD バッジが確認できず、売り切れフィルタの実効は実ブラウザ目視が残る。pokeca-chart 自身の出典表記も当環境では 403 で未確認（同業の公開方法論からは「売り切れ検索の自動収集＋中央値化」が業界標準と推定）
- 代替：①メルカリへ書面許可を申請、②高額上位10種だけ人が目視で記録する半手動の最小実験（約30分、流通量と同定精度の測定）、③現行どおり「ほかのショップで探す」リンクに留める。詳細は research-multishop-20261206.md のメルカリ実売節

## ラクマ実売 調査（2026-12-06、社長質問「ラクマは」）
- 結論：**ラクマもメルカリと同じ規約の壁があり、精度・流通量でも劣るため不採用**。売り切れ価格は未ログインで見える（fril.jp/s 検索・商品ページとも）が、公式ガイドが「許可していないBOTやツールでのアクセス」「コンテンツ・情報の二次利用」「承諾のない営利活動での利用」を明示禁止（メルカリより明示度が高い）。robots.txt も絞り込み付き検索URL（/*?*status= 等）を Disallow
- 精度：ラクマ検索は部分一致型で、型番 `PL!N-BP5-E07-SECE` 検索は約200件のノイズ集合となり対象カードが先頭40件に現れない（メルカリの型番検索＝ほぼ1件と対照的）。加えて公式ショップ REALiZE が売り切れ時に価格を ¥999,999 に書き換える固有ノイズあり
- 流通量：ラブカの個人間実売はメルカリが主戦場で、ラクマは公式ショップの定価出品中心。「フリマ中央値」の構成要素としても寄与が小さく、位置づけは「ほかのショップで探す」リンク先まで。詳細は research-multishop-20261206.md のラクマ実売節

## eBay 調査（2026-12-06、社長質問「eBayは」）
- 結論：**実売（sold）は不採用、出品中価格のみ条件付きで採用余地あり**。eBay は公式APIがある点がメルカリ/ラクマと違うが、sold を返す Marketplace Insights API は Limited Release で新規受付が閉鎖され、旧 findCompletedItems は2025-02廃止。Web の sold 検索のスクレイピングは User Agreement で禁止（メルカリ等と同じ壁）
- 出品中価格は Browse API（無料・開発者登録で keyset 発行・5,000 calls/day）が正規経路。ただしAPIライセンス上、価格モデリング禁止・表示鮮度要件（出品6時間/その他24時間）・履歴データの蓄積/研究利用は書面許可時のみ、という制約があり「取得してDBに貯めて時系列化」はそのままでは不可。やるなら表示用途に限るか書面許可が前提
- 流通量：ラブカ出品は実在し型番タイトル表記もあるが、海外出品中心で少数、ヴァイスシュヴァルツ版ラブライブのノイズが大きい。USD建て・国際送料別・状態区分が独自という換算上の注意もあり、位置づけは「海外参考価格」。優先度は国内ソースより下で、実装する場合は keyset 取得可否の確認から。詳細は research-multishop-20261206.md の eBay 節

## 楽天市場 調査（2026-12-06、社長質問「Amazonや楽天市場は」／同日 社長指摘で規約解釈を訂正）
- 結論【訂正版】：**現在価格の表示はクリア、蓄積しての時系列観測はグレー**（明確な禁止文言はないが、楽天に違反と主張される余地あり。明示許可を取れば解ける）。当初報告の「規約3点が衝突するので不採用」は読みが強すぎたため撤回。在庫自体は国内有数で、「ほかのショップで探す」リンク先としても有用
- 在庫：REALiZE トレカ＆ホビー楽天市場店の店内カテゴリ「ラブライブ！OCG」が全2,088件＋2号店、ドラゴンスター通販楽天市場店も中古シングルを大量出品。タイトルに型番入り（REALiZE＝半角 PL!N-…、ドラゴンスター＝全角 PL！N-…）で、型番突合は技術的に成立する
- API：楽天商品検索API（IchibaItemSearch）が公式経路。無料、アプリID（新APIは accessKey も）発行制、1秒1回以下の制限。shopCode/itemCode 単位の取得が可能
- 規約の再検証（原文確認済み）：①第10条（4）の原文は「**ウェブサービスの使用によって**楽天アフィリエイト以外の方法で収入を得ること」の禁止で、対象はAPI利用による収入であり、サイト全体の収益化の禁止ではない。本家ブログの楽天アフィリエイト＋AdSense併用はアフィリエイトパートナー規約（別制度）の話で、API規約は適用されない（社長の前例は正しいが、API解釈の直接の裏づけではない）。ただしAPIデータを載せた当該アプリ自体の広告収入が「使用によって得た収入」に当たるかはグレー。②第8条4項のリンク要件は「APIを使用した部分」に限る（ブロックを分ければ回避可能）。③公式FAQの価格情報24時間は「キャッシュ目的で格納できる期間」の定めで、履歴化の明示禁止ではない。ただし24時間超の保持は文理上その期間を超過し、第10条（7）の目的制限とも合わせ、蓄積はグレー（違反リスクあり）と判定。詳細は research-multishop-20261206.md の楽天市場節

## Amazon 調査（2026-12-06、社長質問「Amazonや楽天市場は」）
- 結論：**不採用**。理由は3重：①公式APIの資格を満たせない、②価格履歴の蓄積ができない、③価格トラッキング機能そのものが規約で禁止
- 公式経路：PA-API 5 は2026-05-15終了、後継は Creators API。資格は Amazon アソシエイト＋過去30日間に10件以上の適格売上が取得・維持条件で、上限も売上連動。観測所は現時点で資格なし
- 規約（Associates Program Policies 2026-04-14版で一次確認）：価格表示は Amazon 提供リンクか Creators API 経由のデータのみ可（スクレイピング・手入力の価格表示は不可）。Product Advertising Content のキャッシュは最長24時間で履歴蓄積は不可。さらに参加要件6(y)が「サイトに価格トラッキング／価格アラート機能を持ってはならない」と明記しており、価格推移と買い時判定が本体の観測所はアソシエイト参加サイトとして成立しない
- 出品：マーケットプレイスの個人出品でラブカのシングルは実在し型番入りタイトルも多いが、散発的で ASIN が不安定、カタログ型の店舗在庫はない。母集団としても楽天市場に劣る。詳細は research-multishop-20261206.md の Amazon 節

## 買取価格異常の検証と両ソース併記・収集バグ修正・画像修正（2026-12-06）

### 検証結果：マッチング誤りではなく、原典（PRICE BASE）自体の価格
- 社長指摘の「優木せつ菜 PL!N-BP5-E07-SECE：販売 ¥158,000（カードラボ・売り切れ）vs 買取目安 ¥425,000」を原典で確認。PRICE BASE の買取表ページ（2026-12-06取得の生HTML）に同コード・同名で ￥425,000（2026年12月06日現在）と実在。collect.py の対応付けはコード完全一致（PRICE BASE側の全角表記「PL！N-bp5-E07-SECE」は normalize_code で正規化）で、名前突合も 400/401 一致（不一致1件 PL!-BP5-024-L も同一カードの別名表記）。**取り違えではない**
- 全件集計：最新買取 > 最新販売 は 376組中 226組（60%）。販売 ¥10,000 以上でも58件、うち売り切れ70件。bp5 の SECE エネルギー等で PRICE BASE が ¥425,000／¥170,000／¥153,000 等の定型的な高額目安を付けており、**系統的なソース特性**（PRICE BASE＝業界平均の買取目安で高め、カードラボ販売＝1店舗価格で売り切れ掲載含む）と判定
- 社長提供の追加事実：カードラボ自身の買取サイト c-labo-kaitori.jp の同カード商品ページ（product/91283）の買取価格は ¥110,000（税込）。PRICE BASE の ¥425,000 は実態と大きく乖離

### 社長判断：両方収集して出典付き併記（切替・削除なし）
- collect.py に kaitori 収集を追加：カテゴリ product-list/866、全1,539件・13ページ。一覧に買取価格が表示されるため商品ページ巡回は不要。ステータスは「募集中」（stock=None）／「募集数N枚」（stock=N）。2026-12-06 実収集：fetched=1,522、stored=1,516
- generate_site.mjs：カードページに価格カード3枚（販売価格（カードラボ）／買取目安（PRICE BASE）／買取価格（カードラボ買取））を出典ラベル付きで併記し、チャートに買取（カードラボ買取）系列、履歴テーブルを両ソース分、ランキングに「買取価格（カードラボ買取）」表を追加。出典表記はトップフッター・カードページ脚注・about を3ソース明記に更新。見せ方は pokeca-chart のカードページ（価格ラベル自体に出典・店舗を付ける方式）を手本にした
- 応急で先行 push 済みの注記（commit 950ce17）は、この併記実装に置き換え済み

### 収集バグ修正（ページネーション）
- 旧バグ：総件数パース `([\d,]+)\s*件` が表示件数セレクタの「60件」に当たり total=60→1ページのみ取得。2026-12-06 の Actions は fetched=67 で、ページ2〜26の在庫変化63件を取りこぼし（価格変化は元々0件で価格データの欠落なし）
- 修正：総件数依存を廃し、1ページ目のページャリンク最大値を上限化。ただし実地で2つの罠が判明し追加対策済み：①ページャ href は `&amp;page=` とエスケープされ `[?&]page=` ではマッチしない（href 内 `[?&;]page=` で受ける）②範囲外ページは1ページ目を返すが埋め込み時刻（productLastUpdate）だけが違いバイト比較では検出できない（先頭商品コードの一致で巻き戻し検出＋ハードキャップ80ページ）
- runs.fetched が前回比50%未満に激減したら runs.note に WARN_FETCHED_DROP を残し stderr に警告する仕組みを追加
- 復旧：修正版で 2026-12-06 に clabo 再収集を実行し fetched=2,789（26ページ）、stored=63＝取りこぼした在庫変化63件を同日中に回収

### 表示ラベル変更
- トップの統計タイル「本日の価格記録（件）」→「本日の変動記録（件）」（価格記録は価格＋在庫の変化があった日だけ、という社長確認済みの運用に合わせた）

### 画像修正（売り切れでもクリーンな画像を表示）
- 原因：カードラボの画像URLは hex 部に画像処理指定（[ファイル名, サイズ, オーバーレイ文, モード...] の NUL 区切り）を持ち、売り切れはオーバーレイ文＝"SOLD OUT" のスタンプ入り画像になる。在庫ありは同位置が空
- collect.py：extract_image_url でスタンプ指定を除去する正規化（normalize_image_url）を全ソースに適用。あわせて PRICE BASE 表の img を取り込むよう parse_pricebase を拡張（画像なしカードの補完用）
- 落とし穴：ファイル名が型番由来の画像は正規化URLが実在するが、写真ファイル名（llocg_* 等）の画像は正規化URLが404になる。→ 商品詳細ページの og:image（スタンプなし原ファイル）が正解ルート
- DB一括補修（verify-20261206/backfill_images.py＋fix_broken_images.py）：スタンプ付き 67件（カード64＋BOX3）は再収集の正規化で解消、そのうち404だった44件は詳細ページ og:image で差し替え（未解決0件）。画像なし1件 PL!S-BP5-021-SEC は PRICE BASE 画像で補完。結果：スタンプ付き 0件・画像なし 0件
- store() の画像マージ方針を変更：既存 image_url がスタンプ付きの場合だけ新しいURLで置換し、それ以外は既存を保持（補修済み画像が次回収集で壊れた正規化URLに上書きされるのを防止）
- 生成側に画像へ文字を重ねる処理は無し（スタンプは原画像側に焼き込みのため、URL側の対処で完結）

### 反映
- ローカル再生成（915ページ）で確認済み：対象カードページに販売 ¥158,000／買取目安 ¥425,000／買取価格 ¥110,000 の3価格が出典付きで表示、売り切れカード（PL!N-BP7-026-SECL 等）の画像がスタンプなしで表示、PL!S-BP5-021-SEC に画像表示、トップのタイルは「本日の変動記録」
- DBバックアップ：verify-20261206/kansoku-backup-before-buyprice-check.db（掃除前）
- 本番反映は次回 Actions 日次実行（collect→generate→デプロイ）で自動。本節と同時に scripts/collect.py・scripts/generate_site.mjs・data/kansoku.sql・STATUS.md を GitHub main へ push

## 画像修正 第2弾：裏面・NO IMAGE の全件監査と差し替え（2026-12-06、社長指摘）

### 社長指摘
- トップ高額ランキング1位「優木せつ菜 PL!N-SD2-000-SECS ¥598,000」の画像がカード裏面（共通デザイン）
- 同3位「エネルギーカード［上原歩夢］（ピンク箔押し）PL!N-PR-017-PR+ ¥198,000」の画像が NO IMAGE プレースホルダそのまま

### 監査（実画像の中身で判定）
- 全カード・BOXの image_url をファイル名で集計し、共有ファイルと写真ファイル（日付名）189種を全件ダウンロードして aHash 指紋で裏面/NO IMAGE/表面を判定（裏面2種・NO IMAGE・表面の参照指紋と照合。写真ファイルは境界ケース0件で分離）
- **裏面 43件**（全てカード、BOXは0件）：汎用裏面 llocg0000.jpg が26件、裏面写真ファイル（日付名・同一内容の使い回し）が17件
- **NO IMAGE 5件**：URLのファイル名部が空でプレースホルダが返るもの（PL!-PR-011-PR+、PL!S-PR-036-PR+、PL!N-PR-017-PR+、PL!SP-PR-015-PR+、PL!HS-PR-025-PR+）
- ついでに検出：PL!N-PB1-300-LLE が別カード（200番）の表面画像を流用していた → 販売商品ページの専用画像 PLN-pb1-300-LLE.jpg（表面・目視確認済み）に差し替え

### 差し替え結果：48件中 22件を表面に差し替え
- 経路別：販売商品ページ og:image 2件、PRICE BASE 画像 20件（いずれも実画像を指紋＋目視サンプルで表面と確認。PRICE BASE 画像には SAMPLE 透かし入り）
- 残り **26件は全ソース（カードラボ販売・カードラボ買取・PRICE BASE）を確認しても表面画像が存在しなかった**：販売側は商品画像自体が裏面写真（PR系エネルギーカード）または汎用裏面 llocg0000（SD2/PB1/PB2 の SECS・LLE）、NO IMAGE 5件は販売商品ページに画像登録なし。裏面・NO IMAGE のまま残さず image_url を NULL にし、生成側プレースホルダ表示に切り替えた（内訳は verify-20261206/back-audit/unresolved.json）
  - 裏面のまま NULL 化（21件）：PL!-PR-028-PR+、PL!S-PR-049-PR+、PL!S-PR-050-PR+、PL!S-PB1-010-PR、PL!N-PR-035-PR+、PL!N-BP1-024-PR、PL!SP-PR-029-PR+、PL!SP-PR-032-PR+、PL!SP-PR-036-PR+、PL!SP-BP1-016-PR、PL!SP-PB1-013-PR、PL!SP-PB1-014-PR、PL!HS-PR-044-PR、PL!HS-PR-045-PR+、PL!HS-PR-047-PR、PL!N-PB1-700-LLE、PL!HS-PB1-600-LLE、PL!HS-PB1-800-LLE、PL!SP-SD2-000-SECS、PL!N-SD2-000-SECS、PL!-PB2-E00-SECS
  - NO IMAGE のまま NULL 化（5件）：上記 NO IMAGE 5件
- 検証：再生成（915ページ）後、トップ高額ランキング上位12件の画像を全件指紋再検証し、表面またはプレースホルダのみで裏面・NO IMAGE の混入なしを確認。生成物全体でも llocg0000 の混入0件

### 再発防止（collect.py）
- extract_image_url で汎用画像を除外：ファイル名が空（NO IMAGE）と llocg0000.jpg（裏面汎用）を「画像なし」として捨てる（parse_pricebase の img も同様）
- store()/store_boxes() に共有画像ガード：同一ランで3件以上の別カードが同じ画像URLを使っていたら汎用画像とみなして落とす（裏面写真の使い回し対策）
- 画像マージの CASE を拡張：既存画像が裏面汎用・NO IMAGE の場合も新しいURLで差し替え可能に（NO IMAGE パターンは末尾まで完全一致で、通常のサイズ指定 hex を誤検出しない形）
- 残存リスク：1〜2件だけで使い回される裏面写真はファイル名・共有ガードでは検出できない。今回の監査スクリプト（verify-20261206/back-audit/audit_photos.py）で定期再監査が可能

### 反映
- scripts/collect.py・data/kansoku.sql・STATUS.md を GitHub main へ push（公開反映は次回 Actions 日次実行）
- 作業証跡：verify-20261206/back-audit/（監査・修正スクリプト、結果JSON、修正前DBバックアップ kansoku-backup-before-backfix.db）

## 画像残件26件：公式カードリスト調査と自前配信化（2026-12-06、社長判断）

### 公式カードリスト調査（前報）
- 公式サイト（llofficial-cardgame.com、ブシロード）のカード検索は裏側API（/manage/card-list-user/list、keyword＋keyword_type=no で型番検索）で引け、各カードに picture（画像パス）が返る。画像URLの規則は `https://llofficial-cardgame.com/wordpress/wp-content/images/cardlist/<picture>`（例：PL!-bp3-026-SECL → BP08/PL!-bp3-026-SECL.png。社長の具体例どおり Google 画像検索でも公式の表面画像が出る）
- **残件26件は全件、公式カードリストに表面画像が存在した（26/26）**。対応表は verify-20261206/back-audit/official_selfhost_manifest.json（型番→公式 picture パス・URL）
- 注意点：公式画像は全て中央に「SAMPLE」の透かしが入ったものが公式カードリストの標準仕様（ブシロードのカード紹介画像は一律この形式）。画像利用に関する明示のガイドラインは公式サイト上では確認できなかったため、出典を明記した上で公式画像をそのまま使う形にした

### 自前配信化（社長判断「本家ブログみたいに画像アップロードすれば良くね」）
- 外部直リンクにせず、26件の公式画像をダウンロード→JPEG化し、リポジトリ同梱して rabuka サブドメイン配下 /assets/card-img/<slug>.jpg で配信する方式に変更
- GitHub 連携（push-files）は UTF-8 テキストしか送れないため、リポジトリ内は base64 形式 assets/card-img/<slug>.jpg.b64 で保持し、generate_site.mjs が生成時に dist/assets/card-img/<slug>.jpg へ復元する（復元後のバイト一致を MD5 で確認済み）
- DB：26件の cards.image_url を '/assets/card-img/<slug>.jpg' に設定（NULL は 26→0件）
- 保持ルール：collect.py の store()/store_boxes() の画像マージ CASE 先頭に「image_url が '/assets/%' なら無条件で保持」を追加。単体テストで、収集側が別URLを持ってきても自前画像が上書きされないことを確認済み
- 出典表記：フッターに「一部のカードは公式カードリスト（公式サイト）の画像を当サイトのサーバーから配信」を追加
- 検証：再生成（915ページ）でトップ高額ランキング1位 PL!N-SD2-000-SECS を含む26件が自前パス参照になり、dist に26ファイル配置されることを確認
- 結果：**救えた件数 26/26、なお画像が無い件数 0**（プレースホルダ表示のカードはゼロになった）
- 作業証跡：verify-20261206/back-audit/official_selfhost_manifest.json、修正前DBバックアップ kansoku-backup-before-selfhost.db

## 許可申請2通の送信準備（2026-12-06、社長「両方送る」決定・未送信）
- 窓口確定とフォーム形式への整形を permission-drafts-20261206.md 末尾に追記。メルカリ＝専用窓口なし、ヘルプセンターのフォーム（カテゴリ「機能、サービスについて」、ログイン必須、件名欄なし→本文冒頭に件名行）。楽天＝ヘルプページ（Zendesk）のリクエスト送信フォーム（メール/件名/本文＋URL欄、ログイン不要見込み）。ただし楽天公式FAQは「規約抵触の個別確認には回答しない」方針を明記しており、明示許可の個別回答が得られない可能性が高い。残りは [氏名]・[連絡先メールアドレス] とメルカリ送信時の社長本人のログインのみ

- 2026-12-06 10:42 楽天ウェブサービス宛て許可申請を送信完了（Zendeskフォーム、確認メール認証済み）。回答待ち。

- 2026-12-06 10:44 メルカリ宛て許可申請は社長判断で保留（サイトが育ってから送る）。文面は permission-drafts-20261206.md に整形済みで保管。

## サムネイルが買取画像を指すバグの修正（2026-12-06、社長指摘）

### 症状と原因
- 症状：トップ高額ランキング等のサムネイルが、カードラボ買取（c-labo-kaitori）の画像URLを指していた（例：2位 優木せつ菜 PL!N-BP4-034-SECE が買取側の縮小写真 llocg4-010.jpg）。カードページも含め全表示が cards.image_url 由来のため、個別ページも同URLだった（SD2等の自前配信カードは保護ルールで無事）
- 生成側の調査結果：generate_site.mjs のサムネイル選択に買取優先の分岐は存在しない。全て cards.image_url（thumbHtml／cards-data.js の img）を使う。**混入経路は収集側**だった
- 根本原因：collect.py all の収集順（pricebase→kaitori→clabo）と store() の「既存画像を優先」マージの組み合わせ。買取収集（parse_kaitori_html）が一覧ブロックの画像を cards.image_url に書き込み、販売収集より先に走るため、販売側の画像で上書きされる余地が無く固定された。**買取URLのカードは 1,472 件**（sales 1,268／kaitori 1,472／pricebase 21／自前 26 の状態から判明）
- 付随確認：問題の写真 llocg4-010.jpg は、販売側の高解像度版で**カード自体に「PL!N-bp4-034-SECE」の型番と優木せつ菜の金サインが印刷されている正しい表面**だった（買取側の 240px 縮小版では読めず別カードに見えたもの。画像の中身自体は監査済み相当だったが、出所が買取側・低解像度という点が問題）

### 修正
- collect.py：parse_kaitori_html から画像の取り込みを除去（買取収集は価格のみ。画像の正は販売側＋監査済み自前配信のみ）
- collect.py：store() の画像マージ CASE に分岐追加——既存画像が買取ドメインの場合、買取以外のソースが持ってきた画像で差し替える（将来の自己修復用。単体テストで 買取→販売に差替／販売・自前は保持 を確認）
- DB 一括修復（verify-20261206/back-audit/repair_kaitori_images.py、修正前バックアップ kansoku-backup-before-kaitori-repair.db）：買取URL 1,472件を販売側画像へ洗い替え。各候補は実 fetch で検証し、一覧URL（エンコード形式）1,116件／直パス /product/<ファイル名> 355件／解決不能 1件（LL-PR-007-PR は販売一覧に画像が無く NULL＝プレースホルダ化）。買取URLの残存 0件。結果内訳は repair_kaitori_results.json
- 修復後の内訳：clabo-sales 2,739／pricebase 21／自前 26／NULL 1。prices・runs・boxes・カードメタ情報は修復前と完全一致（image_url 以外の差分ゼロを機械確認）

### 検証（ローカル再生成 915 ページ）
- トップ高額ランキング1位 PL!N-SD2-000-SECS が /assets/card-img/pl_n-sd2-000-secs.jpg を参照（2位 BP4-034 は販売直パス llocg4-010.jpg）
- 全生成物チェック（verify-20261206/back-audit/check_thumbnails.py）：HTML 917 ファイル＋cards-data.js で、買取ドメインの img 参照 0件、サムネイルと DB image_url の不一致 0件

### 反映と注意
- scripts/collect.py・data/kansoku.sql・STATUS.md を GitHub main へ push（公開反映は次回 Actions 実行）
- リモート main は run #7 の DB コミット（4bba0ab、2026-12-06 10:59 JST）が先行している。本 push の kansoku.sql はローカルDB（5e95890b 時点＋画像修復のみ）由来のため、run #7 が同日中に記録した価格・在庫の差分があれば次回収集で再記録される（変化した日だけ記録する方式の自己回復。run #2 の前例と同じ）
- ライブ確認（2026-12-06 11:0x 時点、push 前）：トップ1位 SD2 は自前配信で表示済み（run #7 完了で解消）、2位以下の買取URL混入は本修正の dispatch 後に解消見込み

### 追加修正：サムネイルの表示サイズ統一（2026-12-06、社長実機指摘）
- 症状：トップ高額ランキングの画像が、画像ごとにバラバラの大きさで表示され、大きいものは画面幅いっぱいに広がっていた（自前配信画像 452×630 等）。2位（BP4-034）の表示サイズが正解と社長指定
- 原因：.thumb-l（80×113）等の CSS 規則は style.css に存在し配信内容も同一だったが、端末側で古い style.css がキャッシュされていると外部 CSS の制約が効かず、img が自然サイズで出ていた（買取側の 240px 縮小版だけが「正しい大きさ」に見えていた）。サイズ制約が外部 CSS のみに依存していること自体が弱点だった
- 修正（scripts/generate_site.mjs）：全てのサムネイル img に、そのクラス規定サイズの width/height 属性＋インライン style（width/height/object-fit:cover）を直接付与。対象は thumbHtml（サーバー描画）とクライアント描画テンプレート4箇所（カード一覧・比較チップ・比較表・マイリスト）。サイズは現行 CSS と同一（thumb-l 80×113／thumb 54×76／thumb-s 32×45／thumb-xs 20×28）で、同一リスト内は全て同サイズに固定される。プレースホルダ span にも同サイズのインライン style を付与。あわせて style.css／app.js／cards-data.js の参照に版数クエリ（?v=20261206-2）を付け、端末キャッシュの更新を促す
- 検証（ローカル再生成）：トップ高額ランキング12件全て 80×113＋object-fit 指定、dist 全体の thumb 系 img 2,033 件でサイズ指定なし 0件、check_thumbnails.py は不一致 0件・買取参照 0件のまま

## サイトアイコン追加（2026-12-06、社長指摘）

- 経緯：社長のスマホのホーム画面で、本家ブログにはキャラアイコンがあるのにラブカのショートカットは汎用の「K」アイコンのままだった
- デザイン：外部素材・AI生成画像は使わず、scripts/make_icon.py で PIL 描画した自作図形。オレンジのグラデーション（#fbbf24→#f59e0b→#d97706）の地に、少し傾けたクリーム色（#fffbeb）のトレーディングカードの輪郭＋上部にオレンジの帯＋濃いオレンジ（#b45309）の右肩上がりチャート線（矢印付き）。48px でもカード＋上昇線として判別できることを確認
- ファイル構成：リポジトリには card-img と同じ base64 方式で assets/icon/ に同梱（favicon.ico／favicon.png／apple-touch-icon.png／icon-192.png／icon-512.png／icon-maskable-512.png の6点）。generate_site.mjs が dist ルートへ復元し、site.webmanifest も生成する（name=ラブカ買取＆販売価格観測所、short_name=ラブカ観測所、theme_color #f59e0b、maskable 512 を含む）
- head 追加：layout の全ページ共通 head に favicon（ico/png）・apple-touch-icon・manifest の link と theme-color メタを追加。旧検索URLのリダイレクトスタブ（/search/）にも favicon 分を入れた
- 検証（ローカル再生成 915 ページ）：HTML 917 ファイル全てにアイコンタグあり、dist ルートに7ファイル（アイコン6＋manifest）出力、ICO は 16/32/48 マルチサイズ、PNG 各サイズ実寸一致を確認
- 反映：公開反映は次回 Actions 実行（dispatch または定期 04:30）。ホーム画面ショートカットは端末側で作り直すと新しいアイコンになる

### サイトアイコンを彼方版に差し替え（2026-12-06、社長指定）

- 経緯：社長が「彼方ちゃんにしたほうがよくね」と近江彼方の立ち絵（~/workspace/user/files/1000009493_8_093q.png、1800x1720・白背景）を指定。汎用デザイン（オレンジ地＋カード＋チャート線）から彼方版へ差し替え
- 加工（scripts/make_icon.py を彼方版手順に更新）：端に接した白背景だけをフラッドフィルで判定し、テーマ系統のクリーム地 #f1ead9 に置換（キャラ内部の白は輪郭で囲まれているため保持）。角丸は OS 側が付けるので画像は正方形いっぱい
- クロップ構図：通常版は素材座標 (470,170)-(1330,1030) の 860x860。頭頂から胸元（リボン・カーディガンの裾あたり）まで入るバストアップで、顔は画面中央・幅の約4割。maskable 版は (395,95)-(1405,1105) の 1010x1010 と少し引き、顔全体がセーフゾーン（中央80%）に収まる構図
- 検証：48px 縮小でもオレンジのウェーブ髪＋紫の目＋水色リボンで彼方と判別できることを目視確認。ローカル再生成（915ページ）で dist ルートにアイコン6点＋manifest が彼方版で出力され、実寸（512/180/192/512/512、ICO は 16/32/48 マルチ）一致を確認
- 変更範囲：アイコン画像の中身のみ。head タグ・manifest・theme_color 等の仕組みは現状維持（generate_site.mjs はコメント1行のみ更新）
- 反映：公開反映は次回 Actions 実行（dispatch または定期 04:30）。ホーム画面ショートカットは端末側で作り直すと新しいアイコンになる
