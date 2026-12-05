#!/usr/bin/env python3

"""
Fetch Artwork CLI
~~~~~~~~~~~~~~~~~

CLI command to fetch artist artwork from external sources and populate the database.

Usage:
    python -m auralis.cli.fetch_artwork [--discogs-token TOKEN] [--lastfm-key KEY]

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import argparse
import logging
import os
import sys
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from auralis.library.database import LibraryDatabase
from auralis.services.artwork_service import ArtworkService

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
# #5393: traceback text bypasses the sanitizing LogRecordFactory — re-wrap
# basicConfig's handlers so exception output gets the same escaping.
from auralis.utils.log_formatter import install_sanitizing_formatter

install_sanitizing_formatter(
    fmt='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def fetch_artwork_for_all_artists(
    artist_repository: Any,
    artwork_service: ArtworkService,
    force_refresh: bool = False
) -> dict[str, Any]:
    """
    Fetch artwork for all artists in the library.

    Args:
        artist_repository: Artist repository instance
        artwork_service: Artwork service instance
        force_refresh: If True, refetch even if artwork already exists

    Returns:
        Dict with statistics: {
            'total': int,
            'found': int,
            'not_found': int,
            'skipped': int,
            'errors': int
        }
    """
    stats = {
        'total': 0,
        'found': 0,
        'not_found': 0,
        'skipped': 0,
        'errors': 0
    }

    # Get all artists from repository
    artists = artist_repository.get_all_artists()
    stats['total'] = len(artists)

    logger.info(f"Found {len(artists)} artists in library")

    for i, artist in enumerate(artists, 1):
        logger.info(f"[{i}/{len(artists)}] Processing: {artist.name}")

        # Skip if artwork already exists and not forcing refresh
        if artist.artwork_url and not force_refresh:
            logger.info(f"  → Skipping (artwork already exists)")
            stats['skipped'] += 1
            continue

        try:
            # Fetch artwork
            result = artwork_service.fetch_artist_artwork(artist.name)

            if result:
                # Update artist with artwork info via repository
                success = artist_repository.update_artwork(
                    artist_id=artist.id,
                    artwork_url=result['artwork_url'],
                    artwork_source=result['source'],
                    artwork_fetched_at=datetime.now(timezone.utc)
                )

                if success:
                    logger.info(f"  ✓ Found artwork from {result['source']}")
                    stats['found'] += 1
                else:
                    logger.error(f"  ✗ Failed to update artist artwork")
                    stats['errors'] += 1
            else:
                logger.info(f"  ✗ No artwork found")
                stats['not_found'] += 1

        except Exception as e:
            logger.error(f"  ✗ Error fetching artwork: {e}")
            stats['errors'] += 1

    return stats


def resolve_credentials(args: argparse.Namespace, environ: Mapping[str, str]) -> tuple[str | None, str | None]:
    """The Discogs token and Last.fm key, from the environment or (discouraged) the command line.

    An argument is readable by any local user in `ps` / `/proc/<pid>/cmdline` and stays in shell
    history, so AURALIS_DISCOGS_TOKEN / AURALIS_LASTFM_KEY are preferred and win over argv (#6182).
    """
    token = environ.get('AURALIS_DISCOGS_TOKEN') or args.discogs_token or None
    key = environ.get('AURALIS_LASTFM_KEY') or args.lastfm_key or None
    if args.discogs_token or args.lastfm_key:
        logger.warning(
            "Credentials passed as arguments are visible to other local users and in shell "
            "history; set AURALIS_DISCOGS_TOKEN / AURALIS_LASTFM_KEY instead."
        )
    return token, key


def main() -> int:
    """Main entry point for fetch_artwork CLI"""
    parser = argparse.ArgumentParser(
        description='Fetch artist artwork from external sources'
    )
    parser.add_argument(
        '--discogs-token',
        type=str,
        help='Discogs user token (prefer the AURALIS_DISCOGS_TOKEN environment variable: '
             'an argument is visible in `ps` and shell history)'
    )
    parser.add_argument(
        '--lastfm-key',
        type=str,
        help='Last.fm API key (prefer AURALIS_LASTFM_KEY; see --discogs-token)'
    )
    parser.add_argument(
        '--force-refresh',
        action='store_true',
        help='Force refresh even if artwork already exists'
    )
    parser.add_argument(
        '--library-path',
        type=str,
        help='Path to library database (default: ~/.auralis/library.db)'
    )

    args = parser.parse_args()
    args.discogs_token, args.lastfm_key = resolve_credentials(args, os.environ)

    # Initialize services
    try:
        # Get library path
        if args.library_path:
            library_path = Path(args.library_path)
        else:
            from auralis.library.constants import DEFAULT_DB_PATH
            library_path = DEFAULT_DB_PATH

        # Open the library database (handles migration + engine bootstrap).
        # LibraryDatabase owns the bootstrap and exposes the factory directly.
        # Absolute path embeds OS username + install layout (#4351/#4366);
        # keep it at DEBUG only (#4929).
        logger.info("Loading library")
        logger.debug(f"Library path: {library_path}")
        library_db = LibraryDatabase(database_path=str(library_path))
        artist_repository = library_db.repositories.artists

        # Initialize artwork service
        artwork_service = ArtworkService(
            discogs_token=args.discogs_token,
            lastfm_api_key=args.lastfm_key
        )

        # Log which sources are available
        sources = ['MusicBrainz (free)']
        if args.discogs_token:
            sources.append('Discogs')
        if args.lastfm_key:
            sources.append('Last.fm')

        logger.info(f"Available artwork sources: {', '.join(sources)}")

        # Fetch artwork
        logger.info("Starting artwork fetch...")
        stats = fetch_artwork_for_all_artists(
            artist_repository,
            artwork_service,
            force_refresh=args.force_refresh
        )

        # Print statistics
        print("\n" + "="*60)
        print("Artwork Fetch Complete")
        print("="*60)
        print(f"Total artists:    {stats['total']}")
        print(f"Artwork found:    {stats['found']}")
        print(f"Not found:        {stats['not_found']}")
        print(f"Skipped:          {stats['skipped']}")
        print(f"Errors:           {stats['errors']}")
        print("="*60)

        return 0

    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        return 1


if __name__ == '__main__':
    sys.exit(main())
