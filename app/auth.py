from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from app.recommendations import get_personalized_recommendations
from mysql.connector import Error, IntegrityError

from app.db import get_db_connection
from app.models import User

auth = Blueprint("auth", __name__)


@auth.route("/register", methods=["GET", "POST"])
def register():

    if current_user.is_authenticated:
        return redirect(url_for("auth.dashboard"))

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not name or not email or not password:
            flash("Please fill in all required fields.", "error")
            return redirect(url_for("auth.register"))

        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")
            return redirect(url_for("auth.register"))

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return redirect(url_for("auth.register"))

        password_hash = generate_password_hash(password)

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor()

            cursor.execute(
                """
                INSERT INTO users (name, email, password_hash)
                VALUES (%s, %s, %s)
                """,
                (name, email, password_hash)
            )

            connection.commit()

            flash("Registration successful! Please log in.", "success")
            return redirect(url_for("auth.login"))

        except IntegrityError as error:
            if connection:
                connection.rollback()
            print("Registration integrity error:", error)
            flash("This email address is already registered.", "error")

        except Error as error:
            if connection:
                connection.rollback()
            print("REGISTRATION DATABASE ERROR:", repr(error))
            flash("Database error. Check the Flask terminal.", "error")

        finally:
            if cursor:
                cursor.close()
            if connection and connection.is_connected():
                connection.close()

    return render_template("register.html")



@auth.route("/login", methods=["GET", "POST"])
def login():

    if current_user.is_authenticated:
        if current_user.role == "admin":
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("auth.dashboard"))

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            cursor.execute(
                """
                SELECT user_id, name, email, password_hash, role
                FROM users
                WHERE email = %s
                """,
                (email,)
            )

            user_data = cursor.fetchone()

            if user_data and check_password_hash(
                user_data["password_hash"], password
            ):
                user = User(
                    user_data["user_id"],
                    user_data["name"],
                    user_data["email"],
                    user_data["role"]
                )

                login_user(user)

                flash("Welcome back!", "success")

                if user.role == "admin":
                    return redirect(url_for("admin.dashboard"))

                return redirect(url_for("auth.dashboard"))

            flash("Invalid email or password.", "error")

        except Error as error:
            print("LOGIN DATABASE ERROR:", repr(error))
            flash("Unable to connect to the database.", "error")

        finally:
            if cursor:
                cursor.close()
            if connection and connection.is_connected():
                connection.close()

    return render_template("login.html")



@auth.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html")


@auth.route("/logout", methods=["POST"])
@login_required
def logout():

    logout_user()
    flash("You have been logged out.", "success")

    return redirect(url_for("auth.login"))

# --------------------------------------------------
# COFFEE SHOP SEARCH AND SMART FILTERS
# --------------------------------------------------


