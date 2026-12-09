"""WSGI application factory and local development entrypoint."""

import os
import sys
from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS
from flask_jwt_extended import JWTManager

_SERVER_ROOT = os.path.dirname(os.path.abspath(__file__))
if _SERVER_ROOT not in sys.path:
    sys.path.insert(0, _SERVER_ROOT)

from api.v1.faculty_controller import faculty_bp  # noqa: E402
from api.v1.governance_controller import governance_bp  # noqa: E402
from api.v1.identity_controller import identity_bp  # noqa: E402
from api.v1.learner_controller import learner_bp  # noqa: E402
from api.v1.system_controller import system_bp  # noqa: E402
from core.bootstrap import initialize_database  # noqa: E402
from core.resilience import (  # noqa: E402
    register_error_handlers,
    register_jwt_handlers,
    register_request_hooks,
)
from core.settings import ServerSettings  # noqa: E402
from database.entities import db  # noqa: E402


def build_application(test_config=None, seed_demo=True):
    build_dir = ServerSettings.CLIENT_BUILD_FOLDER
    app = Flask(__name__, static_folder=build_dir, static_url_path="")
    app.config.from_object(ServerSettings)
    if test_config:
        app.config.update(test_config)

    CORS(app)
    db.init_app(app)
    jwt = JWTManager(app)

    register_request_hooks(app)
    register_error_handlers(app, db)
    register_jwt_handlers(jwt)

    app.register_blueprint(identity_bp)
    app.register_blueprint(governance_bp)
    app.register_blueprint(faculty_bp)
    app.register_blueprint(learner_bp)
    app.register_blueprint(system_bp)

    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>")
    def serve_client_spa(path):
        if path and os.path.exists(os.path.join(build_dir, path)):
            return send_from_directory(build_dir, path)
        idx = os.path.join(build_dir, "index.html")
        if os.path.exists(idx):
            return send_from_directory(build_dir, "index.html")
        return jsonify({
            "status": "running",
            "application": ServerSettings.APP_NAME,
            "version": ServerSettings.APP_VERSION,
        }), 200

    initialize_database(app, seed_demo_data=seed_demo)
    return app


application = build_application()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    application.run(host="127.0.0.1", port=port, debug=True, use_reloader=False)
