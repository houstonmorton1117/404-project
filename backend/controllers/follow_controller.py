# Showtime
# follow_controller.py - Added by Houston Morton - Iteration 5
# Updated 11/29/26 by Houston Morton - uses the shared get_current_user() in utils/auth_utils.py
# instead of its own copy of the login check.
#
# HTTP endpoints for following a storefront:
#   POST   /api/storefronts/<id>/follow
#   DELETE /api/storefronts/<id>/follow
#   GET    /api/storefronts/<id>/follow/check
#   GET    /api/account/following

from flask import Blueprint, jsonify

from services.follow_service import (
    follow_storefront_service,
    unfollow_storefront_service,
    check_following_service,
    get_followed_storefronts_service,
)
from utils.auth_utils import get_current_user

follow_bp = Blueprint("follow", __name__, url_prefix="/api")


@follow_bp.route("/storefronts/<int:storefront_id>/follow", methods=["POST"])
def follow_route(storefront_id):
    current_user = get_current_user()
    if current_user is None:
        return jsonify({"error": "Unauthorized"}), 401
    user_id = current_user["id"]
    try:
        return jsonify(follow_storefront_service(user_id, storefront_id)), 200
    except Exception as e:
        msg = str(e).lower()
        status = 404 if "not found" in msg else 400
        return jsonify({"error": str(e)}), status


@follow_bp.route("/storefronts/<int:storefront_id>/follow", methods=["DELETE"])
def unfollow_route(storefront_id):
    current_user = get_current_user()
    if current_user is None:
        return jsonify({"error": "Unauthorized"}), 401
    user_id = current_user["id"]
    try:
        return jsonify(unfollow_storefront_service(user_id, storefront_id)), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@follow_bp.route("/storefronts/<int:storefront_id>/follow/check", methods=["GET"])
def check_follow_route(storefront_id):
    current_user = get_current_user()
    if current_user is None:
        return jsonify({"following": False}), 200
    return jsonify(check_following_service(current_user["id"], storefront_id)), 200


@follow_bp.route("/account/following", methods=["GET"])
def get_following_route():
    current_user = get_current_user()
    if current_user is None:
        return jsonify({"error": "Unauthorized"}), 401
    return jsonify({"following": get_followed_storefronts_service(current_user["id"])}), 200
