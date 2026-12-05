# ラブカ買取＆販売価格観測所

ラブライブ！カードゲーム（ラブカ）の販売価格（カードラボ）と
買取目安（PRICE BASE）を毎日記録し、価格推移・指数・買い時を
表示する静的サイト。https://rabuka.kurousagi-investor.com/

## 構成

- `scripts/collect.py` … 収集器（Python標準ライブラリのみ）。
  `python3 scripts/collect.py all` でカードラボ販売価格＋BOX＋
  PRICE BASE買取目安を取得し `data/kansoku.db` に記録
  （変化した日だけ記録。カードラボは素UA・7秒間隔が実証済み条件）
- `scripts/generate_site.mjs` … 静的生成器（Node 22+、依存なし）。
  `node scripts/generate_site.mjs` で `site-build/dist/` へ生成。
  AdSenseは環境変数 `ADSENSE_CODE`（head内）と
  `ADSENSE_SLOT_HTML`（main冒頭）で差し込み、未設定なら広告なし
- `scripts/deploy_ftp.py` … FTP差分同期デプロイ。
  `data/deploy-manifest.json` のハッシュと比較し変更分だけ転送。
  接続情報は環境変数 `FTP_HOST` / `FTP_USER` / `FTP_PASSWORD`
- `scripts/db_io.py` … DB⇔SQLダンプ変換。リポジトリには
  `data/kansoku.sql` をコミットして持ち回る
- `.github/workflows/daily.yml` … 毎日04:30 JSTに
  収集→生成→デプロイ→DBコミット。収集失敗時も前回データで
  生成・デプロイを続ける

## 必要なSecrets（GitHub Actions）

| 名前 | 値 |
|---|---|
| `FTP_HOST` | `sv17044.xserver.jp` |
| `FTP_USER` | `rabuka@kurousagi-investor.com` |
| `FTP_PASSWORD` | rabuka専用FTPアカウントのパスワード |
| `ADSENSE_CODE` | （任意）AdSenseコード上書き。未登録なら既定ユニット rabuka-top を表示 |
| `ADSENSE_SLOT_HTML` | （任意）広告ユニットHTML上書き。`"none"` で無効化 |
