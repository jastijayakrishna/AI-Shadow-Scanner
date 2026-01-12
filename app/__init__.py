"""
Orca - Flask Application Factory
"""

import os
import secrets
import logging
from flask import Flask

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def create_app():
    """Application factory pattern."""
    app = Flask(__name__, 
                template_folder='../templates',
                static_folder='../static')

    # Security config
    secret_key = os.environ.get('SECRET_KEY')
    if not secret_key:
        secret_key = secrets.token_hex(32)
        logger.warning("SECRET_KEY not set. Generated random key.")

    app.config['SECRET_KEY'] = secret_key
    app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024
    app.config['JSON_SORT_KEYS'] = False

    # Register routes
    from app.routes import register_routes
    register_routes(app)

    return app
