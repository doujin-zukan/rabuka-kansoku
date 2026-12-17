#!/usr/bin/env python3
"""ラブカ買取＆販売価格観測所 収集器。

データ源:
  - pricebase: PRICE BASE 買取目安表 (1ページ) を直接取得
  - kaitori: カードラボ買取 (c-labo-kaitori.jp) のラブライブ！OCG
           カテゴリ一覧 (num=120, 全ページ) を直接取得。買取価格と
           募集数（募集数N枚／募集中）を記録する。販売側と同じ
           カードラボ系列の実買取価格で、PRICE BASE の買取目安と
           併記する (2026-12-06 社長判断で両方収集)。
  - clabo: カードラボ販売価格一覧 (num=120, 全ページ) を直接取得。
           シングルカードに加え、未開封BOX・デッキも別枠 (boxes) で
           抽出する。取得は素のUA "Mozilla/5.0"・ページ間隔7秒が
           実証済みの通る条件 (2026-12-05: 27ページ全て200)。
           Chrome完全UA+Accept系ヘッダや urllib は403になった。
           --clabo-from-dir で別経路取得したHTMLファイル群の
           取り込みも可能。
  - furima: Yahoo!フリマ (paypayfleamarket.yahoo.co.jp) の出品中
           価格の統計（平均・中央値・出品数）。対象は公開カードの
           うち現在価格10,000円以上のもの（根拠は STATUS.md）。
           既存収集とは独立したステップで、失敗しても他ソースの
           収集・生成は止まらない。方式はアイカツ観測所の実証済み
           実装が土台（検索ページ埋め込みJSONの抽出）。
  - dragonstar: ドラゴンスター ネット買取 (buy.dorasuta.jp) の
           買取価格。タイトル別カタログの商品ページに型番入りで
           掲載される（2026-11-23頃の検索キャッシュでラブカ商品
           ページと価格を確認済み）。対象は DB に既にあるカード
           のみで、新規カードは作らない。ただし dorasuta.jp /
           buy.dorasuta.jp とも Cloudflare の JS チャレンジ配下で
           curl / urllib のどちらでも 403 になる（2026-12-07
           実測）。取得できる間は取り込み、403 の間は runs に
           BLOCKED を記録して正常終了する（失敗分離）。

価格記録は「変化した日だけ記録」方式。同一 (code, source) で
(price, stock) が前回記録と同一なら新規行を作らない。
cards/boxes の last_seen は毎回更新する。

商品画像はカードラボ一覧HTMLの各商品ブロック内の
global_photo async_image_box の data-src を型番（boxesは商品ID）に
紐付け、cards.image_url / boxes.image_url に保存する。
"""
import argparse
import binascii
import datetime
import html as html_mod
import json
import os
import re
import sqlite3
import statistics
import sys
import time
import unicodedata
import urllib.request
import urllib.error
import urllib.parse

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE, "data", "kansoku.db")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

PRICEBASE_URL = "https://price-base.com/useful/lovelive-kaitorilist"
CLABO_LIST = "https://www.c-labo-online.jp/product-list/2994/0/normal"
KAITORI_LIST = "https://www.c-labo-kaitori.jp/product-list/866"
FURIMA_SEARCH = "https://paypayfleamarket.yahoo.co.jp/search/"
DRAGONSTAR_BUY_BASE = "https://buy.dorasuta.jp"
# タイトル別パスの候補。同プラットフォームの命名規則
# (hololive-official-cardgame 等) からの推定で、2026-12-07 時点では
# Cloudflare の 403 で実在確認が取れていない。取得が開いたら
# 先頭から順に試し、商品が取れたパスを採用する。
DRAGONSTAR_BUY_PATHS = ("lovelive-official-cardgame", "lovelive-cardgame")

# フリマ検索のリクエスト間隔（秒）。取得時間は別にかかるため実効は
# 約10秒/件。アイカツ観測所で4秒間隔だと終盤に429が出た教訓から
# 6秒以上とし、429時はバックオフして自動リトライする。
FURIMA_INTERVAL = 6.0
FURIMA_BACKOFFS = (60, 180, 420)
# フリマ対象の下限（現在価格）。根拠は STATUS.md の設計記録参照。
FURIMA_MIN_PRICE = 10000
# 1回の収集で新規クエリを開始する時間予算（秒）。価格降順に処理
# するため、超過時は低価格側から欠ける（日次ジョブ60分枠の安全弁）。
FURIMA_BUDGET_SEC = 2400
# 生成器 (generate_site.mjs) の PUBLIC_RARITIES と一致させること
PUBLIC_RARITIES = {
    "SECS", "SEC+", "SECE", "SECL", "LLE", "SEC", "PE+", "P+", "AR",
    "PP", "DUO", "SRL", "RE", "CL", "RM",
}

RARITIES = {
    "N", "R", "R+", "L", "L+", "P", "P+", "PE", "PE+", "SEC", "SECE",
    "SECL", "SECS", "SEC+", "LLE", "SRE", "SRL", "AR", "PP", "DUO",
    "SD", "PR", "PR+", "RE", "CL", "RM",
}

CODE_RE = re.compile(
    r"(PL![A-Z]*|LL!?)-([A-Za-z]{1,4}\d{0,2})-([A-Za-z]?\d{1,3})"
    r"(?:-([A-Za-z]{1,4}\+?))?"
)

# 型番パースに失敗して捨てた行の記録（PDCA 2026-12-13）。
# BP8 の LLE は型番が「LL!-bp8-E22-LLE」と LL! 表記で、旧 CODE_RE
# （LL のみ許可）に一致せず全5種が無言で捨てられていた。捨てた
# 型番は main() で stderr と runs テーブルに残し、次に同型が起き
# たら気づけるようにする。
UNPARSED_CODES = []


def normalize_code(raw):
    s = unicodedata.normalize("NFKC", raw).strip().upper().replace(" ", "")
    s = s.strip("()")
    m = re.match(r"^LL-PL!?([A-Z]*)-(.+)$", s)
    if m:
        s = "PL!" + m.group(1) + "-" + m.group(2)
    # LL! 表記（BP8 LLE等）は既存の LL 表記（BP7 LLE等）へ寄せる
    s = re.sub(r"^LL!-", "LL-", s)
    return s


def parse_code(raw):
    s = normalize_code(raw)
    m = CODE_RE.fullmatch(s)
    if not m:
        if s and s not in UNPARSED_CODES:
            UNPARSED_CODES.append(s)
        return None
    series, product, _serial, rarity = m.groups()
    if rarity is not None and rarity not in RARITIES:
        rarity = None
    return s, series, product.lower(), rarity


