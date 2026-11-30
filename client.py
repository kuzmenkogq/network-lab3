import json

import requests

BASE_URL = "http://127.0.0.1:8000"


class ShopClient:
    def __init__(self, base_url, username, password):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.auth = (username, password)

    def _request(self, method, path, **kwargs):
        response = self.session.request(method, self.base_url + path, timeout=10, **kwargs)
        try:
            data = response.json()
        except ValueError:
            data = response.text
        return response.status_code, data

    def get_items(self):
        return self._request("GET", "/items")

    def get_item(self, item_id):
        return self._request("GET", f"/items/{item_id}")

    def create_item(self, item):
        return self._request("POST", "/items", json=item)

    def update_item(self, item_id, fields):
        return self._request("PUT", f"/items/{item_id}", json=fields)

    def update_items(self, items):
        return self._request("PUT", "/items", json=items)

    def delete_item(self, item_id):
        return self._request("DELETE", f"/items/{item_id}")

    def delete_items(self):
        return self._request("DELETE", "/items")


def print_result(status, data):
    print(f"\nStatus: {status}")
    print(json.dumps(data, ensure_ascii=False, indent=2))


def print_table(items):
    if not items:
        print("\nКаталог порожній")
        return
    print(f"\n{'ID':>4}  {'Name':<15} {'Price':>9} {'Color':<10} {'Weight':>7} {'Qty':>5}")
    print("-" * 56)
    for i in items:
        print(f"{i['id']:>4}  {i['name']:<15} {i['price']:>9.2f} {i['color']:<10} "
              f"{i['weight']:>7.2f} {i['quantity']:>5}")


def ask_number(prompt, cast=float, required=True):
    while True:
        value = input(prompt).strip()
        if not value and not required:
            return None
        try:
            return cast(value)
        except ValueError:
            print("Невірне число, спробуйте ще раз")


def ask_text(prompt, required=True):
    while True:
        value = input(prompt).strip()
        if value or not required:
            return value or None
        print("Поле не може бути порожнім")


def ask_item(partial=False):
    req = not partial
    item = {
        "name": ask_text("Назва: ", req),
        "price": ask_number("Ціна: ", float, req),
        "color": ask_text("Колір: ", req),
        "weight": ask_number("Вага (кг): ", float, req),
        "quantity": ask_number("Кількість: ", int, req),
    }
    return {k: v for k, v in item.items() if v is not None}


MENU = """
===== Каталог товарів =====
1. Показати всі товари
2. Показати товар за ID
3. Додати товар
4. Оновити товар
5. Видалити товар
6. Видалити всі товари
0. Вихід
"""


def main():
    print("Підключення до", BASE_URL)
    username = input("Username: ").strip()
    password = input("Password: ").strip()
    client = ShopClient(BASE_URL, username, password)

    try:
        status, data = client.get_items()
    except requests.ConnectionError:
        print("Сервер недоступний. Запустіть server.py")
        return
    if status == 401:
        print("Невірний логін або пароль")
        return

    while True:
        print(MENU)
        choice = input("Ваш вибір: ").strip()
        try:
            if choice == "1":
                status, data = client.get_items()
                if status == 200:
                    print_table(data)
                else:
                    print_result(status, data)
            elif choice == "2":
                item_id = ask_number("ID товару: ", int)
                print_result(*client.get_item(item_id))
            elif choice == "3":
                print_result(*client.create_item(ask_item()))
            elif choice == "4":
                item_id = ask_number("ID товару: ", int)
                print("Залиште поле порожнім, щоб не змінювати його")
                print_result(*client.update_item(item_id, ask_item(partial=True)))
            elif choice == "5":
                item_id = ask_number("ID товару: ", int)
                print_result(*client.delete_item(item_id))
            elif choice == "6":
                if input("Видалити ВСІ товари? (y/n): ").strip().lower() == "y":
                    print_result(*client.delete_items())
            elif choice == "0":
                break
            else:
                print("Невідома команда")
        except requests.ConnectionError:
            print("Сервер недоступний")


if __name__ == "__main__":
    main()
