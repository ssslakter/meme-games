__all__ = ['RULES', 'GAMES_WITH_RULES', 'game_rules']


CODENAMES_RULES = '''# Codenames

Two teams, red and blue, race to find their own agents among 25 word cards.
Each team has one spymaster who can see every card's colour, and one or more
operatives who see only the words. The spymaster gives clues; the operatives
guess. Winning means revealing all of your own team's cards before the other
team reveals theirs.

## Setup

While the lobby is waiting, pick a team and then a role. A team needs at least
two members and exactly one spymaster before the host can start. Once the game
starts the lobby is locked: teams and roles are fixed for the round.

The board is 25 words. The team that moves first has 9 cards, the other has 8,
7 are neutral, and 1 is the assassin (also called the bomb).

## Writing a word pack

Use one short, familiar word per line. Include at least 25 distinct words to
keep the board entirely on theme. Capitalization does not distinguish words,
and a shorter list normally brings in fallback words. If the host skips seen
words, you need 25 distinct words that nobody playing has seen in this pack.
Mix categories so a clue can link several cards without fitting the whole
board. For example, "port" could connect "ship" and "wine".

## Playing

On your team's turn the spymaster gives a clue plus a number. The clue must not
be one of the words visible on the board. The number says how many of your
cards the clue is meant to point at. Guessing is unlimited unless the host turns
that off: then the turn stops after that many correct guesses, plus one extra.

Operatives then reveal cards one at a time. What happens depends on the colour
underneath:

- your own colour: it counts, and you may keep guessing (until the limit, if the host set one)
- neutral or the other team's colour: your turn ends immediately
- the assassin: the game ends at once and the other team wins

Operatives may stop early and end the turn rather than risk a bad guess. When
all of a colour's cards are revealed, that team wins - including when the other
team accidentally reveals your last card for you.

## Playing well

As spymaster, a clue linking two cards is worth more than a safe clue for one,
but a clue that also fits a neutral, an enemy card, or the assassin can lose the
round in a single guess. Say the number honestly - it is the only quantity your
operatives have.

As an operative, guess in the order you are most confident about; the strongest
match first, so a wrong turn costs the least. If the host has capped guesses,
the bonus one is real but optional. If none of the remaining candidates feels
like your colour, ending the turn is a legitimate move, not a forfeit.

Fair play: the spymaster gives a clue and a number and nothing else. No hints
about position, no letters, no gestures, no commenting on guesses in progress,
and no reacting to a guess before the card is turned over. Operatives reason
only from what is publicly visible.'''


ALIAS_RULES = '''# Alias

Teams take turns. On a team's turn one of its members is the active player: they
see a word and describe it out loud, and the rest of their team shouts guesses,
against a timer. Each word guessed correctly scores a point. The first team to
reach the score limit wins.

## Setup

Create or join a team while the lobby is waiting. Up to 4 teams; a game needs at
least one team and every team needs its minimum members. The host picks the word
pack. Default settings: 60 seconds per round, first to 40 points, +1 per correct
guess, no penalty for a mistake.

## Writing a word pack

Put one guessable word or short phrase on each line. Pick things players
can describe quickly without saying any part of the answer, such as "ladder"
or "traffic light". Mix easy and harder entries. The game shuffles the list
and normally reuses it when it runs out. Include enough for several timed
turns, especially if the host skips words anyone has seen in this pack.
In player-submitted mode, players supply the words instead.

## The round

Every member of the active team votes to start; the round begins when all of
them have voted. The timer starts and the active player is shown the first word.

The active player describes the word without saying it, and marks each word
either guessed (scores) or skipped, which immediately deals the next word. Words
keep coming until the timer runs out.

## Review

When time is up the round moves to review, where the other team goes through the
log of what happened and can adjust the points on any entry - taking a point
back if the word was effectively said out loud, or granting one that was
disputed. When review is confirmed, the points are added to the team's score,
the turn passes to the next team, and the next active player in that team's
rotation takes over.

A team wins when it is at or above the score limit and every team has played the
same number of rounds, so nobody wins on an extra turn.

## Playing well

As the describer, lead with the category or the strongest association, then
narrow: broad first, specific after. Short concrete clues beat long careful
sentences - the timer is the real opponent. Skip fast when a word is not landing
rather than burning fifteen seconds on it.

As a guesser, say every candidate out loud, including bad ones; only the correct
word costs nothing and a near miss tells the describer where you are.

Fair play: never say the word, any part of it, a translation of it, or a word
sharing its root. No spelling it, no rhymes, no "sounds like", no gestures at
objects in the room. The review step exists because these lines are judged by
the other team, so describing that skirts the rule usually just loses the point
later.'''


