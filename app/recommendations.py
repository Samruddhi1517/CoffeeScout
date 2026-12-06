
from app.db import get_db_connection


def get_personalized_recommendations(user_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True, buffered=True)

        # Get the user's saved preferences
        cursor.execute("""
            SELECT *
            FROM user_preferences
            WHERE user_id = %s
        """, (user_id,))

        preferences = cursor.fetchone()

        if not preferences:
            return []

        # Get all coffee shops and their facilities
        cursor.execute("""
            SELECT
                cs.shop_id,
                cs.shop_name,
                cs.description,
                cs.address,
                cs.city,
                cs.price_range,
                cs.noise_level,
                cs.average_rating,
                cs.image,
                COALESCE(sf.wifi, 0) AS wifi,
                COALESCE(sf.charging_outlets, 0) AS charging_outlets,
                COALESCE(sf.indoor_seating, 0) AS indoor_seating,
                COALESCE(sf.outdoor_seating, 0) AS outdoor_seating,
                COALESCE(sf.work_friendly, 0) AS work_friendly
            FROM coffee_shops AS cs
            LEFT JOIN shop_facilities AS sf
                ON cs.shop_id = sf.shop_id
        """)

        shops = cursor.fetchall()

        recommendations = []

        for shop in shops:

            score = 0
            reasons = []

            # Budget match
            if shop["price_range"] == preferences["preferred_budget"]:
                score += 20
                reasons.append("Matches your preferred budget")

            # Noise match
            if shop["noise_level"] == preferences["preferred_noise"]:
                score += 20
                reasons.append("Matches your preferred noise level")

            # Wi-Fi match
            if preferences["wifi_required"] and shop["wifi"]:
                score += 20
                reasons.append("Wi-Fi is available")

            # Charging match
            if preferences["charging_required"] and shop["charging_outlets"]:
                score += 20
                reasons.append("Charging outlets are available")

            # Seating match
            seating = preferences["preferred_seating"]

            if seating == "Indoor" and shop["indoor_seating"]:
                score += 20
                reasons.append("Indoor seating is available")

            elif seating == "Outdoor" and shop["outdoor_seating"]:
                score += 20
                reasons.append("Outdoor seating is available")

            elif seating == "Both" and shop["indoor_seating"] and shop["outdoor_seating"]:
                score += 20
                reasons.append("Both indoor and outdoor seating are available")

            # Rating bonus
            if shop["average_rating"] is not None:
                score += float(shop["average_rating"]) * 2

            shop["recommendation_score"] = round(score, 2)
            shop["match_reasons"] = reasons

            recommendations.append(shop)

        # Highest recommendation score first
        recommendations.sort(
            key=lambda shop: shop["recommendation_score"],
            reverse=True
        )

        return recommendations

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()