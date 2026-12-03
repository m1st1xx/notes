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
        "account": "Аккаунт",
        "current_password": "Текущий пароль",
        "new_password": "Новый пароль",
        "change_password": "Сменить пароль",
        "password_changed": "Пароль изменён. Другие устройства вышли из аккаунта.",
        "wrong_password": "Неверный текущий пароль.",
        "delete_account": "Удалить аккаунт",
        "confirm_delete_account": "Удалить аккаунт, все сообщения и файлы без возможности восстановления?",
        "account_deleted": "Аккаунт удалён.",
        "too_many_attempts": "Слишком много попыток входа. Попробуйте через 15 минут.",
        "load_older": "Загрузить старые",
        "back_to_newest": "К новым сообщениям",
        "quota_exceeded": "Не хватает места: файл превышает квоту.",
        "storage_used": "Занято",
        "of": "из",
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
        "account": "Account",
        "current_password": "Current password",
        "new_password": "New password",
        "change_password": "Change password",
        "password_changed": "Password changed. Other devices were logged out.",
        "wrong_password": "Wrong current password.",
        "delete_account": "Delete account",
        "confirm_delete_account": "Delete the account with all messages and files? This cannot be undone.",
        "account_deleted": "Account deleted.",
        "too_many_attempts": "Too many login attempts. Try again in 15 minutes.",
        "load_older": "Load older",
        "back_to_newest": "Back to newest",
        "quota_exceeded": "Not enough space: the file exceeds your quota.",
        "storage_used": "Used",
        "of": "of",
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
