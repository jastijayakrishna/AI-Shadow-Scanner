#!/usr/bin/env python3
"""
Orca - Entry Point
"""

import os
import logging
from app import create_app

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

if __name__ == '__main__':
    app = create_app()
    
    debug = os.environ.get('FLASK_DEBUG', 'False').lower() == 'true'
    host = os.environ.get('FLASK_HOST', '127.0.0.1')
    port = int(os.environ.get('FLASK_PORT', '5000'))
    
    logger.info(f"🐋 Orca running at: http://{host}:{port}")
    app.run(debug=debug, host=host, port=port)
