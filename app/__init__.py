# app/__init__.py
from flask import Flask
from flasgger import Swagger
from app.database import DB_PATH, init_db
from app.patterns import EventManager, MockExternalGateway, NotificationObserver, PaymentAdapter
from app.routes import bp


def create_app(db_path=DB_PATH):
    app = Flask(__name__)
    app.secret_key = "ruet-eventhub-demo-key"
    app.config["DB_PATH"] = db_path
    Swagger(app)
    init_db(db_path)

    app.event_manager = EventManager()
    app.notifier = NotificationObserver(channel="email")
    app.event_manager.attach(app.notifier)
    app.payment_adapter = PaymentAdapter(MockExternalGateway())

    app.register_blueprint(bp)
    return app