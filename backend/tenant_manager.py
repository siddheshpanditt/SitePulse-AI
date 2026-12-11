"""Multi-tenant SaaS management: organizations, projects, RBAC, invitations, API keys, plans, and audit trails."""

import hashlib
import json
import logging
import os
import re
import secrets
import threading
import uuid
from datetime import datetime, timezone

from mongodb_client import mongodb_client

logger = logging.getLogger(__name__)

ROLE_HIERARCHY = {
    "viewer": 1,
    "developer": 2,
    "admin": 3,
    "owner": 4,
}

SAAS_PLANS = {
    "FREE": {
        "name": "Free",
        "price_monthly_usd": 0,
        "max_monitors": 5,
        "max_api_tests": 5,
        "max_members": 2,
        "max_projects": 2,
        "history_days": 7,
        "features": {
            "ai_insights": True,
            "log_intelligence": False,
            "docker_monitoring": False,
            "distributed_monitoring": False,
            "otel_tracing": False,
            "self_healing": True,
        },
    },
    "PRO": {
        "name": "Pro",
        "price_monthly_usd": 29,
        "max_monitors": 25,
        "max_api_tests": 25,
        "max_members": 10,
        "max_projects": 5,
        "history_days": 30,
        "features": {
            "ai_insights": True,
            "log_intelligence": True,
            "docker_monitoring": True,
            "distributed_monitoring": False,
            "otel_tracing": True,
            "self_healing": True,
        },
    },
    "BUSINESS": {
        "name": "Business",
        "price_monthly_usd": 99,
        "max_monitors": 100,
        "max_api_tests": 100,
        "max_members": 50,
        "max_projects": 20,
        "history_days": 90,
        "features": {
            "ai_insights": True,
            "log_intelligence": True,
            "docker_monitoring": True,
            "distributed_monitoring": True,
            "otel_tracing": True,
            "self_healing": True,
        },
    },
    "ENTERPRISE": {
        "name": "Enterprise",
        "price_monthly_usd": 299,
        "max_monitors": 1000,
        "max_api_tests": 1000,
        "max_members": 500,
        "max_projects": 100,
        "history_days": 365,
        "features": {
            "ai_insights": True,
            "log_intelligence": True,
            "docker_monitoring": True,
            "distributed_monitoring": True,
            "otel_tracing": True,
            "self_healing": True,
        },
    },
}


def _slugify(value):
    slug = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return slug or f"org-{uuid.uuid4().hex[:6]}"


