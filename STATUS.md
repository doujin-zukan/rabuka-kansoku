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
