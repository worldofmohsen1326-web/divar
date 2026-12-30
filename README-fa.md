# سرویس MCP برای API رسمی کنار دیوار

این سرویس فقط آگهی‌های عمومی منتشرشده را از Finder رسمی کنار دریافت می‌کند؛ به آگهی خصوصی، حذف‌شده یا محتوای نیازمند ورود دسترسی نمی‌دهد.

## ابزارها
- `kenar_configuration_status`: وجود متغیرهای محرمانه را بررسی می‌کند، نه مجوز واقعی را.
- `divar_get_taxonomy`: دریافت slug رسمی دسته‌ها، شهرها و محله‌ها؛ برای تهران می‌توان `city_slug=tehran` داد.
- `divar_search_public_posts`: جست‌وجوی عمومی با Finder V2.
- `divar_get_public_post`: دریافت جزئیات عمومی آگهی با token.

## پیش‌نیاز
در پنل رسمی کنار برای برنامه، مجوزهای `SEARCH_POST` و `GET_POST` را فعال و API Key صادر کنید:
https://divar.ir/kenar/management/apps

کلید را در GitHub یا چت قرار ندهید؛ فقط در Environment Variables محرمانه Render ذخیره کنید.

## استقرار
1. از Render گزینه New > Blueprint را انتخاب کنید و این مخزن را معرفی کنید.
2. Blueprint را بررسی کنید؛ سرویس Web روی پلن Free تعریف شده است.
3. مقدار `KENAR_API_KEY` را در بخش Environment سرویس وارد کنید.
4. `MCP_ACCESS_TOKEN` به‌صورت تصادفی ساخته می‌شود؛ آن را محرمانه نگه دارید.
5. پس از Deploy، `/health` باید HTTP 200 برگرداند.
6. اتصال MCP در آدرس `https://<host>/mcp` با احراز هویت Bearer و همان `MCP_ACCESS_TOKEN` انجام می‌شود.

## آزمون‌ها
برای اجرای آزمون‌های محلی: `python -m pip install -r requirements.txt pytest` و سپس `pytest -q`. گردش‌کار GitHub Actions نیز نصب SDK واقعی MCP، اجرای آزمون‌ها و import سرور را بررسی می‌کند.

## محدودیت‌ها
Finder عمومی جایگزین دسترسی کامل به همه قابلیت‌های وب‌سایت یا حساب کاربری دیوار نیست. هر درخواست حداکثر ۱۰۰ آگهی می‌دهد و این پیاده‌سازی صفحه‌بندی ندارد. برای جست‌وجوی دقیق باید شناسه‌های معتبر category، city و district از taxonomy رسمی کنار استفاده شوند؛ ابزار `divar_get_taxonomy` این شناسه‌ها را از API رسمی دریافت می‌کند و از حدس‌زدن slug جلوگیری می‌کند.
