# B2B Catalog Parser (Пульс Цен)  Обход SmartCaptcha и выгрузка в Excel/JSON

Двухэтапный парсер товарных каталогов и детальных карточек поставщиков с портала **Пульс Цен** с обходом JS-проверки безопасности (Яндекс SmartCaptcha).

## Возможности
- **Обход антибот-защиты (`fetch_pages.py`):** использование headless-браузера `Playwright` с модулем `playwright-stealth` и эмуляцией пользовательского окружения для прохождения JS-челленджа без ручного ввода капчи.
- **Многостраничный сбор витрины (`parse_listing.py`):** парсинг всех страниц пагинации каталога (наименование, цена / Цена по запросу, статус наличия, поставщик, прямая ссылка на карточку) с экспортом в структурированный **Excel (`.xlsx`)** и **JSON**.
- **Глубокий парсинг карточек (`parse_details.py`):** извлечение полного описания товара, условий доставки/самовывоза и контактных телефонов поставщиков.

## Примеры реальной выгрузки (`examples/`)
В репозитории приложены готовые результаты парсинга рубрики Телефония (143 товарные позиции с 4 страниц пагинации + детальные карточки):
- [`examples/pulscen_all.xlsx`](examples/pulscen_all.xlsx)  итоговая таблица для Excel / Google Таблиц (143 товара).
- [`examples/pulscen_all.json`](examples/pulscen_all.json)  полный дамп витрины в формате JSON.
- [`examples/items_details.json`](examples/items_details.json)  детализация карточек с описаниями, адресами и телефонами поставщиков.

## Быстрый старт
```bash
pip install -r requirements.txt
playwright install chromium

# 1. Загрузка страниц каталога в обход защиты
python fetch_pages.py "https://pulscen.ru" 4

# 2. Парсинг витрины в Excel и JSON
python parse_listing.py
```

## Стек технологий
`Python 3`  `Playwright`  `playwright-stealth`  `BeautifulSoup4`  `OpenPyXL`  `Regex`