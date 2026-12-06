import os
from flask import Flask, render_template
from flask_login import LoginManager
from mysql.connector import Error

from config import Config
from app.models import User
from app.db import get_db_connection

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE_DIR = os.path.join(BASE_DIR, "templates")

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Please log in to access this page."


@login_manager.user_loader
def load_user(user_id):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            "SELECT user_id, name, email, role FROM users WHERE user_id = %s",
            (user_id,)
        )

        data = cursor.fetchone()

        if data:
            return User(
                data["user_id"],
                data["name"],
                data["email"],
                data["role"]
            )

    except Error as error:
        print("User loading error:", error)

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

    return None


def create_app():
    app = Flask(
        __name__,
        template_folder=TEMPLATE_DIR
    )

    app.config.from_object(Config)

    login_manager.init_app(app)

    from app.auth import auth
    app.register_blueprint(auth)

    from app.admin import admin
    app.register_blueprint(admin)

    from app.chatbot import chatbot
    app.register_blueprint(chatbot)

    @app.get("/")
    def home():
        return render_template("index.html")

    @app.get("/health")
    def health():
        return {
            "status": "ok",
            "application": "CoffeeScout"
        }

    return app