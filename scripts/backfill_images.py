#!/usr/bin/env python3
"""保存済みカードラボ raw HTML から image_url をバックフィルする。

再スクレイプせず、data/raw/clabo/<日付>/ の保存HTMLを collect.py の
解析器で読み直し、cards.image_url / boxes.image_url を埋める。
既に値がある行は上書きしない（COALESCE相当）。

使い方: backfill_images.py [raw日付ディレクトリ]
  既定は data/raw/clabo/ 配下の最新日付ディレクトリ。
"""
import os
import sqlite3
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "scripts"))
import collect as C  # noqa: E402

DB_PATH = os.path.join(BASE, "data", "kansoku.db")

PUBLIC_RARITIES = {"SECS", "SEC+", "SECE", "SECL", "LLE", "SEC", "PE+",
                   "P+", "AR", "PP", "DUO", "SRL", "RE", "CL", "RM"}


def main():
    if len(sys.argv) > 1:
        raw_dir = sys.argv[1]
    else:
        root = os.path.join(BASE, "data", "raw", "clabo")
        days = sorted(os.listdir(root))
        raw_dir = os.path.join(root, days[-1])
    print("backfill: source =", raw_dir)

    rows, box_rows = C.collect_clabo_from_dir(raw_dir)
    images = {}
    for r in rows:
        if r.get("image_url"):
            images.setdefault(r["code"], r["image_url"])
    box_images = {}
    for r in box_rows:
        if r.get("image_url"):
            box_images.setdefault(r["code"], r["image_url"])
    print("backfill: parsed card images=%d, box images=%d"
          % (len(images), len(box_images)))

    conn = sqlite3.connect(DB_PATH)
    conn.executescript(C.SCHEMA)
    C.migrate(conn)

    updated = 0
    for code, url in images.items():
        cur = conn.execute(
            "UPDATE cards SET image_url = ? "
            "WHERE code = ? AND image_url IS NULL", (url, code))
        updated += cur.rowcount
    b_updated = 0
    for code, url in box_images.items():
        cur = conn.execute(
            "UPDATE boxes SET image_url = ? "
            "WHERE code = ? AND image_url IS NULL", (url, code))
        b_updated += cur.rowcount
    conn.commit()

    total, with_img = conn.execute(
        "SELECT COUNT(*), SUM(image_url IS NOT NULL) FROM cards").fetchone()
    # 公開対象の判定は generate_site.mjs と同じ:
    # 上位レアリティ集合 ∪ 現在価格（販売優先）5,000円以上
    pub_total = pub_img = 0
    for code, rarity in conn.execute("SELECT code, rarity FROM cards"):
        price = None
        for src in ("clabo", "pricebase"):
            row = conn.execute(
                "SELECT price FROM prices WHERE code = ? AND source = ? "
                "ORDER BY date DESC LIMIT 1", (code, src)).fetchone()
            if row:
                price = row[0]
                break
        if rarity in PUBLIC_RARITIES or (price or 0) >= 5000:
            pub_total += 1
            has = conn.execute(
                "SELECT image_url IS NOT NULL FROM cards WHERE code = ?",
                (code,)).fetchone()[0]
            pub_img += has
    b_total, b_img = conn.execute(
        "SELECT COUNT(*), SUM(image_url IS NOT NULL) FROM boxes").fetchone()
    conn.close()
    print("backfill: cards updated=%d, boxes updated=%d" % (updated, b_updated))
    print("coverage: cards %d/%d (%.1f%%), public %d/%d (%.1f%%), "
          "boxes %d/%d"
          % (with_img, total, 100.0 * with_img / total,
             pub_img, pub_total, 100.0 * pub_img / pub_total,
             b_img, b_total))
    return 0


if __name__ == "__main__":
    sys.exit(main())
