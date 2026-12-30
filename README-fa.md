# سرویس MCP برای API رسمی کنار دیوار

این مخزن یک backend امن و مستقل برای اتصال ابزارهای ChatGPT/MCP به بخش عمومی API رسمی کنار دیوار است. **وجود این کد یا موفقیت CI به معنی اتصال زنده نیست**؛ اتصال واقعی فقط پس از استقرار، ثبت کلید معتبر و آزمون موفق درخواست واقعی تأیید می‌شود.

## ابزارهای MCP پیاده‌سازی‌شده

| ابزار | کاربرد | مجوز اصلی |
|---|---|---|
| `kenar_configuration_status` | بررسی وجود تنظیمات محرمانه، بدون نمایش مقدار | محلی |
| `divar_check_api_connection` | یک درخواست فقط‌خواندنی به فهرست دسته‌ها برای آزمون API Key | API Key معتبر |
| `divar_get_taxonomy` | فهرست دسته‌ها، شهرها، محله‌ها، مجوزها، OAuth scopes و schema ثبت آگهی | API Key |
| `divar_search_public_posts` | جست‌وجوی عمومی با عبارت، شهر، محله و فیلترهای ملکی | `SEARCH_POST` |
| `divar_search_property_area` | جست‌وجوی چند عبارت خیابانی، ادغام و حذف تکراری‌ها، گزارش پوشش | `SEARCH_POST`؛ جزئیات اختیاری: `GET_POST` |
| `divar_get_public_post` | جزئیات عمومی یک آگهی منتشرشده | `GET_POST` |
| `divar_get_public_posts_details` | واکشی جزئیات حداکثر ۱۰ آگهی | `GET_POST` |

### جست‌وجوی هدفمند مسکن تهران‌نو

برای جلوگیری از حدس‌زدن slugها، ابتدا ابزار `divar_get_taxonomy` را اجرا کن:
- `resource="categories"` برای دسته‌ها؛
- `resource="cities"` برای شهرها؛
- `resource="districts", city_slug="tehran"` برای محله‌های تهران؛
- `resource="submit_schema", category_slug="<slug>"` برای schema دسته.

در جست‌وجو، slug واقعی دستهٔ فروش یا اجاره، شهر و محله را عیناً استفاده کن. نام خیابان‌ها در `query_text` قرار می‌گیرند. ابزار چندعبارتی حداکثر ۵ عبارت و برای هر عبارت یک درخواست مستقل Finder ارسال می‌کند؛ برای محدودهٔ مرجع می‌توان عبارت‌های «خشی»، «مهرجو»، «مستوفی»، «مهرآور» و «شواخ» را با یک دستهٔ معامله جست‌وجو کرد. برای فروش و اجاره، دسته‌ها جداگانه جست‌وجو می‌شوند.

فیلترهای ساختاریافته‌ای که مدل SDK رسمی تعریف کرده:
- `size`: بازهٔ متراژ؛
- `production_year`: بازهٔ سال ساخت؛
- `rooms`: فهرست مقادیر معتبر اتاق؛
- `rent` و `credit`: بازه‌های مقادیر اجاره/ودیعه؛
- `only_with_parking`: پارکینگ؛
- `usage` و `brand_model`: فیلدهای عمومی دیگر مدل Finder.

مقادیر Enum و slugها را از taxonomy یا schema همان دسته بگیر؛ مقدار دلخواه را حدس نزن. نمونهٔ ساختار (مقادیر صرفاً نمونه‌اند و باید با مقادیر مجاز همان دسته جایگزین شوند):

```json
{
  "size": {"min": "70", "max": "90"},
  "production_year": {"min": "1380", "max": "1405"},
  "rooms": ["<valid-room-enum>"],
  "only_with_parking": true
}
```

**آسانسور و پکیج** فیلتر مستقل در مدل عمومی Finder نیستند. آن‌ها را فقط بعد از واکشی جزئیات و مشاهدهٔ فیلد واقعی آگهی بررسی کن؛ نبودن یک فیلد را به‌معنی «دارد» یا «ندارد» فرض نکن. متراژ، سال، طبقه، اتاق، پارکینگ و آسانسور در صورت موجودبودن از `real_estate_fields` خلاصه می‌شوند؛ جزئیات دیگر در پاسخ اصلی آگهی حفظ می‌شوند.

## محدودیت‌های رسمی Finder

