"""Rotate hand-written lines without retaining screenshots or player details."""
import random
import threading

MESSAGES = {
    "clean": (
        "Well played! Thanks for keeping matches fair.",
        "Nice work out there. Keep playing fair!",
        "Good game! Your effort deserves respect.",
        "Solid play. Thanks for setting a good example!",
        "Great job on the battlegrounds. Keep going!",
        "Respect for your game. Enjoy the next drop!",
        "Nicely played! Wishing you more chicken dinners.",
        "Good work. Keep bringing that spirit into every match!",
        "Cheers for playing fair. See you next round!",
        "Well done! Keep sharpening those skills.",
    ),
    "standout": (
        "Impressive {stat}! Your skill stands out.",
        "That {stat} deserves applause. Well played!",
        "Great work reaching {stat}. Keep going!",
        "Respect! Your {stat} really stands out.",
        "Strong showing with {stat}. Nicely played!",
        "Excellent performance! That {stat} caught our eye.",
        "Hats off for {stat}. Keep shining!",
        "Sharp play! Your {stat} looks impressive.",
        "What a performance! Respect for that {stat}.",
        "Outstanding skill on display with {stat}. Good game!",
    ),
    "cheat": (
        "These stats point to cheating. If you're using hacks, why? Please stop.",
        "These numbers suggest cheating. Why use hacks? Please stop if you do.",
        "This pattern points to cheating. If hacks are involved, why? Please stop.",
        "Your stats suggest cheating. If you're running hacks, why? Please stop.",
        "These results point toward cheating. Why rely on hacks? Please stop using them.",
        "The numbers suggest cheating. If you use hacks, why? Please stop.",
        "This profile suggests cheating. Why risk using hacks? Please stop.",
        "These figures point to cheating. If hacks help you win, why? Please stop.",
        "Your results suggest cheating. Why play with hacks? Please stop if you do.",
        "This record points to cheating. If you're relying on hacks, why? Please stop.",
    ),
    "insufficient": (
        "Play 20 matches before checking again.",
        "Come back after completing 20 matches.",
        "Reach 20 matches for a player check.",
        "Try again once you finish 20 matches.",
        "Please share stats from at least 20 matches.",
        "Complete 20 matches to unlock analysis.",
        "Return when your profile shows 20 matches.",
        "Keep playing until you reach 20 matches.",
        "Analysis starts after 20 matches.",
        "We need at least 20 matches here.",
    ),
}

_lock = threading.Lock()
_remaining = {}
_last = {}


def verdict_message(case: str, stat: str = "", previous: str = "") -> str:
    with _lock:
        if not _remaining.get(case):
            choices = list(MESSAGES[case])
            random.shuffle(choices)
            if choices[-1] == _last.get(case):
                choices[-1], choices[0] = choices[0], choices[-1]
            _remaining[case] = choices
        # A browser may move between workers. Exclude its last displayed line too.
        if _remaining[case][-1].format(stat=stat) == previous:
            alternatives = [line for line in MESSAGES[case]
                            if line != _last.get(case) and line.format(stat=stat) != previous]
            _remaining[case].append(random.choice(alternatives))
        line = _last[case] = _remaining[case].pop()
    return line.format(stat=stat)
