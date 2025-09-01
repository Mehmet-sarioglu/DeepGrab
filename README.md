# HiRes Image Downloader (PicScraper)

برنامج بلغة Python لتنزيل الصور بجودتها الأصلية من أي صفحة ويب.  
يدعم صور `<img>`, `srcset`, `data-src`, `picture`, `background-image`, ووسوم `meta og:image`.  
مناسب لمستخدمي macOS, Linux, و Windows.

---

## 📦 المتطلبات
- Python 3.8 أو أحدث
- المكتبات:
  - requests
  - beautifulsoup4
  - lxml

يمكن تثبيتها بالأمر:
```bash
pip install -r requirements.txt
```

---

## ⚙️ التثبيت على macOS
1. افتح Terminal.
2. انتقل للمجلد حيث وضعت الملفات:
   ```bash
   cd ~/Downloads
   ```
3. (اختياري) أنشئ بيئة افتراضية:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```
4. ثبّت المكتبات:
   ```bash
   pip install -r requirements.txt
   ```

---

## 🚀 التشغيل
أبسط تشغيل:
```bash
python3 download_images.py "https://example.com/gallery"
```

سيتم حفظ الصور في مجلد `images/`.

### خيارات إضافية
- **-o / --out**: تحديد مجلد الإخراج
  ```bash
  python3 download_images.py "https://example.com/gallery" -o photos
  ```

- **--min-bytes**: تجاهل الصور الصغيرة (مثلاً المصغرات).  
  مثال لتجاهل أقل من 50 كيلوبايت:
  ```bash
  python3 download_images.py "https://example.com/gallery" --min-bytes 50000
  ```

- **--include-anchors**: تضمين الروابط المباشرة للصور داخل `<a href>`
  ```bash
  python3 download_images.py "https://example.com/gallery" --include-anchors
  ```

---

## 📝 ملاحظات
- السكربت يحاول دائمًا التقاط النسخة **الأعلى جودة** من خلال `srcset` أو `data-*` إن وُجدت.
- بعض المواقع تستخدم جافاسكربت لتحميل الصور؛ في هذه الحالة قد تحتاج أدوات إضافية مثل **Playwright** أو **Selenium**.
- يُفضل استخدام `--min-bytes` لتفادي تنزيل المصغّرات.
- احترم حقوق الملكية الفكرية وشروط استخدام المواقع.

---

## ✨ مثال عملي
```bash
python3 download_images.py "https://unsplash.com/t/nature" -o unsplash_nature --min-bytes 80000
```

---

## 📛 الترخيص
استخدام البرنامج على مسؤوليتك الخاصة. الهدف تعليمي وتجريبي فقط.
