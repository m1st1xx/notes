from flask import g, request

LANGS = ("ru", "en")

STRINGS = {
    "ru": {
        "title": "Заметки",
        "login": "Войти",
        "register": "Регистрация",
        "username": "Логин",
        "password": "Пароль",
        "no_account": "Нет аккаунта? Зарегистрироваться",
        "have_account": "Уже есть аккаунт? Войти",
        "logout": "Выйти",
        "send": "Отправить",
        "attach": "Прикрепить файл",
        "placeholder": "Сообщение…",
        "copy": "Копировать",
        "copied": "Скопировано",
        "delete": "Удалить",
        "confirm_delete": "Удалить сообщение?",
        "empty_feed": "Здесь пока пусто. Отправьте текст или файл.",
        "bad_credentials": "Неверный логин или пароль.",
        "username_invalid": "Логин: 3–32 символа, только a-z, 0-9, _ . -",
        "password_short": "Пароль должен быть не короче 8 символов.",
        "username_taken": "Этот логин уже занят.",
        "empty_message": "Пустое сообщение: добавьте текст или файл.",
        "text_too_long": "Текст слишком длинный (максимум 100 000 символов).",
        "file_too_large": "Файл слишком большой.",
        "size_units": "Б КБ МБ ГБ",
    },
    "en": {
        "title": "Notes",
        "login": "Log in",
        "register": "Sign up",
        "username": "Username",
        "password": "Password",
        "no_account": "No account? Sign up",
        "have_account": "Already have an account? Log in",
        "logout": "Log out",
        "send": "Send",
        "attach": "Attach file",
        "placeholder": "Message…",
        "copy": "Copy",
        "copied": "Copied",
        "delete": "Delete",
        "confirm_delete": "Delete this message?",
        "empty_feed": "Nothing here yet. Send a text or a file.",
        "bad_credentials": "Wrong username or password.",
        "username_invalid": "Username: 3–32 chars, only a-z, 0-9, _ . -",
        "password_short": "Password must be at least 8 characters.",
        "username_taken": "This username is already taken.",
        "empty_message": "Empty message: add text or a file.",
        "text_too_long": "Text is too long (max 100,000 characters).",
        "file_too_large": "File is too large.",
        "size_units": "B KB MB GB",
    },
}


def get_lang():
    if "lang" not in g:
        lang = request.cookies.get("lang")
        if lang not in LANGS:
            accept = request.headers.get("Accept-Language", "").strip().lower()
            lang = "ru" if accept.startswith("ru") else "en"
        g.lang = lang
    return g.lang


def t(key):
    return STRINGS[get_lang()].get(key, key)
