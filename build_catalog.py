"""Генератор статического HTML-каталога из JSON."""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

DEFAULT_INPUT = "products.json"
DEFAULT_OUTPUT = "catalog.html"
DEFAULT_TITLE = "Каталог товаров"

_PRICE_RE = re.compile(r"[-+]?\d[\d\s\u00A0.,]*")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


def parse_price(raw: object) -> int | None:
    """Разбирает цену в копейки. Возвращает None при невалидном значении."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw * 100 if raw >= 0 else None
    if isinstance(raw, float):
        if not math.isfinite(raw) or raw < 0:
            return None
        return int(round(raw * 100))

    if not isinstance(raw, str):
        return None

    text = raw.replace("\u00a0", " ").strip()
    if not text:
        return None

    match = _PRICE_RE.search(text)
    if not match:
        return None
    token = match.group(0).replace(" ", "").replace("\u00a0", "")
    if not token or token[0] == "-":
        return None
    token = token.lstrip("+")
    if not re.search(r"\d", token):
        return None

    if "." in token and "," in token:
        # Правый разделитель - десятичный, левый - тысячный.
        if token.rfind(".") > token.rfind(","):
            decimal_sep = "."
            thousands_sep = ","
        else:
            decimal_sep = ","
            thousands_sep = "."
        token = token.replace(thousands_sep, "")
        parts = token.split(decimal_sep)
        if len(parts) != 2:
            return None
        int_part, frac_part = parts
    elif "," in token:
        parts = token.split(",")
        if len(parts) != 2 or not all(parts):
            return None
        int_part, frac_part = parts
        if len(frac_part) not in (1, 2):
            # Тысячный разделитель.
            int_part = "".join(parts)
            frac_part = ""
    elif "." in token:
        parts = token.split(".")
        if len(parts) != 2 or not all(parts):
            return None
        int_part, frac_part = parts
        if len(frac_part) not in (1, 2):
            # Тысячный разделитель.
            int_part = "".join(parts)
            frac_part = ""
    else:
        int_part, frac_part = token, ""

    if not int_part:
        int_part = "0"
    if not int_part.isdigit() or (frac_part and not frac_part.isdigit()):
        return None
    if len(frac_part) > 2:
        return None

    frac_part = (frac_part + "00")[:2] if frac_part else "00"
    try:
        value = int(int_part) * 100 + int(frac_part)
    except ValueError:
        return None
    return value if value >= 0 else None


def escape_html(text: str) -> str:
    """Экранирует текст для безопасной вставки в HTML."""
    return html.escape(text, quote=True)


def sanitize_url(value: object) -> str:
    """Разрешает только http(s) и относительные URL без управляющих символов."""
    if not isinstance(value, str):
        return ""
    raw = value.strip()
    if not raw:
        return ""
    if _CONTROL_RE.search(raw) or any(ch.isspace() for ch in raw):
        return ""
    # Относительные пути/якоря/запросы разрешены.
    if raw.startswith(("/", "./", "../", "#", "?")):
        return raw
    # Явная схема.
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", raw):
        scheme = urlsplit(raw).scheme.lower()
        if scheme in {"http", "https"}:
            return raw
        return ""
    # Относительный путь без схемы (например images/item.jpg).
    return raw


def json_for_script(data: object) -> str:
    """Сериализует данные в JSON, безопасный для встраивания в <script>."""
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return (
        payload.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _as_text(value: object, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, str):
        text = value.strip()
        return text if text else default
    if isinstance(value, (int, float, bool)):
        return str(value)
    return default


def normalize_product(raw: object, index: int) -> dict | None:
    """Нормализует запись товара. Возвращает None, если запись непригодна."""
    if not isinstance(raw, dict):
        return None

    name = _as_text(raw.get("name") or raw.get("title"))
    if not name:
        return None

    seller = _as_text(raw.get("seller"), "Без поставщика")
    category = _as_text(raw.get("category"), "Без категории")
    description = _as_text(raw.get("description") or raw.get("availability"), "")

    price_source = raw.get("price")
    if price_source is None:
        price_raw = ""
    elif isinstance(price_source, str):
        price_raw = price_source.strip()
    else:
        price_raw = str(price_source)
    price_value = parse_price(price_source)

    image = sanitize_url(raw.get("image"))
    url = sanitize_url(raw.get("url"))

    return {
        "id": index,
        "name": name,
        "seller": seller,
        "category": category,
        "description": description,
        "price_raw": price_raw,
        "price_value": price_value,
        "image": image,
        "url": url,
    }


def load_products(path: Path) -> tuple[list[dict], list[str]]:
    """Загружает и нормализует товары из JSON-файла."""
    warnings: list[str] = []
    text = path.read_text(encoding="utf-8-sig")
    data = json.loads(text)
    if not isinstance(data, list):
        raise ValueError("Корень JSON должен быть массивом товаров")

    products: list[dict] = []
    for index, item in enumerate(data):
        if not isinstance(item, dict):
            warnings.append(f"Запись #{index}: пропущена (ожидался объект)")
            continue
        if not _as_text(item.get("name") or item.get("title")):
            warnings.append(f"Запись #{index}: пропущена (нет name)")
            continue
        normalized = normalize_product(item, len(products))
        if normalized is None:
            warnings.append(f"Запись #{index}: пропущена (невалидные данные)")
            continue
        if item.get("price") is not None and normalized["price_value"] is None:
            # Битая цена не блокирует товар, но фиксируется.
            if str(item.get("price")).strip() != "":
                warnings.append(
                    f"Запись #{index}: цена не распознана ({item.get('price')!r})"
                )
        products.append(normalized)

    return products, warnings


STYLE_CSS = r"""
:root {
  --bg: #f6f7fb;
  --surface: #ffffff;
  --surface-2: #eef2f8;
  --text: #1b2430;
  --muted: #5d6a7d;
  --border: #d7deea;
  --accent: #2f6fed;
  --accent-soft: #e8f0ff;
  --danger: #8a3a3a;
  --radius: 14px;
  --shadow: 0 6px 20px rgba(20, 30, 50, 0.08);
  --gap: 16px;
  --maxw: 1280px;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #0f141c;
    --surface: #171d28;
    --surface-2: #1e2735;
    --text: #e8edf5;
    --muted: #a8b4c7;
    --border: #334055;
    --accent: #7aa7ff;
    --accent-soft: #22314a;
    --danger: #ffb3b3;
    --shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
  }
}
*,
*::before,
*::after { box-sizing: border-box; }
html { color-scheme: light dark; }
body {
  margin: 0;
  font-family: "Segoe UI", "Noto Sans", Arial, sans-serif;
  font-size: clamp(14px, 1.6vw, 16px);
  line-height: 1.45;
  color: var(--text);
  background: linear-gradient(180deg, var(--surface-2), var(--bg) 220px);
  min-width: 320px;
}
.page {
  max-width: var(--maxw);
  margin: 0 auto;
  padding: clamp(12px, 2.5vw, 28px);
}
.page-header {
  margin-bottom: 18px;
  padding: clamp(14px, 2vw, 22px);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
}
.page-header h1 {
  margin: 0 0 8px;
  font-size: clamp(22px, 3.2vw, 34px);
  line-height: 1.2;
}
.summary {
  margin: 0;
  color: var(--muted);
  font-size: 0.96rem;
}
.toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: stretch;
  margin-bottom: 18px;
  padding: 14px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
}
.control {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 180px;
  flex: 1 1 220px;
}
.control-label {
  font-size: 0.82rem;
  color: var(--muted);
  font-weight: 600;
}
.control input,
.control select {
  width: 100%;
  min-height: 42px;
  padding: 9px 12px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--bg);
  color: var(--text);
  font: inherit;
}
.control input::placeholder { color: var(--muted); }
.control input:focus-visible,
.control select:focus-visible,
.card-link:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 260px), 1fr));
  gap: var(--gap);
  align-items: stretch;
}
.card {
  display: flex;
  flex-direction: column;
  min-width: 0;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow: hidden;
  box-shadow: var(--shadow);
}
.card-media {
  aspect-ratio: 4 / 3;
  background: var(--surface-2);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--muted);
  font-size: 0.9rem;
  border-bottom: 1px solid var(--border);
}
.card-media img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.card-placeholder { padding: 12px; text-align: center; }
.card-body {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 14px;
  min-width: 0;
}
.card-title {
  margin: 0;
  font-size: 1.02rem;
  line-height: 1.3;
  word-break: break-word;
}
.card-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 10px;
  margin: 0;
  color: var(--muted);
  font-size: 0.82rem;
}
.card-meta span {
  padding: 2px 8px;
  background: var(--accent-soft);
  border-radius: 999px;
  max-width: 100%;
  overflow-wrap: anywhere;
}
.card-description {
  margin: 0;
  color: var(--muted);
  font-size: 0.9rem;
  overflow-wrap: anywhere;
}
.card-price {
  margin-top: auto;
  padding-top: 6px;
  font-size: 1.08rem;
  font-weight: 700;
  color: var(--text);
}
.card-link {
  display: inline-block;
  margin-top: 4px;
  color: var(--accent);
  text-decoration: none;
  font-weight: 600;
  font-size: 0.9rem;
}
.card-link:hover { text-decoration: underline; }
.empty {
  margin: 18px 0 0;
  padding: 18px;
  text-align: center;
  color: var(--muted);
  background: var(--surface);
  border: 1px dashed var(--border);
  border-radius: var(--radius);
}
.noscript {
  margin-top: 16px;
  padding: 12px 14px;
  color: var(--danger);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 10px;
}
@media (max-width: 700px) {
  .control { flex-basis: 100%; min-width: 0; }
}
@media (prefers-reduced-motion: reduce) {
  *,
  *::before,
  *::after {
    animation: none !important;
    transition: none !important;
    scroll-behavior: auto !important;
  }
}
""".strip()


APP_JS = r"""
(() => {
  "use strict";

  const dataEl = document.getElementById("catalog-data");
  const gridEl = document.getElementById("grid");
  const emptyEl = document.getElementById("empty");
  const searchEl = document.getElementById("search");
  const sellerEl = document.getElementById("seller");
  const sortEl = document.getElementById("sort");
  const summaryEl = document.getElementById("summary");

  if (!dataEl || !gridEl || !emptyEl || !searchEl || !sellerEl || !sortEl || !summaryEl) {
    return;
  }

  let products = [];
  try {
    const parsed = JSON.parse(dataEl.textContent || "[]");
    products = Array.isArray(parsed) ? parsed : [];
  } catch (_err) {
    products = [];
  }

  const currencyFormatter = new Intl.NumberFormat("ru-RU", {
    style: "currency",
    currency: "RUB",
    maximumFractionDigits: 2
  });

  const state = {
    query: "",
    seller: "all",
    sort: "name"
  };

  function formatPrice(product) {
    if (product && typeof product.price_value === "number" && Number.isFinite(product.price_value)) {
      return currencyFormatter.format(product.price_value / 100);
    }
    if (product && typeof product.price_raw === "string" && product.price_raw.trim()) {
      return product.price_raw.trim();
    }
    return "Цена не указана";
  }

  function safeText(value, fallback) {
    if (typeof value === "string") {
      const trimmed = value.trim();
      return trimmed || fallback;
    }
    return fallback;
  }

  function createCard(product) {
    const card = document.createElement("article");
    card.className = "card";

    const media = document.createElement("div");
    media.className = "card-media";
    if (product && typeof product.image === "string" && product.image.trim()) {
      const img = document.createElement("img");
      img.src = product.image;
      img.alt = safeText(product.name, "Товар");
      img.loading = "lazy";
      img.decoding = "async";
      media.appendChild(img);
    } else {
      const placeholder = document.createElement("span");
      placeholder.className = "card-placeholder";
      placeholder.textContent = "Нет фото";
      media.appendChild(placeholder);
    }

    const body = document.createElement("div");
    body.className = "card-body";

    const title = document.createElement("h2");
    title.className = "card-title";
    title.textContent = safeText(product.name, "Без названия");

    const meta = document.createElement("p");
    meta.className = "card-meta";
    const sellerBadge = document.createElement("span");
    sellerBadge.textContent = "Поставщик: " + safeText(product.seller, "Без поставщика");
    const categoryBadge = document.createElement("span");
    categoryBadge.textContent = "Категория: " + safeText(product.category, "Без категории");
    meta.appendChild(sellerBadge);
    meta.appendChild(categoryBadge);

    const description = document.createElement("p");
    description.className = "card-description";
    description.textContent = safeText(product.description, "Описание отсутствует.");

    const price = document.createElement("div");
    price.className = "card-price";
    price.textContent = formatPrice(product);

    body.appendChild(title);
    body.appendChild(meta);
    body.appendChild(description);
    body.appendChild(price);

    if (product && typeof product.url === "string" && product.url.trim()) {
      const link = document.createElement("a");
      link.className = "card-link";
      link.href = product.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = "Открыть товар";
      body.appendChild(link);
    }

    card.appendChild(media);
    card.appendChild(body);
    return card;
  }

  function normalizeText(value) {
    return String(value || "").toLocaleLowerCase("ru").trim();
  }

  function compareName(a, b) {
    return safeText(a.name, "").localeCompare(safeText(b.name, ""), "ru", { sensitivity: "base" });
  }

  function comparePriceAsc(a, b) {
    const av = typeof a.price_value === "number" && Number.isFinite(a.price_value) ? a.price_value : null;
    const bv = typeof b.price_value === "number" && Number.isFinite(b.price_value) ? b.price_value : null;
    if (av === null && bv === null) return compareName(a, b);
    if (av === null) return 1;
    if (bv === null) return -1;
    if (av !== bv) return av - bv;
    return compareName(a, b);
  }

  function comparePriceDesc(a, b) {
    const av = typeof a.price_value === "number" && Number.isFinite(a.price_value) ? a.price_value : null;
    const bv = typeof b.price_value === "number" && Number.isFinite(b.price_value) ? b.price_value : null;
    if (av === null && bv === null) return compareName(a, b);
    if (av === null) return 1;
    if (bv === null) return -1;
    if (av !== bv) return bv - av;
    return compareName(a, b);
  }

  function getSorted(items) {
    const copy = items.slice();
    if (state.sort === "price-asc") {
      copy.sort(comparePriceAsc);
    } else if (state.sort === "price-desc") {
      copy.sort(comparePriceDesc);
    } else {
      copy.sort(compareName);
    }
    return copy;
  }

  function getFiltered() {
    const query = normalizeText(state.query);
    return products.filter((product) => {
      const seller = safeText(product.seller, "Без поставщика");
      if (state.seller !== "all" && seller !== state.seller) {
        return false;
      }
      if (!query) {
        return true;
      }
      const haystack = normalizeText(product.name) + " " + normalizeText(product.description);
      return haystack.indexOf(query) !== -1;
    });
  }

  function formatMoney(value) {
    return currencyFormatter.format(value / 100);
  }

  function renderSummary(shownCount) {
    const total = products.length;
    const sellers = new Set();
    let minPrice = null;
    let maxPrice = null;

    for (const product of products) {
      sellers.add(safeText(product.seller, "Без поставщика"));
      if (typeof product.price_value === "number" && Number.isFinite(product.price_value)) {
        if (minPrice === null || product.price_value < minPrice) minPrice = product.price_value;
        if (maxPrice === null || product.price_value > maxPrice) maxPrice = product.price_value;
      }
    }

    let priceText = "нет данных";
    if (minPrice !== null && maxPrice !== null) {
      priceText = formatMoney(minPrice) + " — " + formatMoney(maxPrice);
    }

    summaryEl.textContent =
      "Показано " + shownCount + " из " + total +
      " · поставщиков: " + sellers.size +
      " · цены от " + (minPrice === null ? "—" : formatMoney(minPrice)) +
      " до " + (maxPrice === null ? "—" : formatMoney(maxPrice));

    if (total === 0) {
      summaryEl.textContent = "Показано 0 из 0 · поставщиков: 0 · цены: нет данных";
    } else if (minPrice === null) {
      summaryEl.textContent =
        "Показано " + shownCount + " из " + total +
        " · поставщиков: " + sellers.size +
        " · цены: нет данных";
    }
  }

  function render() {
    const filtered = getSorted(getFiltered());
    gridEl.replaceChildren();
    for (const product of filtered) {
      gridEl.appendChild(createCard(product));
    }
    emptyEl.hidden = filtered.length !== 0;
    renderSummary(filtered.length);
  }

  function fillSellerOptions() {
    const sellers = Array.from(
      new Set(products.map((product) => safeText(product.seller, "Без поставщика")))
    ).sort((a, b) => a.localeCompare(b, "ru", { sensitivity: "base" }));

    sellerEl.replaceChildren();
    const allOption = document.createElement("option");
    allOption.value = "all";
    allOption.textContent = "Все поставщики";
    sellerEl.appendChild(allOption);

    for (const seller of sellers) {
      const option = document.createElement("option");
      option.value = seller;
      option.textContent = seller;
      sellerEl.appendChild(option);
    }
  }

  let debounceTimer = null;
  searchEl.addEventListener("input", () => {
    const value = searchEl.value;
    window.clearTimeout(debounceTimer);
    debounceTimer = window.setTimeout(() => {
      state.query = value;
      render();
    }, 150);
  });

  sellerEl.addEventListener("change", () => {
    state.seller = sellerEl.value;
    render();
  });

  sortEl.addEventListener("change", () => {
    state.sort = sortEl.value;
    render();
  });

  fillSellerOptions();
  render();
})();
""".strip()


HTML_TEMPLATE = """<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>__TITLE__</title>
  <style>
