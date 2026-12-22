import logging

from server import create_app
from server.scheduler import scrapeScheduler
from server.scrape import suru_scrape_task
from server.logger import configure_logging

app = create_app()

if __name__ == '__main__':
    configure_logging()
    logger = logging.getLogger(__name__)
    logger.info('-=Logger Configured=-')

    scrapeScheduler(app, suru_scrape_task)
    logger.info('Scheduled scrape task')
    # use_reloader=False so the debug reloader doesn't start a second scheduler
    app.run(debug=True, use_reloader=False)
