from socket import *
import threading
import json  # Імпортуємо модуль json

server_socket = socket(AF_INET, SOCK_STREAM)
server_socket.bind(('localhost', 9090))
server_socket.listen(5)
print("Server running...")

# Словник для зберігання клієнтів за їхніми іменами користувачів
# Це дозволить легше ідентифікувати, хто вийшов/приєднався
connected_users = {}  # {username: client_socket}


# Для чатів, де ми хочемо знати, хто є учасником,
# можна додати структуру на кшталт {chat_name: [list_of_users_in_chat]}

def send_json_to_client(client_socket, message_dict):
    """
    Відправляє словник як JSON-рядок, завершений символом нового рядка '\n'.
    """
    try:
        json_message = json.dumps(message_dict)
        # Додаємо символ нового рядка та кодуємо в байти
        message_bytes = (json_message + '\n').encode('utf-8')
        client_socket.send(message_bytes)
    except Exception as e:
        print(f"Помилка відправки JSON клієнту: {e}")
        # Якщо відправка не вдалася, можливо, клієнт відключився
        # Обробка цього випадку буде нижче в handle_client


def broadcast(message_dict):
    """
    Надсилає JSON-повідомлення всім підключеним клієнтам.
    """
    # Створюємо копію списку ключів, щоб уникнути помилок під час ітерації,
    # якщо клієнти будуть видалятися під час відправки.
    for username, client_socket in list(connected_users.items()):
        send_json_to_client(client_socket, message_dict)


def handle_client(client_socket):
    user_name = None  # Зберігаємо ім'я користувача для цього з'єднання

    try:
        # Перше повідомлення від клієнта має бути його логін
        initial_data = client_socket.recv(1024).decode('utf-8').strip()
        # Оскільки клієнт відправляє JSON з '\n', можливо, доведеться обрізати
        # або перевірити, чи це повний JSON
        try:
            parsed_data = json.loads(initial_data)
            if parsed_data.get("type") == "login":
                user_name = parsed_data.get("username")
                if user_name:
                    connected_users[user_name] = client_socket
                    print(f"User '{user_name}' connected.")

                    # Повідомляємо всіх, що новий користувач приєднався
                    broadcast({"type": "user_joined", "username": user_name, "chat": "Logika"})
                else:
                    send_json_to_client(client_socket, {"type": "error", "message": "Invalid login format."})
                    client_socket.close()
                    return  # Закриваємо з'єднання, якщо логін недійсний
            else:
                send_json_to_client(client_socket, {"type": "error", "message": "First message must be login."})
                client_socket.close()
                return  # Закриваємо з'єднання, якщо перше повідомлення не логін
        except json.JSONDecodeError:
            print(f"Помилка декодування першого повідомлення від клієнта: {initial_data[:50]}...")
            send_json_to_client(client_socket, {"type": "error", "message": "Invalid JSON format in login."})
            client_socket.close()
            return

        buffer = ""  # Буфер для збору частин JSON-повідомлень
        message_delimiter = "\n"  # Очікуємо роздільник '\n' від клієнта

        while True:
            # Читаємо дані від клієнта
            data_chunk = client_socket.recv(4096).decode('utf-8')  # Збільшений буфер для отримання
            if not data_chunk:
                # Клієнт відключився
                break

            buffer += data_chunk

            # Розбираємо буфер на окремі JSON-повідомлення за роздільником
            while message_delimiter in buffer:
                json_str, buffer = buffer.split(message_delimiter, 1)
                json_str = json_str.strip()  # Видаляємо зайві пробіли

                if not json_str:  # Пропускаємо порожні рядки
                    continue

                try:
                    message_data = json.loads(json_str)

                    # Обробка різних типів повідомлень
                    msg_type = message_data.get("type")

                    if msg_type == "text":
                        # Додаємо інформацію про відправника та пересилаємо всім
                        message_data["sender"] = user_name  # Гарантуємо, що відправник встановлений сервером
                        broadcast(message_data)
                        print(
                            f"Received text from {user_name} in '{message_data.get('chat')}': {message_data.get('text')}")
                    elif msg_type == "voice":
                        # Пересилаємо голосове повідомлення всім
                        message_data["sender"] = user_name
                        broadcast(message_data)
                        print(f"Received voice from {user_name} in '{message_data.get('chat')}'")
                    elif msg_type == "logout":
                        print(f"User '{user_name}' requested logout.")
                        break  # Виходимо з циклу, щоб закрити з'єднання
                    else:
                        print(f"Невідомий тип повідомлення від {user_name}: {message_data}")
                        send_json_to_client(client_socket, {"type": "error", "message": "Unknown message type."})

                except json.JSONDecodeError:
                    print(f"Помилка декодування JSON від {user_name}. Пропускаємо: '{json_str[:100]}...'")
                    # Не потрібно змінювати буфер тут, оскільки split вже обробив його.
                    # Можливо, це неповний JSON або пошкоджений.

    except Exception as e:
        print(f"Error handling client {user_name if user_name else client_socket.getpeername()}: {e}")
    finally:
        # Видаляємо клієнта зі списку при відключенні
        if user_name and user_name in connected_users:
            del connected_users[user_name]
            print(f"User '{user_name}' disconnected.")
            # Повідомляємо всіх про вихід користувача
            broadcast({"type": "user_left", "username": user_name, "chat": "Logika"})
        try:
            client_socket.close()
        except:
            pass  # Якщо сокет вже закритий


# Основний цикл прийому нових підключень
while True:
    client_socket, addr = server_socket.accept()
    print(f"New connection from {addr}")
    # Створюємо потік для кожного нового клієнта
    threading.Thread(target=handle_client, args=(client_socket,), daemon=True).start()