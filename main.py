import numpy as np
import threading
import time
import os
import json
import hashlib
from socket import *
import customtkinter as ctk
from tkinter import messagebox, filedialog
from PIL import Image, ImageDraw, ImageTk, ImageOps, ImageFont
import sounddevice as sd
import base64

# Налаштування customtkinter
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")

# Глобальні константи
FONT = ("Segoe UI", 12)
USERS_FILE = "nexus_users.json"
DEFAULT_AVATAR_PATH = "default_avatar.png"


def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()


def save_users(users_data):
    with open(USERS_FILE, "w") as f:
        json.dump(users_data, f, indent=4)


def load_users_data():
    if os.path.exists(USERS_FILE):
        with open(USERS_FILE, "r") as f:
            return json.load(f)
    return {}


def open_file(filepath):
    try:
        os.startfile(filepath)
    except AttributeError:
        try:
            from subprocess import call
            call(["open", filepath])
        except:
            call(["xdg-open", filepath])


def get_circular_avatar(image_path, size=(64, 64)):
    try:
        img = Image.open(image_path).convert("RGBA")
    except (FileNotFoundError, IOError):
        try:
            img = Image.open(DEFAULT_AVATAR_PATH).convert("RGBA")
        except (FileNotFoundError, IOError):
            img = Image.new("RGBA", size, color="gray")
    img = ImageOps.fit(img, size, Image.LANCZOS)
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse((0, 0, size[0], size[1]), fill=255)
    final_img = Image.new("RGBA", size)
    final_img.paste(img, (0, 0), mask)
    return ctk.CTkImage(light_image=final_img, dark_image=final_img, size=size)


class NexusApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Nexus")
        self.root.geometry("800x600")
        self.root.resizable(True, True)

        self.recording = False
        self.current_chat = "Logika"
        self.data_file = "nexus_data.json"
        self.logged_in_user = None
        self.client_socket = None
        self.receive_thread = None

        self.load_data()
        self.load_users_and_avatars()

        self.build_ui_elements_initialized = False
        self.show_login_screen()

        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        self.sidebar_width = 250
        self.animation_speed = 20
        self.animation_delay = 5
        self.animation_in_progress = False
        self.sidebar_visible = False

        if not os.path.exists(DEFAULT_AVATAR_PATH):
            default_avatar_img = Image.new("RGB", (64, 64), color="gray")
            draw = ImageDraw.Draw(default_avatar_img)
            try:
                font = ImageFont.truetype("arial.ttf", 30)
            except (ImportError, IOError):
                font = ImageFont.load_default()
            draw.text((10, 15), "", fill="white", font=font)
            default_avatar_img.save(DEFAULT_AVATAR_PATH)

    def load_data(self):
        if os.path.exists(self.data_file):
            with open(self.data_file, 'r', encoding='utf-8') as f:
                try:
                    data = json.load(f)
                    self.users = data.get("users", {"user": "password"})
                    loaded_chat_messages = data.get("chat_messages", {
                        "Logika": [],
                        "xacapyr_adgikovic": [],
                        "Saved Messages": []
                    })
                    self.chat_messages = {
                        chat_name: [
                            self.deserialize_message(msg) for msg in loaded_chat_messages.get(chat_name, [])
                        ]
                        for chat_name in loaded_chat_messages
                    }
                except json.JSONDecodeError:
                    messagebox.showerror("Помилка завантаження", "Пошкоджений файл даних. Створюємо новий.")
                    self.users = {"user": "password"}
                    self.chat_messages = {
                        "Logika": [],
                        "xacapyr_adgikovic": [],
                        "Saved Messages": []
                    }
        else:
            self.users = {"user": "password"}
            self.chat_messages = {
                "Logika": [],
                "xacapyr_adgikovic": [],
                "Saved Messages": []
            }

    def save_data(self):
        data_to_save = {
            "users": self.users,
            "chat_messages": {
                chat_name: [
                    self.serialize_message(msg) for msg in messages
                ]
                for chat_name, messages in self.chat_messages.items()
            }
        }
        with open(self.data_file, 'w', encoding='utf-8') as f:
            json.dump(data_to_save, f, indent=4, ensure_ascii=False)

    def load_users_and_avatars(self):
        self.user_data_storage = load_users_data()
        if not self.user_data_storage:
            self.user_data_storage = {}

    def save_user_data(self):
        save_users(self.user_data_storage)

    def get_user_profile(self, username):
        if username not in self.user_data_storage:
            self.user_data_storage[username] = {"username": username, "profile_pic": DEFAULT_AVATAR_PATH}
            self.save_user_data()
        return self.user_data_storage[username]

    def serialize_message(self, message):
        if message["type"] == "voice":
            return {
                "type": "voice",
                "audio_data": message["audio_data"].tolist(),
                "fs": message["fs"],
                "sender": message.get("sender", "Невідомий")
            }
        elif message["type"] == "text":
            return {
                "type": "text",
                "text": message["text"],
                "sender": message.get("sender", "Невідомий")
            }
        elif message["type"] == "file":
            return {
                "type": "file",
                "filename": message["filename"],
                "filepath": message.get("filepath", ""),
                "sender": message.get("sender", "Невідомий")
            }
        return message

    def deserialize_message(self, message):
        if message["type"] == "voice":
            return {
                "type": "voice",
                "audio_data": np.array(message["audio_data"], dtype='float32'),
                "fs": message["fs"],
                "sender": message.get("sender", "Невідомий")
            }
        elif message["type"] == "text":
            return {
                "type": "text",
                "text": message["text"],
                "sender": message.get("sender", "Невідомий")
            }
        elif message["type"] == "file":
            return {
                "type": "file",
                "filename": message["filename"],
                "filepath": message.get("filepath", ""),
                "sender": message.get("sender", "Невідомий")
            }
        return message

    def on_closing(self):
        self.save_data()
        self.save_user_data()
        if self.client_socket:
            try:
                logout_msg = {"type": "logout", "username": self.logged_in_user or "Unknown"}
                self.client_socket.send(json.dumps(logout_msg).encode('utf-8') + b'\n')
                self.client_socket.shutdown(SHUT_RDWR)
                self.client_socket.close()
            except Exception as e:
                print(f"Помилка при закритті сокета: {e}")
        self.root.destroy()

    def show_login_screen(self):
        if hasattr(self, 'register_frame') and self.register_frame.winfo_exists():
            self.register_frame.destroy()
        if hasattr(self, 'main_container_frame') and self.main_container_frame.winfo_exists():
            self.main_container_frame.destroy()

        self.login_frame = ctk.CTkFrame(self.root)
        self.login_frame.pack(fill="both", expand=True)

        ctk.CTkLabel(self.login_frame, text="Вхід до Nexus",
                     font=ctk.CTkFont(size=24, weight="bold")).pack(pady=40)

        self.username_entry = ctk.CTkEntry(self.login_frame, placeholder_text="Ім'я користувача", width=250, height=40)
        self.username_entry.pack(pady=10)

        self.password_entry = ctk.CTkEntry(self.login_frame, placeholder_text="Пароль", show="*", width=250, height=40)
        self.password_entry.pack(pady=10)
        self.password_entry.bind("<Return>", lambda event: self.attempt_login())

        login_button = ctk.CTkButton(self.login_frame, text="Увійти", command=self.attempt_login, width=200, height=40)
        login_button.pack(pady=10)

        register_link = ctk.CTkButton(self.login_frame, text="Немає акаунту? Зареєструватися",
                                      command=self.show_register_screen,
                                      fg_color="transparent",
                                      text_color=ctk.ThemeManager.theme["CTkButton"]["text_color"],
                                      hover_color=ctk.ThemeManager.theme["CTkButton"]["hover_color"])
        register_link.pack(pady=5)

    def show_register_screen(self):
        if hasattr(self, 'login_frame') and self.login_frame.winfo_exists():
            self.login_frame.destroy()

        self.register_frame = ctk.CTkFrame(self.root)
        self.register_frame.pack(fill="both", expand=True)

        ctk.CTkLabel(self.register_frame, text="Реєстрація нового акаунту",
                     font=ctk.CTkFont(size=24, weight="bold")).pack(pady=40)

        self.reg_username_entry = ctk.CTkEntry(self.register_frame, placeholder_text="Ім'я користувача", width=250,
                                               height=40)
        self.reg_username_entry.pack(pady=10)

        self.reg_password_entry = ctk.CTkEntry(self.register_frame, placeholder_text="Пароль", show="*", width=250,
                                               height=40)
        self.reg_password_entry.pack(pady=10)

        self.reg_confirm_password_entry = ctk.CTkEntry(self.register_frame, placeholder_text="Повторіть пароль",
                                                       show="*", width=250, height=40)
        self.reg_confirm_password_entry.pack(pady=10)
        self.reg_confirm_password_entry.bind("<Return>", lambda event: self.attempt_register())

        register_button = ctk.CTkButton(self.register_frame, text="Зареєструватися", command=self.attempt_register,
                                        width=200, height=40)
        register_button.pack(pady=10)

        back_to_login_link = ctk.CTkButton(self.register_frame, text="Вже є акаунт? Увійти",
                                           command=self.show_login_screen,
                                           fg_color="transparent",
                                           text_color=ctk.ThemeManager.theme["CTkButton"]["text_color"],
                                           hover_color=ctk.ThemeManager.theme["CTkButton"]["hover_color"])
        back_to_login_link.pack(pady=5)

    def attempt_login(self):
        username = self.username_entry.get()
        password = self.password_entry.get()

        if username in self.users and self.users[username] == password:
            self.logged_in_user = username
            messagebox.showinfo("Успішний вхід", f"Ви успішно увійшли як '{self.logged_in_user}'!")
            self.login_frame.destroy()

            self.current_user_profile = self.get_user_profile(self.logged_in_user)

            if not self.build_ui_elements_initialized:
                self.build_ui()
                self.build_ui_elements_initialized = True

            self.update_chat_list_ui()

            for widget in self.message_widgets:
                widget.destroy()
            self.message_widgets = []

            self.connect_to_server()

            self.switch_chat(self.current_chat)
        else:
            messagebox.showerror("Помилка входу", "Неправильне ім'я користувача або пароль.")

    def attempt_register(self):
        username = self.reg_username_entry.get().strip()
        password = self.reg_password_entry.get().strip()
        confirm_password = self.reg_confirm_password_entry.get().strip()

        if not username or not password or not confirm_password:
            messagebox.showerror("Помилка реєстрації", "Будь ласка, заповніть всі поля.")
            return

        if password != confirm_password:
            messagebox.showerror("Помилка реєстрації", "Паролі не співпадають.")
            return

        if username in self.users:
            messagebox.showerror("Помилка реєстрації", "Користувач з таким ім'ям вже існує. Будь ласка, виберіть інше.")
            return

        self.users[username] = password
        messagebox.showinfo("Успішна реєстрація", f"Акаунт '{username}' успішно зареєстровано! Тепер ви можете увійти.")
        self.save_data()
        self.show_login_screen()

    def connect_to_server(self):
        try:
            self.client_socket = socket(AF_INET, SOCK_STREAM)
            self.client_socket.connect(('localhost', 9090))
            self.client_socket.send(
                json.dumps({"type": "login", "username": self.logged_in_user}).encode('utf-8') + b'\n')
            self.receive_thread = threading.Thread(target=self.receive_messages_from_server, daemon=True)
            self.receive_thread.start()
            print("Підключено до сервера.")
        except ConnectionRefusedError:
            messagebox.showerror("Помилка підключення",
                                 "Не вдалося підключитися до сервера. Переконайтеся, що сервер запущений.")
            self.root.after(0, self.show_login_screen)
            self.logged_in_user = None
        except Exception as e:
            messagebox.showerror("Помилка мережі", f"Виникла помилка при підключенні: {e}")
            self.root.after(0, self.show_login_screen)
            self.logged_in_user = None

    def receive_messages_from_server(self):
        buffer = ""
        message_delimiter = "\n"
        while True:
            try:
                raw_data_chunk = self.client_socket.recv(8192).decode('utf-8')
                if not raw_data_chunk:
                    print("Сервер відключився.")
                    break
                buffer += raw_data_chunk
                while message_delimiter in buffer:
                    json_str, buffer = buffer.split(message_delimiter, 1)
                    json_str = json_str.strip()
                    if not json_str:
                        continue
                    try:
                        server_message = json.loads(json_str)
                        self.root.after(0, self.process_server_message, server_message)
                    except json.JSONDecodeError:
                        print(f"Помилка декодування JSON. Пропускаємо пошкоджений фрагмент: '{json_str[:100]}...'")
            except OSError:
                print("Сокет закрито, потік прийому зупинено.")
                break
            except Exception as e:
                print(f"Помилка прийому повідомлення: {e}")
                break
        self.root.after(0, self.handle_server_disconnect)

    def process_server_message(self, message_data):
        msg_type = message_data.get("type")
        chat_name = message_data.get("chat", self.current_chat)
        sender = message_data.get("sender", "Невідомий")

        if chat_name not in self.chat_messages:
            self.chat_messages[chat_name] = []
            print(f"Додано новий чат: {chat_name}")
            self.update_chat_list_ui()

        message_to_store = None

        sender_profile = self.get_user_profile(sender)
        sender_avatar = get_circular_avatar(sender_profile["profile_pic"], size=(30, 30))

        if msg_type == "text":
            text = message_data.get("text")
            if text is not None:
                message_to_store = {"type": "text", "text": text, "sender": sender}
                if chat_name == self.current_chat:
                    self.add_message_bubble(text, sender=sender, avatar=sender_avatar)
        elif msg_type == "voice":
            audio_data_list = message_data.get("audio_data")
            fs = message_data.get("fs")
            if audio_data_list is not None and fs is not None:
                audio_data = np.array(audio_data_list, dtype='float32')
                message_to_store = {"type": "voice", "audio_data": audio_data, "fs": fs, "sender": sender}
                if chat_name == self.current_chat:
                    self.add_voice_bubble(audio_data, fs, sender=sender, avatar=sender_avatar)
        elif msg_type == "file":
            filename = message_data.get("filename")
            file_content_base64 = message_data.get("file_content")
            if filename is not None and file_content_base64 is not None:
                if not os.path.exists("received_files"):
                    os.makedirs("received_files")

                filepath = os.path.join("received_files", filename)
                try:
                    with open(filepath, "wb") as f:
                        f.write(base64.b64decode(file_content_base64.encode('utf-8')))
                    message_to_store = {"type": "file", "filename": filename, "filepath": filepath, "sender": sender}
                    if chat_name == self.current_chat:
                        self.add_file_bubble(filename, sender=sender, filepath=filepath, avatar=sender_avatar)
                except Exception as e:
                    print(f"Помилка при збереженні файлу: {e}")
                    message_to_store = {"type": "text", "text": f"Не вдалося зберегти файл: {filename}",
                                        "sender": "Система"}
                    if chat_name == self.current_chat:
                        self.add_message_bubble(message_to_store['text'], sender="Система", is_system_message=True)
        elif msg_type == "user_joined":
            user = message_data.get("username")
            if user and user != self.logged_in_user:
                system_text = f"'{user}' приєднався до чату."
                message_to_store = {"type": "text", "text": system_text, "sender": "Система"}
                if chat_name == self.current_chat:
                    self.add_message_bubble(system_text, sender="Система", is_system_message=True)
        elif msg_type == "user_left":
            user = message_data.get("username")
            if user and user != self.logged_in_user:
                system_text = f"'{user}' покинув чат."
                message_to_store = {"type": "text", "text": system_text, "sender": "Система"}
                if chat_name == self.current_chat:
                    self.add_message_bubble(system_text, sender="Система", is_system_message=True)

        if message_to_store:
            self.chat_messages[chat_name].append(message_to_store)
            self.save_data()

    def handle_server_disconnect(self):
        if self.client_socket:
            try:
                self.client_socket.close()
            except Exception:
                pass
            self.client_socket = None
        messagebox.showwarning("Відключення", "З'єднання з сервером втрачено.")
        self.root.after(0, self.show_login_screen)

    def build_ui(self):
        self.main_container_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        self.main_container_frame.pack(fill="both", expand=True, padx=0, pady=0)

        self.main_container_frame.grid_rowconfigure(0, weight=1)
        self.main_container_frame.grid_columnconfigure(0, weight=0)
        self.main_container_frame.grid_columnconfigure(1, weight=1)

        self.create_profile_sidebar()
        self.sidebar_frame.grid_remove()

        self.chat_frame_container = ctk.CTkFrame(self.main_container_frame, fg_color="transparent")
        self.chat_frame_container.grid(row=0, column=1, sticky="nsew", padx=10, pady=10)

        self.top_bar_frame = ctk.CTkFrame(self.chat_frame_container, height=50)
        self.top_bar_frame.pack(fill="x", padx=0, pady=5)
        self.top_bar_frame.pack_propagate(False)

        self.profile_button = ctk.CTkButton(self.top_bar_frame, text="☰ Профіль",
                                            command=self.toggle_sidebar,
                                            width=100, height=30, corner_radius=10)
        self.profile_button.pack(side="left", padx=5, pady=5)

        self.day_mode_button = ctk.CTkButton(self.top_bar_frame, text=" День",
                                             command=lambda: ctk.set_appearance_mode("light"),
                                             width=80, height=30, corner_radius=10)
        self.day_mode_button.pack(side="right", padx=(5, 0), pady=5)
        self.night_mode_button = ctk.CTkButton(self.top_bar_frame, text=" Ніч",
                                               command=lambda: ctk.set_appearance_mode("dark"),
                                               width=80, height=30, corner_radius=10)
        self.night_mode_button.pack(side="right", padx=(5, 5), pady=5)

        self.chat_list_frame = ctk.CTkFrame(self.chat_frame_container, width=200)
        self.chat_list_frame.pack(side="left", fill="y", padx=(0, 10), pady=0)
        self.chat_list_frame.pack_propagate(False)

        self.chat_list_label = ctk.CTkLabel(self.chat_list_frame, text="Чати",
                                            font=ctk.CTkFont(size=18, weight="bold"))
        self.chat_list_label.pack(pady=(10, 5))

        self.chat_buttons_frame = ctk.CTkScrollableFrame(self.chat_list_frame, fg_color="transparent")
        self.chat_buttons_frame.pack(fill="both", expand=True)

        self.chat_buttons = {}
        self.update_chat_list_ui()

        self.chat_and_entry_frame = ctk.CTkFrame(self.chat_frame_container)
        self.chat_and_entry_frame.pack(side="right", fill="both", expand=True, padx=0, pady=0)

        self.current_chat_label = ctk.CTkLabel(self.chat_and_entry_frame, text=f"Вибраний чат: {self.current_chat}",
                                               font=ctk.CTkFont(size=16, weight="bold"))
        self.current_chat_label.pack(pady=(0, 5))

        self.chat_frame = ctk.CTkScrollableFrame(self.chat_and_entry_frame, height=450)
        self.chat_frame.pack(fill="both", expand=True, padx=5, pady=5)
        self.message_widgets = []

        self.entry_controls_frame = ctk.CTkFrame(self.chat_and_entry_frame, fg_color="transparent")
        self.entry_controls_frame.pack(fill="x", pady=5)

        self.entry_field = ctk.CTkEntry(self.entry_controls_frame, placeholder_text="Напишіть повідомлення...",
                                        height=35)
        self.entry_field.pack(side="left", padx=5, pady=5, fill="x", expand=True)
        self.entry_field.bind("<Return>", lambda event: self.send_message())

        self.send_btn = ctk.CTkButton(self.entry_controls_frame, text="➤", width=40, height=35,
                                      command=self.send_message, font=ctk.CTkFont(size=16, weight="bold"))
        self.send_btn.pack(side="left", padx=5)

        self.file_btn = ctk.CTkButton(self.entry_controls_frame, text="📎", width=40, height=35,
                                      command=self.send_file, font=ctk.CTkFont(size=16))
        self.file_btn.pack(side="left", padx=5)

        self.voice_btn = ctk.CTkButton(self.entry_controls_frame, text="🎤", width=40, height=35,
                                       command=self.toggle_record, font=ctk.CTkFont(size=16))
        self.voice_btn.pack(side="left", padx=5)

    def create_profile_sidebar(self):
        self.sidebar_frame = ctk.CTkFrame(self.main_container_frame, width=self.sidebar_width, corner_radius=0)
        self.sidebar_frame.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        self.sidebar_frame.grid_propagate(False)

        ctk.CTkLabel(self.sidebar_frame, text="Ваш Профіль", font=("Segoe UI", 16, "bold")).pack(pady=20)

        self.sidebar_avatar_label = ctk.CTkLabel(self.sidebar_frame, text="")
        self.sidebar_avatar_label.pack(pady=10)

        self.change_photo_button = ctk.CTkButton(self.sidebar_frame, text="Змінити фото",
                                                 command=self.change_profile_photo,
                                                 fg_color="#3B8ED0",
                                                 hover_color="#36719F")
        self.change_photo_button.pack(pady=5)

        ctk.CTkLabel(self.sidebar_frame, text="Змінити нікнейм:", font=FONT).pack(pady=10)
        self.nickname_entry = ctk.CTkEntry(self.sidebar_frame, font=FONT, width=200)
        self.nickname_entry.pack(pady=5)
        if self.logged_in_user:
            self.nickname_entry.insert(0, self.logged_in_user)

        self.save_nickname_button = ctk.CTkButton(self.sidebar_frame, text="Зберегти нікнейм",
                                                  command=self.update_nickname)
        self.save_nickname_button.pack(pady=5)

        self.update_sidebar_avatar()

    def toggle_sidebar(self):
        if self.animation_in_progress:
            return

        self.animation_in_progress = True
        if self.sidebar_visible:
            self.animate_sidebar(0)
            self.sidebar_visible = False
        else:
            self.sidebar_frame.grid()
            self.sidebar_frame.lift()
            self.animate_sidebar(self.sidebar_width)
            self.sidebar_visible = True

    def animate_sidebar(self, target_width):
        current_width = self.main_container_frame.grid_columnconfigure(0)['minsize']

        if current_width == target_width:
            self.animation_in_progress = False
            if target_width == 0:
                self.sidebar_frame.grid_remove()
            return

        step = self.animation_speed if target_width > current_width else -self.animation_speed
        new_width = current_width + step
        if (step > 0 and new_width >= target_width) or (step < 0 and new_width <= target_width):
            new_width = target_width

        self.main_container_frame.grid_columnconfigure(0, minsize=new_width)
        self.root.update_idletasks()

        if new_width != target_width:
            self.root.after(self.animation_delay, self.animate_sidebar, target_width)
        else:
            self.animation_in_progress = False
            if target_width == 0:
                self.sidebar_frame.grid_remove()

    def update_sidebar_avatar(self):
        if self.logged_in_user:
            avatar_path = self.get_user_profile(self.logged_in_user).get("profile_pic", DEFAULT_AVATAR_PATH)
            self.sidebar_current_avatar = get_circular_avatar(avatar_path, size=(80, 80))
            self.sidebar_avatar_label.configure(image=self.sidebar_current_avatar)

    def update_nickname(self):
        new_nickname = self.nickname_entry.get().strip()
        old_nickname = self.logged_in_user

        if not new_nickname:
            messagebox.showerror("Помилка", "Нікнейм не може бути порожнім.")
            return

        if new_nickname != old_nickname and new_nickname in self.users:
            messagebox.showerror("Помилка", "Цей нікнейм вже зайнятий.")
            return

        if new_nickname == old_nickname:
            messagebox.showinfo("Нікнейм", "Новий нікнейм такий же, як і старий.")
            return

        user_profile = self.get_user_profile(old_nickname)
        user_profile['username'] = new_nickname
        self.users[new_nickname] = self.users.pop(old_nickname)
        self.logged_in_user = new_nickname
        self.save_data()
        self.save_user_data()

        messagebox.showinfo("Успіх", f"Нікнейм змінено на '{new_nickname}'")
        self.nickname_entry.delete(0, ctk.END)
        self.nickname_entry.insert(0, new_nickname)
        self.update_chat_list_ui()

    def change_profile_photo(self):
        file_path = filedialog.askopenfilename(title="Виберіть нове фото профілю",
                                               filetypes=[("Файли зображень", "*.png *.jpg *.jpeg *.gif")])
        if file_path:
            user_profile = self.get_user_profile(self.logged_in_user)
            user_profile['profile_pic'] = file_path
            self.save_user_data()
            self.update_sidebar_avatar()
            messagebox.showinfo("Успіх", "Фото профілю оновлено!")
        else:
            messagebox.showinfo("Скасовано", "Вибір фото скасовано.")

    def update_chat_list_ui(self):
        for widget in self.chat_buttons_frame.winfo_children():
            widget.destroy()
        self.chat_buttons = {}
        sorted_chat_names = sorted(self.chat_messages.keys(),
                                   key=lambda x: (x != "Logika", x != "xacapyr_adgikovic", x != "Saved Messages", x))
        for chat_name in sorted_chat_names:
            button = ctk.CTkButton(self.chat_buttons_frame, text=chat_name,
                                   command=lambda name=chat_name: self.switch_chat(name),
                                   height=40, corner_radius=8,
                                   font=ctk.CTkFont(size=14))
            button.pack(fill="x", padx=10, pady=5)
            self.chat_buttons[chat_name] = button
        if self.current_chat in self.chat_buttons:
            self.chat_buttons[self.current_chat].configure(fg_color=ctk.ThemeManager.theme["CTkButton"]["hover_color"])

    def switch_chat(self, chat_name):
        for widget in self.message_widgets:
            widget.destroy()
        self.message_widgets = []
        self.current_chat = chat_name
        self.current_chat_label.configure(text=f"Вибраний чат: {self.current_chat}")
        self.load_chat_messages()
        for name, button in self.chat_buttons.items():
            if name == chat_name:
                button.configure(fg_color=ctk.ThemeManager.theme["CTkButton"]["hover_color"])
            else:
                button.configure(fg_color=ctk.ThemeManager.theme["CTkButton"]["fg_color"])

    def load_chat_messages(self):
        if self.current_chat not in self.chat_messages:
            self.chat_messages[self.current_chat] = []
        for msg_data in self.chat_messages[self.current_chat]:
            sender_profile = self.get_user_profile(msg_data.get("sender", "Невідомий"))
            sender_avatar = get_circular_avatar(sender_profile["profile_pic"], size=(30, 30))
            if msg_data["type"] == "text":
                self.add_message_bubble(msg_data["text"], sender=msg_data.get("sender", "Невідомий"), initial_load=True,
                                        avatar=sender_avatar)
            elif msg_data["type"] == "voice":
                self.add_voice_bubble(np.copy(msg_data["audio_data"]), msg_data["fs"],
                                      sender=msg_data.get("sender", "Невідомий"), initial_load=True,
                                      avatar=sender_avatar)
            elif msg_data["type"] == "file":
                self.add_file_bubble(msg_data["filename"], sender=msg_data.get("sender", "Невідомий"),
                                     filepath=msg_data["filepath"], initial_load=True, avatar=sender_avatar)

    def add_message_bubble(self, text, sender, initial_load=False, is_system_message=False, avatar=None):
        is_current_user = (sender == self.logged_in_user)

        message_frame = ctk.CTkFrame(self.chat_frame, fg_color="transparent")
        message_frame.grid_columnconfigure(1, weight=1)

        if is_system_message:
            bubble_color = ctk.ThemeManager.theme["CTkFrame"]["fg_color"][
                0] if ctk.get_appearance_mode() == "light" else ctk.ThemeManager.theme["CTkFrame"]["fg_color"][1]
            anchor_side = "center"
            display_text = f"📢 {text}"
            bubble = ctk.CTkFrame(message_frame, corner_radius=10)
            label = ctk.CTkLabel(bubble, text=display_text, anchor="w", justify="left", wraplength=280)
            label.pack(padx=10, pady=5)
            bubble.pack(anchor=anchor_side, pady=5, padx=10)
        else:
            if is_current_user:
                bubble_color = "#2d2d44" if ctk.get_appearance_mode() == "dark" else "#cfe2ff"
                anchor_side = "e"
                display_text = "Ви:"
            else:
                bubble_color = "#3a3f42" if ctk.get_appearance_mode() == "dark" else "#f0f2f5"
                anchor_side = "w"
                display_text = f"{sender}:"

            avatar_label = ctk.CTkLabel(message_frame, text="", image=avatar)
            avatar_label.grid(row=0, column=0, rowspan=2, padx=(0, 5), pady=(0, 0), sticky="nw")

            username_label = ctk.CTkLabel(message_frame, text=display_text, font=("Segoe UI", 10, "bold"), anchor="w")
            username_label.grid(row=0, column=1, sticky="w", pady=(0, 2))

            bubble = ctk.CTkFrame(message_frame, corner_radius=10, fg_color=bubble_color)

            text_color = "white" if ctk.get_appearance_mode() == "dark" else "black"
            label = ctk.CTkLabel(bubble, text=text, anchor="w", justify="left", wraplength=280, text_color=text_color)
            label.pack(padx=10, pady=5)

            bubble.grid(row=1, column=1, sticky="w", pady=(0, 5))

        message_frame.pack(anchor=anchor_side, pady=5, padx=10, fill="x")
        self.message_widgets.append(message_frame)

        if not initial_load:
            self.chat_frame._parent_canvas.yview_moveto(1.0)

    def add_voice_bubble(self, audio_data, fs, sender, initial_load=False, avatar=None):
        is_current_user = (sender == self.logged_in_user)

        message_frame = ctk.CTkFrame(self.chat_frame, fg_color="transparent")
        message_frame.grid_columnconfigure(1, weight=1)

        if is_current_user:
            bubble_color = "#2d2d44" if ctk.get_appearance_mode() == "dark" else "#cfe2ff"
            anchor_side = "e"
            prefix_text = "Ви"
        else:
            bubble_color = "#3a3f42" if ctk.get_appearance_mode() == "dark" else "#f0f2f5"
            anchor_side = "w"
            prefix_text = f"{sender}"

        duration_seconds = len(audio_data) / fs
        mins = int(duration_seconds // 60)
        secs = int(duration_seconds % 60)
        duration_str = f"{mins:02d}:{secs:02d}"

        avatar_label = ctk.CTkLabel(message_frame, text="", image=avatar)
        avatar_label.grid(row=0, column=0, rowspan=2, padx=(0, 5), pady=(0, 0), sticky="nw")

        username_label = ctk.CTkLabel(message_frame, text=f"{prefix_text}:", font=("Segoe UI", 10, "bold"), anchor="w")
        username_label.grid(row=0, column=1, sticky="w", pady=(0, 2))

        bubble = ctk.CTkFrame(message_frame, corner_radius=10, fg_color=bubble_color)
        play_btn = ctk.CTkButton(bubble, text="▶️", width=30, height=30,
                                 command=lambda: self.play_voice_message(audio_data, fs), font=ctk.CTkFont(size=16))
        play_btn.pack(side="left", padx=5, pady=5)

        text_color = "white" if ctk.get_appearance_mode() == "dark" else "black"
        label = ctk.CTkLabel(bubble, text=f"🎙️ Голосове ({duration_str})", anchor="w", justify="left", wraplength=200,
                             text_color=text_color)
        label.pack(side="left", padx=5, pady=5, fill="x", expand=True)

        bubble.grid(row=1, column=1, sticky="w", pady=(0, 5))

        message_frame.pack(anchor=anchor_side, pady=5, padx=10, fill="x")
        self.message_widgets.append(message_frame)

        if not initial_load:
            self.chat_frame._parent_canvas.yview_moveto(1.0)

    def add_file_bubble(self, filename, sender, filepath, initial_load=False, avatar=None):
        is_current_user = (sender == self.logged_in_user)

        message_frame = ctk.CTkFrame(self.chat_frame, fg_color="transparent")
        message_frame.grid_columnconfigure(1, weight=1)

        if is_current_user:
            bubble_color = "#2d2d44" if ctk.get_appearance_mode() == "dark" else "#cfe2ff"
            anchor_side = "e"
            prefix_text = "Ви"
        else:
            bubble_color = "#3a3f42" if ctk.get_appearance_mode() == "dark" else "#f0f2f5"
            anchor_side = "w"
            prefix_text = f"{sender}"

        avatar_label = ctk.CTkLabel(message_frame, text="", image=avatar)
        avatar_label.grid(row=0, column=0, rowspan=2, padx=(0, 5), pady=(0, 0), sticky="nw")

        username_label = ctk.CTkLabel(message_frame, text=f"{prefix_text}:", font=("Segoe UI", 10, "bold"), anchor="w")
        username_label.grid(row=0, column=1, sticky="w", pady=(0, 2))

        bubble = ctk.CTkFrame(message_frame, corner_radius=10, fg_color=bubble_color)
        label = ctk.CTkLabel(bubble, text=f"📎 {filename}", font=FONT, anchor="w", wraplength=280)
        label.pack(padx=10, pady=5)
        label.bind("<Button-1>", lambda e, fp=filepath: open_file(fp))

        link_color = ctk.ThemeManager.theme["CTkButton"]["text_color"] if ctk.get_appearance_mode() == "dark" else \
        ctk.ThemeManager.theme["CTkButton"]["fg_color"][1]
        label.configure(text_color=link_color, cursor="hand2")

        bubble.grid(row=1, column=1, sticky="w", pady=(0, 5))

        message_frame.pack(anchor=anchor_side, pady=5, padx=10, fill="x")
        self.message_widgets.append(message_frame)

        if not initial_load:
            self.chat_frame._parent_canvas.yview_moveto(1.0)

    def play_voice_message(self, audio_data, fs):
        try:
            sd.play(audio_data, fs)
        except Exception as e:
            messagebox.showerror("Помилка відтворення", f"Не вдалося відтворити аудіо: {str(e)}\n"
                                                        "Переконайтеся, що на пристрої доступні пристрої відтворення звуку.")

    def send_message(self):
        msg = self.entry_field.get().strip()
        if not msg:
            return
        if not self.logged_in_user or not self.client_socket:
            messagebox.showwarning("Помилка", "Будь ласка, увійдіть і підключіться до сервера.")
            return

        self.entry_field.delete(0, "end")
        message_to_send = {
            "type": "text",
            "chat": self.current_chat,
            "sender": self.logged_in_user,
            "text": msg
        }
        try:
            self.client_socket.send(json.dumps(message_to_send).encode('utf-8') + b'\n')
        except Exception as e:
            messagebox.showerror("Помилка відправки", f"Не вдалося відправити повідомлення: {e}")

    def send_file(self):
        if not self.logged_in_user or not self.client_socket:
            messagebox.showwarning("Помилка", "Будь ласка, увійдіть і підключіться до сервера.")
            return

        file_path = filedialog.askopenfilename()
        if file_path:
            filename = os.path.basename(file_path)
            try:
                with open(file_path, "rb") as f:
                    file_content_base64 = base64.b64encode(f.read()).decode('utf-8')

                message_to_send = {
                    "type": "file",
                    "chat": self.current_chat,
                    "sender": self.logged_in_user,
                    "filename": filename,
                    "file_content": file_content_base64
                }
                self.client_socket.send(json.dumps(message_to_send).encode('utf-8') + b'\n')
            except FileNotFoundError:
                messagebox.showerror("Помилка", f"Файл '{filename}' не знайдено.")
            except Exception as e:
                messagebox.showerror("Помилка відправки", f"Не вдалося відправити файл: {e}")

    def toggle_record(self):
        if not self.logged_in_user or not self.client_socket:
            messagebox.showwarning("Помилка запису", "Будь ласка, увійдіть і підключіться до сервера.")
            return

        if not self.recording:
            self.voice_btn.configure(text="⏹️")
            self.recording = True
            threading.Thread(target=self.record_voice, daemon=True).start()
        else:
            self.recording = False

    def record_voice(self):
        fs = 44100
        seconds_max = 30
        temp_msg_bubble = ctk.CTkFrame(self.chat_frame, corner_radius=10)
        temp_label = ctk.CTkLabel(temp_msg_bubble, text="🔴 Запис голосового... Натисніть ⏹️ для зупинки.",
                                  anchor="w", justify="left", wraplength=280)
        temp_label.pack(padx=10, pady=5)
        temp_msg_bubble.pack(anchor="w", pady=5, padx=10, fill="x")
        self.message_widgets.append(temp_msg_bubble)
        self.chat_frame._parent_canvas.yview_moveto(1.0)
        audio_data_recorded = np.array([], dtype='float32')

        try:
            with sd.InputStream(samplerate=fs, channels=1, dtype='float32') as stream:
                start_time = time.time()
                while self.recording and (time.time() - start_time) < seconds_max:
                    chunk, overflowed = stream.read(1024)
                    audio_data_recorded = np.append(audio_data_recorded, chunk)
                    time.sleep(0.01)

            self.root.after(0, self.voice_btn.configure, {"text": "🎤"})
            if temp_msg_bubble in self.message_widgets:
                temp_msg_bubble.destroy()
                self.message_widgets.remove(temp_msg_bubble)

            if audio_data_recorded.size > 0.5 * fs:
                voice_message_to_send = {
                    "type": "voice",
                    "chat": self.current_chat,
                    "sender": self.logged_in_user,
                    "audio_data": audio_data_recorded.tolist(),
                    "fs": fs
                }
                try:
                    self.client_socket.send(json.dumps(voice_message_to_send).encode('utf-8') + b'\n')
                except Exception as e:
                    messagebox.showerror("Помилка відправки", f"Не вдалося відправити голосове повідомлення: {e}")
            else:
                msg_text = "Запис голосового повідомлення скасовано або занадто короткий."
                self.add_message_bubble(msg_text, sender="Система", is_system_message=True)
                self.chat_messages[self.current_chat].append({"type": "text", "text": msg_text, "sender": "Система"})
                self.save_data()
        except Exception as e:
            messagebox.showerror("Помилка запису", f"Не вдалося записати аудіо: {str(e)}\n"
                                                   "Переконайтеся, що мікрофон підключений і дозволи на доступ надані.")
            self.root.after(0, self.voice_btn.configure, {"text": "🎤"})
            self.recording = False
            if temp_msg_bubble in self.message_widgets:
                temp_msg_bubble.destroy()
                self.message_widgets.remove(temp_msg_bubble)


if __name__ == "__main__":
    root = ctk.CTk()
    app = NexusApp(root)
    root.mainloop()