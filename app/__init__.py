from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_jwt_extended import JWTManager
from celery import Celery
from .config import Config
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
import os

db = SQLAlchemy()
jwt = JWTManager()
celery = Celery(__name__, broker=os.getenv('CELERY_BROKER_URL', 'redis://localhost:6379/0'),
                           backend=os.getenv('CELERY_RESULT_BACKEND', 'redis://localhost:6379/0'))
celery.conf.task_ignore_result = True

def _rate_limit_key():
    from flask_jwt_extended import get_jwt_identity
    try:
        identity = get_jwt_identity()
        if identity:
            return f"user:{identity}"
    except Exception:
        pass
    return get_remote_address()

limiter = Limiter(
    key_func=_rate_limit_key,
    storage_uri=os.getenv('CELERY_BROKER_URL', 'redis://localhost:6379/0'),
    default_limits=[]
)

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    allowed_origins = os.getenv('CORS_ORIGINS', 'http://localhost:5173').split(',')
    CORS(app, origins=allowed_origins)

    db.init_app(app)
    jwt.init_app(app)
    limiter.init_app(app)

    from app.routes.auth import auth_bp
    app.register_blueprint(auth_bp, url_prefix='/auth')

    from app.routes.documents import documents_bp
    app.register_blueprint(documents_bp, url_prefix='/documents')

    with app.app_context():
        from . import models
        db.create_all()

    @app.route('/ping')
    def ping():
        return {"message": "pong"}

    return app