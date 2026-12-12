from collections import Counter
from dataclasses import dataclass, field
from enum import StrEnum
import random
import secrets

from meme_games.domain import register_game
from .prompts import PAIRS

WRONGCHAT = 'wrongchat'
MIN_PLAYERS, MAX_PLAYERS = 4, 12
DEFAULT_ROUNDS, MAX_ROUNDS = 5, 10
ANSWER_MAX = 160


class Phase(StrEnum):
    WAITING = 'waiting'
    WRITING = 'writing'
    VOTING = 'voting'
    REVEAL = 'reveal'


@dataclass
class WrongChatState:
    reset_on_switch = True

    phase: Phase = Phase.WAITING
    total_rounds: int = DEFAULT_ROUNDS
    round_number: int = 0
    round_id: str = ''
    deck: list[tuple[str, str]] = field(default_factory=list)
    question: str = ''
    other_question: str = ''
    outsider: str = ''
    scores: dict[str, int] = field(default_factory=dict)  # keys are the locked roster
    answers: dict[str, str] = field(default_factory=dict)
    votes: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data):
        return cls(**{**data, 'phase': Phase(data.get('phase', Phase.WAITING))})

    def start(self, players: list[str], rounds: int = DEFAULT_ROUNDS) -> bool:
        if self.phase != Phase.WAITING or not 1 <= rounds <= MAX_ROUNDS: return False
        if not MIN_PLAYERS <= len(players) <= MAX_PLAYERS or len(set(players)) != len(players): return False
        self.scores = dict.fromkeys(players, 0)
        self.total_rounds = rounds
        self.deck = random.sample(PAIRS, rounds)
        self._deal()
        return True

    def _deal(self):
        self.round_number += 1
        self.round_id = secrets.token_urlsafe(12)
        self.question, self.other_question = random.sample(self.deck.pop(), 2)
        self.outsider = random.choice(list(self.scores))
        self.answers.clear()
        self.votes.clear()
        self.phase = Phase.WRITING

    def question_for(self, uid: str) -> str | None:
        if uid not in self.scores: return None
        return self.other_question if uid == self.outsider else self.question

    def answer(self, uid: str, text: str, round_id: str) -> bool:
        if self.phase != Phase.WRITING or round_id != self.round_id: return False
        if uid not in self.scores or uid in self.answers: return False
        text = ' '.join(text.split())
        if not 1 <= len(text) <= ANSWER_MAX: return False
        self.answers[uid] = text
        if self.answers.keys() == self.scores.keys(): self.phase = Phase.VOTING
        return True

    def vote(self, uid: str, target: str, round_id: str) -> bool:
        if self.phase != Phase.VOTING or round_id != self.round_id: return False
        if uid not in self.scores or uid in self.votes or uid == target or target not in self.scores:
            return False
        self.votes[uid] = target
        if self.votes.keys() == self.scores.keys():
            self.phase = Phase.REVEAL
            for player, points in self.points().items(): self.scores[player] += points
        return True

    @property
    def caught(self) -> bool:
        if self.phase != Phase.REVEAL: return False
        counts = Counter(self.votes.values())
        return all(counts[self.outsider] > counts[uid] for uid in self.scores if uid != self.outsider)

    def points(self) -> dict[str, int]:
        if self.phase != Phase.REVEAL: return {}
        points = {uid: int(target == self.outsider) for uid, target in self.votes.items()}
        points[self.outsider] = 0 if self.caught else 2
        return points

    @property
    def finished(self) -> bool:
        return self.phase == Phase.REVEAL and self.round_number == self.total_rounds

    def winners(self) -> list[str]:
        if not self.finished: return []
        best = max(self.scores.values())
        return [uid for uid, score in self.scores.items() if score == best]

    def next_round(self, round_id: str) -> bool:
        if self.phase != Phase.REVEAL or self.finished or round_id != self.round_id: return False
        self._deal()
        return True

    def restart(self):
        self.phase = Phase.WAITING
        self.round_number = 0
        self.round_id = self.question = self.other_question = self.outsider = ''
        self.deck.clear()
        self.scores.clear()
        self.answers.clear()
        self.votes.clear()

    def remove_player(self, uid: str):
        # A secret deal cannot be played with a different roster.
        if uid in self.scores: self.restart()


register_game(WRONGCHAT, WrongChatState, persist=True)