def fetch(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "ja,en;q=0.9",
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", errors="ignore")


def fetch_curl(url):
    """curl経由の取得。カードラボは素のUA "Mozilla/5.0" のみ・
    追加ヘッダなし・ページ間隔7秒で全ページ200を確認済み
    (2026-12-05)。Chrome完全UA+Accept系ヘッダや urllib は403。"""
    import subprocess
    proc = subprocess.run(
        ["curl", "-s", "--max-time", "60",
         "-A", "Mozilla/5.0",
         "-w", "\n%{http_code}", url],
        capture_output=True, text=True)
    body, _, code = proc.stdout.rpartition("\n")
    code = int(code) if code.strip().isdigit() else 0
    if code != 200:
        raise urllib.error.HTTPError(url, code or 0,
                                     "curl http_code=%d" % code,
                                     None, None)
    return body


def parse_pricebase(page_html):
    rows = []
    sections = re.split(
        r'<div[^>]*class="pack-section"[^>]*data-pack="([^"]*)"[^>]*>',
        page_html)
    for i in range(1, len(sections) - 1, 2):
        pack = html_mod.unescape(sections[i]).strip()
        body = sections[i + 1]
        for li in re.findall(r"<li>(.*?)</li>", body, re.S):
            title_m = re.search(r'class="price-list-title"[^>]*>(.*?)</p>', li, re.S)
            meta_m = re.search(r'class="price-list-meta"[^>]*>(.*?)</p>', li, re.S)
            price_m = re.search(r'class="price-list-price"[^>]*>(.*?)</p>', li, re.S)
            if not (title_m and meta_m):
                continue
            name = html_mod.unescape(re.sub(r"<[^>]+>", "", title_m.group(1))).strip()
            meta = html_mod.unescape(re.sub(r"<[^>]+>", "", meta_m.group(1))).strip()
            parts = meta.split()
            if len(parts) < 2:
                continue
            rarity_label, raw_code = parts[0], parts[-1]
            parsed = parse_code(raw_code)
            if not parsed:
                continue
            code, series, product, rarity = parsed
            price = None
            if price_m:
                ptxt = re.sub(r"<[^>]+>", "", price_m.group(1))
                pm = re.search(r"[\d,]+", ptxt)
                if pm:
                    price = int(pm.group(0).replace(",", ""))
            img_m = re.search(r'<img[^>]*src="([^"]+)"', li)
            img_url = html_mod.unescape(img_m.group(1)) if img_m else None
            # PRICE BASE の <img> は WordPress サムネイル（-215x300
            # 等）を指すため、原寸URLに正規化する（2026-12-07 画質
            # 対応、アイカツ観測所と同じ）。原寸は接尾辞を外した
            # URLに存在する（実測: 215×300 → 358×500）。
            if img_url and "price-base.com" in img_url:
                img_url = re.sub(r"-\d+x\d+(?=\.[a-z]+$)", "", img_url)
            if is_generic_image_url(img_url):
                img_url = None
            rows.append({
                "code": code, "name": name,
                "rarity": rarity or rarity_label,
                "series": series, "product": product,
                "pack": pack, "price": price, "stock": None,
                "image_url": img_url,
            })
    return rows


# 鑑定品は同一カードでも相場が別物で、名前にも鑑定表記が付くため
# 通常品と同一 code で衝突する（2026-12-17 横展開監査: PL!N-BP4-007-SEC
# の鑑定品が通常品を上書きし DB 名が鑑定表記になっていた）。
CLABO_EXCLUDE = ("プレイ用特価品", "鑑定済み")


def parse_clabo_text(text):
    rows = []
    for line in text.splitlines():
        if "【ラブカ】" not in line:
            continue
        m = re.search(
            r"【ラブカ】(.+?)【([^】]+)】\s*([A-Za-z0-9!+\-]+)\s+"
            r"([\d,]+)円\s*\(税込\)\s*(在庫数(\d+)枚?|在庫なし)",
            line)
        if not m:
            continue
        name = m.group(1)
        rarity_label = m.group(2)
        raw_code = m.group(3)
        price_s = m.group(4)
        stock = int(m.group(6)) if m.group(6) else 0
        if any(k in name for k in CLABO_EXCLUDE):
            continue
        parsed = parse_code(raw_code)
        if not parsed:
            continue
        code, series, product, rarity = parsed
        pack_m = re.search(
            r"収録タイトル[:：]\s*(.+?)(?:\s+ご注文|\s+商品状態|$)", line)
        pack = pack_m.group(1).strip() if pack_m else ""
        price = int(price_s.replace(",", ""))
        # 在庫0は販売価格として収集しない（PDCA 2026-12-07、社長
        # 指示でダミー値マッチから在庫ベースのルールへ変更）:
        # カードラボは在庫なし商品に ¥99,999 のダミー価格を付ける
        # が、ダミーの値自体は変わり得るため値ではなく在庫で判定
        # する。在庫0 のときは価格なし（None）とし、store 側で
        # 「販売なし」への状態変化として NULL 行を記録する。
        if stock == 0:
            price = None
        rows.append({
            "code": code, "name": name.strip(),
            "rarity": rarity or rarity_label.strip(),
            "series": series, "product": product,
            "pack": pack, "price": price,
            "stock": stock,
        })
    return rows


def parse_kaitori_text(text):
    """カードラボ買取の一覧テキストを行に分解する。

    形式は販売側と同型：【ラブカ】名前【レアリティ】型番 価格円 (税込)
    の後ろのステータスが「募集数N枚」(残り募集数) または「募集中」
    (数指定なし)。stock は募集数N枚→N、募集中→None とする。
    """
    rows = []
    for line in text.splitlines():
        if "【ラブカ】" not in line:
            continue
        m = re.search(
            r"【ラブカ】(.+?)【([^】]+)】\s*([A-Za-z0-9!+\-]+)\s+"
            r"([\d,]+)円\s*\(税込\)\s*(?:募集数(\d+)枚?|募集中)", line)
        if not m:
            continue
        name = m.group(1)
        rarity_label = m.group(2)
        raw_code = m.group(3)
        price_s = m.group(4)
        if any(k in name for k in CLABO_EXCLUDE):
            continue
        parsed = parse_code(raw_code)
        if not parsed:
            continue
        code, series, product, rarity = parsed
        pack_m = re.search(
            r"収録タイトル[:：]\s*(.+?)(?:\s+ご注文|\s+商品状態|$)", line)
        pack = pack_m.group(1).strip() if pack_m else ""
        rows.append({
            "code": code, "name": name.strip(),
            "rarity": rarity or rarity_label.strip(),
            "series": series, "product": product,
            "pack": pack, "price": int(price_s.replace(",", "")),
            "stock": int(m.group(5)) if m.group(5) else None,
        })
    return rows


IMG_RE = re.compile(r'class="global_photo[^"]*"[^>]*data-src="([^"]+)"')


SOLD_OUT_HEX = "534f4c44204f5554"  # "SOLD OUT" を hex 化したもの

_image_exists_cache = {}


def _image_url_exists(url):
    """画像URLが実在するか (HTTP 200) を curl で確認する。

    カードラボは素のUA "Mozilla/5.0" のみ許可する (fetch_curl と同じ)。
    結果は同一ラン内でキャッシュする。
    """
    if url in _image_exists_cache:
        return _image_exists_cache[url]
    import subprocess
    # HEAD で確認する（2026-12-07: c-labo は HEAD に正しく応答する
    # ことを実測。GET だと原画を丸ごと落としてしまい、大量チェック
    # が遅い）。-I はボディを取得しない。
    proc = subprocess.run(
        ["curl", "-sI", "-o", os.devnull, "--max-time", "30",
         "-A", "Mozilla/5.0", "-w", "%{http_code}", url],
        capture_output=True, text=True)
    ok = proc.stdout.strip() == "200"
    _image_exists_cache[url] = ok
    return ok


def normalize_image_url(url):
    """売り切れ商品の画像URLから SOLD OUT スタンプ指定を取り除く。

    カードラボ系の画像URLは、パス中の hex 部が
    [ファイル名, サイズ, オーバーレイ文, モード...] という
    NUL 区切りの画像処理指定になっていて、売り切れだとオーバーレイ文に
    "SOLD OUT" が入り、スタンプ入りの画像が返る。在庫ありは同位置が
    空なので、hex から "SOLD OUT" の部分だけを除けばクリーンな
    画像のURLになる (実在確認済み 2026-12-06)。

    ただし除去後のURLが画像サーバーに実在しない商品がある
    (2026-12-07 に35件で確認。スタンプ除去版だけが存在しない)。
    その場合は壊れたURLを記録せず、スタンプ入りの元URLをそのまま
    使う。除去は実在確認が取れたときだけ行う。
    """
    if not url or SOLD_OUT_HEX not in url:
        return url
    stripped = url.replace(SOLD_OUT_HEX, "")
    if _image_url_exists(stripped):
        return stripped
    print("WARNING: stripped image URL not found, keep stamped: %s"
          % stripped, file=sys.stderr)
    return url


def upgraded_image_url(url):
    """一覧サムネイル（/_/ の 160px バリアント）の大きい版URLを返す。

    2026-12-07 画質対応（社長指摘）: カードページで 160px の一覧
    サムネイルが拡大表示され潰れていた。供給元の実測:
    - 原画直リンク (data/c-labo/<ファイル名>): 店舗がアップした
      元ファイル（実測 ~460×640）で常時配信される → 第一候補
    - 600px バリアント (600/fit_height): 在庫時に描画された
      カードのみ実在 → 第二候補
    どちらも実在しなければ None（元のURLのままにする）。
    スタンプ入りURLでもファイル名は同じなので、原画に付け替えれば
    スタンプも同時に解消する。"""
    if not url or "/_/" not in url:
        return None
    name = decoded_image_name(url)
    if not name:
        return None
    direct = "https://www.c-labo-online.jp/data/c-labo/" + name
    if _image_url_exists(direct):
        return direct
    raw = "%s\x00600\x00\x00t\x00fit_height" % name
    big = ("https://www.c-labo-online.jp/data/c-labo/_/"
           + binascii.hexlify(raw.encode()).decode() + ".jpg")
    if _image_url_exists(big):
        return big
    return None


def upgrade_image_urls(conn, today):
    """DB内の /_/ サムネイルURLを大きい版へ付け替える独立ステップ。

    対象は cards / boxes の image_url が '/_/' を含むもの。
   付け替え先は upgraded_image_url() で実在確認できたものだけ。
    日次では新規カード分だけが対象になる（付け替え済みは /_/ を
    含まないため再チェックしない）。"""
    done = 0
    for table in ("cards", "boxes"):
        rows = conn.execute(
            "SELECT code, image_url FROM %s "
            "WHERE image_url LIKE '%%/_/%%'" % table).fetchall()
        for code, url in rows:
            new_url = upgraded_image_url(url)
            if new_url and new_url != url:
                conn.execute(
                    "UPDATE %s SET image_url = ? WHERE code = ?" % table,
                    (new_url, code))
                done += 1
                if done % 50 == 0:
                    conn.commit()
    conn.commit()
    conn.execute(
        """INSERT INTO runs (date, source, fetched, stored, note)
           VALUES (?, 'images', ?, ?, ?)
           ON CONFLICT(date, source) DO UPDATE SET
             fetched = excluded.fetched,
             stored = excluded.stored, note = excluded.note""",
        (today, done, done, "thumbnail->original upgraded"))
    conn.commit()
    print("images: upgraded=%d" % done)
    return done


GENERIC_IMAGE_BASENAMES = {"llocg0000.jpg"}


def decoded_image_name(url):
    """カードラボ系URLの hex 部先頭要素（実ファイル名）を返す。

    hex 化されていないURLでは None。
    """
    if not url:
        return None
    m = re.search(r"/_/([0-9a-f]+)\.jpg", url)
    if not m:
        return None
    try:
        raw = binascii.unhexlify(m.group(1)).decode("utf-8", "replace")
    except Exception:
        return None
    return raw.split("\x00")[0]


def is_generic_image_url(url):
    """裏面汎用画像・NO IMAGE プレースホルダのURLなら True。

    2026-12-06 の実画像監査で確定した2パターン:
    - ファイル名が llocg0000.jpg = カード裏面の汎用画像（両店舗とも
      商品画像未登録時の既定画像として使う）
    - ファイル名が空 = NO IMAGE プレースホルダが返るURL
    """
    # PRICE BASE 型のプレースホルダ（coming-soon.jpg 等）も汎用画像
    # として捨てる（PDCA 2026-12-09、アイカツ観測所からの横展開。
    # プレースホルダは HTTP 200 で返るため、放置すると「画像あり」
    # と誤判定される）。
    if url and any(m in url.lower() for m in
                   ("coming-soon", "coming_soon", "noimage",
                    "no-image", "no_image", "placeholder")):
        return True
    name = decoded_image_name(url)
    if name is None:
        return False
    if name == "":
        return True
    return name.split("/")[-1] in GENERIC_IMAGE_BASENAMES


def extract_image_url(block):
    """商品ブロック内の商品画像URL（遅延読込用 data-src）を返す。

    裏面汎用画像・NO IMAGE のURLは「画像なし」として捨てる
    （裏面は全カード共通で、カードの画像として意味がないため）。
    """
    m = IMG_RE.search(block)
    if not m:
        return None
    url = normalize_image_url(html_mod.unescape(m.group(1)))
    return None if is_generic_image_url(url) else url


def parse_clabo_html(page_html):
    # 商品ごとに <li class="list_item_cell ..."> ブロックへ分割し、
    # ブロック内を1行化してテキスト解析器へ渡す（実HTML検証済み 2026-12-05）。
    # あわせてブロック内の商品画像URLを型番へ紐付けて image_url に載せる
    # （1ブロック=1商品で、ブロック内から複数行は出ないことを検証済み）。
    lines = []
    images = {}
    for block in re.split(r'<li class="list_item_cell', page_html)[1:]:
        text = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", block,
                      flags=re.S)
        text = re.sub(r"<[^>]+>", " ", text)
        text = html_mod.unescape(text)
        text = re.sub(r"\s+", " ", text).strip()
        text = text.replace(" 円", "円")
        if "【ラブカ】" in text:
            lines.append(text)
            img = extract_image_url(block)
            if img:
                for r in parse_clabo_text(text):
                    # 仕様バリアント（星柄/マル柄加工）は画像も別物
                    # なので、複合キー（code+_p1/_p2）で紐付ける
                    images.setdefault(
                        variant_code(r["code"], r["name"]), img)
    rows = parse_clabo_text("\n".join(lines))
    for r in rows:
        key = variant_code(r["code"], r["name"])
        if key in images:
            r["image_url"] = images[key]
    return rows


