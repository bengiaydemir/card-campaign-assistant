"""Load the seed files into the database: ``python -m app.db.seed [directory]``.

Runs as the app role (data access only), never the migrator or the superuser: loading
data needs no schema rights. Validation happens first, so a broken file writes nothing;
the writes then share one transaction, so a database error writes nothing either.
"""

import asyncio
import logging
import sys
from pathlib import Path

from pydantic import ValidationError

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.seed.loader import apply_seed
from app.db.seed.schemas import DEFAULT_SEED_DIR, read_seed_dir
from app.db.session import create_engine, create_sessionmaker

logger = logging.getLogger("app.db.seed")


async def main(directory: Path) -> int:
    settings = get_settings()
    configure_logging(settings.log_level)

    try:
        data = read_seed_dir(directory)
    except (ValidationError, ValueError, OSError) as error:
        logger.error("Seed files in %s are invalid, nothing was written:\n%s", directory, error)
        return 1

    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as session, session.begin():
            report = await apply_seed(session, data)
    finally:
        await engine.dispose()

    logger.info(
        "Seed loaded: %d banks, %d cards, %d categories, %d merchants, %d campaigns "
        "(%d card links, %d higher tiers)",
        report.banks,
        report.cards,
        report.categories,
        report.merchants,
        report.campaigns,
        report.campaign_cards,
        report.campaign_tiers,
    )
    for bank, title in report.not_in_files:
        logger.warning("In the database but not in the seed files (kept): %s - %s", bank, title)
    return 0


if __name__ == "__main__":
    seed_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SEED_DIR
    sys.exit(asyncio.run(main(seed_dir)))