@auth.route("/shops")
@login_required
def user_shops():

    # Get search and filter values
    search = request.args.get("search", "").strip()
    city = request.args.get("city", "").strip()

    wifi = request.args.get("wifi", "")
    charging = request.args.get("charging", "")
    indoor = request.args.get("indoor", "")
    outdoor = request.args.get("outdoor", "")
    work_friendly = request.args.get("work_friendly", "")

    noise = request.args.get("noise", "").strip()
    budget = request.args.get("budget", "").strip()
    sort = request.args.get("sort", "rating")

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
                cs.latitude,
                cs.longitude,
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
            WHERE 1 = 1
        """

        params = []

        # Search by shop name
        if search:
            query += " AND cs.shop_name LIKE %s"
            params.append("%" + search + "%")

        # Filter by city
        if city:
            query += " AND cs.city LIKE %s"
            params.append("%" + city + "%")

        # Facility filters
        facility_filters = [
            ("wifi", wifi),
            ("charging_outlets", charging),
            ("indoor_seating", indoor),
            ("outdoor_seating", outdoor),
            ("work_friendly", work_friendly)
        ]

        for column, value in facility_filters:
            if value == "1":
                query += f" AND COALESCE(sf.{column}, 0) = 1"

        # Noise filter
        if noise in ["Quiet", "Moderate", "Loud"]:
            query += " AND cs.noise_level = %s"
            params.append(noise)

        # Budget filter
        if budget:
            query += " AND cs.price_range = %s"
            params.append(budget)

        # Sorting
        if sort == "name":
            query += " ORDER BY cs.shop_name ASC"
        elif sort == "rating_low":
            query += " ORDER BY cs.average_rating ASC"
        else:
            query += " ORDER BY cs.average_rating DESC"

        cursor.execute(query, tuple(params))
        shops = cursor.fetchall()

        # Fetch reviews written by other users for the displayed shops
        if shops:

            shop_ids = [shop["shop_id"] for shop in shops]
            placeholders = ", ".join(["%s"] * len(shop_ids))

            review_query = f"""
                SELECT
                    r.shop_id,
                    r.rating,
                    r.comment,
                    r.created_at,
                    u.name AS user_name
                FROM reviews AS r
                INNER JOIN users AS u
                    ON r.user_id = u.user_id
                WHERE r.shop_id IN ({placeholders})
                  AND r.user_id != %s
                ORDER BY r.created_at DESC
            """

            cursor.execute(
                review_query,
                tuple(shop_ids) + (int(current_user.id),)
            )

            all_reviews = cursor.fetchall()

            # Attach reviews to their respective coffee shops
            reviews_by_shop = {}

            for review in all_reviews:
                shop_id = review["shop_id"]

                if shop_id not in reviews_by_shop:
                    reviews_by_shop[shop_id] = []

                reviews_by_shop[shop_id].append(review)

            for shop in shops:
                shop["reviews"] = reviews_by_shop.get(
                    shop["shop_id"], []
                )

        else:
            shops = []

        return render_template(
            "user_shops.html",
            shops=shops,
            search=search,
            city=city,
            wifi=wifi,
            charging=charging,
            indoor=indoor,
            outdoor=outdoor,
            work_friendly=work_friendly,
            noise=noise,
            budget=budget,
            sort=sort
        )

    except Error as error:
        print("COFFEE SHOP SEARCH ERROR:", repr(error))
        flash("Unable to search coffee shops.", "error")
        return redirect(url_for("auth.dashboard"))

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()
            
# --------------------------------------------------
# SUBMIT COFFEE SHOP REVIEW
# --------------------------------------------------

@auth.route("/shops/<int:shop_id>/review", methods=["POST"])
@login_required
def submit_review(shop_id):

    rating = request.form.get("rating", "").strip()
    comment = request.form.get("comment", "").strip()

    # Validate rating
    if not rating.isdigit() or not 1 <= int(rating) <= 5:
        flash("Please select a valid rating between 1 and 5.", "error")
        return redirect(url_for("auth.user_shops"))

    rating = int(rating)

    if not comment:
        flash("Please write a review before submitting.", "error")
        return redirect(url_for("auth.user_shops"))

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(buffered=True)

        # Check whether the coffee shop exists
        cursor.execute(
            "SELECT shop_id FROM coffee_shops WHERE shop_id = %s",
            (shop_id,)
        )

        shop = cursor.fetchone()

        if not shop:
            flash("Coffee shop not found.", "error")
            return redirect(url_for("auth.user_shops"))

        # Insert review
        cursor.execute("""
            INSERT INTO reviews (user_id, shop_id, rating, comment)
            VALUES (%s, %s, %s, %s)
        """, (
            int(current_user.id),
            shop_id,
            rating,
            comment
        ))

        # Update average rating
        cursor.execute("""
            UPDATE coffee_shops
            SET average_rating = (
                SELECT COALESCE(AVG(rating), 0)
                FROM reviews
                WHERE shop_id = %s
            )
            WHERE shop_id = %s
        """, (shop_id, shop_id))

        connection.commit()

        flash("Your review has been submitted successfully!", "success")

    except Error as error:
        if connection:
            connection.rollback()

        print("SUBMIT REVIEW DATABASE ERROR:", repr(error))
        flash("Unable to submit your review. Please try again.", "error")

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

    return redirect(url_for("auth.user_shops"))


# --------------------------------------------------
# ADD COFFEE SHOP TO FAVOURITES
# --------------------------------------------------

@auth.route("/shops/<int:shop_id>/favourite", methods=["POST"])
@login_required
def add_favourite(shop_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(buffered=True)

        # Check whether the coffee shop exists
        cursor.execute(
            "SELECT shop_id FROM coffee_shops WHERE shop_id = %s",
            (shop_id,)
        )

        shop = cursor.fetchone()

        if not shop:
            flash("Coffee shop not found.", "error")
            return redirect(url_for("auth.user_shops"))

        # Insert favourite without creating duplicates
        cursor.execute("""
            INSERT INTO favourites (user_id, shop_id)
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE favourite_id = favourite_id
        """, (int(current_user.id), shop_id))

        connection.commit()

        flash("Coffee shop added to your favourites!", "success")

    except Error as error:
        if connection:
            connection.rollback()

        print("ADD FAVOURITE ERROR:", repr(error))
        flash("Unable to add favourite.", "error")

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

    return redirect(url_for("auth.user_shops"))


# --------------------------------------------------
# VIEW USER FAVOURITES
# --------------------------------------------------

@auth.route("/favourites")
@login_required
def user_favourites():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True, buffered=True)

        cursor.execute("""
            SELECT
                f.favourite_id,
                cs.shop_id,
                cs.shop_name,
                cs.description,
                cs.address,
                cs.city,
                cs.price_range,
                cs.noise_level,
                cs.average_rating,
                cs.image
            FROM favourites AS f
            INNER JOIN coffee_shops AS cs
                ON f.shop_id = cs.shop_id
            WHERE f.user_id = %s
            ORDER BY f.favourite_id DESC
        """, (int(current_user.id),))

        favourites = cursor.fetchall()

        return render_template(
            "user_favourites.html",
            favourites=favourites
        )

    except Error as error:
        print("USER FAVOURITES ERROR:", repr(error))
        flash("Unable to load your favourites.", "error")
        return redirect(url_for("auth.dashboard"))

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# --------------------------------------------------
# REMOVE COFFEE SHOP FROM FAVOURITES
# --------------------------------------------------

@auth.route("/favourites/remove/<int:shop_id>", methods=["POST"])
@login_required
def remove_favourite(shop_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(buffered=True)

        cursor.execute("""
            DELETE FROM favourites
            WHERE user_id = %s AND shop_id = %s
        """, (int(current_user.id), shop_id))

        connection.commit()

        if cursor.rowcount > 0:
            flash("Coffee shop removed from favourites.", "success")
        else:
            flash("Favourite not found.", "error")

    except Error as error:
        if connection:
            connection.rollback()

        print("REMOVE FAVOURITE ERROR:", repr(error))
        flash("Unable to remove favourite.", "error")

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

    return redirect(url_for("auth.user_favourites"))


# --------------------------------------------------
# USER PREFERENCES
# --------------------------------------------------

@auth.route("/preferences", methods=["GET", "POST"])
@login_required
def user_preferences():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True, buffered=True)

        user_id = int(current_user.id)

        if request.method == "POST":

            budget = request.form.get("preferred_budget", "")
            noise = request.form.get("preferred_noise", "")
            wifi = request.form.get("wifi_required", "0")
            charging = request.form.get("charging_required", "0")
            seating = request.form.get("preferred_seating", "")

            # Validate submitted values
            if budget not in ["Budget", "Moderate", "Premium"]:
                flash("Please select a valid budget.", "error")
                return redirect(url_for("auth.user_preferences"))

            if noise not in ["Quiet", "Moderate", "Loud"]:
                flash("Please select a valid noise preference.", "error")
                return redirect(url_for("auth.user_preferences"))

            if wifi not in ["0", "1"] or charging not in ["0", "1"]:
                flash("Invalid facility preference.", "error")
                return redirect(url_for("auth.user_preferences"))

            if seating not in ["Indoor", "Outdoor", "Both"]:
                flash("Please select a valid seating preference.", "error")
                return redirect(url_for("auth.user_preferences"))

            # Insert or update preferences
            cursor.execute("""
                INSERT INTO user_preferences
                (
                    user_id,
                    preferred_budget,
                    preferred_noise,
                    wifi_required,
                    charging_required,
                    preferred_seating
                )
                VALUES (%s, %s, %s, %s, %s, %s)

                ON DUPLICATE KEY UPDATE
                    preferred_budget = VALUES(preferred_budget),
                    preferred_noise = VALUES(preferred_noise),
                    wifi_required = VALUES(wifi_required),
                    charging_required = VALUES(charging_required),
                    preferred_seating = VALUES(preferred_seating)
            """, (
                user_id,
                budget,
                noise,
                int(wifi),
                int(charging),
                seating
            ))

            connection.commit()

            flash("Your preferences have been saved successfully!", "success")
            return redirect(url_for("auth.user_preferences"))

        # Load existing preferences
        cursor.execute("""
            SELECT *
            FROM user_preferences
            WHERE user_id = %s
        """, (user_id,))

        preferences = cursor.fetchone()

        return render_template(
            "user_preferences.html",
            preferences=preferences
        )

    except Error as error:
        if connection:
            connection.rollback()

        print("USER PREFERENCES ERROR:", repr(error))
        flash("Unable to save or load preferences.", "error")
        return redirect(url_for("auth.dashboard"))

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# --------------------------------------------------
# PERSONALIZED RECOMMENDATIONS
# --------------------------------------------------

@auth.route("/recommendations")
@login_required
def user_recommendations():

    recommendations = get_personalized_recommendations(
        int(current_user.id)
    )

    return render_template(
        "user_recommendations.html",
        recommendations=recommendations
    )


# --------------------------------------------------
# USER COFFEE SHOP SUBMISSIONS
# --------------------------------------------------

@auth.route("/submit-shop", methods=["GET", "POST"])
@login_required
def submit_shop():

    if request.method == "POST":

        shop_name = request.form.get("shop_name", "").strip()
        address = request.form.get("address", "").strip()
        description = request.form.get("description", "").strip()

        if not shop_name or not address:
            flash("Shop name and address are required.", "error")
            return redirect(url_for("auth.submit_shop"))

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO submissions
                (user_id, shop_name, address, description, status)
                VALUES (%s, %s, %s, %s, 'Pending')
            """, (
                int(current_user.id),
                shop_name,
                address,
                description
            ))

            connection.commit()

            flash(
                "Coffee shop submitted successfully! Waiting for admin approval.",
                "success"
            )

            return redirect(url_for("auth.dashboard"))

        except Error as error:
            if connection:
                connection.rollback()

            print("SHOP SUBMISSION ERROR:", repr(error))
            flash("Unable to submit coffee shop.", "error")

        finally:
            if cursor:
                cursor.close()

            if connection and connection.is_connected():
                connection.close()

    return render_template("submit_shop.html")


# --------------------------------------------------
# USER MY SUBMISSIONS
# --------------------------------------------------

@auth.route("/my-submissions")
@login_required
def my_submissions():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                submission_id,
                shop_name,
                address,
                description,
                status
            FROM submissions
            WHERE user_id = %s
            ORDER BY submission_id DESC
        """, (int(current_user.id),))

        submissions = cursor.fetchall()

        return render_template(
            "my_submissions.html",
            submissions=submissions
        )

    except Error as error:
        print("MY SUBMISSIONS ERROR:", repr(error))
        flash("Unable to load your submissions.", "error")
        return redirect(url_for("auth.dashboard"))

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()