def parse_kaitori_html(page_html):
    # 買取側も販売側と同じEC基盤で、ブロック構造は同一。
    # ただし買取側の画像は cards.image_url に絶対に載せない（価格のみ
    # 取り込む）。2026-12-06 のバグ: 買取収集が image_url を書き、
    # store() の「既存優先」マージと収集順（kaitori が clabo より先）
    # の組み合わせで買取側の写真画像が 1,472 件のカードに固定され、
    # サムネイルが買取サイトの画像を指し続けた。画像の正は販売側
    # （カードラボ販売）＋監査済みの自前配信のみとする。
    lines = []
    for block in re.split(r'<li class="list_item_cell', page_html)[1:]:
        text = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", block,
                      flags=re.S)
        text = re.sub(r"<[^>]+>", " ", text)
        text = html_mod.unescape(text)
        text = re.sub(r"\s+", " ", text).strip()
        text = text.replace(" 円", "円")
        if "【ラブカ】" in text:
            lines.append(text)
    return parse_kaitori_text("\n".join(lines))


def clean_box_name(raw):
    """BOX・デッキ商品名を表示用に整える。"""
    s = raw.strip()
    s = re.sub(r"^【予約】", "", s)
    s = re.sub(r"^\[(新品ボックス|新品)\]", "", s)
    s = s.replace("ラブライブ！シリーズ オフィシャルカードゲーム ", "")
    s = re.sub(r"\[特典あり\]", "", s)
    s = re.sub(r"\[\d{4}/\d{2}\]\s*$", "", s)      # [2602/28] 発売日
    s = re.sub(r"\[\d{2}/\d{2}\]\s*$", "", s)      # [11/22]
    s = re.sub(r"\s+", " ", s).strip()
    return s


def parse_clabo_boxes_html(page_html):
    """未開封BOX・スタートデッキ等を抽出する (実HTML検証済み 2026-12-05)。

    対象: 商品名に [新品ボックス] を含むもの、および
    スタートデッキ／Anniversaryデッキ。書籍・サプライは除外。
    キーは店舗商品ID (box-<id>)。在庫は「在庫数N」「在庫なし」
    「受付中」(予約・在庫数不明 → None) の3形。
    """
    rows = []
    for block in re.split(r'<li class="list_item_cell', page_html)[1:]:
        name_m = re.search(r'goods_name">(.*?)</span>', block, re.S)
        if not name_m:
            continue
        raw_name = html_mod.unescape(
            re.sub(r"<[^>]+>", "", name_m.group(1))).strip()
        if "【ラブカ】" in raw_name:
            continue
        if "[新品ボックス]" in raw_name:
            kind = "BOX"
        elif "スタートデッキ" in raw_name or "Anniversaryデッキ" in raw_name:
            kind = "デッキ"
        else:
            continue
        pid_m = re.search(r"/product/(\d+)", block)
        if not pid_m:
            continue
        text = re.sub(r"<[^>]+>", " ", block)
        text = re.sub(r"\s+", " ", html_mod.unescape(text)).strip()
        price_m = re.search(r"([\d,]+)\s?円\s*\(税込\)", text)
        if not price_m:
            continue
        stock_m = re.search(r"在庫数(\d+)", text)
        if stock_m:
            stock = int(stock_m.group(1))
        elif "在庫なし" in text:
            stock = 0
        else:
            stock = None  # 受付中など
        rows.append({
            "code": "box-" + pid_m.group(1),
            "name": clean_box_name(raw_name),
            "kind": kind,
            "price": int(price_m.group(1).replace(",", "")),
            "stock": stock,
            "image_url": extract_image_url(block),
        })
    return rows


class ClaboBlocked(Exception):
    def __init__(self, page, code, reason, rows, box_rows):
        super().__init__("HTTP %d at page %d" % (code, page))
        self.page = page
        self.code = code
        self.reason = reason
        self.rows = rows
        self.box_rows = box_rows


def _clabo_page_key(page_html):
    rows = parse_clabo_html(page_html)
    if rows:
        return rows[0]["code"]
    boxes = parse_clabo_boxes_html(page_html)
    return boxes[0]["code"] if boxes else None


def _kaitori_page_key(page_html):
    rows = parse_kaitori_html(page_html)
    return rows[0]["code"] if rows else None


def iter_list_pages(url_base, raw_dir, has_content=None, page_key=None):
    """一覧の全ページを (ページ番号, HTML) で順に yield する。

    ページ数は総件数表示に依存しない（2026-12-06 の事故対策：
    総件数パースが表示件数セレクタの「60件」にマッチし total=60→
    1ページだけ取得して在庫変化63件を取りこぼした）。
    1ページ目のページネーションリンク (page=N) の最大値を上限とし、
    リンクが無い場合は「1ページ目と同一内容（巻き戻し）」または
    has_content が False を返すページで止める。
    取得したHTMLは raw_dir に page-NN.html として保存する。
    HTTPエラー時は ClaboBlocked(行なし) を送出する。
    """
    os.makedirs(raw_dir, exist_ok=True)
    try:
        first = fetch_curl(url_base + "?num=120&page=1")
    except urllib.error.HTTPError as e:
        raise ClaboBlocked(1, e.code, e.reason, [], [])
    with open(os.path.join(raw_dir, "page-01.html"), "w",
              encoding="utf-8") as f:
        f.write(first)
    yield 1, first
    # ページャの href は & が &amp; にエスケープされるため [?&;] で受ける
    page_nums = [int(x) for x in
                 re.findall(r'href="[^"]*[?&;]page=(\d+)', first)]
    max_page = max(page_nums) if page_nums else None
    first_key = page_key(first) if page_key is not None else None
    p = 2
    while p <= 80:  # ハードキャップ（巻き戻し検出が効かない場合の保険）
        if max_page is not None and p > max_page:
            break
        time.sleep(7)  # 実証済みの間隔。詰めると403になる
        try:
            page_html = fetch_curl(url_base + "?num=120&page=" + str(p))
        except urllib.error.HTTPError as e:
            raise ClaboBlocked(p, e.code, e.reason, [], [])
        if page_html == first:
            break  # 範囲外ページは1ページ目に巻き戻る
        if first_key is not None and page_key(page_html) == first_key:
            break  # 埋め込み時刻だけが違う巻き戻しページも先頭コードで検出
        if has_content is not None and not has_content(page_html):
            break  # 商品が無いページに到達
        with open(os.path.join(raw_dir, "page-%02d.html" % p), "w",
                  encoding="utf-8") as f:
            f.write(page_html)
        yield p, page_html
        p += 1


def collect_clabo_direct(today):
    raw_dir = os.path.join(BASE, "data", "raw", "clabo", today)
    rows, box_rows = [], []
    pages = 0
    try:
        for p, page_html in iter_list_pages(
                CLABO_LIST, raw_dir,
                has_content=lambda h: bool(parse_clabo_html(h)
                                           or parse_clabo_boxes_html(h)),
                page_key=_clabo_page_key):
            page_rows = parse_clabo_html(page_html)
            page_boxes = parse_clabo_boxes_html(page_html)
            rows += page_rows
            box_rows += page_boxes
            pages = p
            print("clabo: page %d rows=+%d cum=%d boxes=%d"
                  % (p, len(page_rows), len(rows), len(box_rows)),
                  flush=True)
    except ClaboBlocked as e:
        raise ClaboBlocked(e.page, e.code, e.reason, rows, box_rows)
    return rows, box_rows, pages


def collect_kaitori_direct(today):
    raw_dir = os.path.join(BASE, "data", "raw", "kaitori", today)
    rows = []
    try:
        for p, page_html in iter_list_pages(
                KAITORI_LIST, raw_dir,
                has_content=lambda h: bool(parse_kaitori_html(h)),
                page_key=_kaitori_page_key):
            page_rows = parse_kaitori_html(page_html)
            rows += page_rows
            print("kaitori: page %d rows=+%d cum=%d"
                  % (p, len(page_rows), len(rows)), flush=True)
    except ClaboBlocked as e:
        raise ClaboBlocked(e.page, e.code, e.reason, rows, [])
    return rows


def collect_clabo_from_dir(d):
    rows, box_rows = [], []
    for fn in sorted(os.listdir(d)):
        path = os.path.join(d, fn)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="ignore") as f:
            content = f.read()
        if fn.endswith(".html"):
            rows += parse_clabo_html(content)
            box_rows += parse_clabo_boxes_html(content)
        elif fn.endswith(".txt"):
            rows += parse_clabo_text(content)
    return rows, box_rows


