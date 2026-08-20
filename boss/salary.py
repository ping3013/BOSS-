"""薪资字体反爬解码。

BOSS 直聘薪资数字使用私用区字体（Private Use Area）渲染，
DOM 中拿到的是 \\uE031~\\uE03A 之类的字符，需映射回 0~9。
"""
from __future__ import annotations

_SALARY_FONT_MAP = {
    chr(0xE031): "0",
    chr(0xE032): "1",
    chr(0xE033): "2",
    chr(0xE034): "3",
    chr(0xE035): "4",
    chr(0xE036): "5",
    chr(0xE037): "6",
    chr(0xE038): "7",
    chr(0xE039): "8",
    chr(0xE03A): "9",
}


def decode_salary(text: str) -> str:
    """将私用区字体字符还原为正常数字字符串。"""
    return "".join(_SALARY_FONT_MAP.get(c, c) for c in text)
