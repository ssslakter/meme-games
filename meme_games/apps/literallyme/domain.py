from collections import Counter
from dataclasses import dataclass, field
from enum import StrEnum
import random

from meme_games.core import DI, random_id
from meme_games.domain import register_game
from ..word_packs.domain import PACK_GAMES, RoundViews, WordPack, WordPackRepo, word_key

LITERALLYME = 'literallyme'
QUESTION_PACK = PACK_GAMES[LITERALLYME]
MIN_PLAYERS, MAX_ROUNDS_PER_PLAYER, ANSWER_MAX = 3, 10, 200


class LiterallyMePhase(StrEnum):
    WAITING = 'waiting'
    WRITING = 'writing'
    VOTING = 'voting'
    REVEAL = 'reveal'


@dataclass
class LiterallyMeState:
    reset_on_switch = True

    wordpack: WordPack | None = field(default_factory=lambda: DI.get(WordPackRepo).find(QUESTION_PACK))
    dealt: dict[str, list[str]] = field(default_factory=dict)  # pack id -> lines drawn this pass
    skip_seen: bool = False
    views: RoundViews = field(default_factory=RoundViews, compare=False)
    rounds_per_player: int = 1
    phase: LiterallyMePhase = LiterallyMePhase.WAITING
    players: list[str] = field(default_factory=list)
    round_number: int = 0
    round_id: str = ''
    question: str = ''
    answers: dict[str, str] = field(default_factory=dict)
    choices: list[str] = field(default_factory=list)  # shuffled authors, only positions go to the browser
    votes: dict[str, str] = field(default_factory=dict)  # voter -> chosen author
    scores: dict[str, int] = field(default_factory=dict)

    @property
    def focus_uid(self) -> str | None:
        if self.players: return self.players[(self.round_number - 1) % len(self.players)]

    @property
    def total_rounds(self) -> int:
        return len(self.players) * self.rounds_per_player

    @property
    def finished(self) -> bool:
        return self.phase == LiterallyMePhase.REVEAL and self.round_number >= self.total_rounds

    def totals(self) -> dict[str, int]: return self.scores.copy()

    def score(self, uid: str) -> int: return self.scores.get(uid, 0)

    def deck_progress(self) -> tuple[int, int]:
        if not self.wordpack: return 0, 0
        lines = set(map(word_key, self.wordpack.words))
        return len(lines.intersection(map(word_key, self.dealt.get(self.wordpack.id, [])))), len(lines)

    def available(self, uids: list[str]) -> list[str]:
        if not self.wordpack: return []
        repo = DI.get(WordPackRepo)
        return repo.unseen(self.wordpack, uids if self.skip_seen else (), self.dealt.get(self.wordpack.id, ()))

    def can_change_pack(self) -> bool:
        return self.phase in (LiterallyMePhase.WAITING, LiterallyMePhase.REVEAL)

    def select_pack(self, pack: WordPack | None) -> bool:
        if not self.can_change_pack() or not pack or LITERALLYME not in pack.game_ids or not pack.words: return False
        self.wordpack = pack
        return True

    def set_rounds_per_player(self, rounds: int) -> bool:
        if self.phase != LiterallyMePhase.WAITING or not 1 <= rounds <= MAX_ROUNDS_PER_PLAYER: return False
        self.rounds_per_player = rounds
        return True

    def can_start(self, uids: list[str]) -> bool:
        return (self.phase == LiterallyMePhase.WAITING and len(set(uids)) >= MIN_PLAYERS
                and bool(self.wordpack and self.wordpack.words))

    def start(self, uids: list[str]) -> bool:
        if not self.can_start(uids): return False
        if not self._deal(uids): return False
        self.players = list(dict.fromkeys(uids))
        random.shuffle(self.players)
        return True

    def _deal(self, uids: list[str]) -> bool:
        # A lobby cycles through its deck even when personal history filtering is off.
        # Check exhaustion before changing the current reveal or locking the roster.
        if not self.wordpack or not self.wordpack.words: return False
        options = self.available(uids)
        if self.skip_seen and not options: return False
        dealt = self.dealt.setdefault(self.wordpack.id, [])
        if not options:
            options = DI.get(WordPackRepo).unseen(self.wordpack, (), dealt[-1:]) or self.wordpack.words
            dealt.clear()
        self.question = random.choice(options)
        dealt.append(self.question)
        self.views = RoundViews(self.wordpack.id)
        self.round_number += 1
        self.round_id = random_id(10)
        self.answers.clear()
        self.choices.clear()
        self.votes.clear()
        self.phase = LiterallyMePhase.WRITING
        return True

    def answer_rejection(self, uid: str, text: str) -> str | None:
        if self.phase != LiterallyMePhase.WRITING or uid not in self.players or uid in self.answers:
            return 'Cannot answer this round'
        text = ' '.join(text.split())
        if not 1 <= len(text) <= ANSWER_MAX: return f'Write an answer of 1 to {ANSWER_MAX} characters'
        if any(text.casefold() == reply.casefold() for reply in self.answers.values()):
            return 'Someone already wrote that. Try a different reply.'

    def answer(self, uid: str, text: str) -> bool:
        if self.answer_rejection(uid, text): return False
        self.answers[uid] = ' '.join(text.split())
        if len(self.answers) == len(self.players):
            self.choices = self.players.copy()
            random.shuffle(self.choices)
            self.phase = LiterallyMePhase.VOTING
        return True

    def can_vote(self, uid: str) -> bool:
        return (self.phase == LiterallyMePhase.VOTING and uid in self.players
                and uid != self.focus_uid and uid not in self.votes)

    def vote(self, uid: str, choice: int) -> bool:
        if not self.can_vote(uid) or not 1 <= choice <= len(self.choices): return False
        author = self.choices[choice - 1]
        if author == uid: return False
        self.votes[uid] = author
        if len(self.votes) == len(self.players) - 1:
            self.phase = LiterallyMePhase.REVEAL
            for player, points in self.round_points().items():
                self.scores[player] = self.score(player) + points
        return True

    def round_points(self) -> dict[str, int]:
        """Every guess pays once, either to the correct guesser or to the impersonator."""
        if self.phase != LiterallyMePhase.REVEAL: return {}
        return Counter(voter if author == self.focus_uid else author for voter, author in self.votes.items())

    def next_round(self) -> bool:
        if self.phase != LiterallyMePhase.REVEAL or self.finished: return False
        return self._deal(self.players)

    def restart(self):
        """Clear the match, keeping the host's settings and this lobby's deck history."""
        self.phase = LiterallyMePhase.WAITING
        self.players.clear()
        self.round_number = 0
        self.round_id = self.question = ''
        self.views = RoundViews()
        self.answers.clear()
        self.choices.clear()
        self.votes.clear()
        self.scores.clear()

    def remove_player(self, uid: str):
        if uid in self.players: self.restart()

    def to_dict(self):
        return {**vars(self), 'wordpack': self.wordpack.id if self.wordpack else None,
                'views': self.views.pack_id, 'viewers': list(self.views.shown)}

    @classmethod
    def from_dict(cls, data: dict):
        fields = data.copy()
        fields['phase'] = LiterallyMePhase(fields.get('phase', LiterallyMePhase.WAITING))
        # The host can change decks on the reveal while the board still shows the old question.
        views = RoundViews(fields.get('views', ''))
        views.shown = {uid: {fields['question']} for uid in fields.pop('viewers', [])}
        fields['views'] = views
        if pack_id := fields.pop('wordpack', None):
            pack = DI.get(WordPackRepo).get_by_id(pack_id, LITERALLYME)
            if pack and pack.words: fields['wordpack'] = pack
        return cls(**fields)


register_game(LITERALLYME, LiterallyMeState, persist=True)
