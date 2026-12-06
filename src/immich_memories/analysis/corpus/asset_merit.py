"""How much an asset is worth showing, on one scale for photographs and video.

#677 moved video to a content-first score: what a clip shows, adjusted by how
well it was shot. Photographs kept the additive weighted sum it replaced, which
is why a face there is worth 0.15 + 0.10 — exactly what a favourite is worth —
and three strangers rank a photograph as high as the owner starring it does.

This module holds what both must agree on. Signal availability differs: a
photograph has no motion track and a video has no EXIF maker. The priors do not.
"""

from __future__ import annotations

from typing import Any

REJECTED = -1


def effective_rating(asset: Any) -> int | None:
    """The owner's rating as selection reads it: 1 to 5, -1 when rejected, None when unrated.

    An unrated favourite counts as five stars: starring is the owner's mark that predates
    rating, and nobody rates a starred picture again.
    """
    rating = getattr(asset, "rating", None)
    if rating is None and getattr(asset, "is_favorite", False):
        return 5
    return rating


def is_rejected(asset: Any) -> bool:
    """The owner rejected this picture in Immich: it only fills a gap nothing else can."""
    return effective_rating(asset) == REJECTED


def ranking_key(asset: Any, merit: float) -> tuple[int, float]:
    """Order assets for selection: the owner's mark first, then merit.

    The mark is the rating, 5 > 4 > 3 > 2 > 1 > unrated > rejected, with an unrated
    favourite at five stars. It is a sort key rather than a term in the score, so no
    accumulation of technical signal can buy what the owner marking an asset means.
    Video already orders this way (clip_scaler, clip_backfill); adding a favourite to the
    number instead — as photo scoring did — is what let three detected faces tie with a star.
    """
    rating = effective_rating(asset)
    return (0 if rating is None else rating, merit)
