import logging

from server import create_app
from server.scheduler import scrapeScheduler
from server.scrape import suru_scrape_task

app = create_app()  # also configures logging (server/logger.py)
logger = logging.getLogger(__name__)

if __name__ == '__main__':
    scrapeScheduler(app, suru_scrape_task)
    # use_reloader=False so the debug reloader doesn't start a second scheduler
    app.run(debug=True, use_reloader=False)
