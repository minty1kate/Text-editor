"""Точка входа: обработка аргументов CLI, пакетный режим и перехват ошибок"""
import argparse
from enum import Enum
import sys
import traceback
from core import EditorError, TextBuffer


class BatchAction(Enum):
    """Типы операций пакетного режима"""
    INSERT = "insert"
    DELETE = "delete"
    COPY = "copy"
    CUT = "cut"


def parse_args():
    parser = argparse.ArgumentParser(description="Консольный текстовый редактор.")
    parser.add_argument("file", nargs="?", help="Путь к файлу")
    parser.add_argument("--batch", action="store_true", help="Пакетный режим")
    parser.add_argument("--insert", nargs=2, metavar=("N", "TEXT"), help="Вставить TEXT в строку N")
    parser.add_argument("--delete", type=int, metavar="N", help="Удалить строку N")
    parser.add_argument("--copy", nargs=2, type=int, metavar=("N", "M"), help="Скопировать строку N в M")
    parser.add_argument("--cut", nargs=2, type=int, metavar=("N", "M"), help="Вырезать строку N в M")
    parser.add_argument("--out", metavar="FILE", help="Сохранить в новый файл")
    parser.add_argument("--debug", action="store_true", help="Показывать Traceback при ошибках")
    return parser.parse_args()


def _validate_line_num(value):
    """Обработка номера строки"""
    try:
        num = int(value)
    except ValueError:
        raise EditorError("Номер строки должен быть целым числом")
    if num < 1:
        raise EditorError("Нумерация строк начинается с 1")
    return num


def run_batch(args, buf):
    if not args.file:
        raise EditorError("Укажите файл для пакетного режима")

    commands = []
    if args.insert:
        commands.append((BatchAction.INSERT, args.insert))
    if args.delete is not None:
        commands.append((BatchAction.DELETE, args.delete))
    if args.copy:
        commands.append((BatchAction.COPY, args.copy))
    if args.cut:
        commands.append((BatchAction.CUT, args.cut))

    if not commands:
        raise EditorError("Укажите команду: --insert, --delete, --copy или --cut")

    for action, payload in commands:
        match (action, payload):
            case (BatchAction.INSERT, [raw_n, text]):
                n = _validate_line_num(raw_n)
                buf.paste_line(n - 1, text)

            case (BatchAction.DELETE, n):
                _validate_line_num(n)
                buf.cut_line(n - 1)

            case (BatchAction.COPY, [src, dst]):
                _validate_line_num(src)
                _validate_line_num(dst)
                buf.paste_line(dst - 1, buf.copy_line(src - 1))

            case (BatchAction.CUT, [src, dst]):
                _validate_line_num(src)
                _validate_line_num(dst)
                buf.paste_line(dst - 1, buf.cut_line(src - 1))

    buf.save(args.out)
    print(f"Готово. Сохранено в {buf.filepath}")


def main():
    args = parse_args()
    buf = None
    try:
        buf = TextBuffer(args.file)
        if args.batch:
            run_batch(args, buf)
        else:
            import curses
            from ui import EditorUI
            curses.wrapper(lambda stdscr: EditorUI(stdscr, buf).run())
    except EditorError as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        if args.debug:
            traceback.print_exc()
        sys.exit(1)
    except Exception as e:
        if args.debug:
            traceback.print_exc()
        else:
            print(f"Непредвиденная ошибка: {e} (используйте --debug для деталей)", file=sys.stderr)
        sys.exit(2)
    finally:
        if buf:
            buf.close()


if __name__ == "__main__":
    main()

