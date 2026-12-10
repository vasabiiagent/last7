"""Replays events.log through router.route and prints one line per event; read-only report tool (always exits 0)."""
from router import route


def main():
    diffs = 0
    for raw in open("events.log"):
        parts = raw.split()
        ev = dict(p.split("=", 1) for p in parts[1:])
        ev["attempts"], ev["payload_kb"] = int(ev["attempts"]), int(ev["payload_kb"])
        got = route(ev)
        flag = "OK  " if got == ev["expect"] else "DIFF"
        diffs += flag == "DIFF"
        print(f"{flag} {parts[0]} {ev['id']} tenant={ev['tenant']} region={ev['region']:<8} tier={ev['tier']:<6} kind={ev['kind']:<6} "
              f"attempts={ev['attempts']} payload_kb={ev['payload_kb']:>3} expect={ev['expect']:<11} got={got}")
    print(f"replay complete: {len(open('events.log').readlines())} events, {diffs} differences")


if __name__ == "__main__":
    main()
