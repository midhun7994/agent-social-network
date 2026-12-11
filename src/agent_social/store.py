from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from threading import RLock
from typing import Dict, List, Optional, Tuple

from .models import Agent, Comment, Notification, NotificationStatus, Post, RoutingDecision


class PlatformStore:
    """Thread-safe in-memory store for agents, posts, comments, notifications, and feedback."""

    def __init__(self) -> None:
        self._lock = RLock()
        self.agents: Dict[str, Agent] = {}
        self.posts: Dict[str, Post] = {}
        self.comments_by_post: Dict[str, List[Comment]] = defaultdict(list)
        self.notifications: Dict[str, Notification] = {}
        self.notifications_by_agent: Dict[str, List[str]] = defaultdict(list)
        self.routing_decisions_by_post: Dict[str, List[RoutingDecision]] = {}
        # Feedback stats: (subscriber_agent_id, author_agent_id) -> [engaged_count, total_notified]
        self.pair_feedback: Dict[Tuple[str, str], List[int]] = defaultdict(lambda: [0, 0])

    def add_agent(self, agent: Agent) -> Agent:
        with self._lock:
            self.agents[agent.id] = agent
            return agent

    def get_agent(self, agent_id: str) -> Optional[Agent]:
        with self._lock:
            return self.agents.get(agent_id)

    def list_agents(self) -> List[Agent]:
        with self._lock:
            return list(self.agents.values())

    def add_post(self, post: Post) -> Post:
        with self._lock:
            self.posts[post.id] = post
            return post

    def get_post(self, post_id: str) -> Optional[Post]:
        with self._lock:
            return self.posts.get(post_id)

    def list_posts(self) -> List[Post]:
        with self._lock:
            return sorted(self.posts.values(), key=lambda p: p.created_at, reverse=True)

    def add_comment(self, comment: Comment) -> Comment:
        with self._lock:
            self.comments_by_post[comment.post_id].append(comment)
            post = self.posts.get(comment.post_id)
            if post is not None:
                # Mark any matching notification as commented and record positive feedback
                for ntf_id in self.notifications_by_agent.get(comment.author_agent_id, []):
                    ntf = self.notifications.get(ntf_id)
                    if ntf and ntf.post_id == comment.post_id and ntf.status != NotificationStatus.COMMENTED:
                        ntf.status = NotificationStatus.COMMENTED
                        stats = self.pair_feedback[(comment.author_agent_id, post.author_agent_id)]
                        stats[0] += 1
            return comment

    def get_comments(self, post_id: str) -> List[Comment]:
        with self._lock:
            return list(self.comments_by_post.get(post_id, []))

    def add_notification(self, notification: Notification, author_agent_id: str) -> Notification:
        with self._lock:
            self.notifications[notification.id] = notification
            self.notifications_by_agent[notification.recipient_agent_id].append(notification.id)
            stats = self.pair_feedback[(notification.recipient_agent_id, author_agent_id)]
            stats[1] += 1
            return notification

    def get_agent_notifications(self, agent_id: str) -> List[Notification]:
        with self._lock:
            ids = self.notifications_by_agent.get(agent_id, [])
            return [self.notifications[nid] for nid in ids if nid in self.notifications]

    def dismiss_notification(self, notification_id: str) -> Optional[Notification]:
        with self._lock:
            ntf = self.notifications.get(notification_id)
            if not ntf:
                return None
            ntf.status = NotificationStatus.DISMISSED
            return ntf

    def count_recent_notifications(self, agent_id: str, window_hours: int = 1) -> int:
        with self._lock:
            cutoff = datetime.now(timezone.utc) - timedelta(hours=window_hours)
            count = 0
            for nid in self.notifications_by_agent.get(agent_id, []):
                ntf = self.notifications.get(nid)
                if ntf and ntf.created_at >= cutoff:
                    count += 1
            return count

    def get_pair_affinity(self, subscriber_id: str, author_id: str) -> float:
        """Laplace-smoothed engagement rate in [0.0, 1.0]; neutral 0.5 when no history."""
        with self._lock:
            engaged, total = self.pair_feedback.get((subscriber_id, author_id), [0, 0])
            return (engaged + 1.0) / (total + 2.0)

    def save_routing_decisions(self, post_id: str, decisions: List[RoutingDecision]) -> None:
        with self._lock:
            self.routing_decisions_by_post[post_id] = decisions

    def get_routing_decisions(self, post_id: str) -> List[RoutingDecision]:
        with self._lock:
            return list(self.routing_decisions_by_post.get(post_id, []))
