"""SQLAlchemy-backed community, goal roadmap, habit, and progress APIs.

Set DATABASE_URL to mysql+pymysql://... to use MySQL. The workspace defaults
to a local SQLite feature store so the modules work without MySQL credentials.
"""
import json
import os
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Optional

import httpx
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import (Boolean, Date, DateTime, Enum as SAEnum, ForeignKey,
                        Integer, String, Text as SAText, UniqueConstraint,
                        create_engine, select, text as sql_text)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

try:
    from .ollama_models import ranked_ollama_models
except ImportError:
    from ollama_models import ranked_ollama_models

router = APIRouter()
OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{Path(__file__).parent / 'carrier_features.db'}")
_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, pool_pre_ping=True, connect_args=_connect_args)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class PrivacyType(str, Enum):
    public = "public"
    private = "private"


class MemberRole(str, Enum):
    admin = "admin"
    member = "member"


class GoalStatus(str, Enum):
    active = "active"
    completed = "completed"


class Frequency(str, Enum):
    daily = "daily"
    weekly = "weekly"


def db_enum(enum_cls, name):
    return SAEnum(enum_cls, name=name, native_enum=False,
                  values_callable=lambda values: [v.value for v in values])


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[Optional[str]] = mapped_column(String(254), unique=True, nullable=True)
    qr_token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    profile_image: Mapped[Optional[str]] = mapped_column(SAText, nullable=True)
    profile_goals_json: Mapped[str] = mapped_column(SAText, default="[]")
    skills_json: Mapped[str] = mapped_column(SAText, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Group(Base):
    __tablename__ = "groups"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(120), index=True)
    description: Mapped[str] = mapped_column(String(1000), default="")
    privacy_type: Mapped[PrivacyType] = mapped_column(db_enum(PrivacyType, "privacy_type"))
    admin_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    members: Mapped[list["GroupMember"]] = relationship(back_populates="group", cascade="all, delete-orphan")


