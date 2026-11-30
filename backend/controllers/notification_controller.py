# Showtime
# notification_controller.py - Added by Houston Morton - Iteration 5
# Updated 11/29/26 by Houston Morton - uses the shared get_current_user() in utils/auth_utils.py
# instead of its own copy of the login check.
#
# HTTP endpoints for the in-app notification bell/tab:
#   GET  /api/notifications            - list the current user's notifications
#   GET  /api/notifications/unread-count
#   POST /api/notifications/<id>/read
#   POST /api/notifications/read-all

from flask import Blueprint, jsonify

from services.notification_service import (
    get_notifications_service,
    get_unread_count_service,
    mark_notification_read_service,
    mark_all_read_service,
)
from utils.auth_utils import get_current_user

notification_bp = Blueprint("notifications", __name__, url_prefix="/api")


@notification_bp.route("/notifications", methods=["GET"])
def list_notifications():
    current_user = get_current_user()
    if current_user is None:
        return jsonify({"error": "Unauthorized"}), 401
    try:
        return jsonify({"notifications": get_notifications_service(current_user["id"])}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@notification_bp.route("/notifications/unread-count", methods=["GET"])
def unread_count():
    current_user = get_current_user()
    if current_user is None:
        return jsonify({"error": "Unauthorized"}), 401
    try:
        return jsonify({"unread_count": get_unread_count_service(current_user["id"])}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@notification_bp.route("/notifications/<int:notification_id>/read", methods=["POST"])
def mark_read(notification_id):
    current_user = get_current_user()
    if current_user is None:
        return jsonify({"error": "Unauthorized"}), 401
    try:
        return jsonify(mark_notification_read_service(notification_id, current_user["id"])), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 404


@notification_bp.route("/notifications/read-all", methods=["POST"])
def mark_all_read_route():
    current_user = get_current_user()
    if current_user is None:
        return jsonify({"error": "Unauthorized"}), 401
    try:
        mark_all_read_service(current_user["id"])
        return jsonify({"message": "All notifications marked read."}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
