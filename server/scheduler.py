import logging
logger = logging.getLogger(__name__)
logger.info(f'Started in {__name__}')

from time import sleep
from apscheduler.schedulers.background import BackgroundScheduler
import configparser
import os



config = configparser.ConfigParser()

config.read('config.ini')

c_hour = config['settings']['hourSchedule']
c_minute = config['settings']['minuteSchedule']

def scrapeScheduler(app, func):
    """Run func on the config.ini cron schedule, inside an app context so it can use get_db()."""
    def job():
        with app.app_context():
            try:
                func(trigger='scheduled')
            except Exception:
                logger.exception('Scheduled scrape failed')

    scheduler = BackgroundScheduler()
    scheduled = scheduler.add_job(job, 'cron', hour=c_hour, minute=c_minute)
    scheduler.start()
    logger.info(
        f'Scrape scheduled (cron hour={c_hour!r} minute={c_minute!r}); next run {scheduled.next_run_time:%Y-%m-%d %H:%M}'
    )
    return scheduler