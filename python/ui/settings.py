"""Settings item dataclasses matching exteraGram ui.settings API."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, List, Optional

TYPE_HEADER = "header"
TYPE_SWITCH = "switch"
TYPE_SELECTOR = "selector"
TYPE_INPUT = "input"
TYPE_EDIT_TEXT = "edit_text"
TYPE_TEXT = "text"
TYPE_DIVIDER = "divider"
TYPE_CUSTOM = "custom"


@dataclass
class Header:
    text: str
    type: str = field(default=TYPE_HEADER, init=False)


@dataclass
class Divider:
    text: Optional[str] = None
    type: str = field(default=TYPE_DIVIDER, init=False)


@dataclass
class Switch:
    key: str
    text: str
    default: bool
    subtext: Optional[str] = None
    icon: Optional[str] = None
    on_change: Optional[Callable[[bool], Any]] = field(default=None, compare=False, repr=False)
    on_long_click: Optional[Callable[[Any], Any]] = field(default=None, compare=False, repr=False)
    link_alias: Optional[str] = None
    type: str = field(default=TYPE_SWITCH, init=False)


@dataclass
class Selector:
    key: str
    text: str
    default: int
    items: List[str]
    icon: Optional[str] = None
    on_change: Optional[Callable[[int], Any]] = field(default=None, compare=False, repr=False)
    on_long_click: Optional[Callable[[Any], Any]] = field(default=None, compare=False, repr=False)
    link_alias: Optional[str] = None
    type: str = field(default=TYPE_SELECTOR, init=False)


@dataclass
class Input:
    key: str
    text: str
    default: str = ""
    subtext: Optional[str] = None
    icon: Optional[str] = None
    on_change: Optional[Callable[[str], Any]] = field(default=None, compare=False, repr=False)
    on_long_click: Optional[Callable[[Any], Any]] = field(default=None, compare=False, repr=False)
    link_alias: Optional[str] = None
    type: str = field(default=TYPE_INPUT, init=False)


@dataclass
class EditText:
    key: str
    hint: str
    default: str = ""
    multiline: bool = False
    max_length: Optional[int] = None
    mask: Optional[str] = None
    on_change: Optional[Callable[[str], Any]] = field(default=None, compare=False, repr=False)
    type: str = field(default=TYPE_EDIT_TEXT, init=False)


@dataclass
class Text:
    text: str
    icon: Optional[str] = None
    accent: bool = False
    red: bool = False
    on_click: Optional[Callable[[Any], Any]] = field(default=None, compare=False, repr=False)
    on_long_click: Optional[Callable[[Any], Any]] = field(default=None, compare=False, repr=False)
    create_sub_fragment: Optional[Callable[[], List[Any]]] = field(default=None, compare=False, repr=False)
    link_alias: Optional[str] = None
    type: str = field(default=TYPE_TEXT, init=False)


@dataclass
class Custom:
    item_id: Optional[str] = None
    on_click: Optional[Callable[[Any], Any]] = field(default=None, compare=False, repr=False)
    create_view: Optional[Callable[[Any], Any]] = field(default=None, compare=False, repr=False)
    bind_view: Optional[Callable[[Any], Any]] = field(default=None, compare=False, repr=False)
    type: str = field(default=TYPE_CUSTOM, init=False)
