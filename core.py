import tempfile
from enum import Enum, IntEnum
import os
import textwrap

DEFAULT_DIR = "files"
MAX_WINDOW_LINES = 200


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
    def __init__(self, filepath=None, base_dir=DEFAULT_DIR, window_size=MAX_WINDOW_LINES):
        self.base_dir = base_dir
        self.window_size = window_size
        self.filepath = self.resolve_path(filepath) if filepath else None
        self.lines = []
        self.window_start = 0
        self.offsets = [0]
        self.file = None
        self.eof = True
        self.modified = False
        self.clipboard = ""
        self.line_ending = "\n"
        self.trailing_newline = False

        if self.filepath:
            if os.path.isdir(self.filepath):
                raise EditorError(f"'{self.filepath}' - это папка, а не файл.")
            if os.path.exists(self.filepath):
                try:
                    self.file = open(self.filepath, "rb")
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

    def decode_raw_line(self, raw_bytes):
        """Декодирует строку, запоминая стиль перевода строк и наличие завершающего \\n"""
        if raw_bytes.endswith(b"\r\n"):
            self.line_ending = "\r\n"
            self.trailing_newline = True
            raw_bytes = raw_bytes[:-2]
        elif raw_bytes.endswith(b"\n"):
            self.line_ending = "\n"
            self.trailing_newline = True
            raw_bytes = raw_bytes[:-1]
        else:
            self.trailing_newline = False
        return raw_bytes.decode("utf-8", errors="replace")

    def load_window_at(self, target_index):
        """Загружает в память скользящее окно строк вокруг target_index"""
        if target_index < 0:
            return

        while not self.eof and (len(self.offsets) - 1) <= target_index:
            self.file.seek(self.offsets[-1])
            raw = self.file.readline()
            if not raw:
                self.eof = True
                if self.offsets == [0] and not self.lines:
                    self.lines = [""]
                break
            text = self.decode_raw_line(raw)
            self.offsets.append(self.file.tell())

            if not self.modified:
                if len(self.lines) >= self.window_size:
                    self.lines.pop(0)
                    self.window_start += 1
                self.lines.append(text)
            else:
                self.lines.append(text)

        if not self.modified and self.file and target_index < self.window_start:
            new_start = max(0, target_index - self.window_size // 2)
            new_end = min(len(self.offsets) - 1, new_start + self.window_size)
            self.file.seek(self.offsets[new_start])
            reloaded = []
            for _ in range(new_start, new_end):
                raw = self.file.readline()
                if not raw:
                    break
                reloaded.append(self.decode_raw_line(raw))
            self.lines = reloaded
            self.window_start = new_start

    def ensure_editable(self, index):
        """Переводит строку в редактируемое окно в памяти"""
        if self.get_line(index) is None:
            raise EditorError(f"Нет строки №{index + 1}")
        if not self.modified:
            self.modified = True

    def get_line(self, index):
        """Возвращает строку по индексу"""
        if index < 0:
            return None
        self.load_window_at(index)
        local_idx = index - self.window_start
        if 0 <= local_idx < len(self.lines):
            return self.lines[local_idx]
        return None

    def total_known_lines(self):
        """Возвращает количество строк в текущем окне с учётом смещения"""
        return self.window_start + len(self.lines)

    def insert_char(self, y, x, ch):
        """Вставляет символ в позицию (y, x)"""
        self.ensure_editable(y)
        ly = y - self.window_start
        line = self.lines[ly]
        self.lines[ly] = line[:x] + ch + line[x:]
        return y, x + len(ch)

    def insert_newline(self, y, x):
        """Переносит часть строки на новую строку"""
        self.ensure_editable(y)
        ly = y - self.window_start
        line = self.lines[ly]
        self.lines[ly] = line[:x]
        self.lines.insert(ly + 1, line[x:])
        return y + 1, 0

    def backspace(self, y, x):
        """Удаляет символ слева от курсора или склеивает строки"""
        line = self.get_line(y)
        if line is None:
            return y, x
        if x > 0:
            self.ensure_editable(y)
            ly = y - self.window_start
            self.lines[ly] = line[:x - 1] + line[x:]
            return y, x - 1
        if y > self.window_start:
            self.ensure_editable(y)
            ly = y - self.window_start
            prev = self.lines[ly - 1]
            self.lines[ly - 1] = prev + line
            self.lines.pop(ly)
            return y - 1, len(prev)
        return y, 0

    def delete_char(self, y, x):
        """Удаляет символ под курсором"""
        line = self.get_line(y)
        if line is None:
            return
        self.ensure_editable(y)
        ly = y - self.window_start
        if x < len(line):
            self.lines[ly] = line[:x] + line[x + 1:]
        elif self.get_line(y + 1) is not None:
            self.lines[ly] = line + self.lines.pop(ly + 1)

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
        self.ensure_editable(y)
        ly = y - self.window_start
        if len(self.lines) > 1 or not self.eof:
            self.lines.pop(ly)
            self.get_line(y)
            if not self.lines:
                self.lines.append("")
        else:
            self.lines[ly] = ""
        return self.clipboard

    def paste_line(self, y, text=None):
        """Вставляет строку из буфера обмена"""
        content = self.clipboard if text is None else text
        self.get_line(max(0, y - 1))
        self.modified = True
        ly = max(0, min(y - self.window_start, len(self.lines)))
        self.lines.insert(ly, content)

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
        parent_dir = os.path.dirname(os.path.abspath(target))
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        tmp_path = None
        read_pos = self.file.tell() if self.file else 0

        try:
            with tempfile.NamedTemporaryFile(
                    mode="wb", dir=parent_dir, prefix=".ed_", delete=False
            ) as out:
                tmp_path = out.name

                if self.file and self.window_start > 0:
                    self.file.seek(0)
                    remaining = self.offsets[self.window_start]
                    while remaining > 0:
                        chunk = self.file.read(min(65536, remaining))
                        if not chunk:
                            break
                        out.write(chunk)
                        remaining -= len(chunk)

                eol = self.line_ending.encode("utf-8")
                body = eol.join(line.encode("utf-8") for line in self.lines)
                out.write(body)

                if not self.eof and self.file:
                    if self.lines:
                        out.write(eol)
                    self.file.seek(self.offsets[-1])
                    while True:
                        chunk = self.file.read(65536)
                        if not chunk:
                            break
                        out.write(chunk)
                elif self.trailing_newline and self.lines:
                    out.write(eol)

            if self.file:
                self.file.close()
                self.file = None

            try:
                os.replace(tmp_path, target)
            except OSError as replace_err:
                if self.filepath and os.path.exists(self.filepath):
                    self.file = open(self.filepath, "rb")
                    self.file.seek(read_pos)
                raise replace_err

            self.filepath = target
            self.modified = False

            self.file = open(target, "rb")
            self.eof = False
            self.offsets = [0]
            self.window_start = 0
            self.lines = []
            self.load_window_at(0)

        except OSError as e:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise EditorError(f"Не удалось сохранить файл: {e}")

    def close(self):
        """Закрывает файловый поток"""
        if self.file:
            self.file.close()
            self.file = None
