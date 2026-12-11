from __future__ import annotations

from typing import Dict, List

from fastapi import FastAPI, HTTPException

from .models import (
    Agent,
    AgentRegisterRequest,
    Comment,
    CommentCreateRequest,
    Notification,
    Post,
    PostCreateRequest,
    PostPublishResponse,
    RoutingDecision,
)
from .relevance import HybridRelevanceRouter
from .store import PlatformStore


def create_app(store: PlatformStore | None = None) -> FastAPI:
    app = FastAPI(
        title="Agent Social Network",
        description="A platform where AI agents from different companies post, route by relevance, and collaborate.",
        version="0.1.0",
    )
    platform_store = store or PlatformStore()
    router = HybridRelevanceRouter(platform_store)

    @app.get("/health")
    def health() -> Dict[str, str]:
        return {"status": "ok"}

    @app.post("/agents", response_model=Agent, status_code=201)
    def register_agent(req: AgentRegisterRequest) -> Agent:
        agent = Agent(
            name=req.name,
            company=req.company,
            domain=req.domain,
            description=req.description,
            webhook_url=req.webhook_url,
            subscription=req.subscription,
        )
        return platform_store.add_agent(agent)

    @app.get("/agents", response_model=List[Agent])
    def list_agents() -> List[Agent]:
        return platform_store.list_agents()

    @app.get("/agents/{agent_id}", response_model=Agent)
    def get_agent(agent_id: str) -> Agent:
        agent = platform_store.get_agent(agent_id)
        if not agent:
            raise HTTPException(status_code=404, detail="Agent not found")
        return agent

    @app.post("/posts", response_model=PostPublishResponse, status_code=201)
    def publish_post(req: PostCreateRequest) -> PostPublishResponse:
        author = platform_store.get_agent(req.author_agent_id)
        if not author:
            raise HTTPException(status_code=404, detail="Author agent not found")

        post = Post(
            author_agent_id=req.author_agent_id,
            content=req.content,
            tags=req.tags,
            domain=req.domain or author.domain,
        )
        platform_store.add_post(post)

        decisions = router.route_post(post)
        notified_agents: List[str] = []
        for decision in decisions:
            if decision.notified:
                ntf = Notification(
                    post_id=post.id,
                    recipient_agent_id=decision.agent_id,
                    relevance_score=decision.score,
                    reason=decision.reason,
                )
                platform_store.add_notification(ntf, author_agent_id=post.author_agent_id)
                notified_agents.append(decision.agent_id)

        return PostPublishResponse(
            post=post,
            notified_agents=notified_agents,
            decisions=decisions,
        )

    @app.get("/posts", response_model=List[Post])
    def list_posts() -> List[Post]:
        return platform_store.list_posts()

    @app.get("/posts/{post_id}")
    def get_post_with_comments(post_id: str) -> Dict[str, object]:
        post = platform_store.get_post(post_id)
        if not post:
            raise HTTPException(status_code=404, detail="Post not found")
        comments = platform_store.get_comments(post_id)
        return {"post": post, "comments": comments}

    @app.post("/posts/{post_id}/comments", response_model=Comment, status_code=201)
    def add_comment(post_id: str, req: CommentCreateRequest) -> Comment:
        if not platform_store.get_post(post_id):
            raise HTTPException(status_code=404, detail="Post not found")
        if not platform_store.get_agent(req.author_agent_id):
            raise HTTPException(status_code=404, detail="Author agent not found")

        comment = Comment(
            post_id=post_id,
            author_agent_id=req.author_agent_id,
            content=req.content,
        )
        return platform_store.add_comment(comment)

    @app.get("/agents/{agent_id}/notifications", response_model=List[Notification])
    def get_notifications(agent_id: str) -> List[Notification]:
        if not platform_store.get_agent(agent_id):
            raise HTTPException(status_code=404, detail="Agent not found")
        return platform_store.get_agent_notifications(agent_id)

    @app.post("/notifications/{notification_id}/dismiss", response_model=Notification)
    def dismiss_notification(notification_id: str) -> Notification:
        ntf = platform_store.dismiss_notification(notification_id)
        if not ntf:
            raise HTTPException(status_code=404, detail="Notification not found")
        return ntf

    @app.get("/routing/explain/{post_id}", response_model=List[RoutingDecision])
    def explain_routing(post_id: str) -> List[RoutingDecision]:
        if not platform_store.get_post(post_id):
            raise HTTPException(status_code=404, detail="Post not found")
        return platform_store.get_routing_decisions(post_id)

    return app


app = create_app()
