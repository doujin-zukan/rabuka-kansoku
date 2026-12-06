#!/usr/bin/env python3
"""ラブカ買取＆販売価格観測所 サイトアイコンの生成スクリプト。

モチーフ: 近江彼方の立ち絵（社長がアップロードした素材）から
顔中心のバストアップを切り抜いたもの。ホーム画面アイコンで
誰か分かることが最優先の構図。

手順:
  1. 素材（白背景の全身立ち絵）から、端に接した白背景だけを
     フラッドフィルで判定し、テーマ色のクリーム地 #f1ead9 に置換する。
  2. 通常版は顔中心の正方形クロップ（バストアップ）。
     maskable 版は少し引いたクロップで、顔がセーフゾーン
     （中央 80%）に収まるようにする。
  3. 角丸マスクは OS 側が付けるので、画像は正方形いっぱいに描く。

出力: assets/icon/ に base64 形式 (*.b64) で置く。
リポジトリはテキスト転送のみのため、バイナリは card-img と同じ
.b64 方式で同梱し、generate_site.mjs が dist ルートへ復元する。
再生成: python3 scripts/make_icon.py
素材の置き場所: ~/workspace/user/files/1000009493_8_093q.png
（ワークスペース外の場合は環境変数 KANATA_SRC で指定する）
"""
import base64
import io
import os
from collections import deque

import numpy as np
from PIL import Image

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(BASE, "assets", "icon")

SRC = os.environ.get(
    "KANATA_SRC",
    os.path.expanduser("~/workspace/user/files/1000009493_8_093q.png"))

BG = (241, 234, 217)  # クリーム地 #f1ead9（サイトのテーマ系統）

# クロップ範囲（素材 1800x1720 座標）。顔中心はおよそ (900, 470)。
CROP_NORMAL = (470, 170, 1330, 1030)    # 860x860 バストアップ
CROP_MASKABLE = (395, 95, 1405, 1105)   # 1010x1010 少し引いた構図

L = 1024  # 論理サイズ


def replace_background(im):
    """端に接した近白ピクセルだけを背景とみなし、BG 色に置換する。

    キャラ内部の白（目のハイライト等）は輪郭線で囲まれて端に
    つながっていないため、フラッドフィルでは届かず保持される。
    """
    a = np.asarray(im).astype(int)
    near_white = (a[:, :, 0] > 240) & (a[:, :, 1] > 240) & (a[:, :, 2] > 240)
    h, w = near_white.shape
    bg_mask = np.zeros((h, w), dtype=bool)
    dq = deque()
    for x in range(w):
        for y in (0, h - 1):
            if near_white[y, x] and not bg_mask[y, x]:
                bg_mask[y, x] = True
                dq.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if near_white[y, x] and not bg_mask[y, x]:
                bg_mask[y, x] = True
                dq.append((y, x))
    while dq:
        y, x = dq.popleft()
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < h and 0 <= nx < w and near_white[ny, nx] \
                    and not bg_mask[ny, nx]:
                bg_mask[ny, nx] = True
                dq.append((ny, nx))
    out = a.copy()
    out[bg_mask] = BG
    return Image.fromarray(out.astype(np.uint8))


def render(src_im, crop):
    return src_im.crop(crop).resize((L, L), Image.LANCZOS)


def save_b64(img, name, size=None, fmt="PNG"):
    if size is not None:
        img = img.resize((size, size), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    b64 = base64.encodebytes(buf.getvalue()).decode("ascii")
    with open(os.path.join(OUT_DIR, name + ".b64"), "w") as f:
        f.write(b64)
    return len(buf.getvalue())


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    src = Image.open(SRC).convert("RGB")
    src = replace_background(src)

    normal = render(src, CROP_NORMAL)
    maskable = render(src, CROP_MASKABLE)

    # プレビュー (リポジトリには入れない作業用)
    preview = "/tmp/rabuka-icon-preview.png"
    normal.resize((512, 512), Image.LANCZOS).save(preview)
    normal.resize((48, 48), Image.LANCZOS).save("/tmp/rabuka-icon-48.png")
    maskable.resize((512, 512), Image.LANCZOS).save(
        "/tmp/rabuka-icon-maskable.png")
    maskable.resize((48, 48), Image.LANCZOS).save(
        "/tmp/rabuka-icon-maskable-48.png")

    total = 0
    total += save_b64(normal, "favicon.png", 512)
    total += save_b64(normal, "apple-touch-icon.png", 180)
    total += save_b64(normal, "icon-192.png", 192)
    total += save_b64(normal, "icon-512.png", 512)
    total += save_b64(maskable, "icon-maskable-512.png", 512)

    # favicon.ico (16/32/48 マルチサイズ)
    ico_buf = io.BytesIO()
    normal.resize((256, 256), Image.LANCZOS).save(
        ico_buf, format="ICO", sizes=[(16, 16), (32, 32), (48, 48)])
    with open(os.path.join(OUT_DIR, "favicon.ico.b64"), "w") as f:
        f.write(base64.encodebytes(ico_buf.getvalue()).decode("ascii"))
    total += len(ico_buf.getvalue())

    print(f"icons written to {OUT_DIR} (raw total {total} bytes)")
    print(f"preview: {preview}")


if __name__ == "__main__":
    main()
