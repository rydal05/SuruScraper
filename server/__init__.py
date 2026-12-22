import logging
logger = logging.getLogger(__name__)
logger.info(f'Started in {__name__}')

from pathlib import Path
from flask import Flask, jsonify, send_from_directory

ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIST = ROOT_DIR / 'frontend' / 'dist'


def create_app(test_config=None):
    # The React build (frontend/dist) is the UI; Flask serves it and the /api routes.
    app = Flask(__name__, instance_relative_config=True, static_folder=None)

    app.config.from_mapping(
        SECRET_KEY='dev',
        DATABASE=str(ROOT_DIR / 'data' / 'database.db'),
        FRONTEND_DIST=str(FRONTEND_DIST),
    )

    if test_config is None:
        app.config.from_pyfile('config.py', silent=True)
    else:
        app.config.from_mapping(test_config)

    if not app.testing:
        # Every entry point builds the app here, so this covers flask run and python -m server.app.
        from server.logger import configure_logging
        configure_logging()

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    from . import auth, db, wishlist

    db.init_app(app)
    from .scrape import debug_fetch_command
    app.cli.add_command(debug_fetch_command)
    app.register_blueprint(auth.bp)
    app.register_blueprint(wishlist.bp)

    @app.route('/api/<path:_>')
    def api_not_found(_):
        return jsonify(error='Not found.'), 404

    @app.route('/', defaults={'path': ''})
    @app.route('/<path:path>')
    def frontend(path):
        dist = Path(app.config['FRONTEND_DIST'])
        if path and (dist / path).is_file():
            return send_from_directory(dist, path)
        if (dist / 'index.html').is_file():
            # Client-side routes (/login, /settings, ...) all load the SPA shell.
            return send_from_directory(dist, 'index.html')
        return (
            'Frontend not built. Run `npm run build` in frontend/, '
            'or use the Vite dev server (`npm run dev`).',
            503,
        )

    return app
