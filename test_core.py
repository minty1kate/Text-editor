import subprocess
import pytest
from core import EditorError, TextBuffer, SyntaxManager, TokenType


@pytest.fixture
def sample_file(tmp_path):
    """Создаёт временный тестовый файл с тремя строками"""
    file_path = tmp_path / "test.txt"
    file_path.write_bytes(b"Line 1\nLine 2\nLine 3\n")
    return file_path


def test_lazy_read_and_save(sample_file):
    """Проверка ленивого чтения и сохранения без загрузки всего файла в память"""
    buf = TextBuffer(str(sample_file))
    assert len(buf.lines) == 0

    buf.insert_char(0, 0, "> ")
    assert len(buf.lines) == 1

    buf.save()
    buf.close()

    assert sample_file.read_bytes() == b"> Line 1\nLine 2\nLine 3\n"


def test_save_to_default_folder(tmp_path):
    """Проверка автоматического сохранения в отдельную папку"""
    target_dir = tmp_path / "files"
    buf = TextBuffer(base_dir=str(target_dir))
    buf.insert_char(0, 0, "Привет")
    buf.save("note.txt")
    buf.close()

    saved_file = target_dir / "note.txt"
    assert saved_file.exists()
    assert saved_file.read_text(encoding="utf-8") == "Привет"


def test_edit_operations():
    """Проверка вставки символов, переноса строки, backspace и delete"""
    buf = TextBuffer()
    buf.insert_char(0, 0, "ab")
    buf.insert_newline(0, 1)
    assert buf.lines == ["a", "b"]

    buf.backspace(1, 0)
    assert buf.lines == ["ab"]

    buf.delete_char(0, 0)
    assert buf.lines == ["b"]
    buf.close()


def test_cut_copy_paste_and_wrap(sample_file):
    """Проверка буфера обмена и переноса слов"""
    buf = TextBuffer(str(sample_file))

    buf.copy_line(0)
    buf.paste_line(2)
    assert buf.get_line(2) == "Line 1"

    buf.cut_line(0)
    assert buf.get_line(0) == "Line 2"

    assert buf.wrap_line("раз два три", 5) == ["раз ", "два ", "три"]
    buf.close()


def test_errors(tmp_path):
    """Проверка выброса исключений EditorError при ошибочных действиях"""
    with pytest.raises(EditorError):
        TextBuffer(str(tmp_path))

    buf = TextBuffer()
    with pytest.raises(EditorError):
        buf.save()

    with pytest.raises(EditorError):
        buf.copy_line(10)
    buf.close()


def test_sliding_window_memory_limit(tmp_path):
    """Проверка при прокрутке большого файла в памяти хранится только окно"""
    big_file = tmp_path / "big.txt"
    big_file.write_text("\n".join(f"Ряд {i}" for i in range(50)), encoding="utf-8")

    buf = TextBuffer(str(big_file), window_size=5)
    assert buf.get_line(40) == "Ряд 40"
    assert len(buf.lines) <= 5
    assert buf.get_line(2) == "Ряд 2"
    buf.close()


def test_do_not_overwrite_existing_tmp_file(sample_file):
    """Проверка соседний файл .tmp не затирается при сохранении"""
    neighbor_tmp = sample_file.parent / "test.txt.tmp"
    neighbor_tmp.write_text("ВАЖНЫЕ ДАННЫЕ", encoding="utf-8")

    buf = TextBuffer(str(sample_file))
    buf.insert_char(0, 0, "> ")
    buf.save()
    buf.close()

    assert neighbor_tmp.read_text(encoding="utf-8") == "ВАЖНЫЕ ДАННЫЕ"


def test_undo_redo():
    """Проверка отмены и возврата изменений (Undo / Redo)"""
    buf = TextBuffer()
    assert not buf.undo()

    buf.insert_char(0, 0, "A")
    buf.insert_char(0, 1, "B")
    assert buf.lines == ["AB"]

    assert buf.undo()
    assert buf.lines == ["A"]

    assert buf.undo()
    assert buf.lines == [""]

    assert buf.redo()
    assert buf.lines == ["A"]
    buf.close()


def test_find_and_replace(sample_file):
    """Проверка поиска по тексту и массовой замены с поддержкой Undo"""
    buf = TextBuffer(str(sample_file))

    assert buf.find_text("Line 2") == (1, 0)
    assert buf.find_text("Line 1", start_y=1, start_x=0) == (0, 0)
    assert buf.find_text("Нет такого") is None

    replaced = buf.replace_all("Line", "Row")
    assert replaced == 3
    assert buf.get_line(0) == "Row 1"
    assert buf.get_line(2) == "Row 3"

    assert buf.undo()
    assert buf.get_line(0) == "Line 1"
    buf.close()


def test_syntax_plugin(tmp_path):
    """Проверка загрузки плагина подсветки и разбора строки на токены"""
    plugin_file = tmp_path / "py_plug.py"
    plugin_file.write_text('EXTENSIONS = [".py"]\nKEYWORDS = {"def"}\n', encoding="utf-8")

    sm = SyntaxManager(plugins_dir=str(tmp_path))
    plugin = sm.get_plugin("script.py")
    assert plugin is not None
    assert sm.get_plugin("notes.txt") is None

    tokens = sm.tokenize('def foo(): # коммент', plugin)
    assert tokens[0] == ("def", TokenType.KEYWORD)
    assert tokens[-1] == ("# коммент", TokenType.COMMENT)


def test_git_integration(tmp_path):
    """Проверка определения ветки Git и создания коммита."""
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=tmp_path, check=True)

    repo_file = tmp_path / "code.py"
    buf = TextBuffer(str(repo_file))
    buf.insert_char(0, 0, "x = 1")
    buf.git_commit("Initial commit")

    assert buf.get_git_branch() in ("main", "master")

    with pytest.raises(EditorError):
        buf.git_commit("")
    buf.close()
