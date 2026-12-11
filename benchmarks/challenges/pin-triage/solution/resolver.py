"""Package resolution used by build.py and inventory.py."""
from data import ALIASES


def newest(versions):
    return max(versions, key=lambda s: tuple(map(int, s.split("."))))


def resolve(spec, versions):
    """'^N' -> the newest version whose major is N."""
    major = spec.lstrip("^")
    return newest([v for v in versions if v.split(".")[0] == major])


def canonical(name):
    return ALIASES.get(name.strip().rstrip(".").lower(), name)
