from enum import Enum, IntEnum
import os
import textwrap

DEFAULT_DIR = "files"


class EditorError(Exception):
    """Ошибки логики редактора"""


class WrapMode(Enum):
    """Режимы отображения длинных строк"""
    OFF = "ВЫКЛ"
    WORD = "ВКЛ"


class KeyCode(IntEnum):
    """Коды комбинаций клавиш"""
    CTRL_K = 11
    CTRL_Q = 17
    CTRL_S = 19
    CTRL_U = 21
    CTRL_W = 23
    CTRL_Y = 25
    ENTER_LF = 10
    ENTER_CR = 13
    BACKSPACE_ASCII = 8
    BACKSPACE_DEL = 127


class TextBuffer:
    """Буфер текста, подгружающий файл построчно"""
    def __init__(self, filepath=None, base_dir=DEFAULT_DIR):
        self.base_dir = base_dir
        self.filepath = self.resolve_path(filepath) if filepath else None
        self.lines = []
        self.file = None
        self.eof = True
        self.modified = False
        self.clipboard = ""

        if self.filepath:
            if os.path.isdir(self.filepath):
                raise EditorError(f"'{self.filepath}' - это папка, а не файл.")
            if os.path.exists(self.filepath):
                try:
                    self.file = open(self.filepath, "r", encoding="utf-8", errors="replace")
                    self.eof = False
                except OSError as e:
                    raise EditorError(f"Ошибка открытия файла: {e}")
            else:
                self.lines = [""]
        else:
            self.lines = [""]

    def resolve_path(self, path):
        """Помещает файл в отдельную папку, если путь не содержит директорию"""
        if self.base_dir and not os.path.dirname(path):
            return os.path.join(self.base_dir, path)
        return path

    def get_line(self, index):
        """Возвращает строку по индексу, дочитывая файл с диска"""
        if index < 0:
            return None
        while not self.eof and len(self.lines) <= index:
            raw = self.file.readline()
            if not raw:
                self.eof = True
                if not self.lines:
                    self.lines.append("")
                break
            self.lines.append(raw.rstrip("\r\n"))
        return self.lines[index] if index < len(self.lines) else None

    def insert_char(self, y, x, ch):
        """Вставляет символ в позицию (y, x)"""
        line = self.get_line(y)
        if line is None:
            raise EditorError("Строка не существует")
        self.lines[y] = line[:x] + ch + line[x:]
        self.modified = True
        return y, x + 1

    def insert_newline(self, y, x):
        """Переносит часть строки на новую строку"""
        line = self.get_line(y)
        if line is None:
            raise EditorError("Строка не существует")
        self.lines[y] = line[:x]
        self.lines.insert(y + 1, line[x:])
        self.modified = True
        return y + 1, 0

    def backspace(self, y, x):
        """Удаляет символ слева от курсора или склеивает строки"""
        line = self.get_line(y)
        if line is None:
            return y, x
        if x > 0:
            self.lines[y] = line[:x - 1] + line[x:]
            self.modified = True
            return y, x - 1
        if y > 0:
            prev = self.get_line(y - 1)
            self.lines[y - 1] = prev + line
            self.lines.pop(y)
            self.modified = True
            return y - 1, len(prev)
        return 0, 0

    def delete_char(self, y, x):
        """Удаляет символ под курсором"""
        line = self.get_line(y)
        if line is None:
            return
        if x < len(line):
            self.lines[y] = line[:x] + line[x + 1:]
            self.modified = True
        elif self.get_line(y + 1) is not None:
            self.lines[y] = line + self.lines.pop(y + 1)
            self.modified = True

    def copy_line(self, y):
        """Копирует строку в буфер обмена"""
        line = self.get_line(y)
        if line is None:
            raise EditorError(f"Нет строки №{y + 1}")
        self.clipboard = line
        return line

    def cut_line(self, y):
        """Вырезает строку в буфер обмена"""
        self.copy_line(y)
        if len(self.lines) > 1 or not self.eof:
            self.lines.pop(y)
            self.get_line(y)
            if not self.lines:
                self.lines.append("")
        else:
            self.lines[y] = ""
        self.modified = True
        return self.clipboard

    def paste_line(self, y, text=None):
        """Вставляет строку из буфера обмена"""
        content = self.clipboard if text is None else text
        self.get_line(max(0, y - 1))
        pos = max(0, min(y, len(self.lines)))
        self.lines.insert(pos, content)
        self.modified = True

    def wrap_line(self, line, width):
        """Разбивает строку по словам для режима переноса слов"""
        if width <= 1 or not line:
            return [line[:max(1, width)]]
        return textwrap.wrap(line, width=width, break_long_words=True, drop_whitespace=False)

    def save(self, new_path=None):
        """Сохраняет файл без загрузки непрочитанного хвоста в память"""
        raw_target = new_path or self.filepath
        if not raw_target:
            raise EditorError("Не задано имя файла для сохранения")

        target = self.resolve_path(raw_target)
        parent_dir = os.path.dirname(target)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        tmp = target + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as out:
                out.write("\n".join(self.lines))
                if not self.eof and self.file:
                    if self.lines:
                        out.write("\n")
                    while chunk := self.file.read(65536):
                        out.write(chunk)
            if self.file:
                self.file.close()
                self.file = None
            os.replace(tmp, target)
            self.filepath = target
            self.modified = False
            if not self.eof:
                self.file = open(target, "r", encoding="utf-8", errors="replace")
                for _ in self.lines:
                    self.file.readline()
        except OSError as e:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise EditorError(f"Не удалось сохранить файл: {e}")

    def close(self):
        """Закрывает файловый поток"""
        if self.file:
            self.file.close()
            self.file = None