SCHEMA = """
CREATE TABLE IF NOT EXISTS cards (
  code TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  rarity TEXT,
  series TEXT,
  product TEXT,
  pack TEXT,
  first_seen TEXT NOT NULL,
  last_seen TEXT NOT NULL,
  image_url TEXT
);
CREATE TABLE IF NOT EXISTS prices (
  code TEXT NOT NULL,
  source TEXT NOT NULL,
  date TEXT NOT NULL,
  price INTEGER,
  stock INTEGER,
  PRIMARY KEY (code, source, date)
);
CREATE TABLE IF NOT EXISTS boxes (
  code TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  kind TEXT NOT NULL,
  first_seen TEXT NOT NULL,
  last_seen TEXT NOT NULL,
  image_url TEXT
);
CREATE TABLE IF NOT EXISTS furima_stats (
  code TEXT NOT NULL,
  date TEXT NOT NULL,
  mean INTEGER,
  median INTEGER,
  count INTEGER NOT NULL,
  PRIMARY KEY (code, date)
);
CREATE TABLE IF NOT EXISTS runs (
  date TEXT NOT NULL,
  source TEXT NOT NULL,
  fetched INTEGER NOT NULL,
  stored INTEGER NOT NULL,
  note TEXT,
  PRIMARY KEY (date, source)
);
"""


def migrate(conn):
    """既存DBへの image_url 列追加（CREATE TABLE IF NOT EXISTS では
    既存テーブルに列が増えないため、明示的に ALTER する）。"""
    for table in ("cards", "boxes"):
        cols = [r[1] for r in conn.execute(
            "PRAGMA table_info(%s)" % table)]
        if cols and "image_url" not in cols:
            conn.execute(
                "ALTER TABLE %s ADD COLUMN image_url TEXT" % table)
    conn.commit()


def runs_note(conn, source, today, fetched, unique, extra=""):
    """runs.note を組み立てる。fetched が前回 (前日まで) の半分未満に
    激減していたら警告を残す（2026-12-06 の1ページだけ取得事故の
    再発検知。警告は stderr にも出す）。"""
    note = "unique=" + str(unique)
    if extra:
        note += " " + extra
    prev = conn.execute(
        "SELECT fetched FROM runs WHERE source = ? AND date < ? "
        "ORDER BY date DESC LIMIT 1", (source, today)).fetchone()
    if prev and prev[0] and fetched < prev[0] * 0.5:
        note += " WARN_FETCHED_DROP prev=%d" % prev[0]
        print("WARNING: %s fetched dropped sharply: prev=%d now=%d"
              % (source, prev[0], fetched), file=sys.stderr)
    return note


def drop_shared_images(by_code, source):
    """同一ラン内で3件以上の別カードが同じ画像URLを使っていたら、
    汎用画像（裏面写真の使い回し等）とみなして落とす。

    2026-12-06 の実画像監査で、裏面写真ファイルが複数カードに
    使い回されていたのが裏面混入の主経路だったための対策。
    表面画像はカードごとに別ファイルが原則なので、3件以上の
    共有は表面では起こらない。
    """
    counts = {}
    for r in by_code.values():
        if r.get("image_url"):
            counts[r["image_url"]] = counts.get(r["image_url"], 0) + 1
    for url, n in counts.items():
        if n >= 3:
            print("WARNING: %s image shared by %d cards, dropped: %s"
                  % (source, n, url), file=sys.stderr)
            for r in by_code.values():
                if r.get("image_url") == url:
                    r["image_url"] = None


# 同一型番・同一レアリティの仕様バリアント（PDCA 2026-12-17 横展開監査）。
# プレミアムブースター PB1 の SRE 6種（PL!SP-PB1-038〜043-SRE）は
# 星柄加工／マル柄加工の2仕様が同一 code で販売・買取とも別価格
# （買取 星柄 ¥1,500〜2,200 / マル柄 ¥300〜800）なのに、code 主キーで
# 1件に潰れ、価格履歴が混線していた。同定キーは code＋仕様マーカーの
# 複合キーとし、既知マーカーは _p1/_p2 を code 末尾に付けて分離する。
# マーカー→接尾辞は出現有無に依らない固定対応（片方だけのランでも
# 同じ code になる）。未知の名前違い衝突は自動分離せず（出典側の
# 型番誤記を別カード化しないため）、衝突として集計・警告・runs 記録する。
VARIANT_MARKERS = {"星柄加工": "_p1", "マル柄加工": "_p2"}
_VARIANT_RE = re.compile(r"[（(]([^（()）]*加工)[）)]\s*$")


def variant_code(code, name):
    """名前末尾の既知仕様マーカー（星柄加工等）があれば code に
    _p1/_p2 を付けた複合キーを返す。無ければ code のまま。"""
    if re.search(r"_p\d+$", code):
        return code
    m = _VARIANT_RE.search(unicodedata.normalize("NFKC", name or ""))
    if m and m.group(1) in VARIANT_MARKERS:
        return code + VARIANT_MARKERS[m.group(1)]
    return code


def _collision_key_name(name):
    s = unicodedata.normalize("NFKC", name or "")
    return re.sub(r"\s+", "", s)


def detect_collisions(rows, source):
    """同一 code（バリアント分離後）に名前違い、または同名で価格違いの
    行が複数ある衝突を集計し、stderr 警告＋runs 用の要約文字列を返す。
    無言で上書きしないための検出（分離は既知マーカーのみ）。"""
    groups = {}
    for r in rows:
        groups.setdefault(r["code"], []).append(r)
    hits = []
    for code, rs in sorted(groups.items()):
        if len(rs) < 2:
            continue
        names = {_collision_key_name(r["name"]) for r in rs}
        prices = {r["price"] for r in rs if r.get("price") is not None}
        if len(names) > 1 or len(prices) > 1:
            detail = "/".join(
                "%s:%s" % (r["name"], r.get("price")) for r in rs)
            hits.append("%s[%s]" % (code, detail))
    for h in hits[:20]:
        print("WARNING: %s code collision (same code, different "
              "name/price): %s" % (source, h), file=sys.stderr)
    if not hits:
        return ""
    return "collisions=%d %s" % (len(hits), " ".join(hits[:10]))


def store(conn, rows, source, today):
    # 仕様バリアントを複合キーへ分離してから衝突検出・重複除去する
    rows = [dict(r, code=variant_code(r["code"], r["name"]))
            for r in rows]
    collision_note = detect_collisions(rows, source)
    # 両バリアントが揃ったランでは、旧・潰れた素 code の行（混線した
    # 価格履歴ごと）を置換として除去する。片方だけのランでは消さない
    # （代替データが無い状態でページを消さないため）。
    present = {r["code"] for r in rows}
    replaced = []
    for code in sorted(present):
        m = re.match(r"^(.+)_p1$", code)
        if m and (m.group(1) + "_p2") in present \
                and m.group(1) not in present:
            base = m.group(1)
            cur = conn.execute(
                "DELETE FROM cards WHERE code = ?", (base,))
            if cur.rowcount:
                conn.execute(
                    "DELETE FROM prices WHERE code = ?", (base,))
                try:
                    conn.execute(
                        "DELETE FROM furima_stats WHERE code = ?",
                        (base,))
                except Exception:
                    pass
                replaced.append(base)
                print("WARNING: %s legacy collapsed variant replaced: "
                      "%s -> %s_p1/%s_p2" % (source, base, base, base),
                      file=sys.stderr)
    if replaced:
        collision_note = (collision_note + " " if collision_note else "") \
            + "variant_split_replaced=%d %s" % (
                len(replaced), ",".join(replaced))
    by_code = {}
    for r in rows:
        cur = by_code.get(r["code"])
        if cur is None:
            by_code[r["code"]] = r
        else:
            def score(x):
                return (x["price"] is not None, (x["stock"] or 0) > 0)
            if score(r) > score(cur):
                if not r.get("image_url") and cur.get("image_url"):
                    r = dict(r, image_url=cur["image_url"])
                by_code[r["code"]] = r
            elif not cur.get("image_url") and r.get("image_url"):
                cur["image_url"] = r["image_url"]
    drop_shared_images(by_code, source)
    stored = 0
    for r in by_code.values():
        # image_url が '/assets/%' のものは自前配信画像（公式カード
        # リストから取得しリポジトリ同梱した表面画像）で、収集側では
        # 絶対に上書きしない（CASE の先頭で保持）。
        # image_url の CASE にある hex パターンは、既存画像が
        # 「差し替え可能な質の悪い画像」のときにだけ新しいURLを
        # 優先させるためのもの: 534f...=SOLD OUT スタンプ入り、
        # 6c6c...=裏面汎用 llocg0000.jpg、/_/0031...=ファイル名が
        # 空の NO IMAGE プレースホルダURL（末尾まで完全一致）。
        # 追加の CASE: 既存画像が買取サイト（c-labo-kaitori）の
        # URL の場合は、買取以外のソースが画像を持ってきたときに
        # 差し替える（2026-12-06 の買取画像固定バグの自己修復用。
        # 買取収集は画像を一切持ってこないため excluded が買取
        # URL になることはない）。
        conn.execute(
            """INSERT INTO cards (code, name, rarity, series, product, pack,
                                  first_seen, last_seen, image_url)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(code) DO UPDATE SET
                 name = excluded.name,
                 rarity = COALESCE(excluded.rarity, cards.rarity),
                 pack = CASE WHEN excluded.pack != '' THEN excluded.pack
                             ELSE cards.pack END,
                 last_seen = excluded.last_seen,
                 image_url = CASE
                   WHEN cards.image_url LIKE '/assets/%'
                     THEN cards.image_url
                   WHEN cards.image_url LIKE '%534f4c44204f5554%'
                     OR cards.image_url LIKE '%6c6c6f63673030302e6a7067%'
                     OR cards.image_url LIKE '%/_/003136300000740066.jpg'
                     THEN COALESCE(excluded.image_url, cards.image_url)
                   WHEN cards.image_url LIKE '%c-labo-kaitori%'
                     AND excluded.image_url IS NOT NULL
                     AND excluded.image_url NOT LIKE '%c-labo-kaitori%'
                     THEN excluded.image_url
                   ELSE COALESCE(cards.image_url, excluded.image_url)
                 END""",
            (r["code"], r["name"], r["rarity"], r["series"], r["product"],
             r["pack"], today, today, r.get("image_url")))
        if r["price"] is None and source != "clabo":
            continue
        # clabo は価格 None（在庫0＝販売なし）も状態変化として記録
        # する。前回と (価格, 在庫) が同一なら下の比較でスキップ。
        prev = conn.execute(
            """SELECT price, stock FROM prices
               WHERE code = ? AND source = ? ORDER BY date DESC LIMIT 1""",
            (r["code"], source)).fetchone()
        if prev and prev[0] == r["price"] and prev[1] == r["stock"]:
            continue
        conn.execute(
            """INSERT OR REPLACE INTO prices (code, source, date, price, stock)
               VALUES (?, ?, ?, ?, ?)""",
            (r["code"], source, today, r["price"], r["stock"]))
        stored += 1
    conn.execute(
        """INSERT INTO runs (date, source, fetched, stored, note)
           VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(date, source) DO UPDATE SET
             fetched = excluded.fetched,
             stored = MAX(runs.stored, excluded.stored),
             note = excluded.note""",
        (today, source, len(rows), stored,
         runs_note(conn, source, today, len(rows), len(by_code),
                   collision_note)))
    conn.commit()
    return len(by_code), stored


