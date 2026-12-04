"""So màu "#RRGGBB" có ngưỡng: màu theme có độ sáng (tint) quy đổi từ file lệch vài đơn vị mỗi kênh so với màu
Excel thật trả về qua COM. Đo trên 929 màu theme có tint của 23 file lời giải THVP02: lệch 0–2, riêng một màu
lệch 4 (#21609B so với #215C98, GĐ10 T8.6); hai màu khác nhau thật lệch hàng chục đơn vị."""

COLOR_TOLERANCE = 5  # mỗi kênh 0–255


def colors_close(actual: str | None, expected: str | None, tolerance: int = COLOR_TOLERANCE) -> bool:
    if actual is None or expected is None:
        return actual is None and expected is None
    a, e = actual.lstrip("#"), expected.lstrip("#")
    return all(abs(int(a[i : i + 2], 16) - int(e[i : i + 2], 16)) <= tolerance for i in (0, 2, 4))
