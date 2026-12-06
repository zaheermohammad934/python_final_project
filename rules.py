"""
rules.py

Game rules (no graphics): rounds, typing, damage, combos, the computer opponent
and your saved records. The screen calls Match.update() every frame and reads
Match.drain() for events.
"""

import json
import math
import queue
import random
import socket
import threading
import time

from design import (BOT_AHEAD_WPM, BOT_MIN_WPM, BOT_SPEED_SPREAD, COUNTDOWN, FIGHT_SHOW, GAME_OVER_DELAY, GOLD, JAB_QUEUE_MAX,
                    MATCH_START_DELAY,
                    JAB_SPACING, LONG_WORDS, MAX_HP, PORT, RECORDS_FILE, RED, ROUNDS_TO_WIN,
                    ROUND_BREAK, SPEED_WORDS, SUPER_GAIN, SUPER_MULT, WIN_COLOR, WORDS,
                    WORD_LEVEL_OFFSET, WORDS_PER_LEVEL, WORD_DAMAGE, WPM_PER_TIER)
from network import Net, local_ip


def _tiers():
    allw = sorted(set(WORDS))
    short = [w for w in allw if len(w) <= 5]
    mid = [w for w in allw if 6 <= len(w) <= 7] or allw
    long_ = [w for w in set(allw + LONG_WORDS) if len(w) >= 8] or allw
    return short or allw, mid, long_


def pick_words(round_no, count):
    """Words for a round. The list gets harder as the match goes on: early on short words,
    later longer ones mixed in."""
    short, mid, long_ = _tiers()
    level = max(0, round_no - 1) + WORD_LEVEL_OFFSET
    w_long = min(0.55, 0.05 * level)
    w_short = max(0.10, 0.90 - 0.15 * level)
    w_mid = max(0.0, 1.0 - w_short - w_long)
    chosen, tries = [], 0
    while len(chosen) < count and tries < 400:
        tries += 1
        r = random.random()
        pool = short if r < w_short else (mid if r < w_short + w_mid else long_)
        word = random.choice(pool)
        if word not in chosen:
            chosen.append(word)
    return " ".join(chosen)


def now():
    return time.time()




# ------------------------------------------------------------------ records
DEFAULT_RECORDS = dict(games=0, wins=0, losses=0, draws=0, best_wpm=0.0, best_combo=0,
                       win_streak=0, best_win_streak=0, total_keys=0, total_errors=0,
                       by_mode={},           # wins / losses vs the computer and online
                       typing_wpm=0.0)       # your measured speed (0 = not measured yet)


