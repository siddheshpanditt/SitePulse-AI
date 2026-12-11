import json
import logging
import os
from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

from mongodb_client import mongodb_client

logger = logging.getLogger(__name__)


class LocalAuth:
    """Authentication manager supporting MongoDB with automatic local JSON fallback."""

    def __init__(self):
        data_dir = os.environ.get("DATA_DIR", "").strip()
        if data_dir:
            os.makedirs(data_dir, exist_ok=True)
            self.users_file = os.path.join(data_dir, "users.json")
        else:
            self.users_file = "users.json"
        self.users = self.load_users()

    def load_users(self):
        if os.path.exists(self.users_file):
            try:
                with open(self.users_file, "r") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        return data
            except Exception as e:
                logger.warning(f"Failed to read {self.users_file}, starting fresh: {e}")

        initial_users = {}
        admin_user = os.environ.get("ADMIN_USERNAME", "").strip()
        admin_pass = os.environ.get("ADMIN_PASSWORD", "").strip()
        if admin_user and admin_pass:
            initial_users[admin_user] = {
                "username": admin_user,
                "password_hash": generate_password_hash(admin_pass),
                "email": os.environ.get("ADMIN_EMAIL", "admin@sitepulse.ai"),
                "role": "admin",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "last_login": None,
            }
            self.save_users(initial_users)
        return initial_users

    def save_users(self, users=None):
        if users is None:
            users = self.users
        try:
            with open(self.users_file, "w") as f:
                json.dump(users, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save users: {e}")

    def create_user(self, username, password, email=""):
        username = username.strip()
        email = email.strip()

        if mongodb_client.is_connected():
            try:
                if mongodb_client.get_user(username):
                    return False, "Username already exists"
                password_hash = generate_password_hash(password)
                mongodb_client.create_user(username, password_hash, email=email)
                # Keep local cache synced
                self.users[username] = {
                    "username": username,
                    "password_hash": password_hash,
                    "email": email,
                    "role": "user",
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "last_login": None,
                }
                self.save_users()
                return True, "User created successfully"
            except Exception as e:
                logger.warning(f"MongoDB create_user failed, falling back to local JSON: {e}")

        if username in self.users:
            return False, "Username already exists"

        role = "admin" if len(self.users) == 0 else "user"
        self.users[username] = {
            "username": username,
            "password_hash": generate_password_hash(password),
            "email": email,
            "role": role,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "last_login": None,
        }
        self.save_users()
        return True, "User created successfully"

    def verify_user(self, username, password):
        username = username.strip()

        if mongodb_client.is_connected():
            try:
                user = mongodb_client.get_user(username)
                if user and check_password_hash(user["password_hash"], password):
                    mongodb_client.update_last_login(username)
                    return True, {
                        "username": user["username"],
                        "email": user.get("email", ""),
                        "role": user.get("role", "user"),
                    }
                if user:
                    return False, "Invalid credentials"
            except Exception as e:
                logger.warning(f"MongoDB verify_user failed, falling back to local JSON: {e}")

        if username not in self.users:
            return False, "Invalid credentials"

        user = self.users[username]
        if check_password_hash(user["password_hash"], password):
            self.users[username]["last_login"] = datetime.now(timezone.utc).isoformat()
            self.save_users()
            return True, user

        return False, "Invalid credentials"

    def get_user(self, username):
        if mongodb_client.is_connected():
            try:
                user = mongodb_client.get_user(username)
                if user:
                    return user
            except Exception:
                pass
        return self.users.get(username)


# Global instance
local_auth = LocalAuth()
