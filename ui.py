import curses
from core import EditorError, KeyCode, WrapMode, SyntaxManager, TokenType


class EditorUI:
    """Консольный интерфейс в стиле nano"""

    def __init__(self, stdscr, buf):
        self.stdscr = stdscr
        self.buf = buf
        self.syntax = SyntaxManager()
        self.cursor_Y = 0
        self.cursor_X = 0
        self.scroll = 0
        self.wrap_mode = WrapMode.OFF
        self.git_branch = self.buf.get_git_branch()
        self.msg = "Готов"

    def run(self):
        curses.curs_set(1)
        self.stdscr.keypad(True)
        curses.raw()
        if curses.has_colors():
            curses.start_color()
            curses.use_default_colors()
            curses.init_pair(TokenType.KEYWORD.value, curses.COLOR_YELLOW, -1)
            curses.init_pair(TokenType.BUILTIN.value, curses.COLOR_CYAN, -1)
            curses.init_pair(TokenType.STRING.value, curses.COLOR_GREEN, -1)
            curses.init_pair(TokenType.COMMENT.value, curses.COLOR_BLUE, -1)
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
        plugin = self.syntax.get_plugin(self.buf.filepath)
        for i, (real_Y, start_X, text) in enumerate(visual[:rows]):
            col_x = 0
            for chunk, token_type in self.syntax.tokenize(text, plugin):
                attr = curses.color_pair(token_type.value) if token_type != TokenType.NORMAL else 0
                try:
                    self.stdscr.addstr(i, col_x, chunk, attr)
                except curses.error:
                    pass
                col_x += len(chunk)
            if real_Y == self.cursor_Y and start_X <= self.cursor_X <= start_X + len(text):
                screen_y, screen_x = i, min(self.cursor_X - start_X, w - 1)

        name = self.buf.filepath or "[Новый]"
        mark = "*" if self.buf.modified else ""
        git_info = f" [git:{self.git_branch}]" if self.git_branch else ""
        status = f" {name}{mark}{git_info} | Стр:{self.cursor_Y + 1} Кол:{self.cursor_X + 1} | Перенос:{self.wrap_mode.value} | {self.msg}"
        keys = " ^S:Сохр ^Q:Вых ^E:Поиск ^G:Зам ^P:Git ^W:Перенос ^K:Вырез ^U:Коп ^Y:Вст ^Z:Отм ^R:Повт"

        try:
            self.stdscr.addstr(h - 2, 0, status.ljust(w)[:w], curses.A_REVERSE)
            self.stdscr.addstr(h - 1, 0, keys.ljust(w)[:w])
        except curses.error:
            pass

        self.stdscr.move(screen_y, screen_x)
        self.stdscr.refresh()

    def prompt(self, text):
        h, w = self.stdscr.getmaxyx()
        chars = []
        while True:
            display = (text + "".join(chars)).ljust(w)[:w]
            self.stdscr.addstr(h - 2, 0, display, curses.A_REVERSE)
            self.stdscr.move(h - 2, min(len(text) + len(chars), w - 1))
            self.stdscr.refresh()
            ch = self.stdscr.get_wch()
            code = ord(ch) if isinstance(ch, str) else ch
            if code in (curses.KEY_ENTER, KeyCode.ENTER_LF, KeyCode.ENTER_CR):
                break
            elif code in (curses.KEY_BACKSPACE, KeyCode.BACKSPACE_ASCII, KeyCode.BACKSPACE_DEL):
                if chars:
                    chars.pop()
            elif code == 27:
                return ""
            elif isinstance(ch, str) and ch.isprintable():
                chars.append(ch)
        return "".join(chars).strip()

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
                        self.git_branch = self.buf.get_git_branch()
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

                case KeyCode.CTRL_Z:
                    if self.buf.undo():
                        self.cursor_Y = min(self.cursor_Y, max(0, self.buf.total_known_lines() - 1))
                        self.cursor_X = min(self.cursor_X, len(self.buf.get_line(self.cursor_Y) or ""))
                        self.msg = "Отменено"
                    else:
                        self.msg = "Нечего отменять"

                case KeyCode.CTRL_R:
                    if self.buf.redo():
                        self.cursor_Y = min(self.cursor_Y, max(0, self.buf.total_known_lines() - 1))
                        self.cursor_X = min(self.cursor_X, len(self.buf.get_line(self.cursor_Y) or ""))
                        self.msg = "Повтор"
                    else:
                        self.msg = "Нечего повторять"

                case KeyCode.CTRL_E:
                    query = self.prompt("Поиск: ")
                    if query:
                        found = self.buf.find_text(query, self.cursor_Y, self.cursor_X + 1)
                        if found:
                            self.cursor_Y, self.cursor_X = found
                            self.msg = f"Найдено: '{query}'"
                        else:
                            self.msg = f"Не найдено: '{query}'"

                case KeyCode.CTRL_G:
                    old_text = self.prompt("Что заменить: ")
                    if old_text:
                        new_text = self.prompt("Заменить на: ")
                        count = self.buf.replace_all(old_text, new_text)
                        self.cursor_Y = min(self.cursor_Y, max(0, self.buf.total_known_lines() - 1))
                        self.cursor_X = min(self.cursor_X, len(self.buf.get_line(self.cursor_Y) or ""))
                        self.msg = f"Заменено вхождений: {count}"

                case KeyCode.CTRL_P:
                    msg = self.prompt("Git commit сообщение: ")
                    if msg:
                        self.buf.git_commit(msg)
                        self.git_branch = self.buf.get_git_branch()
                        self.msg = "Коммит создан"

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

