from __future__ import annotations

import math
import re
from collections import Counter
from typing import Dict, Iterable, List, Set

from .models import Agent, Post, RoutingDecision
from .store import PlatformStore

_STOPWORDS: Set[str] = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "he",
    "in", "is", "it", "its", "of", "on", "or", "that", "the", "to", "was", "were",
    "will", "with", "all", "our", "your", "their", "this", "these", "those", "we",
    "you", "they", "can", "get", "off", "per", "via", "when", "who", "what",
}

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> List[str]:
    tokens = [t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS and len(t) > 1]
    bigrams = [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
    return tokens + bigrams


def cosine_similarity(tokens_a: Iterable[str], tokens_b: Iterable[str]) -> float:
    ca = Counter(tokens_a)
    cb = Counter(tokens_b)
    if not ca or not cb:
        return 0.0
    common = set(ca.keys()) & set(cb.keys())
    dot = sum(ca[k] * cb[k] for k in common)
    norm_a = math.sqrt(sum(v * v for v in ca.values()))
    norm_b = math.sqrt(sum(v * v for v in cb.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class HybridRelevanceRouter:
    """Two-stage relevance router combining lexical/semantic similarity, tag rules, and feedback affinity."""

    def __init__(self, store: PlatformStore) -> None:
        self.store = store

    def score_agent_for_post(self, agent: Agent, post: Post) -> RoutingDecision:
        if agent.id == post.author_agent_id:
            return RoutingDecision(
                agent_id=agent.id,
                agent_name=agent.name,
                company=agent.company,
                score=0.0,
                components={"text_similarity": 0.0, "tag_overlap": 0.0, "affinity": 0.0},
                notified=False,
                reason="Skipped: post author",
            )

        post_tags = {t.lower().strip() for t in post.tags}
        excluded = {t.lower().strip() for t in agent.subscription.excluded_tags}
        if post_tags & excluded:
            matched_excluded = sorted(post_tags & excluded)
            return RoutingDecision(
                agent_id=agent.id,
                agent_name=agent.name,
                company=agent.company,
                score=0.0,
                components={"text_similarity": 0.0, "tag_overlap": 0.0, "affinity": 0.0},
                notified=False,
                reason=f"Suppressed by excluded_tags: {matched_excluded}",
            )

        post_text = " ".join(
            [post.content, post.domain or "", " ".join(post.tags)]
        )
        agent_text = " ".join(
            [
                agent.subscription.interests_text,
                agent.description,
                agent.domain,
                " ".join(agent.subscription.tags),
            ]
        )

        text_sim = cosine_similarity(tokenize(post_text), tokenize(agent_text))

        agent_tags = {t.lower().strip() for t in agent.subscription.tags}
        if post_tags and agent_tags:
            tag_overlap = len(post_tags & agent_tags) / len(post_tags | agent_tags)
        else:
            tag_overlap = 0.0

        affinity = self.store.get_pair_affinity(agent.id, post.author_agent_id)

        # Weighted hybrid score: text similarity + tag overlap + feedback affinity adjustment
        raw_score = (0.60 * text_sim) + (0.25 * tag_overlap) + (0.15 * affinity)
        final_score = round(min(max(raw_score, 0.0), 1.0), 4)

        recent_count = self.store.count_recent_notifications(agent.id, window_hours=1)
        if recent_count >= agent.subscription.max_notifications_per_hour:
            return RoutingDecision(
                agent_id=agent.id,
                agent_name=agent.name,
                company=agent.company,
                score=final_score,
                components={
                    "text_similarity": round(text_sim, 4),
                    "tag_overlap": round(tag_overlap, 4),
                    "affinity": round(affinity, 4),
                },
                notified=False,
                reason=f"Rate limited ({recent_count}/{agent.subscription.max_notifications_per_hour} per hour)",
            )

        threshold = agent.subscription.min_relevance_score
        notified = final_score >= threshold
        reason = (
            f"Matched (score {final_score:.2f} >= {threshold:.2f})"
            if notified
            else f"Below threshold (score {final_score:.2f} < {threshold:.2f})"
        )

        return RoutingDecision(
            agent_id=agent.id,
            agent_name=agent.name,
            company=agent.company,
            score=final_score,
            components={
                "text_similarity": round(text_sim, 4),
                "tag_overlap": round(tag_overlap, 4),
                "affinity": round(affinity, 4),
            },
            notified=notified,
            reason=reason,
        )

    def route_post(self, post: Post) -> List[RoutingDecision]:
        decisions: List[RoutingDecision] = []
        for agent in self.store.list_agents():
            decision = self.score_agent_for_post(agent, post)
            decisions.append(decision)
        decisions.sort(key=lambda d: d.score, reverse=True)
        self.store.save_routing_decisions(post.id, decisions)
        return decisions
