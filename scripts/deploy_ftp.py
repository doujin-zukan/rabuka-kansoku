#!/usr/bin/env python3
"""FTP差分同期デプロイ。

site-build/dist/ の中身を、FTPアカウントの接続先
(rabukaドキュメントルート) 直下へ同期する。
前回デプロイ時のハッシュ一覧 data/deploy-manifest.json と
比較し、変更・追加ファイルだけをアップロードする。
マニフェストにあってローカルから消えたファイルは削除するが、
保護対象 (.user.ini / default_page.png) は決して触らない。

接続情報は環境変数 FTP_HOST / FTP_USER / FTP_PASSWORD
(GitHub Actions Secrets) から読む。任意で FTP_REMOTE_DIR
(既定 "." = 接続先直下)、FTP_TLS=0 で平文FTPに切替。
--dry-run は接続せず差分だけ表示する。
"""
import argparse
import ftplib
import hashlib
import io
import json
import os
import posixpath
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(BASE, "site-build", "dist")
MANIFEST = os.path.join(BASE, "data", "deploy-manifest.json")
PROTECTED = {".user.ini", "default_page.png"}


def local_files():
    out = {}
    for root, _dirs, files in os.walk(DIST):
        for fn in files:
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, DIST).replace(os.sep, "/")
            h = hashlib.sha256()
            with open(full, "rb") as f:
                for chunk in iter(lambda: f.read(65536), b""):
                    h.update(chunk)
            out[rel] = h.hexdigest()
    return out


def load_manifest():
    if os.path.exists(MANIFEST):
        with open(MANIFEST, encoding="utf-8") as f:
            return json.load(f)
    return {}


def ensure_remote_dir(ftp, remote_dir):
    if remote_dir in ("", "."):
        return
    parts = remote_dir.strip("/").split("/")
    cur = ""
    for p in parts:
        cur = posixpath.join(cur, p) if cur else p
        try:
            ftp.mkd(cur)
        except ftplib.error_perm:
            pass  # 既存ならOK


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not os.path.isdir(DIST):
        print("deploy: dist not found: %s" % DIST, file=sys.stderr)
        return 1

    local = local_files()
    manifest = load_manifest()
    to_upload = sorted(p for p, h in local.items()
                       if manifest.get(p) != h)
    to_delete = sorted(p for p in manifest
                       if p not in local and p not in PROTECTED)
    print("deploy: local=%d upload=%d delete=%d"
          % (len(local), len(to_upload), len(to_delete)))
    if args.dry_run:
        for p in to_upload[:20]:
            print("  upload %s" % p)
        if len(to_upload) > 20:
            print("  ... and %d more" % (len(to_upload) - 20))
        for p in to_delete:
            print("  delete %s" % p)
        return 0

    host = os.environ.get("FTP_HOST", "")
    user = os.environ.get("FTP_USER", "")
    password = os.environ.get("FTP_PASSWORD", "")
    remote_dir = os.environ.get("FTP_REMOTE_DIR", ".")
    if not (host and user and password):
        print("deploy: FTP_HOST/FTP_USER/FTP_PASSWORD not set",
              file=sys.stderr)
        return 1

    if os.environ.get("FTP_TLS", "1") == "0":
        ftp = ftplib.FTP(host, timeout=60)
    else:
        ftp = ftplib.FTP_TLS(host, timeout=60)
    ftp.login(user, password)
    if isinstance(ftp, ftplib.FTP_TLS):
        ftp.prot_p()
    ftp.set_pasv(True)
    if remote_dir not in ("", "."):
        ensure_remote_dir(ftp, remote_dir)
        ftp.cwd(remote_dir)

    made_dirs = set()
    for rel in to_upload:
        rdir = posixpath.dirname(rel)
        if rdir and rdir not in made_dirs:
            ensure_remote_dir(ftp, rdir)
            made_dirs.add(rdir)
        with open(os.path.join(DIST, rel), "rb") as f:
            ftp.storbinary("STOR " + rel, f)
    for rel in to_delete:
        try:
            ftp.delete(rel)
        except ftplib.error_perm as e:
            print("deploy: delete failed %s (%s)" % (rel, e),
                  file=sys.stderr)
    ftp.quit()

    os.makedirs(os.path.dirname(MANIFEST), exist_ok=True)
    tmp = MANIFEST + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(local, f, ensure_ascii=False, sort_keys=True, indent=0)
        f.write("\n")
    os.replace(tmp, MANIFEST)
    print("deploy: done, manifest updated (%d files)" % len(local))
    return 0


if __name__ == "__main__":
    sys.exit(main())