def load_records():
    rec = dict(DEFAULT_RECORDS, by_mode={})
    try:
        with open(RECORDS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            rec.update({k: data[k] for k in DEFAULT_RECORDS if k in data})
    except (OSError, ValueError):
        pass
    return rec


def save_records(rec):
    try:
        with open(RECORDS_FILE, "w", encoding="utf-8") as f:
            json.dump(rec, f, indent=2)
    except OSError:
        pass




# -------------------------------------------------------------------- match
class Side:
    """One boxer's numbers (the view keeps the 3D model separately)."""

    def __init__(self, name):
        self.name = name
        self.reset()

    def reset(self):
        self.hp = MAX_HP
        self.sup = 0          # super meter 0..100
        self.wins = 0         # rounds won
        self.combo = 0        # words typed in a row without a mistake
        self.recent = []      # speed (WPM) of the last few words
        self.pending = 0      # words typed that wait to be combined into one punch


def words_per_punch(wpm):
    """1-90 WPM: every word is a punch; 91-180: one punch per 2 words; 181-270: per 3 words ..."""
    return max(1, math.ceil(wpm / WPM_PER_TIER))


class Match:
    """
    States: menu, join, host_wait, intro, countdown, typing, result, end

    The fight: one word at a time. Every word typed correctly is a punch; the first fighter
    knocked out loses the round, and the first to win ROUNDS_TO_WIN rounds wins the match.

    Events (dicts with a "type" key) handed to the view through drain():
      reset                      new match, put both fighters back to idle
      round_start  n             a round begins (countdown starts)
      fight                      countdown finished, typing begins
      stumble                    you typed a wrong letter
      jab     attacker, sup, final  a boxer throws a punch ("me"/"opp"), sup = SUPER punch,
                                    final = it will knock the other one out
      jab_hit defender, dmg, sup the punch lands (hit_delay later)
      ko      defender, final    knockout: the round is over (final = the match is over)
    """

    def __init__(self):
        self.me = Side("YOU")
        self.opp = Side("COMPUTER")
        self.net = None
        self.server = None
        self.accept_q = queue.Queue()
        self.mode = None            # "cpu", "host", "client"
        self.state = "menu"
        self.message = ""
        self.host_ip = ""
        self.events = []
        self.hit_delay = 0.25       # seconds between punch start and impact
        self.super_delay = 0.25     # the same for a SUPER punch
        self.finisher_delay = 0.7   # and for the knockout punch
        self.finisher_until = 0.0   # a knockout punch is on its way until then
        self.measuring = False      # this vs-computer fight measures your speed (no punches back)
        self.paused_at = None
        self.records = load_records()
        self.reset_match()

    # ------------------------------------------------------------ helpers
    def emit(self, type_, **kw):
        kw["type"] = type_
        self.events.append(kw)

    def drain(self):
        ev, self.events = self.events, []
        return ev

    def side(self, who):
        return self.me if who == "me" else self.opp

    def reset_match(self):
        self.me.reset()
        self.opp.reset()
        self.round_no = 0           # fight round (a round ends with a knockout)
        self.round_over = False     # True after a knockout, until the next round starts
        self.target = ""            # the word to type now
        self.typed = ""             # the letters of it typed so far (always correct)
        self.game_over = False
        self.jabs = []              # punches in the air: dict(t, defender, sup)
        self.jab_queue = []         # punches waiting for their turn: the attacker of each
        self.next_jab_at = 0.0      # when the next punch may be thrown
        self.cpu_next_word = 0.0    # when the computer finishes its next word
        self.cpu_word_wpm = 0.0     # the speed of the computer's current word
        self.words_typed = 0        # your words this match (they get longer over time)
        self.cpu_words = 0          # the computer's words this match
        self.word_t0 = now()        # when you started the current word (for WPM)
        self.over_delay = GAME_OVER_DELAY   # the screen sets this to fit the KO / victory
        self.recorded = False
        self.measuring = False      # start_cpu() turns it on for the speed-measuring fight
        self.last_record_note = ""
        self.stats = dict(rounds=0, won=0, wpms=[], best_wpm=0.0, best_combo=0, dealt=0,
                          taken=0, keys=0, errors=0, landed=0, letters=0, seconds=0.0)
        self.banner = None          # dict(lines=[(text, level, rgb)], t0, dur)
        self.state_t0 = now()
        self.start_time = now()
        self.result_t0 = now()
        self.next_at = now()
        self.emit("reset")

    def leave(self):
        if self.net:
            self.net.close()
            self.net = None
        if self.server:
            try:
                self.server.close()
            except OSError:
                pass
            self.server = None
        self.mode = None

    # -------------------------------------------------------------- menus
    def go_menu(self, message=""):
        self.leave()
        self.state = "menu"
        self.message = message
        self.opp.name = "COMPUTER"
        self.reset_match()

    # ------------------------------------------------- the computer's speed
    def bot_wpm(self):
        """The computer's typing speed: the number you typed in the menu, else your top speed
        + BOT_AHEAD_WPM, or None before your speed has been measured."""
        if self.records.get("bot_wpm_custom", 0) > 0:
            return self.records["bot_wpm_custom"]
        mine = self.records.get("typing_wpm", 0.0)
        if mine <= 0:
            return None
        return max(BOT_MIN_WPM, mine + BOT_AHEAD_WPM)

    def set_bot_wpm(self, wpm):
        """The computer's speed typed in the menu (1 - 250 WPM)."""
        self.records["bot_wpm_custom"] = max(1, min(250, int(wpm)))
        save_records(self.records)

    def reset_bot(self):
        """Forget your measured speed: the next fight measures it again."""
        self.records["typing_wpm"] = 0.0
        self.records["bot_wpm_custom"] = 0
        save_records(self.records)

    def match_wpm(self):
        """Your typing speed over this whole fight (5 letters = 1 word)."""
        st = self.stats
        if st["seconds"] <= 0:
            return 0.0
        return (st["letters"] / 5) / (st["seconds"] / 60)

    def start_cpu(self):
        self.leave()
        self.mode = "cpu"
        self.reset_match()
        self.measuring = self.bot_wpm() is None      # first fight: just measure your speed
        self.opp.name = "COMPUTER"
        self.authority_next_round()

    def start_host(self):
        self.leave()
        try:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(("0.0.0.0", PORT))
            srv.listen(1)
        except OSError as e:
            self.go_menu(f"Could not host: {e}")
            return
        self.server = srv

        def accept():
            try:
                conn, _ = srv.accept()
                self.accept_q.put(conn)
            except OSError:
                pass

        threading.Thread(target=accept, daemon=True).start()
        self.state = "host_wait"
        self.host_ip = local_ip()

    def join(self, ip):
        self.leave()
        try:
            sock = socket.create_connection((ip, PORT), timeout=5)
            sock.settimeout(None)
        except OSError as e:
            self.state = "join"
            self.message = f"Could not connect: {e}"
            return False
        self.net = Net(sock)
        self.mode = "client"
        self.reset_match()
        self.opp.name = "OPPONENT"
        self.state = "intro"
        self.state_t0 = now()
        return True

    # ------------------------------------------------------ round control
    def authority_next_round(self):
        """vs-computer and host only: start the next fight round (with a countdown)."""
        self.round_no += 1
        if self.mode == "host":
            self.net.send({"t": "round", "n": self.round_no})
        self.begin_round()

    def begin_round(self):
        """A new fight round: both fighters back to full health, then the countdown."""
        self.me.hp = self.opp.hp = MAX_HP
        self.me.combo = self.opp.combo = 0
        self.me.sup = self.opp.sup = 0                  # the super meter starts empty every round
        self.me.pending = self.opp.pending = 0
        self.finisher_until = 0.0
        self.round_over = False
        self.jabs, self.jab_queue = [], []
        self.new_word()
        self.banner = None
        self.state = "countdown"
        # the first round waits a moment so the menu has faded out before "Round one"
        self.state_t0 = now() + (MATCH_START_DELAY if self.round_no == 1 else 0.0)
        self.emit("round_start", n=self.round_no)

    def end_round(self, loser):
        """A knockout: this round is over (and maybe the whole match)."""
        winner = self.side("opp" if loser == "me" else "me")
        self.side(loser).hp = 0
        self.round_over = True
        self.game_over = winner.wins >= ROUNDS_TO_WIN
        self.jabs, self.jab_queue = [], []
        self.stats["rounds"] += 1
        self.stats["won"] += 1 if winner is self.me else 0
        self.state = "result"
        self.result_t0 = now()
        self.next_at = now() + (GAME_OVER_DELAY if self.game_over else ROUND_BREAK)
        self.banner = dict(lines=[("K.O.!", 0, RED)], t0=now(), dur=3.0)   # every round: just K.O.
        self.emit("ko", defender=loser, final=self.game_over)

    # ------------------------------------------------------------- typing
    def new_word(self):
        """The next word to type (the words get longer as the match goes on)."""
        level = 1 + self.words_typed // WORDS_PER_LEVEL
        word = self.target
        while word == self.target:                     # never the same word twice in a row
            word = pick_words(level, 1)
        self.target = word
        self.typed = ""

    def key_char(self, ch):
        if self.state != "typing" or not ch or not ch.isprintable() or ch == " ":
            return                                     # no spaces needed between words
        self.stats["keys"] += 1
        if ch != self.target[len(self.typed)]:         # wrong letter: start the word again
            self.stats["errors"] += 1
            self.me.combo = 0
            self.typed = ""
            self.emit("stumble", who="me")
            return
        self.typed += ch
        if self.typed == self.target:
            self.word_done()

    def word_done(self):
        """A whole word typed correctly: throw a punch and show the next word."""
        t = now()
        seconds = max(0.2, t - self.word_t0)
        wpm = min(250.0, (len(self.target) / 5) / (seconds / 60))   # 5 letters = 1 "word"
        st = self.stats
        st["wpms"].append(wpm)
        st["letters"] += len(self.target)
        st["seconds"] += seconds
        st["best_wpm"] = max(st["best_wpm"], wpm)
        self.me.combo += 1                                          # words in a row, no typos
        st["best_combo"] = max(st["best_combo"], self.me.combo)
        self.words_typed += 1
        power = self.word_typed("me", wpm)
        if power and self.net:
            self.net.send({"t": "jab", "n": self.round_no, "x": power})
        self.word_t0 = t
        self.new_word()

    def backspace(self):
        if self.state == "typing":
            self.typed = self.typed[:-1]

    def delete_word(self):
        """Ctrl+Backspace: start the current word again."""
        if self.state == "typing":
            self.typed = ""

    def cpu_word_time(self):
        """How long the computer takes for its next word, at its typing speed."""
        speed = self.bot_wpm() or BOT_MIN_WPM
        speed *= random.uniform(1 - BOT_SPEED_SPREAD, 1 + BOT_SPEED_SPREAD)
        self.cpu_word_wpm = speed
        word = pick_words(1 + self.cpu_words // WORDS_PER_LEVEL, 1)
        self.cpu_words += 1
        return (len(word) / 5) / (speed / 60)

    # ------------------------------------------------------------ punches
    def word_typed(self, who, wpm):
        """A finished word. Fast typists' words are combined: at 91-180 WPM every 2nd word is a
        punch with 2x damage, at 181-270 WPM every 3rd word with 3x damage, and so on.
        Returns the punch's power (1, 2, 3 ...) when a punch is thrown, else None."""
        side = self.side(who)
        side.recent = (side.recent + [wpm])[-SPEED_WORDS:]
        need = words_per_punch(sum(side.recent) / len(side.recent))
        side.pending += 1
        if side.pending < need:
            return None
        side.pending = 0
        self.queue_jab(who, need)
        return need

    def queue_jab(self, attacker, power=1):
        """Punches take turns, so two boxers never punch each other at the same moment."""
        if len(self.jab_queue) >= JAB_QUEUE_MAX and now() >= self.finisher_until:
            self.land_jab("opp" if attacker == "me" else "me", power=power)   # lands now
        else:
            self.jab_queue.append((attacker, power))

    def throw_next_jab(self, t):
        """Throw the next waiting punch once the previous one has landed."""
        if not self.jab_queue or t < self.next_jab_at:
            return
        attacker, power = self.jab_queue.pop(0)
        att = self.side(attacker)
        sup = att.sup >= 100                           # a full super meter: SUPER punch
        if sup:
            att.sup = 0
        defender = "opp" if attacker == "me" else "me"
        dmg = round(WORD_DAMAGE * power * (SUPER_MULT if sup else 1))
        final = self.side(defender).hp - dmg <= 0      # this punch will knock them out
        delay = self.finisher_delay if final else (self.super_delay if sup else self.hit_delay)
        self.emit("jab", attacker=attacker, sup=sup, final=final)
        self.jabs.append(dict(t=t + delay, defender=defender, sup=sup, final=final, power=power))
        self.next_jab_at = t + max(JAB_SPACING, delay + 0.05)
        if final:
            self.finisher_until = t + delay + 0.05

    def land_jab(self, defender, sup=False, final=False, power=1):
        side = self.side(defender)
        attacker = self.side("opp" if defender == "me" else "me")
        dmg = round(WORD_DAMAGE * power * (SUPER_MULT if sup else 1))
        if self.mode == "client":
            dmg = min(dmg, max(0, side.hp - 1))        # online, the host decides the knockouts
        side.hp = max(0, side.hp - dmg)
        if not sup:
            attacker.sup = min(100, attacker.sup + SUPER_GAIN * power)
        self.stats["taken" if defender == "me" else "dealt"] += dmg
        if defender == "opp":
            self.stats["landed"] += 1
        self.emit("jab_hit", defender=defender, dmg=dmg, sup=sup, final=final)
        if side.hp <= 0 and self.mode != "client":     # knockout
            attacker.wins += 1
            if self.mode == "host":
                self.net.send({"t": "ko", "n": self.round_no,
                               "loser": "host" if defender == "me" else "client",
                               "wins_host": self.me.wins, "wins_client": self.opp.wins})
            self.end_round(defender)

    # ----------------------------------------------------------- messages
    def handle_msg(self, msg):
        t = msg.get("t")
        if t == "disconnect":
            if self.mode in ("host", "client") and self.state not in ("end", "menu"):
                self.go_menu("The other player disconnected.")
        elif t == "jab":
            if msg.get("n") == self.round_no and self.state == "typing":
                self.queue_jab("opp", int(msg.get("x", 1)))
        elif t == "round" and self.mode == "client":
            self.round_no = msg["n"]
            self.begin_round()
        elif t == "ko" and self.mode == "client":
            if msg.get("n") == self.round_no and not self.round_over:
                self.me.wins, self.opp.wins = msg["wins_client"], msg["wins_host"]
                self.end_round("me" if msg["loser"] == "client" else "opp")

    # ------------------------------------------------------------- update
    def update(self):
        t = now()
        try:
            conn = self.accept_q.get_nowait()
        except queue.Empty:
            conn = None
        if conn is not None:
            if self.state == "host_wait":
                self.net = Net(conn)
                self.mode = "host"
                self.reset_match()
                self.opp.name = "OPPONENT"
                self.state = "intro"
                self.state_t0 = t
            else:
                conn.close()

        while self.net is not None:
            try:
                msg = self.net.q.get_nowait()
            except queue.Empty:
                break
            self.handle_msg(msg)

        if self.state == "intro":
            if self.mode == "host" and t - self.state_t0 > 1.5:
                self.authority_next_round()
        elif self.state == "countdown":
            if t - self.state_t0 >= COUNTDOWN + FIGHT_SHOW:   # after 3-2-1 and FIGHT!
                self.state = "typing"
                self.start_time = self.word_t0 = t
                self.cpu_next_word = t + self.cpu_word_time()
                self.emit("fight")
        elif self.state == "typing":
            if self.mode == "cpu" and not self.measuring and t >= self.cpu_next_word:
                self.word_typed("opp", self.cpu_word_wpm)  # the computer finished a word
                self.cpu_next_word = t + self.cpu_word_time()
        elif self.state == "result":
            if self.game_over:                    # results appear after the victory animation
                if t >= self.result_t0 + self.over_delay:
                    self.enter_end()
            elif self.mode in ("cpu", "host") and t >= self.next_at:
                self.authority_next_round()

        if self.state == "typing":
            self.throw_next_jab(t)
            for j in [j for j in self.jabs if t >= j["t"]]:
                if self.state != "typing":                # a knockout ended the round
                    break
                self.jabs.remove(j)
                self.land_jab(j["defender"], j["sup"], j.get("final", False), j.get("power", 1))

    # -------------------------------------------------------------- pause
    def pause(self):
        """vs-computer only: freeze the round clocks (online games cannot be paused)."""
        if self.mode == "cpu" and self.paused_at is None and self.state != "end":
            self.paused_at = now()
            return True
        return False

    def resume(self):
        """Returns how many seconds the pause lasted (0 if it was not paused)."""
        if self.paused_at is None:
            return 0.0
        d = now() - self.paused_at
        self.paused_at = None
        self.state_t0 += d
        self.start_time += d
        self.result_t0 += d
        self.next_at += d
        self.word_t0 += d
        for j in self.jabs:
            j["t"] += d
        self.next_jab_at += d
        self.finisher_until += d
        self.cpu_next_word += d
        if self.banner:
            self.banner["t0"] += d
        return d

    # ------------------------------------------------------ end + records
    def enter_end(self):
        self.state = "end"
        if self.recorded:
            return
        self.recorded = True
        head, _ = self.outcome()
        won, lost = head.startswith(("KNOCKOUT", "YOU WIN")), head.startswith(("KNOCKED", "YOU LOSE"))
        rec = self.records
        notes = []
        speed = self.match_wpm()
        if self.mode == "cpu" and speed > 0:
            if self.measuring:                             # the measuring fight
                rec["typing_wpm"] = round(speed, 1)
                notes.append(f"YOUR SPEED: {speed:.0f} WPM  -  THE COMPUTER NOW TYPES "
                             f"{self.bot_wpm():.0f} WPM")
            elif speed > rec.get("typing_wpm", 0.0):       # faster than ever: the computer too
                rec["typing_wpm"] = round(speed, 1)
                rec["bot_wpm_custom"] = 0                  # back to following your speed
                notes.append(f"NEW TOP SPEED: {speed:.0f} WPM  -  THE COMPUTER NOW TYPES "
                             f"{self.bot_wpm():.0f} WPM")
        if self.measuring:                                 # not a real fight: no win or loss
            pass
        elif won:
            rec["games"] += 1
            rec["wins"] += 1
            rec["win_streak"] += 1
            if rec["win_streak"] > rec["best_win_streak"]:
                rec["best_win_streak"] = rec["win_streak"]
                if rec["win_streak"] > 1:
                    notes.append(f"NEW BEST WIN STREAK: {rec['win_streak']}")
        elif lost:
            rec["games"] += 1
            rec["losses"] += 1
            rec["win_streak"] = 0
        else:
            rec["games"] += 1
            rec["draws"] += 1
        st = self.stats
        if st["best_wpm"] > rec["best_wpm"] + 0.5:
            if rec["best_wpm"] > 0:
                notes.append(f"NEW PERSONAL BEST SPEED: {st['best_wpm']:.0f} WPM")
            rec["best_wpm"] = round(st["best_wpm"], 1)
        if st["best_combo"] > rec["best_combo"]:
            rec["best_combo"] = st["best_combo"]
        rec["total_keys"] += st["keys"]
        rec["total_errors"] += st["errors"]
        if not self.measuring:
            key = "cpu" if self.mode == "cpu" else "online"
            d = rec["by_mode"].setdefault(key, dict(w=0, l=0, d=0))
            d["w" if won else "l" if lost else "d"] += 1
        self.last_record_note = "   ".join(notes)
        save_records(rec)

    def stats_text(self):
        st = self.stats
        avg = self.match_wpm()
        acc = 100.0 * (st["keys"] - st["errors"]) / st["keys"] if st["keys"] else 100.0
        lines = [f"Rounds won {self.me.wins} of {self.round_no}     Punches landed {st['landed']}"
                 f"     Damage dealt {st['dealt']}  /  taken {st['taken']}",
                 f"Average speed {avg:.0f} WPM     Fastest word {st['best_wpm']:.0f} WPM",
                 f"Typing accuracy {acc:.0f}%     Best combo x{st['best_combo']} (words in a row)"]
        return "\n".join(lines)

    def record_text(self):
        r = self.records
        return (f"CAREER   {r['wins']}W  {r['losses']}L  {r['draws']}D     "
                f"Best speed {r['best_wpm']:.0f} WPM     Best combo x{r['best_combo']}     "
                f"Win streak {r['win_streak']} (best {r['best_win_streak']})")

    def menu_record_text(self):
        r = self.records
        if not r["games"]:
            return "No fights yet - win one to start your record!"
        return (f"Record {r['wins']}W - {r['losses']}L - {r['draws']}D     "
                f"Best speed {r['best_wpm']:.0f} WPM     Best win streak {r['best_win_streak']}")

    # ---------------------------------------------------------- read-only
    def outcome(self):
        """(headline, rgb) for the end screen."""
        me, opp = self.me, self.opp
        if me.wins >= ROUNDS_TO_WIN:
            return f"YOU WIN THE MATCH!  {me.wins} - {opp.wins}", WIN_COLOR
        if opp.wins >= ROUNDS_TO_WIN:
            return f"YOU LOSE THE MATCH  {me.wins} - {opp.wins}", RED
        if me.hp <= 0 and opp.hp <= 0:
            return "DOUBLE KO - DRAW!", GOLD
        if opp.hp <= 0:
            return "KNOCKOUT! YOU WIN!", WIN_COLOR
        if me.hp <= 0:
            return "KNOCKED OUT - YOU LOSE", RED
        if me.hp > opp.hp:
            return "YOU WIN ON POINTS!", WIN_COLOR
        if me.hp < opp.hp:
            return "YOU LOSE ON POINTS", RED
        return "IT'S A DRAW!", GOLD




GAME_STATES = ("intro", "countdown", "typing", "waiting", "result", "end")