def store_boxes(conn, rows, today):
    """未開封BOX・デッキを boxes テーブル＋prices(source=clabo-box) へ。"""
    by_code = {}
    for r in rows:
        cur = by_code.get(r["code"])
        if cur and not r.get("image_url") and cur.get("image_url"):
            r = dict(r, image_url=cur["image_url"])
        by_code[r["code"]] = r
    drop_shared_images(by_code, "clabo-box")
    stored = 0
    for r in by_code.values():
        conn.execute(
            """INSERT INTO boxes (code, name, kind, first_seen, last_seen,
                                  image_url)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(code) DO UPDATE SET
                 name = excluded.name, kind = excluded.kind,
                 last_seen = excluded.last_seen,
                 image_url = CASE
                   WHEN boxes.image_url LIKE '/assets/%'
                     THEN boxes.image_url
                   WHEN boxes.image_url LIKE '%534f4c44204f5554%'
                     OR boxes.image_url LIKE '%6c6c6f63673030302e6a7067%'
                     OR boxes.image_url LIKE '%/_/003136300000740066.jpg'
                     THEN COALESCE(excluded.image_url, boxes.image_url)
                   ELSE COALESCE(boxes.image_url, excluded.image_url)
                 END""",
            (r["code"], r["name"], r["kind"], today, today,
             r.get("image_url")))
        prev = conn.execute(
            """SELECT price, stock FROM prices
               WHERE code = ? AND source = 'clabo-box'
               ORDER BY date DESC LIMIT 1""",
            (r["code"],)).fetchone()
        if prev and prev[0] == r["price"] and prev[1] == r["stock"]:
            continue
        conn.execute(
            """INSERT OR REPLACE INTO prices (code, source, date, price, stock)
               VALUES (?, 'clabo-box', ?, ?, ?)""",
            (r["code"], today, r["price"], r["stock"]))
        stored += 1
    conn.execute(
        """INSERT INTO runs (date, source, fetched, stored, note)
           VALUES (?, 'clabo-box', ?, ?, ?)
           ON CONFLICT(date, source) DO UPDATE SET
             fetched = excluded.fetched,
             stored = MAX(runs.stored, excluded.stored),
             note = excluded.note""",
        (today, len(rows), stored,
         runs_note(conn, "clabo-box", today, len(rows), len(by_code))))
    conn.commit()
    return len(by_code), stored


# ---------- Yahoo!フリマ ----------
def furima_search(keyword, state):
    """検索1ページ目（最大100件）の出品 [(id, title, price)]。

    検索結果ページのHTMLに検索APIレスポンスJSONが埋め込まれて
    いるため、それを抽出する（アイカツ観測所で実証済みの方式）。
    ヒット0件は HTTP 404 で返るため、出品なしとして [] を返す。
    429 はバックオフ (60→180→420秒) で最大3回リトライし、
    それでも駄目なら例外を送出する（呼び出し側でそのクエリを
    失敗として記録し、収集自体は継続する）。
    """
    url = FURIMA_SEARCH + urllib.parse.quote(keyword)
    attempt = 0
    while True:
        req = urllib.request.Request(url, headers={
            "User-Agent": UA, "Accept-Language": "ja"})
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                h = r.read().decode("utf-8", errors="ignore")
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return []
            if e.code == 429 and attempt < len(FURIMA_BACKOFFS):
                wait = FURIMA_BACKOFFS[attempt]
                attempt += 1
                state["rate_limited"] += 1
                print("furima: 429 for %r, backoff %ds (retry %d/%d)"
                      % (keyword, wait, attempt, len(FURIMA_BACKOFFS)),
                      file=sys.stderr, flush=True)
                time.sleep(wait)
                continue
            raise
    items = {}
    for im in re.finditer(
            r'\{"id":"(z\d+)","title":"((?:[^"\\]|\\.)*)","price":(\d+)', h):
        title = im.group(2)
        if "\\u" in title:
            title = title.encode().decode("unicode_escape", errors="ignore")
        items[im.group(1)] = (title, int(im.group(3)))
    return [(i, t, p) for i, (t, p) in items.items()]


def furima_search_name(name):
    """フリマ検索・照合用のカード名。装飾を落とす:
    「エネルギーカード［澁谷かのん］（ピンク箔押し）」→「澁谷かのん」。
    末尾の（…）注記と空白も除く。"""
    m = re.search(r"［([^］]+)］", name)
    if m:
        name = m.group(1)
    else:
        name = re.sub(r"（[^）]*）\s*$", "", name)
    return re.sub(r"\s+", "", name)


def furima_query(card):
    """検索クエリは「カード名 弾-番号」（例: 優木せつ菜 bp7-e03）。

    型番フル表記は出品者によって「!」の有無が揺れ、フリマ検索は
    表記が一致したものしか当たらない（実測: PL!N表記のタイトルは
    PLINクエリで404、逆も同様）。揺れない部分（弾-番号）で広く
    拾い、同定は furima_stats_for の型番照合で行う。
    """
    parts = card["code"].split("-")
    frag = (parts[1] + "-" + parts[2]).lower() if len(parts) >= 3 else ""
    return (furima_search_name(card["name"]) + " " + frag).strip()


def _furima_norm(s):
    """型番照合用の正規化: NFKC＋大文字化し、「!」と空白・
    ハイフンを除く。日本語文字は区切りとして残る。"""
    s = unicodedata.normalize("NFKC", s or "").upper().replace("!", "")
    return re.sub(r"[\s\-‐]+", "", s)


_ALNUM_PLUS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789+")


def _furima_contains(text_norm, pat_norm):
    """正規化済みタイトルに正規化済み型番パターンが含まれ、直後が
    英数字・「+」でないこと（SEC と SECE、PR と PR+ のような
    レアリティの前方一致を別カードと誤認しないため）。"""
    i = text_norm.find(pat_norm)
    while i != -1:
        after = text_norm[i + len(pat_norm): i + len(pat_norm) + 1]
        if after not in _ALNUM_PLUS:
            return True
        i = text_norm.find(pat_norm, i + 1)
    return False


FURIMA_SET_WORDS = ("セット", "一式", "コンプリート", "まとめ売り", "まとめ")


def furima_stats_for(items, card):
    """検索結果から対象カードの出品を同定し、統計を返す。

    同定は2段:
    - 強: タイトルに型番フル表記（シリーズ込み。「!」有無・大小は
      正規化で吸収）が含まれる
    - 弱: タイトルに「弾+番号+レアリティ」の部分表記とカード名が
      含まれる（出品者がシリーズ接頭辞を省略する表記向け。名前が
      シリーズを事実上特定するため併用できる）
    セット売りと PSA 等の鑑定品は相場が別物なので除外する。
    戻り値: (mean, median, count) / 出品なしは None。
    """
    full = _furima_norm(card["code"])
    parts = card["code"].split("-")
    weak = None
    if card["rarity"] and len(parts) >= 4:
        weak = _furima_norm(parts[1] + parts[2] + card["rarity"])
    name_norm = _furima_norm(furima_search_name(card["name"]))
    # 仕様バリアント（星柄/マル柄加工）は型番が同一のため、出品
    # タイトルに仕様表記が無いものはどちらの相場か同定できない。
    _vm = _VARIANT_RE.search(
        unicodedata.normalize("NFKC", card["name"] or ""))
    variant_word = _vm.group(1).replace("加工", "") if _vm else None
    sel = []
    for _id, title, price in items:
        t = unicodedata.normalize("NFKC", title)
        if variant_word and variant_word not in t:
            continue
        if any(w in t for w in FURIMA_SET_WORDS):
            continue
        if "PSA" in t.upper():
            continue
        tn = _furima_norm(title)
        if _furima_contains(tn, full):
            sel.append(price)
        elif weak and _furima_contains(tn, weak) and name_norm in tn:
            sel.append(price)
    if not sel:
        return None
    return (round(statistics.mean(sel)), int(statistics.median(sel)),
            len(sel))


def store_furima_stat(conn, code, today, mean, median, count):
    """フリマ統計を「変わった日だけ記録」。記録したら True。"""
    prev = conn.execute(
        """SELECT mean, median, count FROM furima_stats
           WHERE code = ? ORDER BY date DESC LIMIT 1""",
        (code,)).fetchone()
    if prev and tuple(prev) == (mean, median, count):
        return False
    conn.execute(
        """INSERT OR REPLACE INTO furima_stats
           (code, date, mean, median, count) VALUES (?, ?, ?, ?, ?)""",
        (code, today, mean, median, count))
    return True


