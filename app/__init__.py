from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_login import LoginManager
from flask_mail import Mail
from config import Config

db = SQLAlchemy()
migrate = Migrate()
login = LoginManager()
mail = Mail()
login.login_view = 'auth.login'

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    migrate.init_app(app, db)
    login.init_app(app)
    mail.init_app(app)

    # Import models to ensure they are registered with SQLAlchemy
    from app import models

    # Register Blueprints
    from app.routes import auth
    app.register_blueprint(auth.bp)
    
    # from app.routes import admin, customer, api
    from app.routes import admin, customer, voice
    app.register_blueprint(admin.bp)
    app.register_blueprint(customer.bp)
    app.register_blueprint(voice.bp)
    # app.register_blueprint(api.bp)

    return app
