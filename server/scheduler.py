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
            func()

    scheduler = BackgroundScheduler()
    scheduler.add_job(job, 'cron', hour=c_hour, minute=c_minute)
    scheduler.start()
    return scheduler