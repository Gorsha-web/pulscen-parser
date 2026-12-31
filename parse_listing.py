import json
from bs4 import BeautifulSoup
import openpyxl

pages = ['page_1.html', 'page_2.html', 'page_3.html', 'page_4.html']
data = []

for page in pages:
    with open(page, 'r', encoding='utf-8') as file:
        content = file.read()
    soup = BeautifulSoup(content, 'html.parser')
    products = soup.select('li.product-listing__item')
    for product in products:
        title = ' '.join(product.select_one('.product-listing__product-name').get_text().split()) if product.select_one('.product-listing__product-name') else ''
        price = ' '.join(product.select_one('.product-listing__price').get_text().split()) if product.select_one('.product-listing__price') else ''
        availability = ' '.join(product.select_one('.product-listing__price-info-item').get_text().split()) if product.select_one('.product-listing__price-info-item') else ''
        seller = ' '.join(product.select_one('.product-listing__company-name-span-in-grid').get_text().split()) if product.select_one('.product-listing__company-name-span-in-grid') else ''
        url = product.select_one('a.product-listing__product-name')['href'] if product.select_one('a.product-listing__product-name') else ''
        data.append({
            'page': pages.index(page) + 1,
            'title': title,
            'price': price,
            'availability': availability,
            'seller': seller,
            'url': url
        })

with open('pulscen_all.json', 'w', encoding='utf-8') as file:
    json.dump(data, file, ensure_ascii=False, indent=2)

wb = openpyxl.Workbook()
ws = wb.active
ws.append(['page', 'title', 'price', 'availability', 'seller', 'url'])
for item in data:
    ws.append([item['page'], item['title'], item['price'], item['availability'], item['seller'], item['url']])
wb.save('pulscen_all.xlsx')

print(f'Количество записей: {len(data)}')
print('Первая запись:')
print(json.dumps(data[0], ensure_ascii=False, indent=4))
print('Последняя запись:')
print(json.dumps(data[-1], ensure_ascii=False, indent=4))