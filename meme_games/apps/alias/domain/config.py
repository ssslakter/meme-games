from meme_games.apps.word_packs import WordPack, WordPackRepo
from meme_games.core import *

@dataclass
class GameConfig:
    wordpack: Optional[WordPack] = field(default_factory=lambda: DI.get(WordPackRepo).find('default'))
    time_limit: int = 60  # Time limit for each round in seconds
    max_score: int = 40  # Maximum score a team can achieve
    max_teams: int = 4    # Maximum number of teams allowed in the game
    min_team_players: int = 1 # Minimum number of members in a team
    min_teams: int = 1    # Minimum number of teams required to start the game
    correct_guess_score: int = 1
    mistake_penalty: int = 0
    player_words: bool = False
    hide_skipped_words: bool = False
    player_words_last_word: bool = False
    disable_skip: bool = False
    word_collection_time: int = 60
    skip_seen: bool = False

    def __post_init__(self):
        for name in ('time_limit', 'max_score', 'max_teams', 'min_team_players', 'min_teams',
                     'correct_guess_score', 'word_collection_time'):
            setattr(self, name, max(1, int(getattr(self, name))))
