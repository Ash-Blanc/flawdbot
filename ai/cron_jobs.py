from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from ai.dspy_modules import optimize_extractor_job
from ai.patterns import discover_patterns, detect_contradictions
import logging

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()

def start_scheduler():
    """Start the background job scheduler."""
    if scheduler.running:
        return

    # 1. Optimize DSPy extractor every night at 3 AM
    scheduler.add_job(
        optimize_extractor_job,
        CronTrigger(hour=3),
        id="optimize_extractor",
        replace_existing=True
    )
    
    # 2. Discover patterns every 6 hours
    scheduler.add_job(
        discover_patterns,
        CronTrigger(hour="*/6"),
        id="discover_patterns",
        replace_existing=True,
        kwargs={"min_occurrences": 3}
    )
    
    # 3. Detect contradictions every day at 4 AM
    scheduler.add_job(
        detect_contradictions,
        CronTrigger(hour=4),
        id="detect_contradictions",
        replace_existing=True,
        kwargs={"threshold": 0.85}
    )

    scheduler.start()
    logger.info("Background job scheduler started")
