
import mysql.connector
from flask import current_app


def get_db_connection():
    """Create a MySQL connection with optional SSL support."""

    connection_config = {
        "host": current_app.config["DB_HOST"],
        "port": current_app.config["DB_PORT"],
        "user": current_app.config["DB_USER"],
        "password": current_app.config["DB_PASSWORD"],
        "database": current_app.config["DB_NAME"],
    }

    # Enable SSL when connecting to a cloud database.
    ssl_ca = current_app.config.get("DB_SSL_CA")

    if ssl_ca:
        connection_config.update({
            "ssl_ca": ssl_ca,
            "ssl_verify_cert": True,
        })

    return mysql.connector.connect(**connection_config)
