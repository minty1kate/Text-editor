"""Плагин подсветки синтаксиса для языка Python."""

EXTENSIONS = [".py"]

KEYWORDS = {
    "def", "class", "if", "elif", "else", "for", "while", "try", "except",
    "finally", "return", "import", "from", "as", "with", "match", "case",
    "in", "is", "not", "and", "or", "pass", "break", "continue", "raise",
}

BUILTINS = {
    "True", "False", "None", "self", "int", "str", "list", "dict", "len", "print",
}
