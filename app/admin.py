import os
import uuid
import cloudinary
import cloudinary.uploader

from werkzeug.utils import secure_filename
from functools import wraps

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, abort, current_app
)
from flask_login import current_user, login_required
from mysql.connector import Error

from app.db import get_db_connection

admin = Blueprint("admin", __name__, url_prefix="/admin")

# Allowed image formats
ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}


def save_shop_image(uploaded_file):
    """Upload a coffee shop image to Cloudinary when configured."""

    if not uploaded_file or not uploaded_file.filename:
        return None

    original_filename = secure_filename(uploaded_file.filename)

    if "." not in original_filename:
        raise ValueError("Invalid image filename.")

    extension = original_filename.rsplit(".", 1)[1].lower()

    if extension not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValueError("Only JPG, JPEG, PNG and WEBP images are allowed.")

    cloud_name = current_app.config.get("CLOUDINARY_CLOUD_NAME")
    api_key = current_app.config.get("CLOUDINARY_API_KEY")
    api_secret = current_app.config.get("CLOUDINARY_API_SECRET")

    # Use Cloudinary when credentials are configured.
    if cloud_name and api_key and api_secret:
        try:
            cloudinary.config(
                cloud_name=cloud_name,
                api_key=api_key,
                api_secret=api_secret,
                secure=True
            )

            result = cloudinary.uploader.upload(
                uploaded_file,
                folder="coffeescout/shops",
                resource_type="image"
            )

            return result["secure_url"]

        except Exception as error:
            current_app.logger.exception(
                "Cloudinary image upload failed"
            )
            raise ValueError(
                "Image upload failed. Please try again."
            ) from error

    # Local fallback for development without Cloudinary credentials.
    upload_folder = os.path.join(
        current_app.static_folder,
        "uploads",
        "shops"
    )

    os.makedirs(upload_folder, exist_ok=True)

    filename = f"{uuid.uuid4().hex}.{extension}"
    file_path = os.path.join(upload_folder, filename)

    uploaded_file.save(file_path)

    return filename


# Admin access protection
def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if current_user.role != "admin":
            abort(403)
        return view(*args, **kwargs)

    return wrapped


# Admin Dashboard
@admin.route("/dashboard")
@admin_required
def dashboard():
    return render_template("admin_dashboard.html")


# View Coffee Shops
@admin.route("/shops")
@admin_required
def shops():
    connection = None
    cursor = None
    shops_list = []

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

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
                cs.is_verified,
                sf.wifi,
                sf.charging_outlets,
                sf.indoor_seating,
                sf.outdoor_seating,
                sf.work_friendly
            FROM coffee_shops AS cs
            LEFT JOIN shop_facilities AS sf
                ON cs.shop_id = sf.shop_id
            ORDER BY cs.shop_id DESC
        """)

        shops_list = cursor.fetchall()

    except Error as error:
        print("ADMIN SHOP LIST ERROR:", repr(error))
        flash("Unable to load coffee shops. Check the Flask terminal.", "error")

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

    # Important: Always return a response
    return render_template("admin_shops.html", shops=shops_list)


# Add Coffee Shop
@admin.route("/shops/add", methods=["GET", "POST"])
@admin_required
def add_shop():

    if request.method == "POST":

        shop_name = request.form.get("shop_name", "").strip()
        description = request.form.get("description", "").strip()
        address = request.form.get("address", "").strip()
        city = request.form.get("city", "").strip()

        latitude = request.form.get("latitude") or None
        longitude = request.form.get("longitude") or None

        price_range = request.form.get("price_range", "").strip()
        noise_level = request.form.get("noise_level") or None
        image = request.form.get("image", "").strip() or None
        
        try:
            uploaded_image = save_shop_image(request.files.get("image_file"))
            
            if uploaded_image:
                image = uploaded_image
                
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("admin.add_shop"))

        if not shop_name:
            flash("Coffee shop name is required.", "error")
            return redirect(url_for("admin.add_shop"))

        try:
            latitude = float(latitude) if latitude else None
            longitude = float(longitude) if longitude else None

            if latitude is not None and not -90 <= latitude <= 90:
                raise ValueError

            if longitude is not None and not -180 <= longitude <= 180:
                raise ValueError

        except ValueError:
            flash("Please enter valid latitude and longitude values.", "error")
            return redirect(url_for("admin.add_shop"))

        facilities = (
            1 if request.form.get("wifi") else 0,
            1 if request.form.get("charging_outlets") else 0,
            1 if request.form.get("indoor_seating") else 0,
            1 if request.form.get("outdoor_seating") else 0,
            1 if request.form.get("work_friendly") else 0,
        )

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO coffee_shops
                (
                    shop_name, description, address, city,
                    latitude, longitude, price_range,
                    noise_level, image
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                shop_name,
                description or None,
                address or None,
                city or None,
                latitude,
                longitude,
                price_range or None,
                noise_level,
                image
            ))

            shop_id = cursor.lastrowid

            cursor.execute("""
                INSERT INTO shop_facilities
                (
                    shop_id, wifi, charging_outlets,
                    indoor_seating, outdoor_seating,
                    work_friendly
                )
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (shop_id, *facilities))

            connection.commit()

            flash("Coffee shop added successfully!", "success")
            return redirect(url_for("admin.shops"))

        except Error as error:
            if connection:
                connection.rollback()

            print("ADD SHOP ERROR:", repr(error))
            flash("Unable to add coffee shop. Check the Flask terminal.", "error")

        finally:
            if cursor:
                cursor.close()

            if connection and connection.is_connected():
                connection.close()

    return render_template("admin_add_shop.html")