__STYLE__
  </style>
</head>
<body>
  <div class="page">
    <header class="page-header">
      <h1>__TITLE__</h1>
      <p id="summary" class="summary" aria-live="polite">Загрузка каталога…</p>
    </header>

    <main>
      <section class="toolbar" aria-label="Фильтры и сортировка">
        <label class="control">
          <span class="control-label">Поиск</span>
          <input id="search" type="search" placeholder="По названию или описанию" autocomplete="off">
        </label>

        <label class="control">
          <span class="control-label">Поставщик</span>
          <select id="seller">
            <option value="all">Все поставщики</option>
          </select>
        </label>

        <label class="control">
          <span class="control-label">Сортировка</span>
          <select id="sort">
            <option value="name">По названию</option>
            <option value="price-asc">Цена: по возрастанию</option>
            <option value="price-desc">Цена: по убыванию</option>
          </select>
        </label>
      </section>

      <section id="grid" class="grid" aria-live="polite" aria-label="Список товаров"></section>
      <p id="empty" class="empty" hidden>Ничего не найдено. Попробуйте изменить фильтры.</p>
      <noscript>
        <p class="noscript">Для поиска, фильтрации и сортировки включите JavaScript. Данные каталога встроены в страницу.</p>
      </noscript>
    </main>
  </div>

  <script type="application/json" id="catalog-data">__DATA__</script>
  <script>
