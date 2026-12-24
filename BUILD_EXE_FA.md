# ساخت فایل NeuroResearchAI.exe به‌صورت خودکار

این پروژه Workflow آماده GitHub Actions دارد که روی Windows x64 فایل تک‌فایلی `NeuroResearchAI.exe` را می‌سازد.

## مراحل
1. در GitHub یک repository جدید بساز.
2. محتویات این پوشه را در repository بارگذاری کن (از جمله پوشه مخفی `.github`).
3. وارد تب **Actions** شو.
4. Workflow با نام **Build NeuroResearchAI for Windows** را انتخاب کن.
5. روی **Run workflow** بزن (یا پس از push به شاخه main به‌صورت خودکار اجرا می‌شود).
6. پس از سبز شدن اجرا، در پایین صفحه بخش **Artifacts** فایل `NeuroResearchAI-Windows-x64` را دانلود و Extract کن.
7. فایل `NeuroResearchAI.exe` داخل آن قرار دارد.

## نکته مهم
- برای ساخت EXE نیازی به نصب Python روی کامپیوتر مقصد نیست؛ خروجی PyInstaller شامل runtime لازم است.
- برای تحلیل ابری، فایل `.env` با کلید API باید کنار EXE قرار بگیرد. کلید API را هرگز داخل GitHub repository بارگذاری نکن.
- برای تحلیل محلی، Ollama باید جداگانه روی دستگاه نصب و مدل موردنیاز دریافت شده باشد.
- اجرای نخست ممکن است چند لحظه طول بکشد چون خروجی one-file در زمان اجرا استخراج موقت می‌شود.
- Windows Defender ممکن است برای فایل‌های self-built هشدار عمومی نشان دهد؛ فقط خروجی ساخته‌شده از repository خودت را اجرا کن.