def furima_targets(conn):
    """フリマ収集の対象カードを現在価格の降順で返す。

    対象は生成器の公開対象（PUBLIC_RARITIES ∪ 現在価格5,000円
    以上）のうち、現在価格（販売価格優先、無ければ買取目安）が
    FURIMA_MIN_PRICE 以上のもの。根拠は STATUS.md の設計記録。
    """
    latest = {}
    for code, source, price in conn.execute(
            "SELECT code, source, price FROM prices "
            "ORDER BY code, source, date"):
        latest[(code, source)] = price
    cur = conn.execute("SELECT * FROM cards")
    cols = [d[0] for d in cur.description]
    out = []
    for row in cur.fetchall():
        c = dict(zip(cols, row))
        price = latest.get((c["code"], "clabo"))
        if price is None:
            price = latest.get((c["code"], "pricebase"))
        price = price or 0
        if (c["rarity"] in PUBLIC_RARITIES or price >= 5000) \
                and price >= FURIMA_MIN_PRICE:
            c["_cur"] = price
            out.append(c)
    out.sort(key=lambda c: -c["_cur"])
    return out


def collect_furima(today, conn, limit=None, interval=FURIMA_INTERVAL,
                   budget=FURIMA_BUDGET_SEC):
    """対象カードについて Yahoo!フリマを検索し相場統計を記録する。

    同一クエリ（同名・同弾番号でレアリティ違い）は1リクエストに
    まとめ、レアリティは照合側で分離する。クエリ失敗時はその
    カードの統計を更新しない（前回値を保持。「出品なし」の誤記録
    を防ぐ）。budget 秒を超えたら新規クエリを開始しない。
    """
    targets = furima_targets(conn)
    groups = {}
    for c in targets:
        groups.setdefault(furima_query(c), []).append(c)
    queries = sorted(groups, key=lambda q: -groups[q][0]["_cur"])
    if limit:
        queries = queries[:limit]
    # 同日再実行時のレジューム: 今日ぶんの統計が全カードそろって
    # いるクエリは再検索しない（クエリ単位でコミットしているため、
    # 途中終了しても続きから再開できる）。
    done_today = {r[0] for r in conn.execute(
        "SELECT code FROM furima_stats WHERE date = ?", (today,))}
    resumed = 0
    if done_today:
        kept = []
        for q in queries:
            if all(c["code"] in done_today for c in groups[q]):
                resumed += 1
            else:
                kept.append(q)
        queries = kept
    print("furima: %d cards -> %d unique queries (interval %.1fs, "
          "budget %ds, resumed %d)"
          % (len(targets), len(queries) + resumed, interval, budget,
             resumed), flush=True)
    state = {"rate_limited": 0}
    stored = 0
    with_price = 0
    errors = 0
    done = 0
    started = time.time()
    for i, q in enumerate(queries):
        if i > 0 and time.time() - started > budget:
            print("furima: budget %ds exceeded, stop at %d/%d queries"
                  % (budget, i, len(queries)), flush=True)
            break
        try:
            items = furima_search(q, state)
        except Exception as e:
            print("furima: query %r FAILED %s" % (q, e), file=sys.stderr,
                  flush=True)
            errors += 1
            items = None
        if items is not None:
            for c in groups[q]:
                st = furima_stats_for(items, c)
                if st is None:
                    mean = median = None
                    count = 0
                else:
                    mean, median, count = st
                    with_price += 1
                if store_furima_stat(conn, c["code"], today,
                                     mean, median, count):
                    stored += 1
            conn.commit()
        done = i + 1
        if done % 25 == 0:
            print("furima: %d/%d queries done (with_price=%d stored=%d "
                  "errors=%d 429s=%d)"
                  % (done, len(queries), with_price, stored, errors,
                     state["rate_limited"]), flush=True)
        if i + 1 < len(queries):
            time.sleep(interval)
    note = ("cards=%d with_price=%d errors=%d rate_limited=%d "
            "interval=%.1fs done=%d/%d resumed=%d"
            % (len(targets), with_price, errors, state["rate_limited"],
               interval, done, len(queries), resumed))
    conn.execute(
        """INSERT INTO runs (date, source, fetched, stored, note)
           VALUES (?, 'furima', ?, ?, ?)
           ON CONFLICT(date, source) DO UPDATE SET
             fetched = excluded.fetched,
             stored = MAX(runs.stored, excluded.stored),
             note = excluded.note""",
        (today, done, stored, note))
    conn.commit()
    print("furima: done %s" % note, flush=True)
    return with_price


# ---------- ドラゴンスター ネット買取 ----------
def _dragonstar_row(raw_name, price):
    """商品タイトル「カード名(型番) | レアリティ | …」と価格から
    収集行を作る。型番が解釈できないものは捨てる。"""
    if price is None:
        return None
    try:
        price = int(str(price).replace(",", ""))
    except (TypeError, ValueError):
        return None
    m = re.search(r"\(([^)]+)\)", raw_name or "")
    if not m:
        return None
    parsed = parse_code(m.group(1))
    if not parsed:
        return None
    code, series, product, rarity = parsed
    name = (raw_name or "")[:m.start()].strip()
    name = re.sub(r"^ラブライブ！オフィシャルカードゲーム\s*", "", name)
    if any(k in name for k in CLABO_EXCLUDE):
        return None
    return {"code": code, "name": name, "rarity": rarity,
            "series": series, "product": product, "pack": "",
            "price": price, "stock": None}


def parse_dragonstar_buy_html(page_html):
    """ネット買取の一覧ページから買取価格行を抽出する。

    商品ページには JSON-LD (Product / offers.price) が埋め込まれ、
    タイトルは「カード名(型番) | レアリティ | ドラゴンスター
    ネット買取」形式であることを検索キャッシュの実物で確認済み
    (2026-12-07)。まず JSON-LD を読み、取れなければタグを落とした
    テキストから「名前(型番)」＋直後の価格表記を拾う予備経路を使う。
    """
    rows = []
    seen = set()
    for m in re.finditer(
            r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',
            page_html, re.S):
        try:
            data = json.loads(m.group(1))
        except Exception:
            continue
        items = data if isinstance(data, list) else [data]
        for it in items:
            if not isinstance(it, dict) or it.get("@type") != "Product":
                continue
            offers = it.get("offers") or {}
            if isinstance(offers, list):
                offers = offers[0] if offers else {}
            row = _dragonstar_row(it.get("name"),
                                  offers.get("price"))
            if row and row["code"] not in seen:
                seen.add(row["code"])
                rows.append(row)
    if rows:
        return rows
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", page_html,
                  flags=re.S)
    text = re.sub(r"<[^>]+>", "\n", text)
    text = html_mod.unescape(text)
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for i, ln in enumerate(lines):
        if not re.search(r"\([^)]+\)", ln):
            continue
        price = None
        for ln2 in lines[i:i + 4]:
            pm = re.search(r"([\d,]+)\s*円", ln2)
            if pm:
                price = int(pm.group(1).replace(",", ""))
                break
        row = _dragonstar_row(ln, price)
        if row and row["code"] not in seen:
            seen.add(row["code"])
            rows.append(row)
    return rows


def _dragonstar_name_key(s):
    """名前照合用キー: NFKC化し、（…）注記と空白を落とす。"""
    s = unicodedata.normalize("NFKC", s or "")
    s = re.sub(r"（[^）]*）", "", s)
    return re.sub(r"\s+", "", s)


def _fetch_dragonstar(url):
    """カードラボで実証済みの curl（素のUA）を先に試し、駄目なら
    urllib（ブラウザ系ヘッダ）に切り替える。どちらも HTTP エラー
    なら最後の HTTPError を送出する。"""
    try:
        return fetch_curl(url)
    except urllib.error.HTTPError:
        return fetch(url)


def collect_dragonstar(today, conn):
    """ドラゴンスター ネット買取の買取価格を、DB に既にある
    カード分だけ取り込む（型番＋レアリティで同定し、カード名の
    照合も通ったものだけ。新規カードは作らない）。

    2026-12-07 時点では Cloudflare の JS チャレンジで 403 となり
    取得できない。403 の場合は runs に BLOCKED を記録して正常
    終了する（失敗分離。サイト側の制限が変われば自動で復活する）。
    """
    existing = {}
    for code, name, rarity, series, product, pack in conn.execute(
            "SELECT code, name, rarity, series, product, pack "
            "FROM cards"):
        existing[code] = {"name": name, "rarity": rarity,
                          "series": series, "product": product,
                          "pack": pack}
    rows = []
    last_err = None
    used_url = None
    for path_slug in DRAGONSTAR_BUY_PATHS:
        url = DRAGONSTAR_BUY_BASE + "/" + path_slug
        try:
            first = _fetch_dragonstar(url)
        except urllib.error.HTTPError as e:
            last_err = (url, e.code)
            print("dragonstar: HTTP %d at %s" % (e.code, url),
                  file=sys.stderr, flush=True)
            continue
        page_rows = parse_dragonstar_buy_html(first)
        rows += page_rows
        used_url = url
        # ページネーション (page=N) があれば上限まで辿る
        page_nums = [int(x) for x in re.findall(
            r'href="[^"]*[?&;]page=(\d+)', first)]
        max_page = max(page_nums) if page_nums else 1
        for p in range(2, min(max_page, 30) + 1):
            time.sleep(3)
            try:
                page_html = _fetch_dragonstar(url + "?page=" + str(p))
            except Exception as e:
                print("dragonstar: page %d failed %s" % (p, e),
                      file=sys.stderr, flush=True)
                break
            rows += parse_dragonstar_buy_html(page_html)
        if rows:
            break
    if not rows:
        if last_err is not None:
            url, code = last_err
            note = ("BLOCKED HTTP %d at %s unique=0"
                    % (code, url)) if code == 403 else (
                    "FAILED HTTP %d at %s unique=0" % (code, url))
        else:
            note = "NO PRODUCTS (title path candidates exhausted) unique=0"
        conn.execute(
            """INSERT OR REPLACE INTO runs
               (date, source, fetched, stored, note)
               VALUES (?, 'dragonstar', 0, 0, ?)""",
            (today, note))
        conn.commit()
        print("dragonstar: %s (recorded, skip)" % note, flush=True)
        return 0, 0
    matched = []
    rejected = 0
    for r in rows:
        card = existing.get(r["code"])
        if card is None:
            continue
        site_key = _dragonstar_name_key(r["name"])
        db_key = _dragonstar_name_key(card["name"])
        if site_key and site_key not in db_key and db_key not in site_key:
            rejected += 1
            print("dragonstar: name mismatch skip %s site=%r db=%r"
                  % (r["code"], r["name"], card["name"]),
                  file=sys.stderr, flush=True)
            continue
        matched.append({
            "code": r["code"], "name": card["name"],
            "rarity": card["rarity"], "series": card["series"],
            "product": card["product"], "pack": card["pack"],
            "price": r["price"], "stock": None})
    uniq, stored = store(conn, matched, "dragonstar", today)
    print("dragonstar: fetched=%d matched=%d name_rejected=%d "
          "stored=%d (%s)"
          % (len(rows), uniq, rejected, stored, used_url), flush=True)
    return uniq, stored