WHOAMI_RULES = '''# Who Am I

Everyone wears a hidden card that names someone or something - a character, a
person, a thing. You cannot see your own card, but everyone else can. Each
player writes the card for another player. You win by working out what is
written on yours.

## Setup

Who Am I uses player-written cards and does not draw from word packs.
The lobby may set a topic (for example "cartoon characters", "scientists",
"things in a kitchen"). Each player writes the card for the next player in
order. The game starts when there are at least two players and every player has
a card written for them.

If the topic changes after you have written a card, your card is flagged as
written under an older topic - rewrite it to fit the new one. Cards can be
written or revised at any point, including in the middle of somebody else's
turn.

**A shared agreement, not a rule the code enforces: no two players ever have the
same card.** Before writing a card for someone, look at every card already on
the table and pick something nobody else has. Nothing in the game stops you from
duplicating a card, and nothing ever should - it is a convention players and
agents keep by hand, and every player is entitled to rely on it. Because it
holds, a card you can see is a card you do not have, which is real information
you can reason with.

## Turns

Players take turns in order. On your turn you ask a yes/no question about your
own card. The player before you in the order answers it, with yes, no, or not
sure.

- a yes lets you keep going: up to three questions per turn
- a no ends your questioning; end your turn
- three questions asked also ends the turn

When you are convinced you know your card, say it - if you are right you are
marked as having guessed and the turn order skips you from then on. The game
carries on for the players still looking.

Notes are a private scratchpad for tracking what you have learned. Depending on
the lobby setting they may be visible to others or private to you.

## Playing well

Ask questions that split the remaining possibilities roughly in half rather than
guessing at specific names early: alive or fictional, human or not, from a film
or from history. A yes buys you another question this turn, so chain from broad
to narrow while your streak lasts - and a question you expect a yes to is worth
more than a clever one that will probably end your turn.

Watch other players' questions and answers: they narrow their cards, and since
no card is duplicated, everything you learn about someone else's card is also
something yours is not.

Fair play: answer honestly to the best of your knowledge, use not sure when you
genuinely are, and never hint at someone's card outside of answering their
question. When writing a card, aim for something the player can actually reach
in a handful of questions - obscure enough to be interesting, known enough to be
guessable, and inside the topic.'''


HIVEMIND_RULES = '''# Hive Mind

Everyone answers the same question at the same time, in secret - with a list of
up to six words. Then the lists are revealed and compared: every one of your
words that somebody else also wrote scores you a point, and a word nobody else
shared scores nothing. So the winning move is not to be clever, it is to be
*ordinary*. The game runs for a fixed number of rounds and the highest score
wins.

## Setup

The host picks the decks, which round types are on, the number of rounds (5 by
default) and the seconds per round (120 by default; 0 means no clock). A deck is
a wordpack, one line per entry, so you can write your own under Word Packs.
The app ships "Prompts" (one question a round) and "Topics" (six lines a round).
The host can change the decks, the round types, the number of rounds and the
clock between rounds, once the answers are on the table. While everyone is
still writing, those stay as they were when the round opened.

Three round types, and a match cycles through the ones the host left on. With
all three on, that is same, different, topics, same, different, topics. Same
pays for a shared word. Different pays for a word nobody else wrote. Topics
deals six lines from its own deck and pays when somebody else wrote the same
word on that same line. The topic deck is shuffled once when the match starts, and again if the host
picks another deck between rounds. Each topics round takes the next six lines,
reshuffling when fewer than six lines remain. The prompt deck is shuffled
at the start, again when the host picks another one between rounds, and again
once every question has been dealt.

At least two players join the game, then the host starts it. The lobby locks
while a match is running.

## Writing word packs

Make two separate packs. For same and different rounds, write one open-ended
prompt per line, such as "Name something you pack for a picnic". Include at
least one prompt, ideally one per planned prompt round. Each should have
enough familiar answers for a player to give six.

For topics rounds, write one short category per line, such as "Pizza topping"
or "Ocean animal". Include at least six topics to start and aim for six per
topics round to avoid repeats. Players give one answer per topic. In both
packs, leave out answers, numbering and headings. Every line can be dealt.
If the host skips seen entries, each deal needs enough fresh lines for
everyone playing. Include extras for returning players.

## A round

A question goes up - something like "Name a pizza topping". On a topics round
there are six of them, numbered, and each cell answers the line with that
number. You fill up to six cells with words. Each cell saves as you type and
nobody else sees your list while the round is open: the board shows only how
many players are done. Fill in what you have and press **Done**.

The round closes as soon as every player is done, or when the clock runs out,
whichever comes first - so one player cannot hold the table up. The host can
also close it early with "Reveal now".

## The reveal

Every player's list goes on the board as six cells, empty ones included. On a
same round a cell is marked when somebody else wrote that word. On a different
round it is marked when nobody else did. On a topics round a cell is marked
only when somebody else wrote that word on the same line. Capitals, spacing and
trailing punctuation do not matter. A marked cell is one point. An empty cell
is never a point, and clearing a cell does not remove it.

A cell can be rewritten right there, by its author or by the host: fix a typo,
or reword a paraphrase so the table agrees it counts. The scores follow the
words. The host then deals the next round.

## Playing well

Answer with the first ordinary thing that comes to mind, not the funniest or the
most precise: "pizza topping" wants pepperoni, not truffle oil. Six easy words
usually beat two clever ones - every word that agrees is a point, and a word
nobody shares is worth nothing.

Read the room between rounds: the reveal tells you what this table finds obvious,
and it is often not what people in general would say. Scores reset when a new
game starts.'''


