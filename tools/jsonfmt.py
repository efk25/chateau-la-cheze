"""Écrit du JSON lisible : les listes de valeurs simples tiennent sur une ligne."""
import json, re

_SCAL = r'(?:"(?:[^"\\]|\\.)*"|-?[0-9][0-9.eE+-]*|true|false|null)'
_LIST = re.compile(r"\[\s+(" + _SCAL + r"(?:,\s+" + _SCAL + r")*)\s+\]")


def dumps(obj):
    s = json.dumps(obj, indent=2, ensure_ascii=False)
    return _LIST.sub(lambda m: "[" + re.sub(r",\s+", ", ", m.group(1)) + "]", s)
