#!/usr/bin/env python3
"""ラブカ買取＆販売価格観測所 サイトアイコンの生成スクリプト。

外部素材・AI生成画像は使わず、PIL で図形を直接描く。
モチーフ: オレンジの地に、クリーム色のトレーディングカードの輪郭と
右肩上がりのチャート線（矢印付き）。小サイズでも判別できるよう
要素は太く少なく保つ。

出力: assets/icon/ に base64 形式 (*.b64) で置く。
リポジトリはテキスト転送のみのため、バイナリは card-img と同じ
.b64 方式で同梱し、generate_site.mjs が dist ルートへ復元する。
再生成: python3 scripts/make_icon.py
"""
import base64
import io
import os
from PIL import Image, ImageDraw, ImageFilter

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(BASE, "assets", "icon")

SS = 4            # スーパーサンプリング倍率
L = 1024          # 論理サイズ
S = L * SS        # 実描画サイズ

# サイトのテーマカラー (style.css と同じ系統)
C_TOP = (251, 191, 36)      # #fbbf24
C_MID = (245, 158, 11)      # #f59e0b
C_BOT = (217, 119, 6)       # #d97706
C_CREAM = (255, 251, 235)   # #fffbeb
C_LINE = (180, 83, 9)       # #b45309
C_CARD_EDGE = (146, 64, 14)  # #92400e


def gradient(size, top, mid, bot):
    """3色の縦グラデーション (size x size)。"""
    strip = Image.new("RGB", (1, size))
    px = strip.load()
    for y in range(size):
        t = y / (size - 1)
        if t < 0.5:
            a, b, u = top, mid, t * 2
        else:
            a, b, u = mid, bot, (t - 0.5) * 2
        px[0, y] = tuple(round(a[i] + (b[i] - a[i]) * u) for i in range(3))
    return strip.resize((size, size))


def draw_card_layer(motif_scale=1.0):
    """カード+チャートを描いた透明レイヤー (S x S) を返す。"""
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    k = SS
    cw, ch = 480 * k, 672 * k           # カード寸法 (論理 480x672)
    x0 = (S - cw) // 2
    y0 = (S - ch) // 2
    x1, y1 = x0 + cw, y0 + ch
    r = 52 * k

    # 影
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ds = ImageDraw.Draw(shadow)
    ds.rounded_rectangle([x0, y0 + 26 * k, x1, y1 + 26 * k],
                         radius=r, fill=(0, 0, 0, 110))
    shadow = shadow.filter(ImageFilter.GaussianBlur(20 * k))
    layer = Image.alpha_composite(layer, shadow)
    d = ImageDraw.Draw(layer)

    # カード本体
    d.rounded_rectangle([x0, y0, x1, y1], radius=r, fill=C_CREAM + (255,),
                        outline=C_CARD_EDGE + (255,), width=9 * k)
    # 内枠
    inset = 28 * k
    d.rounded_rectangle([x0 + inset, y0 + inset, x1 - inset, y1 - inset],
                        radius=34 * k, outline=C_MID + (255,), width=6 * k)
    # ヘッダー帯
    d.rounded_rectangle([x0 + inset, y0 + inset, x1 - inset, y0 + 118 * k],
                        radius=24 * k, fill=C_MID + (255,))

    # チャート線 (右肩上がり + 矢印)
    pts = [(86, 486), (182, 408), (272, 444), (362, 308), (404, 236)]
    pts = [(x0 + px * k, y0 + py * k) for px, py in pts]
    w = 30 * k
    d.line(pts, fill=C_LINE + (255,), width=w, joint="curve")
    for p in pts[:-1]:
        d.ellipse([p[0] - w // 2, p[1] - w // 2, p[0] + w // 2, p[1] + w // 2],
                  fill=C_LINE + (255,))
    # 矢印の頭 (最終区間の向きから計算し、カード内に収める)
    import math
    (ax, ay), (ex, ey) = pts[-2], pts[-1]
    dx, dy = ex - ax, ey - ay
    norm = math.hypot(dx, dy)
    ux, uy = dx / norm, dy / norm
    px_, py_ = -uy, ux
    tip = (ex + ux * 40 * k, ey + uy * 40 * k)
    base = (ex - ux * 14 * k, ey - uy * 14 * k)
    c1 = (base[0] + px_ * 30 * k, base[1] + py_ * 30 * k)
    c2 = (base[0] - px_ * 30 * k, base[1] - py_ * 30 * k)
    d.polygon([tip, c1, c2], fill=C_LINE + (255,))
    d.ellipse([ex - w // 2, ey - w // 2, ex + w // 2, ey + w // 2],
              fill=C_LINE + (255,))

    if motif_scale != 1.0:
        small = layer.resize((round(S * motif_scale), round(S * motif_scale)),
                             Image.LANCZOS)
        layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        layer.alpha_composite(small, ((S - small.width) // 2,
                                      (S - small.height) // 2))
    # カードを少し傾ける
    return layer.rotate(-6, resample=Image.BICUBIC, center=(S // 2, S // 2))


def render(motif_scale=1.0):
    bg = gradient(S, C_TOP, C_MID, C_BOT).convert("RGBA")
    bg.alpha_composite(draw_card_layer(motif_scale))
    return bg.convert("RGB").resize((L, L), Image.LANCZOS)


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
    normal = render(1.0)
    maskable = render(0.78)

    # プレビュー (リポジトリには入れない作業用)
    preview = "/tmp/rabuka-icon-preview.png"
    normal.resize((512, 512), Image.LANCZOS).save(preview)
    normal.resize((48, 48), Image.LANCZOS).save("/tmp/rabuka-icon-48.png")
    maskable.resize((512, 512), Image.LANCZOS).save(
        "/tmp/rabuka-icon-maskable.png")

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
