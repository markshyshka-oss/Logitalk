import threading
import os
import socket
from customtkinter import *
from tkinter import filedialog
from PIL import Image
from datetime import datetime

# ---------- Настройки сервера — проверь их! ----------
SERVER_HOST = '6.tcp.eu.ngrok.io'   # <-- проверь адрес ngrok или поставь '127.0.0.1' для локального теста
SERVER_PORT = 19439                 # <-- проверь порт
CONNECT_TIMEOUT = 5                 # seconds

class MainWindow(CTk):
    def __init__(self):
        super().__init__()
        self.title("Чат")
        self.minsize(400, 300)
        self.geometry("700x450")

        # Для хранения объектов изображений (чтобы GC не удалял)
        self.image_refs = []

        # ---------- Цвета чата ----------
        self.colors = {
            "Светло-чёрный": "#2E2E2E",
            "Белый": "#FFFFFF",
            "Голубой": "#ADD8E6",
            "Жёлтый": "#FFFFE0",
            "Серый": "#D3D3D3",
            "Светло-зелёный": "#90EE90"
        }
        self.current_bg_color = "Светло-чёрный"

        # ---------- ЛЕВОЕ МЕНЮ (НАСТРОЙКИ) ----------
        self.frame = CTkFrame(self, width=0)
        self.frame.pack(side="left", fill="y")
        self.frame.pack_propagate(False)
        self.is_show_menu = False
        self.frame_width = 0

        # Заголовок меню
        self.label = CTkLabel(self.frame, text='Ваше Ім`я')
        self.label.pack(pady=10)

        # Ввод ника
        self.entry = CTkEntry(self.frame)
        self.entry.pack(pady=5)

        # Кнопка сохранения ника
        self.save_btn = CTkButton(self.frame, text="Зберегти нік", command=self.save_username)
        self.save_btn.pack(pady=10)

        # Меню выбора фона чата
        self.label_color = CTkLabel(self.frame, text="Колір чату")
        self.label_color.pack(pady=(20, 5))

        self.color_menu = CTkOptionMenu(
            self.frame,
            values=list(self.colors.keys()),
            command=self.change_chat_color
        )
        self.color_menu.set(self.current_bg_color)
        self.color_menu.pack(pady=5)

        # Переключатель темы приложения
        self.label_theme = CTkOptionMenu(
            self.frame,
            values=['Темна', 'Світла'],
            command=self.change_theme
        )
        self.label_theme.pack(side='bottom', pady=10)

        # Кнопка подключения
        self.connect_btn = CTkButton(self.frame, text="Підключитись", command=self.start_connect_thread)
        self.connect_btn.pack(side='bottom', pady=10)

        # ---------- ЧАТ ----------
        self.chat_frame = CTkFrame(self)
        self.chat_frame.pack(side="left", fill="both", expand=True, padx=5, pady=5)

        # Кнопка для открытия/закрытия меню
        self.btn = CTkButton(self, text='▶️', command=self.toggle_show_menu, width=30)
        self.btn.place(x=0, y=0)
        self.menu_show_speed = 20

        # Прокручиваемая область для сообщений
        self.messages_area = CTkScrollableFrame(self.chat_frame)
        self.messages_area.pack(fill="both", expand=True, padx=5, pady=(5, 0))

        # Строка статуса
        self.status_label = CTkLabel(self.chat_frame, text="Статус: НЕ підключено")
        self.status_label.pack(fill="x", padx=5, pady=(2, 0))

        # ---------- Нижняя панель ----------
        self.bottom_frame = CTkFrame(self.chat_frame)
        self.bottom_frame.pack(fill="x", pady=5)

        self.message_input = CTkEntry(self.bottom_frame, placeholder_text='Введіть повідомлення:')
        self.message_input.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.message_input.bind("<Return>", lambda e: self.send_message())

        self.send_button = CTkButton(self.bottom_frame, text='▶️', width=40, command=self.send_message)
        self.send_button.pack(side="right")

        # Кнопка для отправки картинок
        self.image_button = CTkButton(self.bottom_frame, text="📷", width=40, command=self.send_image)
        self.image_button.pack(side="right", padx=(0, 5))

        self.username = "Mark"

        # Сокет/поток/флаги
        self.sock = None
        self.recv_thread = None
        self.running = False

        # Применяем начальный цвет
        self.change_chat_color(self.current_bg_color)

        # Авто-попытка подключиться через 0.5 сек (если хочешь — закомментируй)
        self.after(500, self.start_connect_thread)

        # Корректное завершение
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    # ---------- МЕНЮ ----------
    def toggle_show_menu(self):
        if self.is_show_menu:
            self.is_show_menu = False
            self.close_menu()
        else:
            self.is_show_menu = True
            self.show_menu()

    def show_menu(self):
        if self.frame_width <= 200:
            self.frame_width += self.menu_show_speed
            self.frame.configure(width=self.frame_width, height=self.winfo_height())
            if self.frame_width >= 30:
                self.btn.configure(width=self.frame_width, text='◀️')
        if self.is_show_menu:
            self.after(20, self.show_menu)

    def close_menu(self):
        if self.frame_width >= 0:
            self.frame_width -= self.menu_show_speed
            self.frame.configure(width=self.frame_width)
            if self.frame_width >= 30:
                self.btn.configure(width=self.frame_width, text='▶️')
        if not self.is_show_menu:
            self.after(20, self.close_menu)

    def change_theme(self, value):
        if value == 'Темна':
            set_appearance_mode('dark')
        else:
            set_appearance_mode('light')

    # ---------- ИЗМЕНЕНИЕ ЦВЕТА ЧАТА ----------
    def change_chat_color(self, selected_color):
        self.current_bg_color = selected_color
        color = self.colors.get(selected_color, "#2E2E2E")
        self.messages_area.configure(fg_color=color)

    # ---------- Подключение (в отдельном потоке) ----------
    def start_connect_thread(self):
        if self.recv_thread and self.recv_thread.is_alive():
            self.add_message("⚠️ Уже есть активное подключение.")
            return
        t = threading.Thread(target=self.connect_to_server, daemon=True)
        t.start()

    def connect_to_server(self):
        self.update_status("Підключаємось...")
        try:
            s = socket.create_connection((SERVER_HOST, SERVER_PORT), timeout=CONNECT_TIMEOUT)
            s.settimeout(None)
            self.sock = s
            self.running = True

            # Посылаем привет
            hello = f"TEXT@{self.username}@[SYSTEM] {self.username} приєднався(лась) до чату!\n"
            try:
                self.sock.sendall(hello.encode('utf-8'))
            except Exception as e:
                self.add_message(f"❌ Помилка при відправці hello: {e}")

            self.update_status(f"Підключено до {SERVER_HOST}:{SERVER_PORT}")
            self.recv_thread = threading.Thread(target=self.recv_message, daemon=True)
            self.recv_thread.start()
        except Exception as e:
            self.update_status("Не вдалося підключитися")
            self.add_message(f"❌ Не вдалося підключитися: {repr(e)}")
            try:
                if self.sock:
                    self.sock.close()
            except:
                pass
            self.sock = None
            self.running = False

    def update_status(self, text):
        try:
            self.status_label.configure(text=f"Статус: {text}")
        except:
            pass

    # ---------- ОТПРАВКА ТЕКСТА ----------
    def send_message(self):
        message = self.message_input.get().strip()
        if not message:
            return
        time_now = datetime.now().strftime("%H:%M")
        self.add_message(f"[{time_now}] {self.username}: {message}")
        data = f"TEXT@{self.username}@{message}\n"
        try:
            if self.sock:
                self.sock.sendall(data.encode('utf-8'))
            else:
                self.add_message("⚠️ Не підключено до сервера. Натисніть 'Підключитись'.")
        except Exception as e:
            self.add_message(f"❌ Помилка відправки: {e}")
        self.message_input.delete(0, "end")

    # ---------- ОТПРАВКА ИЗОБРАЖЕНИЙ (уведомление) ----------
    def send_image(self):
        file_path = filedialog.askopenfilename(
            title="Выберите изображение",
            filetypes=[("Image Files", "*.png;*.jpg;*.jpeg;*.gif")]
        )
        if not file_path:
            return

        filename = os.path.basename(file_path)
        time_now = datetime.now().strftime("%H:%M")

        # Отображаем в чате
        self.add_image_message(self.username, file_path, time_now)

        # Отправляем серверу (только уведомление, не сам файл)
        try:
            msg = f"IMAGE@{self.username}@{filename}@IMAGE_SENT\n"
            if self.sock:
                self.sock.sendall(msg.encode('utf-8'))
            else:
                self.add_message("⚠️ Не підключено до сервера. Зображення не відправлено.")
        except Exception as e:
            self.add_message(f"❌ Помилка відправки зображення: {e}")

    # ---------- ВЫВОД СООБЩЕНИЙ ----------
    def add_message(self, text):
        label = CTkLabel(
            self.messages_area,
            text=text,
            anchor="w",
            justify="left",
            fg_color=self.colors.get(self.current_bg_color, "#2E2E2E")
        )
        label.pack(fill="x", padx=5, pady=2)
        try:
            self.messages_area.update_idletasks()
            self.messages_area.yview_moveto(1.0)
        except:
            pass

    def add_image_message(self, author, image_path, time_now):
        try:
            img = Image.open(image_path)
            img_thumb = img.copy()
            img_thumb.thumbnail((150, 150))

            # используем CTkImage (принимает PIL.Image)
            from customtkinter import CTkImage
            ctki = CTkImage(light_image=img_thumb, size=img_thumb.size)
            self.image_refs.append(ctki)

            frame = CTkFrame(self.messages_area, fg_color=self.colors.get(self.current_bg_color, "#2E2E2E"))
            frame.pack(fill="x", pady=5)

            lbl_author = CTkLabel(frame, text=f"[{time_now}] {author} отправил изображение:")
            lbl_author.pack(anchor="w")

            img_label = CTkLabel(frame, image=ctki, text="")
            img_label.pack(anchor="w", padx=5)
            img_label.bind("<Button-1>", lambda e: self.open_full_image(image_path))
        except Exception as e:
            self.add_message(f"Ошибка отображения изображения: {e}")

    def open_full_image(self, image_path):
        top = CTkToplevel(self)
        top.title("Изображение")
        top.geometry("600x600")
        try:
            img = Image.open(image_path)
            from customtkinter import CTkImage
            ctki = CTkImage(light_image=img, size=(min(600, img.width), min(600, img.height)))
            self.image_refs.append(ctki)
            lbl = CTkLabel(top, image=ctki, text="")
            lbl.pack(expand=True)
        except Exception as e:
            self.add_message(f"Ошибка открытия изображения: {e}")

    # ---------- ПРИЕМ ДАННЫХ ----------
    def recv_message(self):
        buffer = ""
        while self.running and self.sock:
            try:
                chunk = self.sock.recv(4096)
                if not chunk:
                    self.add_message("🔌 З'єднання закрито сервером.")
                    break
                try:
                    s = chunk.decode('utf-8')
                except:
                    s = chunk.decode('utf-8', errors='replace')
                buffer += s
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    self.handle_line(line.strip())
            except Exception as e:
                self.add_message(f"❌ Помилка при приёмі: {e}")
                break
        self.update_status("Відключено")
        try:
            if self.sock:
                self.sock.close()
        except:
            pass
        self.sock = None
        self.running = False

    def handle_line(self, line):
        if not line:
            return
        parts = line.split("@", 3)
        msg_type = parts[0]

        if msg_type == "TEXT" and len(parts) >= 3:
            author = parts[1]
            message = parts[2]
            time_now = datetime.now().strftime("%H:%M")
            self.add_message(f"[{time_now}] {author}: {message}")

        elif msg_type == "IMAGE" and len(parts) >= 4:
            author = parts[1]
            filename = parts[2]
            time_now = datetime.now().strftime("%H:%M")
            self.add_message(f"[{time_now}] {author} отправил изображение: {filename}")

        else:
            self.add_message(line)

    # ---------- СМЕНА НИКА ----------
    def save_username(self):
        new_name = self.entry.get().strip()
        if new_name:
            old_name = self.username
            self.username = new_name
            try:
                msg = f"TEXT@{self.username}@[SYSTEM] {old_name} змінив(ла) імʼя на {self.username}\n"
                if self.sock:
                    self.sock.sendall(msg.encode('utf-8'))
            except Exception as e:
                self.add_message(f"❌ Помилка при повідомленні про зміну ніку: {e}")
            self.add_message(f"✅ Нік змінено на {self.username}")

    def on_close(self):
        self.running = False
        try:
            if self.sock:
                try:
                    self.sock.shutdown(socket.SHUT_RDWR)
                except:
                    pass
                self.sock.close()
        except:
            pass
        self.destroy()


if __name__ == "__main__":
    set_appearance_mode("System")
    set_default_color_theme("blue")
    win = MainWindow()
    win.mainloop()
