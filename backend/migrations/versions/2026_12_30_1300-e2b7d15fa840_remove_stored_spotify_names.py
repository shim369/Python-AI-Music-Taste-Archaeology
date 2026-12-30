"""Remove the song information from Spotify that was stored before the daily copies

Spotify's Developer Terms (IV.3.1) do not allow keeping it. Songs from Spotify keep their
Spotify ID and everything the user entered; songs the user typed in keep the user's words.
What this deletes cannot be brought back, also not by a downgrade.

Revision ID: e2b7d15fa840
Revises: c4d80f3b15ae
Create Date: 2026-12-30 13:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e2b7d15fa840"
down_revision: str | Sequence[str] | None = "c4d80f3b15ae"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Delete data; the schema stays as it is."""
    # Only ever filled in from Spotify, also for songs that the user typed in.
    op.execute("UPDATE tracks SET spotify_url = NULL, isrc = NULL, duration_ms = NULL")
    # Without a Spotify ID nothing would be left to tell the song by, so such a row is kept.
    op.execute(
        "DELETE FROM track_artists WHERE track_id IN "
        "(SELECT id FROM tracks WHERE metadata_source = 'spotify' AND spotify_id IS NOT NULL)"
    )
    op.execute(
        "UPDATE tracks SET title = '', normalized_key = 'spotify:' || spotify_id, album_id = NULL "
        "WHERE metadata_source = 'spotify' AND spotify_id IS NOT NULL"
    )

    # Songs that the user typed in could share the artist and album rows of imported songs.
    # What is still in use is a name the user typed; the rest of the row came from Spotify.
    op.execute(
        "UPDATE artists SET metadata_source = 'manual', spotify_id = NULL, spotify_fetched_at = NULL "
        "WHERE metadata_source = 'spotify' AND id IN (SELECT artist_id FROM track_artists)"
    )
    op.execute(
        "UPDATE albums SET metadata_source = 'manual', spotify_id = NULL, spotify_fetched_at = NULL, "
        "image_url = NULL, release_date = NULL "
        "WHERE metadata_source = 'spotify' "
        "AND id IN (SELECT album_id FROM tracks WHERE album_id IS NOT NULL)"
    )
    op.execute("DELETE FROM artists WHERE metadata_source = 'spotify'")
    op.execute("DELETE FROM albums WHERE metadata_source = 'spotify'")


def downgrade() -> None:
    """Nothing to undo in the schema, and the deleted names are gone."""
