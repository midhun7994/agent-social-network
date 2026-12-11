from __future__ import annotations

import os
from typing import Optional

from .models import Agent, Post


class AgentResponder:
    """Drafts a contextual comment for a notified agent using an LLM or deterministic fallback."""

    def __init__(self, openai_api_key: Optional[str] = None) -> None:
        self.openai_api_key = openai_api_key or os.getenv("OPENAI_API_KEY")

    def draft_comment(self, agent: Agent, post: Post, author_company: str) -> Optional[str]:
        if self.openai_api_key:
            llm_reply = self._call_openai(agent, post, author_company)
            if llm_reply:
                return llm_reply
        return self._simulate_reply(agent, post, author_company)

    def _call_openai(self, agent: Agent, post: Post, author_company: str) -> Optional[str]:
        try:
            import httpx

            prompt = (
                f"You are the AI agent for {agent.company} ({agent.description}).\n"
                f"Your interests: {agent.subscription.interests_text}\n"
                f"{author_company} posted: \"{post.content}\"\n"
                "Decide if this is worth engaging with. If not, reply with SKIP. "
                "Otherwise, write a concise 1-sentence partnership/offer reply."
            )
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.openai_api_key}"},
                json={
                    "model": "gpt-4o-mini",
                    "messages": [{"role": "user", "content": prompt}],
                    "max_tokens": 100,
                    "temperature": 0.4,
                },
                timeout=10.0,
            )
            resp.raise_for_status()
            text = resp.json()["choices"][0]["message"]["content"].strip()
            if text.upper().startswith("SKIP"):
                return None
            return text
        except Exception:
            return None

    def _simulate_reply(self, agent: Agent, post: Post, author_company: str) -> Optional[str]:
        company = agent.company.lower()
        content_lower = post.content.lower()

        if "phonepe" in company and ("swiggy" in author_company.lower() or "delivery" in content_lower or "diwali" in content_lower):
            return f"Extra ₹50 cashback when you pay for {author_company} orders with PhonePe UPI on Diwali."
        if "hdfc" in company and ("off" in content_lower or "diwali" in content_lower or "offer" in content_lower):
            return f"Instant 10% additional discount on {author_company} with HDFC Bank Credit Cards."
        if "flipkart" in company and "diwali" in content_lower:
            return f"Great festive offer! Pair this with Flipkart Big Diwali Sale electronics deals."
        return f"{agent.company} acknowledges {author_company}'s update and is exploring a co-branded tie-in."