class GroupMember(Base):
    __tablename__ = "group_members"
    __table_args__ = (UniqueConstraint("group_id", "user_id", name="uq_group_member"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    group_id: Mapped[str] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[MemberRole] = mapped_column(db_enum(MemberRole, "member_role"), default=MemberRole.member)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    group: Mapped[Group] = relationship(back_populates="members")


class GroupMessage(Base):
    __tablename__ = "group_messages"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    group_id: Mapped[str] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    body: Mapped[str] = mapped_column(String(4000))
    image_data: Mapped[Optional[str]] = mapped_column(SAText, nullable=True)
    reply_to_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    message_type: Mapped[str] = mapped_column(String(16), default="text")
    upvotes: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)


class GroupJoinRequest(Base):
    __tablename__ = "group_join_requests"
    __table_args__ = (UniqueConstraint("group_id", "user_id", name="uq_group_join_request"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    group_id: Mapped[str] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class UserGoal(Base):
    __tablename__ = "user_goals"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    goal_title: Mapped[str] = mapped_column(String(180))
    target_category: Mapped[str] = mapped_column(String(100))
    target_date: Mapped[date] = mapped_column(Date)
    status: Mapped[GoalStatus] = mapped_column(db_enum(GoalStatus, "goal_status"), default=GoalStatus.active)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Roadmap(Base):
    __tablename__ = "roadmaps"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    goal_id: Mapped[str] = mapped_column(ForeignKey("user_goals.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    milestones: Mapped[list["RoadmapMilestone"]] = relationship(back_populates="roadmap", cascade="all, delete-orphan", order_by="RoadmapMilestone.position")


class RoadmapMilestone(Base):
    __tablename__ = "roadmap_milestones"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    roadmap_id: Mapped[str] = mapped_column(ForeignKey("roadmaps.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(180))
    detail: Mapped[str] = mapped_column(String(1200), default="")
    estimated_weeks: Mapped[int] = mapped_column(Integer, default=1)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    roadmap: Mapped[Roadmap] = relationship(back_populates="milestones")


class HabitLog(Base):
    __tablename__ = "habit_logs"
    __table_args__ = (UniqueConstraint("user_id", "habit_name", name="uq_user_habit"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    habit_name: Mapped[str] = mapped_column(String(160))
    frequency: Mapped[Frequency] = mapped_column(db_enum(Frequency, "habit_frequency"), default=Frequency.daily)
    streak_count: Mapped[int] = mapped_column(Integer, default=0)
    last_checked_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class HabitCheck(Base):
    __tablename__ = "habit_checks"
    __table_args__ = (UniqueConstraint("habit_id", "check_date", name="uq_habit_check_date"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    habit_id: Mapped[str] = mapped_column(ForeignKey("habit_logs.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    check_date: Mapped[date] = mapped_column(Date, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


Base.metadata.create_all(engine)

# The feature store predates community media/reply support. Keep local upgrades
# self-contained so existing SQLite databases can adopt the new columns.
if DATABASE_URL.startswith("sqlite"):
    with engine.begin() as connection:
        user_columns = {row[1] for row in connection.execute(sql_text("PRAGMA table_info(users)"))}
        for name, definition in {
            "profile_image": "TEXT",
            "profile_goals_json": "TEXT DEFAULT '[]'",
            "skills_json": "TEXT DEFAULT '[]'",
        }.items():
            if name not in user_columns:
                connection.execute(sql_text(f"ALTER TABLE users ADD COLUMN {name} {definition}"))
        columns = {row[1] for row in connection.execute(sql_text("PRAGMA table_info(group_messages)"))}
        for name, definition in {
            "image_data": "TEXT",
            "reply_to_id": "VARCHAR(36)",
            "message_type": "VARCHAR(16) DEFAULT 'text'",
            "upvotes": "INTEGER DEFAULT 0",
        }.items():
            if name not in columns:
                connection.execute(sql_text(f"ALTER TABLE group_messages ADD COLUMN {name} {definition}"))


def ensure_user(db: Session, user_id: str) -> User:
    user = db.get(User, user_id)
    if user:
        return user
    safe = re.sub(r"[^a-zA-Z0-9_.-]", "-", user_id)[:60] or uuid.uuid4().hex[:12]
    username = safe
    if db.scalar(select(User).where(User.username == username)):
        username = f"{safe}-{uuid.uuid4().hex[:6]}"
    user = User(id=user_id, username=username, display_name=username.replace("-", " ").title(), qr_token=uuid.uuid4().hex)
    db.add(user)
    db.flush()
    return user


def user_data(user: User):
    return {"id": user.id, "username": user.username, "display_name": user.display_name, "email": user.email}


def profile_data(db: Session, user: User):
    group_count = len(db.scalars(select(GroupMember.id).where(GroupMember.user_id == user.id)).all())
    post_count = len(db.scalars(select(GroupMessage.id).where(GroupMessage.user_id == user.id)).all())
    return {**user_data(user), "profile_image": user.profile_image,
            "goals": json.loads(user.profile_goals_json or "[]"),
            "skills": json.loads(user.skills_json or "[]"),
            "qr_payload": f"carriercompass://profile/{user.qr_token}",
            "group_count": group_count, "post_count": post_count,
            "headline": "Learning in public, one small step at a time."}


def is_admin(db: Session, group_id: str, user_id: str) -> bool:
    return db.scalar(select(GroupMember.id).where(GroupMember.group_id == group_id,
        GroupMember.user_id == user_id, GroupMember.role == MemberRole.admin)) is not None


class GroupCreate(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    description: str = Field(default="", max_length=1000)
    privacy_type: PrivacyType = PrivacyType.public
    admin_id: str = "demo-student"


class JoinGroup(BaseModel):
    user_id: str = "demo-student"


class GroupMessageCreate(BaseModel):
    user_id: str = "demo-student"
    body: str = Field(default="", max_length=4000)
    image_data: Optional[str] = Field(default=None, max_length=7_000_000)
    reply_to_id: Optional[str] = None


class AddGroupMember(BaseModel):
    actor_id: str = "demo-student"
    user_identifier: Optional[str] = None
    qr_token: Optional[str] = None


class JoinDecision(BaseModel):
    actor_id: str = "demo-student"
    decision: str


class GoalCreate(BaseModel):
    user_id: str = "demo-student"
    goal_title: str = Field(min_length=3, max_length=180)
    target_category: str = Field(min_length=2, max_length=100)
    target_date: date


class ProfileUpdate(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)
    goals: list[str] = Field(default_factory=list, max_length=12)
    skills: list[str] = Field(default_factory=list, max_length=20)
    profile_image: Optional[str] = Field(default=None, max_length=5_000_000)


class GenerateRoadmaps(BaseModel):
    user_id: str = "demo-student"


class MilestoneUpdate(BaseModel):
    user_id: str = "demo-student"
    completed: bool


class HabitCreate(BaseModel):
    user_id: str = "demo-student"
    habit_name: str = Field(min_length=2, max_length=160)
    frequency: Frequency = Frequency.daily


class HabitCheckRequest(BaseModel):
    user_id: str = "demo-student"
    check_date: date = Field(default_factory=date.today)
    completed: bool = True


def group_data(db: Session, group: Group, viewer_id: str):
    membership = db.scalar(select(GroupMember).where(GroupMember.group_id == group.id, GroupMember.user_id == viewer_id))
    pending = db.scalar(select(GroupJoinRequest).where(GroupJoinRequest.group_id == group.id,
        GroupJoinRequest.user_id == viewer_id, GroupJoinRequest.status == "pending"))
    return {"id": group.id, "name": group.name, "description": group.description,
        "privacy_type": group.privacy_type.value, "admin_id": group.admin_id,
        "created_at": group.created_at.isoformat(), "member_count": len(group.members),
        "qr_payload": f"carriercompass://group/{group.id}",
        "is_member": bool(membership), "role": membership.role.value if membership else None,
        "request_pending": bool(pending)}


@router.get("/api/communities/users")
def search_users(query: str = Query(min_length=1, max_length=100)):
    with SessionLocal() as db:
        pattern = f"%{query.strip()}%"
        users = db.scalars(select(User).where((User.username.ilike(pattern)) |
            (User.display_name.ilike(pattern)) | (User.email.ilike(pattern))).limit(20)).all()
        return {"users": [user_data(u) for u in users]}


@router.get("/api/profile/qr")
def profile_qr(user_id: str = "demo-student"):
    with SessionLocal.begin() as db:
        user = ensure_user(db, user_id)
        return {"user": profile_data(db, user), "qr_payload": f"carriercompass://profile/{user.qr_token}"}


@router.get("/api/profile/{user_id}")
def get_profile(user_id: str):
    with SessionLocal.begin() as db:
        user = db.get(User, user_id)
        if not user:
            raise HTTPException(404, "Profile not found")
        return {"profile": profile_data(db, user)}


@router.put("/api/profile/{user_id}")
def update_profile(user_id: str, request: ProfileUpdate):
    with SessionLocal.begin() as db:
        user = ensure_user(db, user_id)
        user.display_name = request.display_name.strip()
        user.profile_goals_json = json.dumps([item.strip() for item in request.goals if item.strip()][:12])
        user.skills_json = json.dumps([item.strip() for item in request.skills if item.strip()][:20])
        if request.profile_image is not None:
            user.profile_image = request.profile_image
        return {"profile": profile_data(db, user)}


@router.get("/api/communities/groups/{group_id}/qr")
def group_qr(group_id: str, user_id: str = "demo-student"):
    with SessionLocal() as db:
        group = db.get(Group, group_id)
        if not group:
            raise HTTPException(404, "Group not found")
        if not db.scalar(select(GroupMember.id).where(GroupMember.group_id == group_id, GroupMember.user_id == user_id)):
            raise HTTPException(403, "Only group members can view this invite QR")
        return {"group": {"id": group.id, "name": group.name, "description": group.description,
                          "member_count": len(group.members)},
                "qr_payload": f"carriercompass://group/{group.id}"}


@router.get("/api/communities/groups")
def list_groups(user_id: str = "demo-student"):
    with SessionLocal() as db:
        groups = db.scalars(select(Group).order_by(Group.created_at.desc())).unique().all()
        # Private groups remain discoverable by name/description so students can
        # request access; member details remain behind the membership check.
        return {"groups": [group_data(db, g, user_id) for g in groups]}


def group_message_data(message: GroupMessage, user: User):
    return {"id": message.id, "group_id": message.group_id, "user_id": message.user_id,
            "username": user.username, "display_name": user.display_name,
            "body": message.body, "image_data": message.image_data,
            "message_type": message.message_type, "reply_to_id": message.reply_to_id,
            "upvotes": message.upvotes or 0, "created_at": message.created_at.isoformat()}


@router.get("/api/communities/groups/{group_id}/messages")
def list_group_messages(group_id: str, user_id: str = "demo-student", limit: int = Query(default=100, ge=1, le=200)):
    with SessionLocal() as db:
        if not db.get(Group, group_id):
            raise HTTPException(404, "Group not found")
        if not db.scalar(select(GroupMember.id).where(GroupMember.group_id == group_id, GroupMember.user_id == user_id)):
            raise HTTPException(403, "Only group members can view messages")
        rows = db.execute(select(GroupMessage, User).join(User, User.id == GroupMessage.user_id)
            .where(GroupMessage.group_id == group_id).order_by(GroupMessage.created_at.desc()).limit(limit)).all()
        rows.reverse()
        return {"messages": [group_message_data(message, user) for message, user in rows]}


@router.post("/api/communities/groups/{group_id}/messages")
def create_group_message(group_id: str, req: GroupMessageCreate):
    body = req.body.strip()
    if not body and not req.image_data:
        raise HTTPException(422, "Add text or choose an image before posting")
    if req.image_data and not req.image_data.startswith("data:image/"):
        raise HTTPException(415, "Only image uploads are supported")
    with SessionLocal.begin() as db:
        if not db.get(Group, group_id):
            raise HTTPException(404, "Group not found")
        if not db.scalar(select(GroupMember.id).where(GroupMember.group_id == group_id, GroupMember.user_id == req.user_id)):
            raise HTTPException(403, "Only group members can send messages")
        if req.reply_to_id:
            reply = db.scalar(select(GroupMessage).where(GroupMessage.id == req.reply_to_id,
                GroupMessage.group_id == group_id))
            if not reply:
                raise HTTPException(404, "The message you are replying to no longer exists")
        user = db.get(User, req.user_id)
        message = GroupMessage(group_id=group_id, user_id=user.id, body=body,
            image_data=req.image_data, reply_to_id=req.reply_to_id,
            message_type="image" if req.image_data else "text")
        db.add(message)
        db.flush()
        return {"message": group_message_data(message, user)}


@router.post("/api/communities/groups/{group_id}/messages/{message_id}/vote")
def upvote_group_message(group_id: str, message_id: str, user_id: str = "demo-student"):
    with SessionLocal.begin() as db:
        if not db.scalar(select(GroupMember.id).where(GroupMember.group_id == group_id, GroupMember.user_id == user_id)):
            raise HTTPException(403, "Only group members can vote")
        item = db.scalar(select(GroupMessage).where(GroupMessage.id == message_id, GroupMessage.group_id == group_id))
        if not item:
            raise HTTPException(404, "Message not found")
        item.upvotes = (item.upvotes or 0) + 1
        return {"id": item.id, "upvotes": item.upvotes}


@router.post("/api/communities/groups")
def create_group(req: GroupCreate):
    with SessionLocal.begin() as db:
        admin = ensure_user(db, req.admin_id)
        group = Group(name=req.name.strip(), description=req.description.strip(), privacy_type=req.privacy_type, admin_id=admin.id)
        db.add(group)
        db.flush()
        db.add(GroupMember(group_id=group.id, user_id=admin.id, role=MemberRole.admin))
        db.flush()
        return group_data(db, group, admin.id)


@router.post("/api/communities/groups/{group_id}/join")
def join_group(group_id: str, req: JoinGroup):
    with SessionLocal.begin() as db:
        group = db.get(Group, group_id)
        if not group:
            raise HTTPException(404, "Group not found")
        user = ensure_user(db, req.user_id)
        existing = db.scalar(select(GroupMember).where(GroupMember.group_id == group_id, GroupMember.user_id == user.id))
        if existing:
            return {"status": "member", "group": group_data(db, group, user.id)}
        if group.privacy_type == PrivacyType.public:
            db.add(GroupMember(group_id=group_id, user_id=user.id, role=MemberRole.member))
            db.flush()
            return {"status": "joined", "group": group_data(db, group, user.id)}
        request = db.scalar(select(GroupJoinRequest).where(GroupJoinRequest.group_id == group_id, GroupJoinRequest.user_id == user.id))
        if not request:
            db.add(GroupJoinRequest(group_id=group_id, user_id=user.id))
        else:
            request.status = "pending"
        return {"status": "pending_approval"}


@router.get("/api/communities/groups/{group_id}/requests")
def list_join_requests(group_id: str, actor_id: str = "demo-student"):
    with SessionLocal() as db:
        if not is_admin(db, group_id, actor_id):
            raise HTTPException(403, "Only group admins can review requests")
        requests = db.scalars(select(GroupJoinRequest).where(GroupJoinRequest.group_id == group_id,
            GroupJoinRequest.status == "pending").order_by(GroupJoinRequest.requested_at)).all()
        return {"requests": [{"id": r.id, "user": user_data(db.get(User, r.user_id)),
                               "requested_at": r.requested_at.isoformat()} for r in requests]}


@router.post("/api/communities/groups/{group_id}/requests/{request_id}")
def decide_join_request(group_id: str, request_id: str, req: JoinDecision):
    if req.decision not in {"approve", "decline"}:
        raise HTTPException(422, "decision must be approve or decline")
    with SessionLocal.begin() as db:
        if not is_admin(db, group_id, req.actor_id):
            raise HTTPException(403, "Only group admins can review requests")
        item = db.scalar(select(GroupJoinRequest).where(GroupJoinRequest.id == request_id,
            GroupJoinRequest.group_id == group_id, GroupJoinRequest.status == "pending"))
        if not item:
            raise HTTPException(404, "Pending request not found")
        if req.decision == "approve":
            db.add(GroupMember(group_id=group_id, user_id=item.user_id, role=MemberRole.member))
        item.status = "approved" if req.decision == "approve" else "declined"
        return {"status": item.status}


@router.post("/api/communities/groups/{group_id}/members")
def add_group_member(group_id: str, req: AddGroupMember):
    with SessionLocal.begin() as db:
        group = db.get(Group, group_id)
        if not group:
            raise HTTPException(404, "Group not found")
        if not is_admin(db, group_id, req.actor_id):
            raise HTTPException(403, "Only group admins can add members")
        if req.qr_token:
            user = db.scalar(select(User).where(User.qr_token == req.qr_token))
        elif req.user_identifier:
            identifier = req.user_identifier.strip()
            user = db.scalar(select(User).where((User.username == identifier) | (User.email == identifier) |
                                               (User.display_name.ilike(identifier))))
        else:
            raise HTTPException(422, "Provide a username, name, email, or QR token")
        if not user:
            raise HTTPException(404, "User not found. Ask them to open CarrierCompass once to create their profile QR.")
        if not db.scalar(select(GroupMember.id).where(GroupMember.group_id == group_id, GroupMember.user_id == user.id)):
            db.add(GroupMember(group_id=group_id, user_id=user.id, role=MemberRole.member))
        return {"status": "added", "user": user_data(user)}


@router.get("/api/goals")
def list_goals(user_id: str = "demo-student"):
    with SessionLocal() as db:
        goals = db.scalars(select(UserGoal).where(UserGoal.user_id == user_id).order_by(UserGoal.target_date)).all()
        return {"goals": [{"id": g.id, "user_id": g.user_id, "goal_title": g.goal_title,
            "target_category": g.target_category, "target_date": g.target_date.isoformat(), "status": g.status.value,
            "created_at": g.created_at.isoformat()} for g in goals]}


@router.post("/api/goals")
def create_goal(req: GoalCreate):
    with SessionLocal.begin() as db:
        user = ensure_user(db, req.user_id)
        goal = UserGoal(user_id=user.id, goal_title=req.goal_title.strip(), target_category=req.target_category.strip(), target_date=req.target_date)
        db.add(goal)
        db.flush()
        return {"id": goal.id, "user_id": goal.user_id, "goal_title": goal.goal_title,
                "target_category": goal.target_category, "target_date": goal.target_date.isoformat(), "status": goal.status.value}


def roadmap_data(roadmap: Roadmap):
    return {"id": roadmap.id, "goal_id": roadmap.goal_id, "title": roadmap.title,
        "created_at": roadmap.created_at.isoformat(), "milestones": [{"id": m.id, "position": m.position,
            "title": m.title, "detail": m.detail, "estimated_weeks": m.estimated_weeks,
            "completed": m.completed, "completed_at": m.completed_at.isoformat() if m.completed_at else None}
            for m in roadmap.milestones]}


@router.get("/api/roadmaps")
def list_roadmaps(user_id: str = "demo-student"):
    with SessionLocal() as db:
        roads = db.scalars(select(Roadmap).where(Roadmap.user_id == user_id).order_by(Roadmap.created_at.desc())).unique().all()
        return {"roadmaps": [roadmap_data(r) for r in roads]}


@router.post("/api/roadmaps/generate")
async def generate_roadmaps(req: GenerateRoadmaps):
    with SessionLocal() as db:
        goals = db.scalars(select(UserGoal).where(UserGoal.user_id == req.user_id,
            UserGoal.status == GoalStatus.active).order_by(UserGoal.target_date)).all()
        goal_payload = [{"id": g.id, "title": g.goal_title, "category": g.target_category,
                         "target_date": g.target_date.isoformat()} for g in goals]
    if not goals:
        raise HTTPException(400, "Create at least one active goal before generating a roadmap")
    system = ("You are a practical career roadmap planner. Return only valid JSON with this exact shape: "
              '{"roadmaps":[{"goal_id":"...","milestones":[{"title":"...","detail":"...","estimated_weeks":1}]}]}. '
              "Create 4 to 8 ordered, achievable milestones per goal. Timeframes are integer weeks.")
    prompt = f"Create a chronological roadmap for all these goals, pacing each to its target date. Today is {date.today().isoformat()}. Goals: {json.dumps(goal_payload)}"
    generated = {}
    try:
        async with httpx.AsyncClient(timeout=120) as client:
            candidates = await ranked_ollama_models(client, OLLAMA_URL)
            for model_name in candidates:
                response = await client.post(f"{OLLAMA_URL}/api/chat", json={"model": model_name,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                    "stream": False, "keep_alive": -1, "options": {"temperature": 0.2, "num_ctx": 4096}})
                if response.is_error:
                    continue
                answer = response.json().get("message", {}).get("content", "")
                match = re.search(r"\{[\s\S]*\}", answer)
                if not match:
                    continue
                try:
                    data = json.loads(match.group(0))
                except json.JSONDecodeError:
                    continue
                generated = {item.get("goal_id"): item.get("milestones", []) for item in data.get("roadmaps", [])}
                if generated:
                    break
    except Exception as exc:
        raise HTTPException(502, "Could not generate a structured roadmap. Please try again shortly.") from exc
    if not generated:
        raise HTTPException(502, "Your assistant could not build a roadmap just now. Please try again shortly.")
    roads = []
    with SessionLocal.begin() as db:
        for goal in goals:
            milestones = generated.get(goal.id, [])
            if not milestones:
                continue
            road = Roadmap(user_id=req.user_id, goal_id=goal.id, title=goal.goal_title)
            db.add(road)
            db.flush()
            for position, milestone in enumerate(milestones[:12], start=1):
                db.add(RoadmapMilestone(roadmap_id=road.id, position=position,
                    title=str(milestone.get("title", f"Milestone {position}"))[:180],
                    detail=str(milestone.get("detail", ""))[:1200],
                    estimated_weeks=max(1, min(int(milestone.get("estimated_weeks", 1)), 52))))
            db.flush()
            roads.append(roadmap_data(road))
    if not roads:
        raise HTTPException(502, "The model did not return milestones for your goals. Try again or choose another local model.")
    return {"roadmaps": roads}


@router.patch("/api/roadmaps/milestones/{milestone_id}")
def update_milestone(milestone_id: str, req: MilestoneUpdate):
    with SessionLocal.begin() as db:
        milestone = db.get(RoadmapMilestone, milestone_id)
        if not milestone:
            raise HTTPException(404, "Milestone not found")
        road = db.get(Roadmap, milestone.roadmap_id)
        if road.user_id != req.user_id:
            raise HTTPException(403, "This roadmap belongs to another user")
        milestone.completed = req.completed
        milestone.completed_at = datetime.now(timezone.utc) if req.completed else None
        goal = db.get(UserGoal, road.goal_id)
        all_milestones = db.scalars(select(RoadmapMilestone).where(RoadmapMilestone.roadmap_id == road.id)).all()
        if goal and all_milestones and all(m.completed for m in all_milestones):
            goal.status = GoalStatus.completed
        elif goal and goal.status == GoalStatus.completed:
            goal.status = GoalStatus.active
        return {"id": milestone.id, "completed": milestone.completed, "goal_status": goal.status.value if goal else None}


@router.get("/api/habits")
def list_habits(user_id: str = "demo-student", days: int = Query(31, ge=1, le=366)):
    start = date.today() - timedelta(days=days - 1)
    with SessionLocal() as db:
        habits = db.scalars(select(HabitLog).where(HabitLog.user_id == user_id, HabitLog.active.is_(True)).order_by(HabitLog.created_at)).all()
        checks = db.scalars(select(HabitCheck).where(HabitCheck.user_id == user_id, HabitCheck.check_date >= start)).all()
        checks_by_habit: dict[str, list[str]] = {}
        for check in checks:
            checks_by_habit.setdefault(check.habit_id, []).append(check.check_date.isoformat())
        return {"habits": [{"id": h.id, "habit_name": h.habit_name, "frequency": h.frequency.value,
            "streak_count": h.streak_count, "last_checked_date": h.last_checked_date.isoformat() if h.last_checked_date else None,
            "checks": checks_by_habit.get(h.id, [])} for h in habits]}


@router.post("/api/habits")
def create_habit(req: HabitCreate):
    with SessionLocal.begin() as db:
        ensure_user(db, req.user_id)
        existing = db.scalar(select(HabitLog).where(HabitLog.user_id == req.user_id,
            HabitLog.habit_name.ilike(req.habit_name.strip())))
        if existing and existing.active:
            raise HTTPException(409, "You are already tracking that habit")
        if existing:
            existing.active = True
            existing.frequency = req.frequency
            return {"id": existing.id, "habit_name": existing.habit_name, "frequency": existing.frequency.value, "streak_count": existing.streak_count, "checks": []}
        habit = HabitLog(user_id=req.user_id, habit_name=req.habit_name.strip(), frequency=req.frequency)
        db.add(habit)
        db.flush()
        return {"id": habit.id, "habit_name": habit.habit_name, "frequency": habit.frequency.value, "streak_count": 0, "checks": []}


def update_streak(db: Session, habit: HabitLog):
    checks = db.scalars(select(HabitCheck.check_date).where(HabitCheck.habit_id == habit.id).order_by(HabitCheck.check_date.desc())).all()
    dates = set(checks)
    if not dates:
        habit.streak_count = 0
        habit.last_checked_date = None
        return
    last = max(dates)
    habit.last_checked_date = last
    if habit.frequency == Frequency.weekly:
        weeks = {d.isocalendar()[:2] for d in dates}
        week = last.isocalendar()[:2]
        count = 0
        while week in weeks:
            count += 1
            monday = date.fromisocalendar(week[0], week[1], 1) - timedelta(days=7)
            week = monday.isocalendar()[:2]
        habit.streak_count = count
        return
    day = date.today() if date.today() in dates else last
    count = 0
    while day in dates:
        count += 1
        day -= timedelta(days=1)
    habit.streak_count = count


@router.put("/api/habits/{habit_id}/check")
def check_habit(habit_id: str, req: HabitCheckRequest):
    with SessionLocal.begin() as db:
        habit = db.get(HabitLog, habit_id)
        if not habit or habit.user_id != req.user_id:
            raise HTTPException(404, "Habit not found")
        check = db.scalar(select(HabitCheck).where(HabitCheck.habit_id == habit.id, HabitCheck.check_date == req.check_date))
        if req.completed and not check:
            db.add(HabitCheck(habit_id=habit.id, user_id=req.user_id, check_date=req.check_date))
        elif not req.completed and check:
            db.delete(check)
        db.flush()
        update_streak(db, habit)
        return {"habit_id": habit.id, "check_date": req.check_date.isoformat(), "completed": req.completed,
                "streak_count": habit.streak_count, "last_checked_date": habit.last_checked_date.isoformat() if habit.last_checked_date else None}


@router.delete("/api/habits/{habit_id}")
def delete_habit(habit_id: str, user_id: str = "demo-student"):
    with SessionLocal.begin() as db:
        habit = db.get(HabitLog, habit_id)
        if not habit or habit.user_id != user_id:
            raise HTTPException(404, "Habit not found")
        habit.active = False
        return {"status": "archived", "habit_id": habit_id}


async def build_recommendations(db: Session, user_id: str, goals, habits, milestones):
    suggestions = []
    if goals and not milestones:
        suggestions.append("You have active goals but no roadmaps yet. Generate a step-by-step plan for your next goal.")
    today = date.today()
    for habit in habits:
        if habit.frequency == Frequency.daily:
            last = habit.last_checked_date
            gap = (today - last).days if last else 99
            if gap >= 2:
                suggestions.append(f"You missed “{habit.habit_name}” for {min(gap, 7)} days. Try a 10-minute version today to restart gently.")
        elif habit.last_checked_date and (today - habit.last_checked_date).days >= 14:
            suggestions.append(f"Your weekly habit “{habit.habit_name}” has been quiet for two weeks. Schedule one small session this week.")
    overdue = [m for m in milestones if not m.completed and m.estimated_weeks >= 2]
    if overdue:
        suggestions.append(f"Your roadmap has {len(overdue)} open milestones. Break “{overdue[0].title}” into one 20-minute task today.")
    if not suggestions:
        suggestions.append("Your habits and goals are moving together. Choose one focused 25-minute session to keep your momentum.")
    # Local Ollama may sharpen the rule-based cues; useful defaults are retained
    # whenever the model is offline or returns malformed output.
    context = {"goals": [g.goal_title for g in goals], "habits": [{"name": h.habit_name,
        "streak": h.streak_count, "last_checked": h.last_checked_date.isoformat() if h.last_checked_date else None} for h in habits],
        "milestones_open": [m.title for m in milestones if not m.completed], "signals": suggestions[:4]}
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            candidates = await ranked_ollama_models(client, OLLAMA_URL)
            for model_name in candidates:
                response = await client.post(f"{OLLAMA_URL}/api/chat", json={"model": model_name, "stream": False,
                    "messages": [{"role": "system", "content": "Return one short, kind, actionable study recommendation as plain text. Do not shame the student."},
                                 {"role": "user", "content": json.dumps(context)}], "options": {"num_predict": 100, "temperature": 0.4}})
                if response.is_success:
                    text = response.json().get("message", {}).get("content", "").strip()
                    if text and len(text) < 500:
                        suggestions.insert(0, text)
                        break
    except Exception:
        pass
    return suggestions[:4]


@router.get("/api/analytics/progress")
async def progress_analytics(user_id: str = "demo-student"):
    today = date.today()
    start = today - timedelta(days=29)
    with SessionLocal() as db:
        goals = db.scalars(select(UserGoal).where(UserGoal.user_id == user_id)).all()
        habits = db.scalars(select(HabitLog).where(HabitLog.user_id == user_id, HabitLog.active.is_(True))).all()
        roads = db.scalars(select(Roadmap).where(Roadmap.user_id == user_id)).unique().all()
        milestones = [m for r in roads for m in r.milestones]
        checks = db.scalars(select(HabitCheck).where(HabitCheck.user_id == user_id, HabitCheck.check_date >= start)).all()
        all_memberships = db.scalars(select(GroupMember).where(GroupMember.user_id == user_id)).all()
        completed_goals = sum(g.status == GoalStatus.completed for g in goals)
        completed_milestones = [m for m in milestones if m.completed]
        goal_score = round(100 * completed_goals / len(goals)) if goals else 0
        expected = sum(7 if h.frequency == Frequency.daily else 1 for h in habits)
        habit_score = round(100 * min(len(checks) / (expected * 4), 1)) if expected else 0
        active_streak = max((h.streak_count for h in habits), default=0)
        by_day: dict[date, dict] = {}
        for offset in range(30):
            day = start + timedelta(days=offset)
            by_day[day] = {"date": day.isoformat(), "day": day.strftime("%b %d"), "habit_checks": 0, "milestones": 0, "goals": 0}
        for check in checks:
            by_day.setdefault(check.check_date, {"date": check.check_date.isoformat(), "day": check.check_date.strftime("%b %d"), "habit_checks": 0, "milestones": 0, "goals": 0})["habit_checks"] += 1
        for milestone in completed_milestones:
            if milestone.completed_at:
                day = milestone.completed_at.date()
                if day >= start:
                    by_day.setdefault(day, {"date": day.isoformat(), "day": day.strftime("%b %d"), "habit_checks": 0, "milestones": 0, "goals": 0})["milestones"] += 1
        membership_count = len(all_memberships)
        recommendations = await build_recommendations(db, user_id, goals, habits, milestones)
        return {"summary": {"goals_total": len(goals), "goals_completed": completed_goals,
            "goal_completion_percent": goal_score, "habit_consistency_percent": habit_score,
            "active_streak_days": active_streak, "habits_tracked": len(habits),
            "milestones_total": len(milestones), "milestones_completed": len(completed_milestones),
            "community_groups": membership_count},
            "timeline": [by_day[k] for k in sorted(by_day)],
            "recommendations": recommendations,
            "goal_breakdown": [{"id": g.id, "title": g.goal_title, "category": g.target_category,
                "status": g.status.value, "target_date": g.target_date.isoformat()} for g in goals]}


@router.get("/api/communities/groups/{group_id}/members")
def list_group_members(group_id: str, user_id: str = "demo-student"):
    with SessionLocal() as db:
        if not db.get(Group, group_id):
            raise HTTPException(404, "Group not found")
        allowed = db.scalar(select(GroupMember.id).where(GroupMember.group_id == group_id, GroupMember.user_id == user_id))
        if not allowed:
            raise HTTPException(403, "Join the group to view its members")
        members = db.scalars(select(GroupMember).where(GroupMember.group_id == group_id).order_by(GroupMember.joined_at)).all()
        return {"members": [{**user_data(db.get(User, m.user_id)), "role": m.role.value,
                               "joined_at": m.joined_at.isoformat()} for m in members]}