WRONGCHAT_RULES = '''# Wrong Chat

One person gets a different question. Even that person has to figure out who
it is. Play with 3–12 players. The host chooses the number of rounds, up to
the number of available pairs. The default is 5.

## Choose a question deck

The host can change decks before a match. To make your own, open **Word Packs**
and write one pair per line, like `What would you say at a wedding? | What would you say at a funeral?`
Use a single | between two different questions that invite similar replies.
Either question can go to the outsider. Reversing the questions still counts
as a duplicate pair. Include at least one unique pair per round. If the host
skips seen questions, both questions must be new to everyone playing, so avoid
reusing a question across pairs.

## Send a reply

Read your question privately and write one short answer. Keep the question
to yourself. Once you send your reply, it is locked. Spectators can follow
the discussion, but they never get a question or a vote.

## Find the outsider

Everyone's replies appear together with their names. Read them, talk it over
out loud or in the lobby chat, and defend your own answer. Avoid quoting the
question. If you think you got the odd question, try to blend in.

Choose another player and lock in your vote. Everyone votes, even the outsider.
Ballots stay private. The last vote reveals both questions, the outsider and
the number of votes each player received.

## Score

- Earn **1 point** for guessing the outsider.
- The outsider is caught only if they get more votes than anyone else.
  Otherwise they escape and earn **2 points**. A tie lets them escape.

The host deals the next round. The highest total wins, and players who tie
share the win. If someone loses their connection they can reopen the same
link on the same browser. The host can also end a match and clear the scores.
When the host resets the match, disconnected players return to the spectator
list and can join again.'''


LITERALLYME_RULES = '''# Literally Me

One player is in the spotlight each round. Everyone answers the same question
as that person. Can you tell which answer they actually wrote?

## Setup

At least three players join. The host chooses a question deck and how many
times each player gets the spotlight. Everyone gets a turn before anyone goes
twice. The default is one turn each.

The host can change decks between rounds. Make your own in **Word Packs**
with one question per line. Put `{name}` where the featured player's name
should go. This lobby remembers which questions it has seen in each deck,
even across new games. Normally questions come around again once the deck
runs out. Turn on **Skip words seen by any player** in Round settings to
exclude questions that any seated player has seen in this pack across lobbies.
If none are left, change decks or turn off that setting. You can review or
clear your own history in Word Packs.

## Write an answer

For example, “What would Greg text if he were an hour late to his own wedding?”
Greg might put “5 min”. Everyone else tries to sound like Greg too. Think
about his choice of words, punctuation and favourite excuses.

Write privately and press **Submit answer**. If someone already wrote the
same thing, try a different reply so the choices are distinct.

## Find the real answer

Once everyone has answered, the replies appear in random order without
names. Greg knows his own answer, so he watches this part. Everyone else
chooses the reply they think Greg wrote. You get one guess and you can't
pick your own reply.

## Score

The last guess reveals the authors and who picked each reply.

- Earn **1 point** for guessing the real answer.
- Earn **1 point** for each person who picked your impersonation.

You can score both ways in one round. The host deals the next question.
The highest score wins, and players who tie for first share the win.

If a player disconnects, they can rejoin the same round. The host can also
choose **New game** to clear the scores and move offline players to the
spectators.'''


RULES: dict[str, str] = {
    'codenames': CODENAMES_RULES,
    'alias': ALIAS_RULES,
    'whoami': WHOAMI_RULES,
    'hivemind': HIVEMIND_RULES,
    'wrongchat': WRONGCHAT_RULES,
    'literallyme': LITERALLYME_RULES,
}

GAMES_WITH_RULES: list[str] = list(RULES)


def game_rules(game: str) -> str | None: return RULES.get(game)
