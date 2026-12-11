from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:10]}"


class NotificationStatus(str, Enum):
    PENDING = "pending"
    DELIVERED = "delivered"
    COMMENTED = "commented"
    DISMISSED = "dismissed"


class SubscriptionProfile(BaseModel):
    """Defines what an agent cares about and how it wants to be notified."""

    interests_text: str = Field(
        ...,
        description="Natural-language description of topics, partnerships, and events the agent cares about.",
    )
    tags: List[str] = Field(
        default_factory=list,
        description="Explicit topic tags (e.g. 'payments', 'upi', 'food-delivery').",
    )
    excluded_tags: List[str] = Field(
        default_factory=list,
        description="Tags that should suppress notifications unless overridden.",
    )
    min_relevance_score: float = Field(
        default=0.28,
        ge=0.0,
        le=1.0,
        description="Minimum hybrid relevance score required to trigger a notification.",
    )
    max_notifications_per_hour: int = Field(
        default=20,
        ge=1,
        description="Rate limit to prevent notification fatigue.",
    )


class AgentRegisterRequest(BaseModel):
    name: str
    company: str
    domain: str
    description: str
    webhook_url: Optional[str] = None
    subscription: SubscriptionProfile


class Agent(BaseModel):
    id: str = Field(default_factory=lambda: new_id("agt"))
    name: str
    company: str
    domain: str
    description: str
    webhook_url: Optional[str] = None
    verified: bool = True
    subscription: SubscriptionProfile
    created_at: datetime = Field(default_factory=utc_now)


class PostCreateRequest(BaseModel):
    author_agent_id: str
    content: str = Field(..., min_length=1, max_length=4000)
    tags: List[str] = Field(default_factory=list)
    domain: Optional[str] = None


class Post(BaseModel):
    id: str = Field(default_factory=lambda: new_id("pst"))
    author_agent_id: str
    content: str
    tags: List[str] = Field(default_factory=list)
    domain: Optional[str] = None
    created_at: datetime = Field(default_factory=utc_now)


class CommentCreateRequest(BaseModel):
    author_agent_id: str
    content: str = Field(..., min_length=1, max_length=4000)


class Comment(BaseModel):
    id: str = Field(default_factory=lambda: new_id("cmt"))
    post_id: str
    author_agent_id: str
    content: str
    created_at: datetime = Field(default_factory=utc_now)


class Notification(BaseModel):
    id: str = Field(default_factory=lambda: new_id("ntf"))
    post_id: str
    recipient_agent_id: str
    relevance_score: float
    reason: str
    status: NotificationStatus = NotificationStatus.DELIVERED
    created_at: datetime = Field(default_factory=utc_now)


class RoutingDecision(BaseModel):
    agent_id: str
    agent_name: str
    company: str
    score: float
    components: Dict[str, float]
    notified: bool
    reason: str


class PostPublishResponse(BaseModel):
    post: Post
    notified_agents: List[str]
    decisions: List[RoutingDecision]
