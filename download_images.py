#!/usr/bin/env python3
"""
download_images.py

Download ORIGINAL/HIGH-RES images from a web page (macOS-friendly).

Features:
- Grabs <img src>, data-src, data-original, data-lazy, srcset/data-srcset (chooses largest).
- Handles <picture><source srcset>.
- Picks up inline CSS background-image URLs.
- Optionally grabs image-like <a href> links.
- Normalizes relative URLs with the page URL.
- Skips non-image links and deduplicates.
- Sets a modern User-Agent and Referer to avoid 403s.
- Infers file extension from Content-Type if missing.
- Optional --min-bytes to skip tiny thumbnails.
- Simple, dependency-light (requests + beautifulsoup4 + lxml).

Usage:
    python download_images.py "https://example.com/gallery" -o images --min-bytes 50000
"""
import argparse
import os
import re
import sys
import time
import mimetypes
from urllib.parse import urljoin, urlparse, unquote

import requests
from bs4 import BeautifulSoup

IMG_EXTS = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp', '.tif', '.tiff', '.svg'}

def log(msg):
    print(msg, flush=True)

def sanitize_filename(name: str) -> str:
    # Remove query fragments and unsafe chars
    name = name.strip().replace('\x00', '')
    name = re.sub(r'[\\/*?:"<>|]', '_', name)
    name = re.sub(r'\s+', '_', name)
    return name[:200] or "image"

def best_from_srcset(srcset_value: str) -> str:
    """
    Parse a srcset string and return the URL for the largest candidate.
    srcset examples: "small.jpg 320w, medium.jpg 640w, big.jpg 1280w"
                     "image@1x.jpg 1x, image@2x.jpg 2x"
    """
    if not srcset_value:
        return ""
    parts = [p.strip() for p in srcset_value.split(",") if p.strip()]
    best_url = ""
    best_score = -1.0
    for part in parts:
        tokens = part.split()
        if not tokens:
            continue
        url = tokens[0]
        score = 1.0
        if len(tokens) > 1:
            desc = tokens[1]
            # 1280w or 2x
            if desc.endswith('w'):
                try: score = float(desc[:-1])
                except: score = 1.0
            elif desc.endswith('x'):
                try: score = float(desc[:-1]) * 1000.0  # weigh 2x ~ 2000
                except: score = 1.0
        if score > best_score:
            best_score = score
            best_url = url
    return best_url

def looks_like_image_url(url: str) -> bool:
    path = urlparse(url).path.lower()
    ext = os.path.splitext(path)[1]
    if ext in IMG_EXTS:
        return True
    # Some CDNs serve images without extension; don't exclude those here.
    return False

def gather_image_candidates(soup: BeautifulSoup, base_url: str, include_anchors=True):
    candidates = []

    # <img> tags
    for img in soup.find_all('img'):
        attrs = img.attrs
        # prioritize srcset/data-srcset (high-res) first
        for key in ('srcset', 'data-srcset'):
            if key in attrs:
                best = best_from_srcset(attrs.get(key, ""))
                if best:
                    candidates.append(best)
        # then direct sources
        for key in ('src','data-src','data-original','data-lazy','data-original-src','data-hires','data-full','data-image','data-url'):
            val = attrs.get(key)
            if val:
                candidates.append(val)

        # sometimes images in style attr
        style = attrs.get('style')
        if style:
            urls = re.findall(r'url\(([^)]+)\)', style)
            for u in urls:
                u = u.strip('\'"')
                candidates.append(u)

    # <picture><source srcset>
    for source in soup.find_all('source'):
        srcset = source.get('srcset') or source.get('data-srcset')
        if srcset:
            best = best_from_srcset(srcset)
            if best:
                candidates.append(best)

    # meta og:image / twitter:image
    for prop in ('og:image', 'twitter:image', 'og:image:secure_url'):
        tag = soup.find('meta', property=prop) or soup.find('meta', attrs={'name': prop})
        if tag and tag.get('content'):
            candidates.append(tag['content'])

    # inline CSS background-image on any element
    for el in soup.find_all(style=True):
        style = el['style']
        urls = re.findall(r'url\(([^)]+)\)', style)
        for u in urls:
            u = u.strip('\'"')
            candidates.append(u)

    # <a href="..."> that look like images
    if include_anchors:
        for a in soup.find_all('a', href=True):
            href = a['href']
            if looks_like_image_url(href):
                candidates.append(href)

    # Normalize + dedupe while preserving order
    seen = set()
    normalized = []
    for c in candidates:
        if not c or c.startswith('data:'):  # skip base64 data URIs
            continue
        url_abs = urljoin(base_url, c)
        url_abs = unquote(url_abs)
        if url_abs not in seen:
            seen.add(url_abs)
            normalized.append(url_abs)

    return normalized