# ---------- 画像の全件自前配信 (selfhost_all, 2026-12-12 社長指示) ----------
# リモート画像を全件、自前サーバー配信へ切り替える。
# - 同定は複合キー: code 自体が型番+レアリティ(+パラレル/バリアント/
#   シリーズ)を含み、保存ファイル名は code の slug。型番単独では扱わない。
# - 取得元URLは収集時に商品ブロック/買取表の行(商品名+型番+レアリティ)
#   と紐付けてDBへ保存されたものだけを使う。同一URLを別名義
#   (名前・レアリティ違い)の複数カードが共有する場合は混線の疑いとして
#   載せず未取得に倒す。汎用画像・プレースホルダ・SOLD OUTスタンプも除外。
# - 解像度は落とさない。WebP quality=88 で圧縮のみ行う
#   (原画がWebPでそれより小さい場合は原画バイト列をそのまま使う)。
# - 保存は assets/card-img/<slug>.webp (バイナリ)。生成器が dist へ複写。
#   既存の <slug>.jpg.b64 自前画像はそのまま維持する。
# - 取得できないものは image_url を変えず未取得として件数・コードを記録する
#   (壊れたURLや他カード画像で埋めない。ランキングからは外さない)。
# - GitHub Actions では保存した画像をその場で commit/push する
#   (ワークフローの git add 対象外リポジトリでも翌日消えないため。
#   失敗しても収集・生成・デプロイは止めない)。

SELFHOST_KIND = "rabuka"
_CARD_IMG_DIR_ALL = os.path.join(BASE, "assets", "card-img")
_GENERIC_MARKERS = ("coming-soon", "coming_soon", "noimage", "no-image",
                    "no_image", "placeholder", "llocg0000")


def _slug_all(code):
    return re.sub(r"[^a-z0-9-]", "_", str(code).lower())


def _ensure_pillow():
    try:
        from PIL import Image  # noqa: F401
        return True
    except ImportError:
        pass
    # GitHub Actions (ラブカ) には Pillow が無いため、その場で入れる。
    import subprocess
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet",
                        "pillow"], timeout=300, check=True)
        from PIL import Image  # noqa: F401
        return True
    except Exception as e:
        print("selfhost_all: Pillow unavailable (%s), skipped" % e,
              file=sys.stderr)
        return False


def _selfhost_candidates(row):
    """row=(code,name,rarity,series,image_url,table) の候補URL列。"""
    code, name, rarity, series, url, table = row
    cands = []
    if SELFHOST_KIND == "horoka" and table == "cards":
        model = code.rsplit("-", 1)[0]
        off = official_candidate_url(series, model, rarity)
        if off:
            cands.append(off)
        if rarity == "P":
            cands.append("https://hololive-official-cardgame.com/"
                         "wp-content/images/cardlist/hPR/%s_P.png" % model)
        if url:
            cands.append(url)
        # 公式に無い分はカードラボ買取/販売のスタンプ無し版を試す
        nm = decoded_image_name(url) if url and "c-labo" in url else None
        if not nm and model and rarity:
            nm = "product/%s_%s.png" % (model, rarity)
        if nm:
            cands += kaitori_variant_urls(nm)[:1]
            cands += clabo_variant_urls(nm)[:1]
            d = direct_image_url(nm)
            if d:
                cands.append(d)
    elif SELFHOST_KIND == "aikatsu":
        if url:
            cands.append(url)
        # 画像なし/プレースホルダ時の公式候補 (旧シリーズ型番 NN-NN)
        parts = str(code).split("|")
        cc = parts[1] if len(parts) > 1 else ""
        if re.fullmatch(r"\d{2}-\d+", cc or ""):
            cands.append("https://card.aikatsu.net/cardlist/images/"
                         "cardlist/cardimg/%s.png" % cc)
    else:  # rabuka
        if url and "/_/" in url:
            nm = decoded_image_name(url)
            if nm:
                cands.append("https://www.c-labo-online.jp/data/c-labo/"
                             + nm)
        if url:
            cands.append(url)
    out = []
    for u in cands:
        if not u or u in out:
            continue
        low = u.lower()
        if any(m in low for m in _GENERIC_MARKERS):
            continue
        if "534f4c44204f5554" in low:  # SOLD OUT スタンプ入り
            continue
        out.append(u)
    return out


