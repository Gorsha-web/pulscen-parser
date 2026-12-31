import os
import json
from bs4 import BeautifulSoup
import re

files = ['item_1.html', 'item_2.html', 'item_3.html']
items_details = []

for file in files:
    with open(file, 'r', encoding='utf-8') as f:
        content = f.read()
        soup = BeautifulSoup(content, 'html.parser')

        title = soup.find('h1', class_='product-info__header').get_text(strip=True)
        phones = re.findall(r'(?:\+7|8) *\([0-9]{3,4}\) *[0-9-]{5,10}', content)
        description = ' '.join(soup.find('div', class_='product-description').get_text(' ').split()) if soup.find('div', class_='product-description') else ''
        delivery_and_address = ' '.join(soup.find('div', class_='product-deliveries__type').get_text(' ').split()) if soup.find('div', class_='product-deliveries__type') else ' '.join(soup.find('div', class_='product-deliveries__description-text').get_text(' ').split()) if soup.find('div', class_='product-deliveries__description-text') else ''

        items_details.append({'file': file, 'title': title, 'phone': phones, 'description': description, 'delivery_and_address': delivery_and_address})

with open('items_details.json', 'w', encoding='utf-8') as f:
    json.dump(items_details, f, ensure_ascii=False, indent=4)

for item in items_details:
    print(item)