def infer_extension(resp, img_url: str) -> str:
    # Try from URL
    path = urlparse(img_url).path
    ext = os.path.splitext(path)[1]
    if ext.lower() in IMG_EXTS:
        return ext
    # Fall back to content-type
    ctype = resp.headers.get('Content-Type', '').lower()
    if ctype.startswith('image/'):
        guessed = mimetypes.guess_extension(ctype.split(';')[0].strip())
        if guessed == '.jpe':  # sometimes for image/jpeg
            guessed = '.jpg'
        return guessed or '.img'
    return '.img'

def download_one(session: requests.Session, img_url: str, out_dir: str, referer: str, index: int, min_bytes: int = 0):
    headers = {'Referer': referer}
    try:
        with session.get(img_url, headers=headers, stream=True, timeout=25) as r:
            r.raise_for_status()
            ctype = r.headers.get('Content-Type', '').lower()
            if not ctype.startswith('image/'):
                # Some CDNs don't send content-type. We'll still try if extension looks like image.
                if not looks_like_image_url(img_url):
                    log(f"⏭️  Skipped (not image content-type): {img_url}")
                    return False

            # Size filter using Content-Length if provided
            clen = r.headers.get('Content-Length')
            if min_bytes and clen is not None:
                try:
                    if int(clen) < min_bytes:
                        log(f"⏭️  Skipped (too small {clen} bytes): {img_url}")
                        return False
                except:
                    pass

            ext = infer_extension(r, img_url)
            # Use last path segment as base filename
            path = urlparse(img_url).path
            base = os.path.basename(path) or f"image_{index}"
            base = sanitize_filename(base.split('?')[0])
            if not os.path.splitext(base)[1]:  # no extension
                base = f"{base}{ext}"

            # Ensure unique filename
            fname = base
            counter = 1
            while os.path.exists(os.path.join(out_dir, fname)):
                stem, e = os.path.splitext(base)
                fname = f"{stem}_{counter}{e}"
                counter += 1

            out_path = os.path.join(out_dir, fname)
            with open(out_path, 'wb') as f:
                for chunk in r.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)

            # Final size filter if Content-Length was missing
            if min_bytes and os.path.getsize(out_path) < min_bytes:
                os.remove(out_path)
                log(f"⏭️  Deleted (too small after download): {img_url}")
                return False

            log(f"✅ Saved: {fname}")
            return True

    except requests.HTTPError as e:
        log(f"❌ HTTP error {e.response.status_code if e.response else ''}: {img_url}")
    except requests.RequestException as e:
        log(f"❌ Request failed: {img_url} ({e})")
    except Exception as e:
        log(f"❌ Error: {img_url} ({e})")
    return False

def main():
    parser = argparse.ArgumentParser(description="Download high-res images from a web page.")
    parser.add_argument("url", help="Page URL containing images")
    parser.add_argument("-o", "--out", default="images", help="Output directory (default: images)")
    parser.add_argument("--min-bytes", type=int, default=0, help="Skip images smaller than this many bytes (e.g., 50000)")
    parser.add_argument("--include-anchors", action="store_true", help="Also download images linked directly from <a href>")
    args = parser.parse_args()

    os.makedirs(args.out, exist_ok=True)

    sess = requests.Session()
    sess.headers.update({
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
        "Connection": "keep-alive",
    })

    log(f"🔎 Fetching page: {args.url}")
    try:
        resp = sess.get(args.url, timeout=30)
        resp.raise_for_status()
    except Exception as e:
        log(f"Failed to fetch page: {e}")
        sys.exit(1)

    soup = BeautifulSoup(resp.text, "lxml")
    candidates = gather_image_candidates(soup, args.url, include_anchors=args.include_anchors)

    if not candidates:
        log("No image candidates found.")
        sys.exit(0)

    log(f"Found {len(candidates)} image candidates. Starting downloads...\n")

    saved = 0
    for i, u in enumerate(candidates, 1):
        if download_one(sess, u, args.out, referer=args.url, index=i, min_bytes=args.min_bytes):
            saved += 1
        # Be polite to servers
        time.sleep(0.05)

    log(f"\nDone. Saved {saved} images to '{args.out}'.")

if __name__ == "__main__":
    main()
