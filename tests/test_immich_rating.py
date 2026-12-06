"""The owner's Immich star rating ranks pictures, the way a favourite always has.

Immich stores a rating of 1 to 5 stars, -1 for a rejected picture, or nothing. Three rules:

1. A 5-star picture is a favourite everywhere a favourite is special, and an unrated
   favourite counts as 5 stars.
2. Selection orders 5 > 4 > 3 > 2 > 1 > unrated, then by merit.
3. A rejected picture is never preferred. Like junk, it only fills a gap nothing else can.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from immich_memories.analysis.corpus.asset_merit import effective_rating, ranking_key
from immich_memories.analysis.film.material import UnitBuilder
from immich_memories.analysis.stories.rule_reader import RuleStructureReader
from immich_memories.api.models import Asset
from immich_memories.config.loader import Config
from immich_memories.photos.burst_dedup import PhotoCandidate, drop_burst_duplicates
from tests.picture_fake import PictureFake

ASSET_ID = "6c1a0ba4-6d43-4bd0-9ac6-5f1c2d43a6e1"


def _immich_asset(*, rating, favourite=False, exif=True) -> Asset:
    payload = {
        "id": ASSET_ID,
        "type": "IMAGE",
        "fileCreatedAt": "2026-06-14T11:00:00Z",
        "fileModifiedAt": "2026-06-14T11:00:00Z",
        "updatedAt": "2026-06-14T11:00:00Z",
        "isFavorite": favourite,
    }
    if exif:
        payload["exifInfo"] = {"rating": rating}
    return Asset.model_validate(payload)


# Rule 1: five stars is a favourite.


def test_a_five_star_picture_reads_as_a_favourite():
    asset = _immich_asset(rating=5)

    assert asset.is_favorite
    assert asset.rating == 5


@pytest.mark.parametrize("rating", [4, 1, None])
def test_any_other_rating_leaves_the_favourite_flag_as_immich_sent_it(rating):
    assert not _immich_asset(rating=rating).is_favorite
    assert _immich_asset(rating=rating, favourite=True).is_favorite


def test_a_rejected_favourite_is_not_kept_as_a_favourite():
    """Rejecting is the opposite mark, so it wins: Immich Rate clears the star as it rejects."""
    asset = _immich_asset(rating=-1, favourite=True)

    assert not asset.is_favorite
    assert effective_rating(asset) == -1


def test_a_picture_without_exif_is_unrated():
    assert _immich_asset(rating=None, exif=False).rating is None


@pytest.mark.parametrize(
    ("rating", "favourite", "expected"),
    [
        (None, True, 5),
        (3, True, 3),
        (4, False, 4),
        (None, False, None),
        (-1, False, -1),
    ],
)
def test_an_unrated_favourite_counts_as_five_stars(rating, favourite, expected):
    assert effective_rating(SimpleNamespace(rating=rating, is_favorite=favourite)) == expected


def test_a_five_star_picture_always_stands_like_a_favourite():
    """The rules reader always keeps a favourite (standing 2); five stars earns the same."""
    rated = _immich_asset(rating=5)

    assert _reader(rated, frame_kind="body_part_closeup", people="one").standing(ASSET_ID) == 2


# Rule 2: rating before merit.


def test_ranking_orders_by_rating_then_merit():
    def picture(name, rating, favourite=False):
        return SimpleNamespace(name=name, rating=rating, is_favorite=favourite)

    # Merit runs against the rating, so only the rating can produce this order.
    pool = [
        (picture("unrated", None), 0.9),
        (picture("one", 1), 0.8),
        (picture("two", 2), 0.7),
        (picture("three", 3), 0.6),
        (picture("four", 4), 0.5),
        (picture("five", 5), 0.4),
        (picture("starred", None, favourite=True), 0.3),
    ]

    ranked = sorted(pool, key=lambda row: ranking_key(row[0], row[1]), reverse=True)

    assert [p.name for p, _merit in ranked] == [
        "five",
        "starred",
        "four",
        "three",
        "two",
        "one",
        "unrated",
    ]


def test_within_one_rating_merit_decides():
    sharp = SimpleNamespace(rating=4, is_favorite=False)
    soft = SimpleNamespace(rating=4, is_favorite=False)

    assert ranking_key(sharp, 0.9) > ranking_key(soft, 0.2)


def test_a_picture_with_no_rating_attribute_ranks_as_before():
    """Callers that pass only a favourite flag keep the order they always had."""
    assert ranking_key(SimpleNamespace(is_favorite=True), 0.1) > ranking_key(
        SimpleNamespace(is_favorite=False), 0.9
    )


BASE = datetime(2026, 6, 14, 11, 0, 0)
SCENE = "ff00ff00ff00ff00"


def _burst(*frames):
    return drop_burst_duplicates(
        [
            PhotoCandidate(
                key=key,
                taken_at=BASE + timedelta(seconds=i),
                thumbnail_hash=SCENE,
                score=score,
                rating=rating,
            )
            for i, (key, score, rating) in enumerate(frames)
        ],
        window_seconds=300,
        hash_threshold=8,
    )


def test_a_burst_keeps_its_highest_rated_frame_over_a_sharper_one():
    assert _burst(("sharp", 0.9, 3), ("rated", 0.2, 4)) == ["rated"]


# Rule 3: a rejected picture is never preferred.


def test_a_burst_keeps_an_unrated_frame_over_a_sharper_rejected_one():
    assert _burst(("rejected", 0.9, -1), ("unrated", 0.1, None)) == ["unrated"]


def test_a_burst_of_rejected_frames_still_keeps_one():
    assert len(_burst(("a", 0.9, -1), ("b", 0.1, -1))) == 1


def test_a_rejected_picture_ranks_below_an_unrated_one():
    rejected = SimpleNamespace(rating=-1, is_favorite=False)
    unrated = SimpleNamespace(rating=None, is_favorite=False)

    assert ranking_key(rejected, 1.0) < ranking_key(unrated, 0.0)


def _reader(asset, *, ticked=(), **heads):
    source = SimpleNamespace(
        assets={ASSET_ID: asset},
        audience_annotations={
            ASSET_ID: SimpleNamespace(heads=tuple(heads.items()), description=None)
        },
        annotations={ASSET_ID: ""},
        intent=SimpleNamespace(product="month"),
        audience="family",
        owner_required_asset_ids=frozenset(ticked),
    )
    return RuleStructureReader(source)


def _person(rating):
    return SimpleNamespace(
        is_favorite=False, rating=rating, people=[SimpleNamespace(id="p1", name="Robin")]
    )


def test_a_rejected_picture_stands_like_junk():
    """Standing 0 is what a picture carrying nothing gets: refused unless a gap needs it."""
    heads = {"frame_kind": "people_moment", "people": "one"}

    assert _reader(_person(None), **heads).standing(ASSET_ID) == 2
    assert _reader(_person(-1), **heads).standing(ASSET_ID) == 0


def test_an_owner_requirement_outranks_a_rejection():
    assert _reader(_person(-1), ticked=(ASSET_ID,), people="one").standing(ASSET_ID) == 2


def test_the_film_material_hands_the_rating_to_burst_selection():
    """A burst inside one film keeps the 4-star frame, though another frame is sharper."""
    assets = [
        PictureFake(
            id=asset_id,
            is_favorite=False,
            rating=rating,
            people=[],
            faces=[],
            duration_seconds=None,
            type=SimpleNamespace(value="IMAGE"),
            file_created_at=datetime(2024, 2, 7, 10, 0, second, tzinfo=UTC),
        )
        for asset_id, rating, second in (("sharp", None, 0), ("rated", 4, 1))
    ]
    source = SimpleNamespace(
        assets={a.id: a for a in assets},
        motion_residuals={},
        clip_frames={},
        audience="family",
        companion_detectors={},
        speech_regions={},
        config=Config(),
        pixel_facts={"sharp": (900.0, 118.0), "rated": (100.0, 118.0)},
    )
    wall = SimpleNamespace(
        event_assets={"F01": ["sharp", "rated"]}, moment_of_asset={"sharp": "M01", "rated": "M01"}
    )
    ports = SimpleNamespace(
        resolve_motion=None,
        live_source_integrity=None,
        thumbnail_hash=lambda _asset_id: SCENE,
        rules=object(),
    )
    builder = UnitBuilder(source, ports, wall, renderings={}, never_auto=set(), document_sources={})

    assert [u["asset_id"] for u in builder.units_of("F01")] == ["rated"]