# Edit Coffee Shop
@admin.route("/shops/edit/<int:shop_id>", methods=["GET", "POST"])
@admin_required
def edit_shop(shop_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True, buffered=True)

        # Check whether the coffee shop exists
        cursor.execute(
            "SELECT shop_id FROM coffee_shops WHERE shop_id = %s",
            (shop_id,)
        )

        existing_shop = cursor.fetchone()

        if not existing_shop:
            abort(404)

        if request.method == "POST":

            shop_name = request.form.get("shop_name", "").strip()
            description = request.form.get("description", "").strip()
            address = request.form.get("address", "").strip()
            city = request.form.get("city", "").strip()
            price_range = request.form.get("price_range", "").strip()
            noise_level = request.form.get("noise_level") or None
            # Preserve the existing image
            cursor.execute(
                "SELECT image FROM coffee_shops WHERE shop_id = %s",
                (shop_id,)
                )
                
            current_image_record = cursor.fetchone()
            current_image = current_image_record["image"] if current_image_record else None
            
            # Keep existing image unless a new URL or upload is provided
            image_url = request.form.get("image", "").strip()
            image = image_url or current_image

            try:
                uploaded_image = save_shop_image(request.files.get("image_file"))
                
                if uploaded_image:
                    image = uploaded_image
                    
            except ValueError as error:
                flash(str(error), "error")
                return redirect(url_for("admin.edit_shop", shop_id=shop_id))

            if not shop_name:
                flash("Shop name is required.", "error")
                return redirect(url_for("admin.edit_shop", shop_id=shop_id))

            try:
                latitude = request.form.get("latitude") or None
                longitude = request.form.get("longitude") or None

                latitude = float(latitude) if latitude else None
                longitude = float(longitude) if longitude else None

                if latitude is not None and not -90 <= latitude <= 90:
                    raise ValueError

                if longitude is not None and not -180 <= longitude <= 180:
                    raise ValueError

            except ValueError:
                flash("Enter valid latitude and longitude values.", "error")
                return redirect(url_for("admin.edit_shop", shop_id=shop_id))

            facilities = (
                1 if request.form.get("wifi") else 0,
                1 if request.form.get("charging_outlets") else 0,
                1 if request.form.get("indoor_seating") else 0,
                1 if request.form.get("outdoor_seating") else 0,
                1 if request.form.get("work_friendly") else 0,
            )

            cursor.execute("""
                UPDATE coffee_shops
                SET shop_name=%s,
                    description=%s,
                    address=%s,
                    city=%s,
                    latitude=%s,
                    longitude=%s,
                    price_range=%s,
                    noise_level=%s,
                    image=%s
                WHERE shop_id=%s
            """, (
                shop_name, description or None, address or None,
                city or None, latitude, longitude,
                price_range or None, noise_level, image, shop_id
            ))

            # Check whether facilities already exist
            cursor.execute(
                "SELECT facility_id FROM shop_facilities WHERE shop_id = %s",
                (shop_id,)
            )

            facility_record = cursor.fetchone()

            if facility_record:

                cursor.execute("""
                    UPDATE shop_facilities
                    SET wifi=%s,
                        charging_outlets=%s,
                        indoor_seating=%s,
                        outdoor_seating=%s,
                        work_friendly=%s
                    WHERE shop_id=%s
                """, (*facilities, shop_id))

            else:

                cursor.execute("""
                    INSERT INTO shop_facilities
                    (shop_id, wifi, charging_outlets,
                     indoor_seating, outdoor_seating, work_friendly)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (shop_id, *facilities))

            connection.commit()

            flash("Coffee shop updated successfully!", "success")
            return redirect(url_for("admin.shops"))

        # Load shop details and facilities
        cursor.execute("""
            SELECT
                cs.*,
                sf.wifi,
                sf.charging_outlets,
                sf.indoor_seating,
                sf.outdoor_seating,
                sf.work_friendly
            FROM coffee_shops AS cs
            LEFT JOIN shop_facilities AS sf
                ON cs.shop_id = sf.shop_id
            WHERE cs.shop_id = %s
        """, (shop_id,))

        shop = cursor.fetchone()

        return render_template("admin_edit_shop.html", shop=shop)

    except Error as error:
        if connection:
            connection.rollback()

        print("EDIT SHOP DATABASE ERROR:", repr(error))
        flash("Unable to edit coffee shop. Check the Flask terminal.", "error")
        return redirect(url_for("admin.shops"))

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()



# Delete Coffee Shop
@admin.route("/shops/delete/<int:shop_id>", methods=["POST"])
@admin_required
def delete_shop(shop_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()

        # Buffered cursor prevents unread-result errors
        cursor = connection.cursor(buffered=True)

        # Check whether shop exists
        cursor.execute(
            "SELECT shop_id FROM coffee_shops WHERE shop_id = %s",
            (shop_id,)
        )

        shop = cursor.fetchone()

        if not shop:
            flash("Coffee shop not found.", "error")
            return redirect(url_for("admin.shops"))

        # Delete all related facilities
        cursor.execute(
            "DELETE FROM shop_facilities WHERE shop_id = %s",
            (shop_id,)
        )

        # Delete the coffee shop
        cursor.execute(
            "DELETE FROM coffee_shops WHERE shop_id = %s",
            (shop_id,)
        )

        connection.commit()

        flash("Coffee shop deleted successfully!", "success")

    except Error as error:
        if connection:
            connection.rollback()

        print("DELETE SHOP DATABASE ERROR:", repr(error))

        flash(
            "Unable to delete coffee shop. Check the Flask terminal.",
            "error"
        )

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

    return redirect(url_for("admin.shops"))


# Manage User Reviews
@admin.route("/reviews")
@admin_required
def reviews():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True, buffered=True)

        cursor.execute("""
            SELECT
                r.review_id,
                r.user_id,
                r.shop_id,
                u.name AS user_name,
                cs.shop_name,
                r.rating,
                r.comment,
                r.created_at
            FROM reviews AS r
            INNER JOIN users AS u
                ON r.user_id = u.user_id
            INNER JOIN coffee_shops AS cs
                ON r.shop_id = cs.shop_id
            ORDER BY r.created_at DESC
        """)

        reviews_list = cursor.fetchall()

        return render_template(
            "admin_reviews.html",
            reviews=reviews_list
        )

    except Error as error:
        print("ADMIN REVIEWS DATABASE ERROR:", repr(error))
        flash("Unable to load reviews.", "error")
        return redirect(url_for("admin.dashboard"))

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# Delete User Review
@admin.route("/reviews/delete/<int:review_id>", methods=["POST"])
@admin_required
def delete_review(review_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True, buffered=True)

        # Check whether the review exists and get its coffee shop ID
        cursor.execute(
            "SELECT shop_id FROM reviews WHERE review_id = %s",
            (review_id,)
        )
        review = cursor.fetchone()

        if not review:
            flash("Review not found.", "error")
            return redirect(url_for("admin.reviews"))

        shop_id = review["shop_id"]

        # Delete the selected review
        cursor.execute(
            "DELETE FROM reviews WHERE review_id = %s",
            (review_id,)
        )

        # Recalculate the coffee shop's average rating
        cursor.execute("""
            UPDATE coffee_shops
            SET average_rating = COALESCE(
                (SELECT AVG(rating)
                 FROM reviews
                 WHERE shop_id = %s),
                0
            )
            WHERE shop_id = %s
        """, (shop_id, shop_id))

        connection.commit()

        flash("Review deleted successfully.", "success")

    except Error as error:
        if connection:
            connection.rollback()

        print("DELETE REVIEW ERROR:", repr(error))
        flash("Unable to delete the review.", "error")

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

    return redirect(url_for("admin.reviews"))


# --------------------------------------------------
# REPORTS AND ANALYTICS
# --------------------------------------------------

@admin.route("/analytics")
@admin_required
def analytics():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True, buffered=True)

        # Total registered users
        cursor.execute("""
            SELECT COUNT(*) AS total_users
            FROM users
        """)
        total_users = cursor.fetchone()["total_users"]

        # Total coffee shops
        cursor.execute("""
            SELECT COUNT(*) AS total_shops
            FROM coffee_shops
        """)
        total_shops = cursor.fetchone()["total_shops"]

        # Total reviews and average rating
        cursor.execute("""
            SELECT
                COUNT(*) AS total_reviews,
                COALESCE(AVG(rating), 0) AS average_rating
            FROM reviews
        """)
        review_stats = cursor.fetchone()

        # Total favourites
        cursor.execute("""
            SELECT COUNT(*) AS total_favourites
            FROM favourites
        """)
        total_favourites = cursor.fetchone()["total_favourites"]

        # Top-rated coffee shops
        cursor.execute("""
            SELECT
                cs.shop_name,
                cs.city,
                cs.average_rating,
                COUNT(r.review_id) AS review_count
            FROM coffee_shops AS cs
            LEFT JOIN reviews AS r
                ON cs.shop_id = r.shop_id
            GROUP BY
                cs.shop_id,
                cs.shop_name,
                cs.city,
                cs.average_rating
            ORDER BY cs.average_rating DESC, review_count DESC
            LIMIT 5
        """)
        top_shops = cursor.fetchall()

        # Most favourited coffee shops
        cursor.execute("""
            SELECT
                cs.shop_name,
                cs.city,
                COUNT(f.favourite_id) AS favourite_count
            FROM coffee_shops AS cs
            LEFT JOIN favourites AS f
                ON cs.shop_id = f.shop_id
            GROUP BY
                cs.shop_id,
                cs.shop_name,
                cs.city
            ORDER BY favourite_count DESC
            LIMIT 5
        """)
        popular_shops = cursor.fetchall()

        # Review rating distribution
        cursor.execute("""
            SELECT
                rating,
                COUNT(*) AS rating_count
            FROM reviews
            WHERE rating BETWEEN 1 AND 5
            GROUP BY rating
            ORDER BY rating
        """)
        rating_distribution = cursor.fetchall()

        return render_template(
            "admin_analytics.html",
            total_users=total_users,
            total_shops=total_shops,
            total_reviews=review_stats["total_reviews"],
            average_rating=float(review_stats["average_rating"]),
            total_favourites=total_favourites,
            top_shops=top_shops,
            popular_shops=popular_shops,
            rating_distribution=rating_distribution
        )

    except Error as error:
        print("ADMIN ANALYTICS ERROR:", repr(error))
        flash("Unable to load analytics reports.", "error")
        return redirect(url_for("admin.dashboard"))

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# --------------------------------------------------
# ADMIN SHOP SUBMISSIONS
# --------------------------------------------------

@admin.route("/submissions")
@admin_required
def submissions():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True, buffered=True)

        cursor.execute("""
            SELECT
                s.submission_id,
                s.user_id,
                s.shop_name,
                s.address,
                s.description,
                s.status,
                u.name AS submitted_by,
                u.email AS user_email
            FROM submissions AS s
            JOIN users AS u ON s.user_id = u.user_id
            ORDER BY s.submission_id DESC
        """)

        all_submissions = cursor.fetchall()

        return render_template(
            "admin_submissions.html",
            submissions=all_submissions
        )

    except Error as error:
        print("ADMIN SUBMISSIONS ERROR:", repr(error))
        flash("Unable to load shop submissions.", "error")
        return redirect(url_for("admin.dashboard"))

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# --------------------------------------------------
# APPROVE SHOP SUBMISSION
# --------------------------------------------------

@admin.route("/submissions/approve/<int:submission_id>", methods=["POST"])
@admin_required
def approve_submission(submission_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True, buffered=True)

        cursor.execute("""
            SELECT *
            FROM submissions
            WHERE submission_id = %s
            AND status = 'Pending'
        """, (submission_id,))

        submission = cursor.fetchone()

        if not submission:
            flash("Submission not found or already processed.", "error")
            return redirect(url_for("admin.submissions"))

        # Add the approved shop to the main coffee shops table
        cursor.execute("""
            INSERT INTO coffee_shops
            (shop_name, address, description, is_verified)
            VALUES (%s, %s, %s, 1)
        """, (
            submission["shop_name"],
            submission["address"],
            submission["description"]
        ))

        # Update submission status
        cursor.execute("""
            UPDATE submissions
            SET status = 'Approved'
            WHERE submission_id = %s
        """, (submission_id,))

        connection.commit()

        flash("Coffee shop approved and added successfully!", "success")

    except Error as error:
        if connection:
            connection.rollback()

        print("APPROVE SUBMISSION ERROR:", repr(error))
        flash("Unable to approve this submission.", "error")

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

    return redirect(url_for("admin.submissions"))


# --------------------------------------------------
# REJECT SHOP SUBMISSION
# --------------------------------------------------

@admin.route("/submissions/reject/<int:submission_id>", methods=["POST"])
@admin_required
def reject_submission(submission_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True, buffered=True)

        cursor.execute("""
            UPDATE submissions
            SET status = 'Rejected'
            WHERE submission_id = %s
            AND status = 'Pending'
        """, (submission_id,))

        connection.commit()

        if cursor.rowcount > 0:
            flash("Shop submission rejected.", "success")
        else:
            flash("Submission not found or already processed.", "error")

    except Error as error:
        if connection:
            connection.rollback()

        print("REJECT SUBMISSION ERROR:", repr(error))
        flash("Unable to reject this submission.", "error")

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

    return redirect(url_for("admin.submissions"))