class TenantManager:
    """Manages organizations, workspaces, RBAC, API keys, plans, and tenant-scoped audit logs."""

    def __init__(self):
        self._lock = threading.Lock()
        data_dir = os.environ.get("DATA_DIR", "").strip()
        if data_dir:
            os.makedirs(data_dir, exist_ok=True)
            self.state_file = os.path.join(data_dir, "tenants.json")
        else:
            self.state_file = "tenants.json"

        self.data = self._load_json()

    def _load_json(self):
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, "r") as f:
                    d = json.load(f)
                    if isinstance(d, dict):
                        d.setdefault("organizations", {})
                        d.setdefault("invitations", [])
                        d.setdefault("api_keys", [])
                        d.setdefault("audit_logs", [])
                        return d
            except Exception as e:
                logger.warning(f"Failed to load {self.state_file}: {e}")
        return {"organizations": {}, "invitations": [], "api_keys": [], "audit_logs": []}

    def _save_json(self):
        try:
            with open(self.state_file, "w") as f:
                json.dump(self.data, f, indent=2, default=str)
        except Exception as e:
            logger.error(f"Failed to save {self.state_file}: {e}")

    def sync_from_db(self):
        if not mongodb_client.is_connected():
            return
        try:
            orgs = list(mongodb_client.db.organizations.find({}, {"_id": 0}))
            if orgs:
                with self._lock:
                    for o in orgs:
                        self.data["organizations"][o["id"]] = o
                    self._save_json()
            keys = list(mongodb_client.db.api_keys.find({}, {"_id": 0}))
            if keys:
                with self._lock:
                    self.data["api_keys"] = keys
                    self._save_json()
            invites = list(mongodb_client.db.invitations.find({}, {"_id": 0}))
            if invites:
                with self._lock:
                    self.data["invitations"] = invites
                    self._save_json()
        except Exception as e:
            logger.warning(f"Tenant sync_from_db failed: {e}")

    def _persist_org(self, org):
        with self._lock:
            self.data["organizations"][org["id"]] = org
            self._save_json()
        if mongodb_client.is_connected():
            try:
                mongodb_client.db.organizations.replace_one({"id": org["id"]}, dict(org), upsert=True)
            except Exception as e:
                logger.warning(f"Failed to persist org to MongoDB: {e}")

    def ensure_user_org(self, username, email=""):
        """Ensure user belongs to at least one organization; create personal workspace if none."""
        user_orgs = self.get_user_organizations(username)
        if user_orgs:
            return user_orgs[0]

        org_id = f"org_{uuid.uuid4().hex[:10]}"
        base_slug = _slugify(f"{username}-workspace")
        existing_slugs = {o.get("slug") for o in self.data["organizations"].values()}
        slug = base_slug if base_slug not in existing_slugs else f"{base_slug}-{uuid.uuid4().hex[:4]}"

        org = {
            "id": org_id,
            "name": f"{username}'s Workspace",
            "slug": slug,
            "plan": os.environ.get("DEFAULT_SAAS_PLAN", "PRO").upper() if os.environ.get("DEFAULT_SAAS_PLAN", "PRO").upper() in SAAS_PLANS else "PRO",
            "owner": username,
            "members": [
                {
                    "username": username,
                    "email": email,
                    "role": "owner",
                    "joined_at": datetime.now(timezone.utc).isoformat(),
                }
            ],
            "projects": [
                {
                    "id": f"proj_{uuid.uuid4().hex[:8]}",
                    "name": "Production",
                    "environment": "production",
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
            ],
            "sla_target": 99.9,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self._persist_org(org)
        self.record_audit(org_id, username, "organization.created", org_id, {"name": org["name"]})
        return org

    def get_user_organizations(self, username):
        with self._lock:
            orgs = list(self.data["organizations"].values())
        return [
            o for o in orgs
            if any(m.get("username") == username for m in o.get("members", []))
        ]

    def get_organization(self, org_id):
        with self._lock:
            return self.data["organizations"].get(org_id)

    def get_organization_by_slug(self, slug):
        with self._lock:
            for o in self.data["organizations"].values():
                if o.get("slug") == slug:
                    return o
        return None

    def get_user_role(self, org_id, username):
        org = self.get_organization(org_id)
        if not org:
            return None
        for m in org.get("members", []):
            if m.get("username") == username:
                return m.get("role")
        return None

    def has_permission(self, org_id, username, min_role="viewer"):
        role = self.get_user_role(org_id, username)
        if not role:
            return False
        return ROLE_HIERARCHY.get(role, 0) >= ROLE_HIERARCHY.get(min_role, 99)

    def create_organization(self, username, name, email="", plan="FREE"):
        name = (name or "").strip()
        if not name:
            return False, "Organization name is required"

        plan_key = plan.upper() if plan and plan.upper() in SAAS_PLANS else "FREE"
        org_id = f"org_{uuid.uuid4().hex[:10]}"
        base_slug = _slugify(name)
        with self._lock:
            existing_slugs = {o.get("slug") for o in self.data["organizations"].values()}
        slug = base_slug if base_slug not in existing_slugs else f"{base_slug}-{uuid.uuid4().hex[:4]}"

        org = {
            "id": org_id,
            "name": name,
            "slug": slug,
            "plan": plan_key,
            "owner": username,
            "members": [
                {
                    "username": username,
                    "email": email,
                    "role": "owner",
                    "joined_at": datetime.now(timezone.utc).isoformat(),
                }
            ],
            "projects": [
                {
                    "id": f"proj_{uuid.uuid4().hex[:8]}",
                    "name": "Production",
                    "environment": "production",
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
            ],
            "sla_target": 99.9,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self._persist_org(org)
        self.record_audit(org_id, username, "organization.created", org_id, {"name": name, "plan": plan_key})
        return True, org

    def add_project(self, org_id, actor, name, environment="production"):
        org = self.get_organization(org_id)
        if not org:
            return False, "Organization not found"
        plan = SAAS_PLANS.get(org.get("plan", "FREE"), SAAS_PLANS["FREE"])
        if len(org.get("projects", [])) >= plan["max_projects"]:
            return False, f"Plan project limit reached ({plan['max_projects']})"

        proj = {
            "id": f"proj_{uuid.uuid4().hex[:8]}",
            "name": (name or "").strip() or "New Project",
            "environment": (environment or "production").strip().lower(),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        org.setdefault("projects", []).append(proj)
        self._persist_org(org)
        self.record_audit(org_id, actor, "project.created", proj["id"], proj)
        return True, proj

    def invite_member(self, org_id, actor, invite_email, role="developer"):
        org = self.get_organization(org_id)
        if not org:
            return False, "Organization not found"
        if role not in ("admin", "developer", "viewer"):
            return False, "Role must be admin, developer, or viewer"

        plan = SAAS_PLANS.get(org.get("plan", "FREE"), SAAS_PLANS["FREE"])
        if len(org.get("members", [])) >= plan["max_members"]:
            return False, f"Member limit reached for {plan['name']} plan ({plan['max_members']})"

        invite = {
            "id": f"inv_{uuid.uuid4().hex[:10]}",
            "org_id": org_id,
            "org_name": org["name"],
            "email": invite_email.strip().lower(),
            "role": role,
            "token": secrets.token_urlsafe(18),
            "invited_by": actor,
            "status": "pending",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            self.data["invitations"].insert(0, invite)
            self._save_json()
        if mongodb_client.is_connected():
            try:
                mongodb_client.db.invitations.insert_one(dict(invite))
            except Exception as e:
                logger.warning(f"Failed to persist invitation: {e}")
        self.record_audit(org_id, actor, "member.invited", invite["email"], {"role": role})
        return True, invite

    def accept_invitation(self, token, username, email=""):
        with self._lock:
            invite = next((i for i in self.data["invitations"] if i.get("token") == token and i.get("status") == "pending"), None)
            if not invite:
                return False, "Invalid or expired invitation token"
            invite["status"] = "accepted"
            invite["accepted_by"] = username
            invite["accepted_at"] = datetime.now(timezone.utc).isoformat()
            self._save_json()

        org = self.get_organization(invite["org_id"])
        if not org:
            return False, "Organization no longer exists"

        if not any(m.get("username") == username for m in org.get("members", [])):
            org["members"].append({
                "username": username,
                "email": email or invite.get("email", ""),
                "role": invite["role"],
                "joined_at": datetime.now(timezone.utc).isoformat(),
            })
            self._persist_org(org)

        if mongodb_client.is_connected():
            try:
                mongodb_client.db.invitations.update_one(
                    {"id": invite["id"]},
                    {"$set": {"status": "accepted", "accepted_by": username, "accepted_at": invite["accepted_at"]}},
                )
            except Exception:
                pass
        self.record_audit(org["id"], username, "member.joined", username, {"role": invite["role"]})
        return True, org

    def update_member_role(self, org_id, actor, target_username, new_role):
        if new_role not in ("admin", "developer", "viewer"):
            return False, "Invalid role"
        org = self.get_organization(org_id)
        if not org:
            return False, "Organization not found"
        if org.get("owner") == target_username:
            return False, "Cannot change organization owner role"
        for m in org.get("members", []):
            if m.get("username") == target_username:
                m["role"] = new_role
                self._persist_org(org)
                self.record_audit(org_id, actor, "member.role_updated", target_username, {"role": new_role})
                return True, m
        return False, "Member not found"

    def get_invitations(self, org_id):
        with self._lock:
            return [i for i in self.data["invitations"] if i.get("org_id") == org_id]

    # ------------------------------------------------------------------
    # API Keys
    # ------------------------------------------------------------------
    def create_api_key(self, org_id, actor, name, scopes=None):
        raw_key = f"sp_live_{secrets.token_urlsafe(24)}"
        key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
        record = {
            "id": f"key_{uuid.uuid4().hex[:10]}",
            "org_id": org_id,
            "name": (name or "").strip() or "Default API Key",
            "prefix": raw_key[:14] + "...",
            "key_hash": key_hash,
            "scopes": scopes or ["read", "write"],
            "created_by": actor,
            "revoked": False,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "last_used_at": None,
        }
        with self._lock:
            self.data["api_keys"].insert(0, record)
            self._save_json()
        if mongodb_client.is_connected():
            try:
                mongodb_client.db.api_keys.insert_one(dict(record))
            except Exception as e:
                logger.warning(f"Failed to persist API key: {e}")

        self.record_audit(org_id, actor, "api_key.created", record["id"], {"name": record["name"]})
        safe_record = dict(record)
        safe_record.pop("key_hash", None)
        safe_record["raw_key"] = raw_key
        return safe_record

    def list_api_keys(self, org_id):
        with self._lock:
            keys = [dict(k) for k in self.data["api_keys"] if k.get("org_id") == org_id]
        for k in keys:
            k.pop("key_hash", None)
        return keys

    def revoke_api_key(self, org_id, actor, key_id):
        found = False
        with self._lock:
            for k in self.data["api_keys"]:
                if k.get("id") == key_id and k.get("org_id") == org_id:
                    k["revoked"] = True
                    self._save_json()
                    found = True
                    break
        if not found:
            return False
        if mongodb_client.is_connected():
            try:
                mongodb_client.db.api_keys.update_one({"id": key_id}, {"$set": {"revoked": True}})
            except Exception:
                pass
        self.record_audit(org_id, actor, "api_key.revoked", key_id, {})
        return True

    def verify_api_key(self, raw_key):
        if not raw_key:
            return None
        key_hash = hashlib.sha256(raw_key.strip().encode("utf-8")).hexdigest()
        with self._lock:
            for k in self.data["api_keys"]:
                if k.get("key_hash") == key_hash and not k.get("revoked"):
                    k["last_used_at"] = datetime.now(timezone.utc).isoformat()
                    self._save_json()
                    return k
        return None

    # ------------------------------------------------------------------
    # SaaS Plans, Usage & Billing
    # ------------------------------------------------------------------
    def get_plan_details(self, org_id):
        org = self.get_organization(org_id)
        plan_key = (org or {}).get("plan", "FREE")
        return plan_key, SAAS_PLANS.get(plan_key, SAAS_PLANS["FREE"])

    def check_quota(self, org_id, resource_type, current_count):
        plan_key, plan = self.get_plan_details(org_id)
        limit_map = {
            "monitors": plan["max_monitors"],
            "api_tests": plan["max_api_tests"],
            "members": plan["max_members"],
            "projects": plan["max_projects"],
        }
        limit = limit_map.get(resource_type, 9999)
        if current_count >= limit:
            return False, f"{plan['name']} plan limit reached ({current_count}/{limit} {resource_type}). Upgrade plan to add more."
        return True, None

    def update_plan(self, org_id, actor, new_plan, sla_target=None):
        plan_key = (new_plan or "").upper()
        if plan_key not in SAAS_PLANS:
            return False, "Invalid plan tier"
        org = self.get_organization(org_id)
        if not org:
            return False, "Organization not found"
        org["plan"] = plan_key
        if sla_target is not None:
            try:
                org["sla_target"] = float(sla_target)
            except (TypeError, ValueError):
                pass
        self._persist_org(org)
        self.record_audit(org_id, actor, "billing.plan_changed", org_id, {"plan": plan_key})
        return True, org

    # ------------------------------------------------------------------
    # Audit Trail
    # ------------------------------------------------------------------
    def record_audit(self, org_id, actor, action, resource, details=None):
        entry = {
            "id": f"aud_{uuid.uuid4().hex[:10]}",
            "org_id": org_id,
            "actor": actor,
            "action": action,
            "resource": resource,
            "details": details or {},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            self.data["audit_logs"].insert(0, entry)
            self.data["audit_logs"] = self.data["audit_logs"][:500]
            self._save_json()
        if mongodb_client.is_connected():
            try:
                mongodb_client.db.audit_logs.insert_one(dict(entry))
            except Exception:
                pass
        return entry

    def get_audit_logs(self, org_id, limit=100):
        if mongodb_client.is_connected():
            try:
                return list(
                    mongodb_client.db.audit_logs.find({"org_id": org_id}, {"_id": 0})
                    .sort("timestamp", -1)
                    .limit(limit)
                )
            except Exception:
                pass
        with self._lock:
            return [a for a in self.data["audit_logs"] if a.get("org_id") == org_id][:limit]


tenant_manager = TenantManager()
