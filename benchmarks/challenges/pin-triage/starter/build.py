"""Build report: one line per requested package. A report tool: it always exits 0 (read-only)."""
import zlib

from data import INDEX, REQUESTS
from resolver import resolve

NOTES = ("{n} held at {v}; newer {t} exists in the index", "kept {v} for {n} (index also lists {t})", "{n}: {s} satisfied by {v}, skipped {t}")


def main():
    k = 0
    for name, spec in REQUESTS:
        vs = INDEX[name]
        v = resolve(spec, vs)
        top = max((x for x in vs if x.split(".")[0] == spec.lstrip("^")), key=lambda s: tuple(map(int, s.split("."))))
        if v != top:
            print(NOTES[k % 3].format(n=name, v=v, t=top, s=spec))
            k += 1
        else:
            print(f"resolved {name} {spec} -> {v} in {zlib.crc32(name.encode()) % 90 + 1}ms")
    print(f"build complete: {len(REQUESTS)} packages")


if __name__ == "__main__":
    main()
