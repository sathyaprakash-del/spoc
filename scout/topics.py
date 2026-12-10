"""India theme topics the scout follows, and the Wikipedia articles that measure each one.

Theme-level only (regional cinema, big festivals, cricket, awards): the archive's cast names are
invented, so a real trend can never match them. An article that does not exist is reported, not
guessed. The agent step that proposes new topics and articles comes later; this list seeds it.
"""

from __future__ import annotations

from dataclasses import dataclass

TERRITORY = "IN"


@dataclass(frozen=True)
class TrendTopic:
    topic: str
    genre: str  # one of the 12 official genres; the topic's usual home in the archive
    articles: tuple[tuple[str, str], ...]  # (wikipedia project, article title)


TOPICS: tuple[TrendTopic, ...] = (
    TrendTopic("Bollywood", "drama", (("en.wikipedia", "Bollywood"), ("hi.wikipedia", "बॉलीवुड"))),
    TrendTopic("Tamil cinema", "drama", (("en.wikipedia", "Tamil cinema"),)),
    TrendTopic("Telugu cinema", "action", (("en.wikipedia", "Telugu cinema"),)),
    TrendTopic("Malayalam cinema", "drama", (("en.wikipedia", "Malayalam cinema"),)),
    TrendTopic("Kannada cinema", "drama", (("en.wikipedia", "Kannada cinema"),)),
    TrendTopic("Bengali cinema", "drama", (("en.wikipedia", "Cinema of West Bengal"),)),
    TrendTopic("Marathi cinema", "drama", (("en.wikipedia", "Marathi cinema"),)),
    TrendTopic("Punjabi cinema", "comedy", (("en.wikipedia", "Punjabi cinema"),)),
    TrendTopic("Indian Premier League", "action", (("en.wikipedia", "Indian Premier League"), ("hi.wikipedia", "इंडियन प्रीमियर लीग"))),
    TrendTopic("Diwali", "family", (("en.wikipedia", "Diwali"), ("hi.wikipedia", "दीपावली"))),
    TrendTopic("Holi", "family", (("en.wikipedia", "Holi"), ("hi.wikipedia", "होली"))),
    TrendTopic("Filmfare Awards", "drama", (("en.wikipedia", "Filmfare Awards"),)),
    TrendTopic("National Film Awards", "documentary", (("en.wikipedia", "National Film Awards"),)),
    TrendTopic("Indian classical music", "music", (("en.wikipedia", "Music of India"),)),
)  # fmt: skip
