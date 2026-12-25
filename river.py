"""Public hand changes since the last draw, call and riichi. Never uses a draw's face."""

from dataclasses import dataclass, field


def kind(p):
    if len(p) == 1:
        return 27 + "ESWNPFC".index(p)
    return "mps".index(p[1]) * 9 + int(p[0]) - 1


@dataclass
class River:
    cuts: int = 0
    consecutive: int = 0
    changes: int = 0
    last_change: int | None = None
    last_call: str = ""
    since_call: int = 0
    after_call: int | None = None
    swaps: int = 0
    declared: bool = False
    declaration_cut: int | None = None
    declaration_draw: bool | None = None
    exposed: set = field(default_factory=set)
    recent: set = field(default_factory=set)
    first: list = field(default_factory=list)
    pushing: int = 0

    def call(self, typ):
        self.last_call = typ
        self.consecutive = self.swaps = self.since_call = 0
        self.after_call = self.last_change = None
        self.recent.clear()

    def discard(self, k, tsumogiri, vs_reach):
        self.cuts += 1
        if self.cuts <= 6:
            self.first.append(k)
        if self.declared and self.declaration_cut is None:
            self.declaration_cut = k
            self.declaration_draw = tsumogiri
        if self.last_call:
            if not self.since_call:
                self.after_call = k
            elif tsumogiri is False:
                self.swaps += 1
            self.since_call += 1
        self.exposed.add(k)
        if tsumogiri is True:
            self.consecutive += 1
        else:
            # An unknown flag proves neither a change nor a tsumogiri.
            self.recent.clear()
            self.consecutive = 0
            self.last_change = k if tsumogiri is False else None
            if tsumogiri is False:
                self.changes += 1
        if vs_reach and not self.declared:
            self.pushing += 1


class Reading:
    def __init__(self):
        self.seats = [River() for _ in range(4)]

    def feed(self, event):
        typ = event["type"]
        if typ == "start_kyoku":
            self.seats = [River() for _ in range(4)]
            return
        if typ not in ("chi", "pon", "daiminkan", "kakan", "ankan", "reach", "dahai"):
            return
        p = event["actor"]
        actor = self.seats[p]
        if typ == "reach":
            actor.declared = True
        elif typ == "dahai":
            k = kind(event["pai"])
            pushes = any(
                i != p and s.declared and k not in s.exposed
                for i, s in enumerate(self.seats)
            )
            actor.discard(k, event.get("tsumogiri"), pushes)
            for i, s in enumerate(self.seats):
                if i != p:
                    s.recent.add(k)
        else:
            actor.call(typ)