def _fetch_encode(task):
    """1件取得+圧縮。(row, status, payload) を返す。
    status: ok / unresolved / error。payload は ok 時 dict。"""
    row, cands = task
    code, name, rarity, series, url, table = row
    import hashlib
    import io
    last_status = None
    for cand in cands:
        try:
            req = urllib.request.Request(
                urllib.parse.quote(cand, safe=":/?&=%#"),
                headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = resp.read()
                last_status = resp.status
        except Exception as e:
            last_status = getattr(e, "code", None) or str(e)[:60]
            continue
        try:
            from PIL import Image
            im = Image.open(io.BytesIO(data))
            im.load()
        except Exception:
            last_status = "not-image"
            continue
        w, h = im.size
        if w < 150 or h < 150 or not (0.45 <= w / h <= 2.2):
            last_status = "bad-size %dx%d" % (w, h)
            continue
        digest = hashlib.sha256(data).hexdigest()
        if im.format == "WEBP" and len(data) <= 130000:
            return row, "ok", {"ext": "webp", "data": data, "w": w, "h": h,
                               "src": cand, "sha": digest,
                               "orig_bytes": len(data)}
        rgb = im.convert("RGB")
        if max(rgb.size) > 1200:
            # 巨大原画 (2756px等) のみ表示速度のため長辺1200pxへ。
            # 通常カード (〜640px) の解像度は落とさない。
            r = 1200 / max(rgb.size)
            rgb = rgb.resize((int(rgb.width * r), int(rgb.height * r)),
                             Image.LANCZOS)
        buf = io.BytesIO()
        rgb.save(buf, "WEBP", quality=88, method=4)
        enc = buf.getvalue()
        return row, "ok", {"ext": "webp", "data": enc, "w": w, "h": h,
                           "src": cand, "sha": digest,
                           "orig_bytes": len(data)}
    return row, "unresolved", {"last": last_status, "cands": cands}


def _git_commit_assets():
    """Actions 上で assets/card-img の新規画像を commit/push する。"""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    if os.environ.get("SELFHOST_NO_GIT_COMMIT"):
        return
    import subprocess

    def run(*a):
        return subprocess.run(a, cwd=BASE, capture_output=True,
                              text=True, timeout=1800)
    try:
        run("git", "config", "user.name", "github-actions[bot]")
        run("git", "config", "user.email",
            "41898282+github-actions[bot]@users.noreply.github.com")
        run("git", "add", "assets/card-img")
        if run("git", "diff", "--cached", "--quiet").returncode == 0:
            return
        r = run("git", "commit", "-m",
                "selfhost card images (auto)")
        if r.returncode != 0:
            print("selfhost_all: git commit failed: %s"
                  % (r.stdout + r.stderr)[-500:], file=sys.stderr)
            return
        run("git", "pull", "--rebase", "origin", "main")
        r = run("git", "push", "origin", "HEAD:main")
        print("selfhost_all: git push assets rc=%d" % r.returncode,
              flush=True)
        if r.returncode != 0:
            print((r.stdout + r.stderr)[-500:], file=sys.stderr)
    except Exception as e:
        print("selfhost_all: git commit/push failed (%s)" % e,
              file=sys.stderr)


def selfhost_all(conn, today):
    if not _ensure_pillow():
        return 0
    limit = int(os.environ.get("SELFHOST_LIMIT") or 0)
    if not limit and os.environ.get("GITHUB_ACTIONS") == "true":
        # 初回一括で日次ジョブをタイムアウトさせないための上限。
        # 残りは翌日以降の実行で続きから取得する (取得済みは kept)。
        limit = 1600
    workers = int(os.environ.get("SELFHOST_WORKERS") or 6)
    rows = []
    for code, name, rarity, series, url in conn.execute(
            "SELECT code, name, rarity, %s, image_url FROM cards "
            "ORDER BY (SELECT MAX(price) FROM prices "
            "WHERE prices.code = cards.code) DESC"
            % ("series" if SELFHOST_KIND != "aikatsu" else "series")):
        rows.append((code, name, rarity, series, url, "cards"))
    if SELFHOST_KIND != "aikatsu":
        for code, name, url in conn.execute(
                "SELECT code, name, image_url FROM boxes"):
            rows.append((code, name, None, None, url, "boxes"))
    # 同一URLを別名義で共有するものは混線疑いとして除外。ただし
    # 仕様バリアント（code+_p1/_p2）は店舗が同一画像ファイルを使う
    # ため、素 code が同じ共有は混線とみなさない（2026-12-17）。
    by_url = {}
    for r in rows:
        if r[4] and r[4].startswith("http"):
            by_url.setdefault(r[4], set()).add(
                (re.sub(r"_p\d+$", "", r[0]), r[2]))
    shared_bad = {u for u, s in by_url.items() if len(s) > 1}
    tasks = []
    kept = 0
    for r in rows:
        code, name, rarity, series, url, table = r
        slug = _slug_all(code)
        if url and url.startswith("/assets/"):
            # 既存自前画像: ファイル実在を確認できれば維持。
            # 実在しなければ再取得対象に回す (候補は公式等から再構成)。
            fn = os.path.join(_CARD_IMG_DIR_ALL,
                              url.rsplit("/", 1)[-1])
            if os.path.exists(fn) or os.path.exists(fn + ".b64"):
                kept += 1
                continue
            r = (code, name, rarity, series, None, table)
        elif url in shared_bad:
            print("selfhost_all: shared-url skipped %s %s %s"
                  % (code, name, url), file=sys.stderr)
            continue
        cands = _selfhost_candidates(r)
        if SELFHOST_KIND == "aikatsu" and not cands:
            continue
        tasks.append((r, cands))
    if limit:
        tasks = tasks[:limit]
    print("selfhost_all: targets=%d kept=%d shared_bad=%d"
          % (len(tasks), kept, len(shared_bad)), flush=True)
    os.makedirs(_CARD_IMG_DIR_ALL, exist_ok=True)
    saved = unresolved = dup_hash = 0
    seen_hash = {}
    unresolved_list = []
    from concurrent.futures import ThreadPoolExecutor, as_completed
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(_fetch_encode, t) for t in tasks]
        for fut in as_completed(futs):
            row, status, payload = fut.result()
            code, name, rarity, series, url, table = row
            done += 1
            if status != "ok":
                unresolved += 1
                unresolved_list.append((code, name, rarity,
                                        payload.get("last")))
                continue
            prev = seen_hash.get(payload["sha"])
            base_code = re.sub(r"_p\d+$", "", code)
            if prev and prev != (base_code, rarity):
                dup_hash += 1
                unresolved += 1
                unresolved_list.append((code, name, rarity,
                                        "dup-hash with %s" % (prev,)))
                continue
            seen_hash[payload["sha"]] = (base_code, rarity)
            slug = _slug_all(code)
            path = os.path.join(_CARD_IMG_DIR_ALL,
                                slug + "." + payload["ext"])
            with open(path, "wb") as f:
                f.write(payload["data"])
            conn.execute(
                "UPDATE %s SET image_url = ? WHERE code = ?" % table,
                ("/assets/card-img/%s.%s" % (slug, payload["ext"]), code))
            saved += 1
            if saved % 100 == 0:
                conn.commit()
            if done % 500 == 0:
                print("selfhost_all: progress %d/%d saved=%d unresolved=%d"
                      % (done, len(tasks), saved, unresolved), flush=True)
    conn.commit()
    for code, name, rarity, why in unresolved_list[:50]:
        print("selfhost_all: unresolved %s %s %s (%s)"
              % (code, name, rarity, why), file=sys.stderr)
    note = ("saved=%d kept=%d unresolved=%d dup_hash=%d shared_bad=%d"
            % (saved, kept, unresolved, dup_hash, len(shared_bad)))
    try:
        conn.execute(
            """INSERT INTO runs (date, source, fetched, stored, note)
               VALUES (?, 'selfhost_all', ?, ?, ?)
               ON CONFLICT(date, source) DO UPDATE SET
                 fetched = excluded.fetched,
                 stored = excluded.stored, note = excluded.note""",
            (today, len(tasks), saved, note))
        conn.commit()
    except Exception:
        pass
    print("selfhost_all: " + note, flush=True)
    if saved:
        _git_commit_assets()
    return saved


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source",
                    choices=["pricebase", "kaitori", "clabo", "furima",
                             "dragonstar", "images", "selfhost", "all"])
    ap.add_argument("--furima-limit", type=int, default=None,
                    help="フリマ検索クエリ数の上限（テスト用）")
    ap.add_argument("--furima-interval", type=float,
                    default=FURIMA_INTERVAL)
    ap.add_argument("--furima-budget", type=int,
                    default=FURIMA_BUDGET_SEC,
                    help="フリマ収集の時間予算（秒）")
    ap.add_argument("--clabo-from-dir", default=None)
    ap.add_argument("--date", default=None)
    args = ap.parse_args()
    today = args.date or datetime.datetime.now(
        datetime.timezone(datetime.timedelta(hours=9))).strftime("%Y-%m-%d")

    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA)
    migrate(conn)

    failed = []
    if args.source in ("pricebase", "all"):
        try:
            rows = parse_pricebase(fetch(PRICEBASE_URL))
            uniq, stored = store(conn, rows, "pricebase", today)
            print("pricebase: fetched=%d unique=%d stored=%d"
                  % (len(rows), uniq, stored))
        except Exception as e:
            print("pricebase: FAILED %s" % e, file=sys.stderr)
            failed.append("pricebase")
    if args.source in ("kaitori", "all"):
        try:
            rows = collect_kaitori_direct(today)
            uniq, stored = store(conn, rows, "kaitori", today)
            print("kaitori: fetched=%d unique=%d stored=%d"
                  % (len(rows), uniq, stored))
        except ClaboBlocked as e:
            uniq, stored = (0, 0)
            if e.rows:
                uniq, stored = store(conn, e.rows, "kaitori", today)
            conn.execute(
                """INSERT OR REPLACE INTO runs
                   (date, source, fetched, stored, note)
                   VALUES (?, 'kaitori', ?, ?, ?)""",
                (today, len(e.rows), stored,
                 "BLOCKED HTTP %d %s at page %d unique=%d"
                 % (e.code, e.reason, e.page, uniq)))
            conn.commit()
            print("kaitori: BLOCKED HTTP %d %s at page %d "
                  "(fetched=%d unique=%d stored=%d)"
                  % (e.code, e.reason, e.page, len(e.rows), uniq, stored),
                  file=sys.stderr)
            failed.append("kaitori")
        except Exception as e:
            print("kaitori: FAILED %s" % e, file=sys.stderr)
            failed.append("kaitori")
    if args.source in ("clabo", "all"):
        try:
            if args.clabo_from_dir:
                rows, box_rows = collect_clabo_from_dir(args.clabo_from_dir)
                note = "from-dir " + args.clabo_from_dir
            else:
                rows, box_rows, pages = collect_clabo_direct(today)
                note = "direct pages=%d" % pages
            uniq, stored = store(conn, rows, "clabo", today)
            print("clabo: fetched=%d unique=%d stored=%d (%s)"
                  % (len(rows), uniq, stored, note))
            b_uniq, b_stored = store_boxes(conn, box_rows, today)
            print("clabo-box: fetched=%d unique=%d stored=%d"
                  % (len(box_rows), b_uniq, b_stored))
        except ClaboBlocked as e:
            # 403等で途中停止。取得済み分だけ保存し、叩き続けない
            uniq, stored = (0, 0)
            if e.rows:
                uniq, stored = store(conn, e.rows, "clabo", today)
            if e.box_rows:
                store_boxes(conn, e.box_rows, today)
            conn.execute(
                """INSERT OR REPLACE INTO runs
                   (date, source, fetched, stored, note)
                   VALUES (?, 'clabo', ?, ?, ?)""",
                (today, len(e.rows), stored,
                 "BLOCKED HTTP %d %s at page %d unique=%d"
                 % (e.code, e.reason, e.page, uniq)))
            conn.commit()
            print("clabo: BLOCKED HTTP %d %s at page %d "
                  "(fetched=%d unique=%d stored=%d)"
                  % (e.code, e.reason, e.page, len(e.rows), uniq, stored),
                  file=sys.stderr)
            failed.append("clabo")
        except Exception as e:
            print("clabo: FAILED %s" % e, file=sys.stderr)
            failed.append("clabo")
    if args.source in ("images", "all"):
        # 画像URLの大きい版への付け替え。失敗しても他は止めない
        try:
            upgrade_image_urls(conn, today)
        except Exception as e:
            print("images: FAILED %s" % e, file=sys.stderr)
            failed.append("images")
    if args.source in ("selfhost", "all"):
        try:
            selfhost_all(conn, today)
        except Exception as e:
            print("selfhost_all: FAILED %s" % e, file=sys.stderr)
            if args.source == "selfhost":
                failed.append("selfhost")
    if args.source in ("furima", "all"):
        # フリマは独立ステップ。失敗しても既存収集・生成は止めない
        try:
            collect_furima(today, conn, limit=args.furima_limit,
                           interval=args.furima_interval,
                           budget=args.furima_budget)
        except Exception as e:
            print("furima: FAILED %s" % e, file=sys.stderr)
            failed.append("furima")
    if args.source in ("dragonstar", "all"):
        # ドラゴンスターも独立ステップ。失敗しても既存収集・生成は
        # 止めない（Cloudflare の 403 は collect_dragonstar 内で
        # BLOCKED として記録され、ここには上がってこない）
        try:
            collect_dragonstar(today, conn)
        except Exception as e:
            print("dragonstar: FAILED %s" % e, file=sys.stderr)
            failed.append("dragonstar")
    if UNPARSED_CODES:
        # 型番が解釈できず捨てたカードがある。無言で落とさず
        # stderr と runs に残す（PDCA 2026-12-13、LL! 表記欠落）。
        note = "unparsed codes dropped: " + ",".join(UNPARSED_CODES[:50])
        print("WARNING " + note, file=sys.stderr)
        try:
            conn.execute(
                """INSERT OR REPLACE INTO runs
                   (date, source, fetched, stored, note)
                   VALUES (?, 'unparsed', ?, 0, ?)""",
                (today, len(UNPARSED_CODES), note))
            conn.commit()
        except Exception:
            pass
    conn.close()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
