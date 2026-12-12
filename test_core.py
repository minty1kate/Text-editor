import pytest
from core import EditorError, TextBuffer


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