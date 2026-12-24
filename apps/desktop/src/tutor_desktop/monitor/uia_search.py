"""Tìm phần tử UIA bằng lệnh tìm gốc của Windows (FindFirst).

`uiautomation` tìm bằng cách tự đi từng nút của cây, mỗi nút một lần gọi sang Excel: khi không có phần tử
cần tìm, một lượt mất 4–10 giây và Excel khựng theo (nó phải trả lời từng lần gọi). FindFirst chỉ gọi sang
một lần.
"""

from typing import Any

import uiautomation as auto

TREE_CHILDREN, TREE_DESCENDANTS = 2, 4  # TreeScope


def _client() -> Any:
    # uiautomation 2.0.29 (đã ghim phiên bản) không mở lệnh tạo điều kiện tìm kiếm ra ngoài
    return auto.uiautomation._AutomationClient.instance().IUIAutomation


def find_first(
    root: auto.Control,
    *,
    automation_id: str | None = None,
    name: str | None = None,
    class_name: str | None = None,
    control_type: int | None = None,
    children_only: bool = False,
) -> auto.Control | None:
    """Phần tử đầu tiên dưới `root` khớp mọi thuộc tính đã cho; không có thì None (không chờ)."""
    client = _client()
    wanted = (
        (auto.PropertyId.AutomationIdProperty, automation_id),
        (auto.PropertyId.NameProperty, name),
        (auto.PropertyId.ClassNameProperty, class_name),
        (auto.PropertyId.ControlTypeProperty, control_type),
    )
    condition = None
    for key, value in wanted:
        if value is None:
            continue
        one = client.CreatePropertyCondition(key, value)
        condition = one if condition is None else client.CreateAndCondition(condition, one)
    if condition is None:
        raise ValueError("cần ít nhất một thuộc tính để tìm")
    scope = TREE_CHILDREN if children_only else TREE_DESCENDANTS
    element = root.Element.FindFirst(scope, condition)
    return auto.Control.CreateControlFromElement(element) if element else None
