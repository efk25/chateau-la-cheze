"""Écrit du JSON lisible : listes de nombres sur une seule ligne."""
import json, re


def dumps(obj):
    s = json.dumps(obj, indent=2, ensure_ascii=False)
    return re.sub(r"\[\s+([-0-9.,\s]+?)\s+\]", lambda m: "[" + ", ".join(x.strip() for x in m.group(1).split(",")) + "]", s)
