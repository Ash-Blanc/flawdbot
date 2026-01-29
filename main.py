import utils.http_session
import utils.transport
import utils.session
import asyncio
from bot import start_bot
from queue_worker import main_worker
from config import settings


async def main():
    # Run bot and worker concurrently
    await asyncio.gather(
        start_bot(),
        main_worker(),
    )


if __name__ == "__main__":
    asyncio.run(main())