"""Reflection and class lookup helpers compatible with exteraGram plugins."""
from __future__ import annotations

import traceback
from typing import Any, Optional

from android_utils import log

try:
    from java import jclass as _jclass
    _JavaObject = _jclass("java.lang.Object")
except Exception:
    _jclass = None
    _JavaObject = object


def find_class(class_name: str) -> Optional[Any]:
    if not isinstance(class_name, str) or not class_name:
        return None
    if _jclass is None:
        return None
    try:
        return _jclass(class_name)
    except Exception as exc:
        log(f"Error finding class '{class_name}': {exc}")
        return None


def _resolve_field(obj: Any, field_name: str):
    clazz = obj.getClass()
    while clazz is not None:
        try:
            field = clazz.getDeclaredField(field_name)
            field.setAccessible(True)
            return field
        except Exception:
            clazz = clazz.getSuperclass()
    return None


def get_private_field(obj: Any, field_name: str) -> Optional[Any]:
    if obj is None or not isinstance(field_name, str):
        return None
    try:
        field = _resolve_field(obj, field_name)
        if field is None:
            return None
        return field.get(obj)
    except Exception as exc:
        log(f"Error reading field '{field_name}' on {obj}: {exc}\n{traceback.format_exc()}")
        return None


def set_private_field(obj: Any, field_name: str, new_value: Any) -> bool:
    if obj is None or not isinstance(field_name, str):
        return False
    try:
        field = _resolve_field(obj, field_name)
        if field is None:
            return False
        field.set(obj, new_value)
        return True
    except Exception as exc:
        log(f"Error writing field '{field_name}' on {obj}: {exc}\n{traceback.format_exc()}")
        return False


def get_static_private_field(clazz: Any, field_name: str) -> Optional[Any]:
    if clazz is None or not isinstance(field_name, str):
        return None
    try:
        cur = clazz
        while cur is not None:
            try:
                field = cur.getDeclaredField(field_name)
                field.setAccessible(True)
                return field.get(None)
            except Exception:
                cur = cur.getSuperclass()
        return None
    except Exception as exc:
        log(f"Error reading static field '{field_name}': {exc}")
        return None


def set_static_private_field(clazz: Any, field_name: str, new_value: Any) -> bool:
    if clazz is None or not isinstance(field_name, str):
        return False
    try:
        cur = clazz
        while cur is not None:
            try:
                field = cur.getDeclaredField(field_name)
                field.setAccessible(True)
                field.set(None, new_value)
                return True
            except Exception:
                cur = cur.getSuperclass()
        return False
    except Exception as exc:
        log(f"Error writing static field '{field_name}': {exc}")
        return False
