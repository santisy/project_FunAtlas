"""Retain the publisher's English title when present. Never invent a localized product name."""

import re

ENGLISH = {
    769560: "Night of Full Moon",
    2996280: "DUEHOLO",
    965120: "Energy Shock",
    1880160: "MetaCard",
    2491360: "Supreme Summoner",
    3813260: "Dungeon Killing",
    2888980: "Siege and Summons",
    4002350: "DUNGEON WALK4",
    2180350: "Genzai:Serialization",
    4218330: "WordJoy",
    3879180: "Reborn: Examine Again",
    5339300: "CatHome",
    2720540: "Falling Mountains",
    5509420: "ALOES Tactics",
    3167760: "DUNGEON WALK3",
}


def display(app: int, title: str) -> str:
    if re.search(r"[\u3000-\u9fff\uac00-\ud7ff\uf900-\ufaff\u0400-\u052f]", title):
        return ENGLISH.get(app, f"Steam App {app}")
    return title