__SCRIPT__
  </script>
</body>
</html>
"""


def render_page(products: list[dict], title: str) -> str:
    """Рендерит самодостаточную HTML-страницу каталога."""
    safe_title = escape_html(title)
    # Важно: JSON подставляем последним, чтобы его содержимое не затрагивалось другими заменами.
    page = HTML_TEMPLATE.replace("__STYLE__", STYLE_CSS)
    page = page.replace("__SCRIPT__", APP_JS)
    page = page.replace("__TITLE__", safe_title)
    page = page.replace("__DATA__", json_for_script(products))
    return page


def build_catalog(input_path: Path, output_path: Path, title: str) -> list[str]:
    """Собирает catalog.html из JSON-каталога. Возвращает предупреждения."""
    products, warnings = load_products(input_path)
    page = render_page(products, title)
    output_path.write_text(page, encoding="utf-8")
    return warnings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="build_catalog.py",
        description="Генерирует статический HTML-каталог из JSON-файла с товарами.",
    )
    parser.add_argument(
        "-i",
        "--input",
        default=DEFAULT_INPUT,
        help=f"Путь к входному JSON (по умолчанию: {DEFAULT_INPUT})",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=DEFAULT_OUTPUT,
        help=f"Путь к выходному HTML (по умолчанию: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "-t",
        "--title",
        default=DEFAULT_TITLE,
        help=f"Заголовок страницы (по умолчанию: {DEFAULT_TITLE})",
    )
    return parser


def run(argv: list[str] | None = None) -> int:
    """CLI-обработчик. Возвращает код выхода, не вызывает sys.exit."""
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        return code if isinstance(code, int) else 2

    input_path = Path(args.input)
    output_path = Path(args.output)

    try:
        products, warnings = load_products(input_path)
        page = render_page(products, args.title)
        output_path.write_text(page, encoding="utf-8")
    except FileNotFoundError as exc:
        print(f"Ошибка: входной файл не найден: {exc.filename}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as exc:
        print(f"Ошибка: некорректный JSON: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Ошибка записи/чтения: {exc}", file=sys.stderr)
        return 1

    for warning in warnings:
        print(f"Предупреждение: {warning}", file=sys.stderr)

    print(f"Готово: {output_path} (товаров: {len(products)})")
    return 0


def main(argv: list[str] | None = None) -> int:
    return run(argv)


if __name__ == "__main__":
    sys.exit(main())
