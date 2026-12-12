import curses
from core import EditorError, KeyCode, WrapMode


class EditorUI:
    """Консольный интерфейс в стиле nano"""

    def __init__(self, stdscr, buf):
        self.stdscr = stdscr
        self.buf = buf
        self.cursor_Y = 0
        self.cursor_X = 0
        self.scroll = 0
        self.wrap_mode = WrapMode.OFF
        self.msg = "Готов"

    def run(self):
        curses.curs_set(1)
        self.stdscr.keypad(True)
        curses.raw()
        while True:
            self.draw()
            try:
                key = self.stdscr.get_wch()
            except curses.error:
                continue
            if not self.handle_key(key):
                break

    def draw(self):
        self.stdscr.erase()
        h, w = self.stdscr.getmaxyx()
        rows = max(1, h - 2)

        if self.cursor_Y < self.scroll:
            self.scroll = self.cursor_Y
        elif self.cursor_Y >= self.scroll + rows:
            self.scroll = self.cursor_Y - rows + 1

        visual = []
        y = self.scroll
        while len(visual) < rows and (line := self.buf.get_line(y)) is not None:
            match self.wrap_mode:
                case WrapMode.OFF:
                    visual.append((y, 0, line[:w]))
                case WrapMode.WORD:
                    offset = 0
                    for part in self.buf.wrap_line(line, w):
                        visual.append((y, offset, part))
                        offset += len(part)
            y += 1

        screen_y, screen_x = 0, 0
        for i, (real_Y, start_X, text) in enumerate(visual[:rows]):
            try:
                self.stdscr.addstr(i, 0, text)
            except curses.error:
                pass
            if real_Y == self.cursor_Y and start_X <= self.cursor_X <= start_X + len(text):
                screen_y, screen_x = i, min(self.cursor_X - start_X, w - 1)

        name = self.buf.filepath or "[Новый]"
        mark = "*" if self.buf.modified else ""
        status = f" {name}{mark} | Стр:{self.cursor_Y + 1} Кол:{self.cursor_X + 1} | Перенос:{self.wrap_mode.value} | {self.msg}"
        keys = " ^S:Сохр ^Q:Выход ^W:Перенос ^K:Вырезать ^U:Копировать ^Y:Вставить"

        try:
            self.stdscr.addstr(h - 2, 0, status.ljust(w)[:w], curses.A_REVERSE)
            self.stdscr.addstr(h - 1, 0, keys.ljust(w)[:w])
        except curses.error:
            pass

        self.stdscr.move(screen_y, screen_x)
        self.stdscr.refresh()

    def prompt(self, text):
        h, w = self.stdscr.getmaxyx()
        curses.echo()
        self.stdscr.addstr(h - 2, 0, text.ljust(w)[:w], curses.A_REVERSE)
        inp = self.stdscr.getstr(h - 2, len(text), max(1, w - len(text) - 1))
        curses.noecho()
        return inp.decode("utf-8", errors="replace").strip()

    def handle_key(self, key):
        line = self.buf.get_line(self.cursor_Y) or ""
        code = ord(key) if isinstance(key, str) else key

        try:
            match code:
                case KeyCode.CTRL_Q:
                    if self.buf.modified and self.prompt("Выйти без сохранения? (y/n): ").lower() != "y":
                        return True
                    return False

                case KeyCode.CTRL_S:
                    path = self.buf.filepath or self.prompt("Имя файла: ")
                    if path:
                        self.buf.save(path)
                        self.msg = "Сохранено"

                case KeyCode.CTRL_W:
                    self.wrap_mode = WrapMode.WORD if self.wrap_mode is WrapMode.OFF else WrapMode.OFF
                    self.msg = f"Перенос: {self.wrap_mode.value}"

                case KeyCode.CTRL_K:
                    self.buf.cut_line(self.cursor_Y)
                    self.cursor_Y = min(self.cursor_Y, len(self.buf.lines) - 1)
                    self.cursor_X = 0
                    self.msg = "Вырезано"

                case KeyCode.CTRL_U:
                    self.buf.copy_line(self.cursor_Y)
                    self.msg = "Скопировано"

                case KeyCode.CTRL_Y:
                    self.buf.paste_line(self.cursor_Y)
                    self.cursor_Y += 1
                    self.msg = "Вставлено"

                case curses.KEY_UP:
                    if self.cursor_Y > 0:
                        self.cursor_Y -= 1
                        self.cursor_X = min(self.cursor_X, len(self.buf.get_line(self.cursor_Y) or ""))

                case curses.KEY_DOWN:
                    if self.buf.get_line(self.cursor_Y + 1) is not None:
                        self.cursor_Y += 1
                        self.cursor_X = min(self.cursor_X, len(self.buf.get_line(self.cursor_Y)))

                case curses.KEY_LEFT:
                    if self.cursor_X > 0:
                        self.cursor_X -= 1
                    elif self.cursor_Y > 0:
                        self.cursor_Y -= 1
                        self.cursor_X = len(self.buf.get_line(self.cursor_Y))

                case curses.KEY_RIGHT:
                    if self.cursor_X < len(line):
                        self.cursor_X += 1
                    elif self.buf.get_line(self.cursor_Y + 1) is not None:
                        self.cursor_Y += 1
                        self.cursor_X = 0

                case curses.KEY_BACKSPACE | KeyCode.BACKSPACE_ASCII | KeyCode.BACKSPACE_DEL:
                    self.cursor_Y, self.cursor_X = self.buf.backspace(self.cursor_Y, self.cursor_X)

                case curses.KEY_DC:
                    self.buf.delete_char(self.cursor_Y, self.cursor_X)

                case curses.KEY_ENTER | KeyCode.ENTER_LF | KeyCode.ENTER_CR:
                    self.cursor_Y, self.cursor_X = self.buf.insert_newline(self.cursor_Y, self.cursor_X)

                case k if 32 <= k <= 126 or k > 127:
                    self.cursor_Y, self.cursor_X = self.buf.insert_char(self.cursor_Y, self.cursor_X, chr(k))

                case _ if isinstance(key, str) and key.isprintable():
                    self.cursor_Y, self.cursor_X = self.buf.insert_char(self.cursor_Y, self.cursor_X, key)

        except EditorError as e:
            self.msg = f"Ошибка: {e}"
        return True

