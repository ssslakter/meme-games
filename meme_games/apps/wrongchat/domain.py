from collections import Counter
from dataclasses import dataclass, field
from enum import StrEnum
import random
import secrets

from meme_games.core import DI
from meme_games.domain import register_game
from ..word_packs.domain import WRONGCHAT_PACK, RoundViews, WordPack, WordPackRepo, word_key

WRONGCHAT = 'wrongchat'
MIN_PLAYERS, MAX_PLAYERS = 3, 12
DEFAULT_ROUNDS = 5
ANSWER_MAX = 160


class PackError(ValueError): pass


def parse_pairs(text: str) -> list[tuple[str, str]]:
    pairs, seen = [], set()
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip(): continue
        parts = [part.strip() for part in line.split('|')]
        if len(parts) != 2 or not all(parts):
            raise PackError(f'Line {number} needs two questions separated by a single |')
        # Either question can go to the outsider, so reversing a pair is a repeat.
        key = frozenset(map(word_key, parts))
        if len(key) != 2: raise PackError(f'Line {number} needs two different questions')
        if key in seen: raise PackError(f'Line {number} repeats a pair')
        seen.add(key)
        pairs.append((parts[0], parts[1]))
    if not pairs: raise PackError('This deck is empty')
    return pairs


def pack_pairs(pack: WordPack | None) -> list[tuple[str, str]]:
    if not pack: raise PackError('This deck is unavailable. Choose another deck.')
    return parse_pairs(pack.words_)


class Phase(StrEnum):
    WAITING = 'waiting'
    WRITING = 'writing'
    VOTING = 'voting'
    REVEAL = 'reveal'


@dataclass
class WrongChatState:
    reset_on_switch = True

    phase: Phase = Phase.WAITING
    pack_id: str = ''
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
    skip_seen: bool = False

    def __post_init__(self):
        # Older saved matches used an empty ID for the built-in deck.
        if self.phase != Phase.WAITING and not self.pack_id and (pack := self.pack):
            self.pack_id = pack.id
        self.views = RoundViews(self.pack_id)

    @classmethod
    def from_dict(cls, data):
        return cls(**{**data, 'phase': Phase(data.get('phase', Phase.WAITING))})

    @property
    def pack(self) -> WordPack | None:
        repo = DI.get(WordPackRepo)
        return repo.get_by_id(self.pack_id, WRONGCHAT) if self.pack_id else repo.find(WRONGCHAT_PACK)

    def available_pairs(self, pack: WordPack, players: list[str]) -> list[tuple[str, str]]:
        pairs = pack_pairs(pack)
        if not self.skip_seen: return pairs
        seen = DI.get(WordPackRepo).seen_keys(pack.id, players)
        fresh = []
        for pair in pairs:
            keys = set(map(word_key, pair))
            if seen.isdisjoint(keys):
                fresh.append(pair)
                # Different pairs in a custom pack can share a question.
                seen.update(keys)
        return fresh

    def select_pack(self, pack_id: str, players=()) -> bool:
        if self.phase != Phase.WAITING: return False
        pack = DI.get(WordPackRepo).get_by_id(pack_id, WRONGCHAT)
        pairs = self.available_pairs(pack, players)
        self.pack_id = pack.id
        self.total_rounds = max(1, min(self.total_rounds, len(pairs)))
        return True

    def pairs_for_rounds(self, rounds: int, players=()) -> list[tuple[str, str]]:
        pairs = self.available_pairs(self.pack, players)
        if not pairs: raise PackError('No unseen pairs left. Choose another deck or allow repeats.')
        if rounds > len(pairs):
            unit = 'round' if len(pairs) == 1 else 'rounds'
            raise PackError(f'Choose at most {len(pairs)} {unit} or a larger deck.')
        return pairs

    def start(self, players: list[str], rounds: int = DEFAULT_ROUNDS) -> bool:
        if self.phase != Phase.WAITING or rounds < 1: return False
        if not MIN_PLAYERS <= len(players) <= MAX_PLAYERS or len(set(players)) != len(players): return False
        # Re-read edits at start, then keep the deal independent of the shared pack.
        pairs = self.pairs_for_rounds(rounds, players)
        if not self.pack_id: self.pack_id = self.pack.id
        self.scores = dict.fromkeys(players, 0)
        self.total_rounds = rounds
        self.deck = random.sample(pairs, rounds)
        self._deal()
        return True

    def _deal(self):
        self.views = RoundViews(self.pack_id)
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