- Finder فقط آگهی‌های منتشرشده و عمومی را برمی‌گرداند؛ اطلاعات خصوصی یا حذف‌شده قابل‌دسترسی فرض نمی‌شوند.
- هر درخواست حداکثر ۱۰۰ آگهی برمی‌گرداند و API cursor/page token ندارد. این سرویس صفحه‌بندی ساختگی ایجاد نمی‌کند.
- ابزار چندعبارتی تعداد درخواست‌های واقعی و هم‌پوشانی نتایج را گزارش می‌دهد و آگهی‌ها را با token یکتا می‌کند.
- `last_modified_at` زمان آخرین تغییر است، نه الزاماً تاریخ انتشار. جزئیات آگهی می‌تواند `first_published_at` و `last_modified_at` هر دو را جدا برگرداند.
- روی خطای ۴۲۹ هیچ retry خودکاری انجام نمی‌شود؛ درخواست‌های بیشتر متوقف می‌شوند. فقط خطاهای گذرای شبکه و ۵xx با تعداد محدود retry می‌شوند.
- سهمیهٔ دقیقه‌ای و روزانه وابسته به برنامه است؛ مقدار دقیق را فقط از پنل همان برنامه بخوان. مستندات جاری کنار محدودیت دقیقه‌ای و سهمیه روزانهٔ مستقل هر برنامه را توضیح می‌دهند.

## آنچه هنوز در این سرویس پیاده‌سازی نشده است

SDK رسمی شامل APIهای حساب کاربر، آگهی‌های شخصی، ثبت/ویرایش/حذف آگهی، چت، رویداد/Webhook، پرداخت، افزونه‌های درون دیوار و دادهٔ معنایی نیز هست. این موارد در این backend فعال نشده‌اند، چون برخلاف Finder عمومی معمولاً به OAuth و scopeهای کاربر، تأیید Production، مجوز تجاری یا تأیید جداگانه نیاز دارند. فهرست و پیش‌نیازها در `API_COVERAGE.md` آمده است. اشتراک حرفه‌ای دیوار جای API Key یا رضایت OAuth را نمی‌گیرد.

این پروژه CAPTCHA، صفحهٔ ورود، session cookie یا endpoint خصوصی/مستندنـشده را دور نمی‌زند و برای scraping محدودشده ساخته نشده است.

## کلیدها و راه‌اندازی

1. در پنل کنار برنامه بساز/انتخاب کن و دسترسی‌های `SEARCH_POST` و `GET_POST` را درخواست کن. در صورت نیاز برای use case جست‌وجوی عمومی ملک، تیکت پشتیبانی کنار را نیز ثبت کن.
2. API Key را فقط به‌صورت secret در Render با نام `KENAR_API_KEY` ذخیره کن. این کلید با `MCP_ACCESS_TOKEN` متفاوت است؛ دومی endpoint MCP را محافظت می‌کند.
3. Render Blueprint مخزن را از فایل `render.yaml` می‌خواند. سرویس روی منطقه Frankfurt و پلن Free تعریف شده است. اگر Render اطلاعات پرداخت درخواست کرد، تا افزودن روش پرداخت، ساخت سرویس را انجام نمی‌دهد؛ در حال حاضر هیچ سرویس زنده‌ای از این مخزن تأیید نشده است.
4. پس از Deploy، `GET /health` باید HTTP 200 بدهد؛ این فقط وجود secrets را بررسی می‌کند. سپس ابزار `divar_check_api_connection` را اجرا کن تا مجوز API Key برای Assets واقعاً آزموده شود.
5. برای تأیید کامل‌تر، یک جست‌وجوی محدود با `SEARCH_POST` و یک دریافت جزئیات با `GET_POST` اجرا کن. موفقیت Assets به‌تنهایی مجوز Finder را ثابت نمی‌کند.
6. endpoint MCP برابر `https://<render-host>/mcp` است و با Bearer token محافظت می‌شود. کلیدها را در GitHub، چت، log یا فایل عمومی قرار نده.

## تست توسعه

```bash
python -m pip install -r requirements.txt pytest
pytest -q
```

GitHub Actions با هر push به شاخهٔ main و هر Pull Request اجرا می‌شود؛ وابستگی‌ها را نصب می‌کند، آزمون‌های واحد را اجرا می‌کند و import واقعی SDK و سرور MCP را smoke-test می‌کند.

## منابع رسمی
- Finder V2: https://divar-ir.github.io/kenar-docs/openapi-doc/finder-search-post-v-2/
- دریافت آگهی عمومی: https://divar-ir.github.io/kenar-docs/openapi-doc/finder-get-post/
- دسته‌ها: https://divar-ir.github.io/kenar-docs/openapi-doc/assets-get-categories/
- شهرها: https://divar-ir.github.io/kenar-docs/openapi-doc/assets-get-cities/
- محله‌ها: https://divar-ir.github.io/kenar-docs/openapi-doc/assets-get-districts/
- schema دسته: https://divar-ir.github.io/kenar-docs/openapi-doc/assets-get-submit-schema/
- محدودیت‌ها: https://divar-ir.github.io/kenar-docs/scopes/
- SDK رسمی Python: https://github.com/divar-ir/kenar-sdk-python
