
from flask import Blueprint, request, jsonify, render_template, current_app
from flask_login import login_required
from google import genai
from app.db import get_db_connection
import json

chatbot = Blueprint("chatbot", __name__)


# Display chatbot page
@chatbot.route("/chatbot")
@login_required
def chatbot_page():
    return render_template("chatbot.html")


# Search matching coffee shops from MySQL
def find_matching_shops(user_message):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True, buffered=True)

        query = """
            SELECT
                cs.shop_id,
                cs.shop_name,
                cs.description,
                cs.address,
                cs.city,
                cs.price_range,
                cs.noise_level,
                cs.average_rating,
                sf.wifi,
                sf.charging_outlets,
                sf.indoor_seating,
                sf.outdoor_seating,
                sf.work_friendly
            FROM coffee_shops AS cs
            LEFT JOIN shop_facilities AS sf
                ON cs.shop_id = sf.shop_id
            WHERE 1 = 1
        """

        params = []
        message = user_message.lower()

        if "pune" in message:
            query += " AND cs.city LIKE %s"
            params.append("%Pune%")

        if "quiet" in message:
            query += " AND cs.noise_level = %s"
            params.append("Quiet")

        if "wifi" in message or "wi-fi" in message:
            query += " AND COALESCE(sf.wifi, 0) = 1"

        if "charging" in message or "outlet" in message:
            query += " AND COALESCE(sf.charging_outlets, 0) = 1"

        if "indoor" in message:
            query += " AND COALESCE(sf.indoor_seating, 0) = 1"

        if "outdoor" in message:
            query += " AND COALESCE(sf.outdoor_seating, 0) = 1"

        if "work" in message or "study" in message:
            query += " AND COALESCE(sf.work_friendly, 0) = 1"

        query += " ORDER BY cs.average_rating DESC LIMIT 10"

        cursor.execute(query, tuple(params))
        shops = cursor.fetchall()

        return shops

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# Handle chatbot messages
@chatbot.route("/chat", methods=["POST"])
@login_required
def chat():
    try:
        data = request.get_json(silent=True) or {}
        user_message = (data.get("message") or "").strip()

        if not user_message:
            return jsonify({
                "success": False,
                "reply": "Please enter a message."
            }), 400

        if len(user_message) > 1000:
            return jsonify({
                "success": False,
                "reply": "Please keep your message under 1000 characters."
            }), 400

        api_key = current_app.config.get("GEMINI_API_KEY")

        if not api_key:
            return jsonify({
                "success": False,
                "reply": "Gemini API key is not configured."
            }), 500

        # Retrieve matching shops from MySQL
        shops = find_matching_shops(user_message)

        shop_context = (
            json.dumps(shops, default=str, indent=2)
            if shops
            else "No matching coffee shops were found in the database."
        )

        prompt = f"""
        You are CoffeeScout AI, a friendly coffee shop assistant.

        Answer using the actual MySQL database records below.

        Rules:
        1. Recommend only shops present in the records.
        2. Never invent shop names, addresses, facilities or ratings.
        3. If no matching shops are found, clearly say so.
        4. Explain why each matching shop meets the user's requirements.
        5. Use simple and friendly language.

        USER QUESTION:
        {user_message}

        COFFEE SHOPS FROM MYSQL:
        {shop_context}
        """

        client = genai.Client(api_key=api_key)

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt
        )

        reply = response.text or "Sorry, I couldn't generate a response."

        return jsonify({
            "success": True,
            "reply": reply
        })

    except Exception as error:
        print("CHATBOT ERROR:", repr(error))

        return jsonify({
            "success": False,
            "reply": "Sorry, the chatbot is temporarily unavailable. Please try again."
        }), 500
