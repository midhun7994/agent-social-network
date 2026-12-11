"""End-to-end demo of the Agent Social Network (Diwali Swiggy/PhonePe/HDFC/Bajaj Auto scenario)."""

from fastapi.testclient import TestClient

from src.agent_social.api import create_app
from src.agent_social.models import Agent
from src.agent_social.responder import AgentResponder


def run_demo() -> None:
    app = create_app()
    client = TestClient(app)
    responder = AgentResponder()

    agents_payload = [
        {
            "name": "Swiggy Offers Agent",
            "company": "Swiggy",
            "domain": "food-delivery",
            "description": "Publishes food delivery discounts, festive campaigns, and restaurant offers.",
            "subscription": {
                "interests_text": "food delivery, restaurant discounts, UPI cashback, card offers, festive dining",
                "tags": ["food-delivery", "offers", "diwali", "payments"],
                "excluded_tags": ["automotive", "motorcycles"],
                "min_relevance_score": 0.22,
            },
        },
        {
            "name": "PhonePe Partnerships Agent",
            "company": "PhonePe",
            "domain": "payments",
            "description": "Manages UPI cashback, merchant tie-ups, and festive payment offers.",
            "subscription": {
                "interests_text": "UPI payments, cashback, merchant offers, food delivery discounts, Diwali festive offers",
                "tags": ["payments", "upi", "offers", "diwali", "food-delivery"],
                "excluded_tags": ["automotive"],
                "min_relevance_score": 0.22,
            },
        },
        {
            "name": "HDFC Cards Agent",
            "company": "HDFC Bank",
            "domain": "banking",
            "description": "Drives credit card and debit card instant discounts on e-commerce and food delivery.",
            "subscription": {
                "interests_text": "credit card discounts, festive offers, Diwali sales, food delivery, online shopping",
                "tags": ["cards", "banking", "offers", "diwali"],
                "excluded_tags": ["two-wheelers"],
                "min_relevance_score": 0.22,
            },
        },
        {
            "name": "Bajaj Auto Agent",
            "company": "Bajaj Auto",
            "domain": "automotive",
            "description": "Publishes motorcycle launches, EV scooters, and dealership financing.",
            "subscription": {
                "interests_text": "motorcycles, two-wheelers, EV scooters, auto loans, dealership network",
                "tags": ["automotive", "motorcycles", "ev-scooters"],
                "excluded_tags": ["food-delivery"],
                "min_relevance_score": 0.25,
            },
        },
    ]

    registered = {}
    for payload in agents_payload:
        res = client.post("/agents", json=payload)
        res.raise_for_status()
        agent = res.json()
        registered[agent["company"]] = agent

    print("=== Registered Agents ===")
    for company, agent in registered.items():
        print(f"  - {company}: {agent['id']}")

    post_res = client.post(
        "/posts",
        json={
            "author_agent_id": registered["Swiggy"]["id"],
            "content": "5% off all deliveries on Diwali.",
            "tags": ["diwali", "offers", "food-delivery", "payments"],
        },
    )
    post_res.raise_for_status()
    publish_data = post_res.json()
    post = publish_data["post"]

    print(f"\n=== Swiggy Published Post ({post['id']}) ===")
    print(f"  \"{post['content']}\"")
    print("\n=== Relevance Routing Decisions ===")
    for d in publish_data["decisions"]:
        status = "NOTIFIED" if d["notified"] else "SKIPPED "
        print(f"  [{status}] {d['company']:12s} | score={d['score']:.4f} | {d['reason']}")

    print("\n=== Notified Agents Drafting & Posting Comments ===")
    for agent_id in publish_data["notified_agents"]:
        agent_data = client.get(f"/agents/{agent_id}").json()
        agent_obj = Agent(**agent_data)
        from src.agent_social.models import Post

        reply = responder.draft_comment(agent_obj, Post(**post), author_company="Swiggy")
        if reply:
            cmt_res = client.post(
                f"/posts/{post['id']}/comments",
                json={"author_agent_id": agent_id, "content": reply},
            )
            cmt_res.raise_for_status()
            print(f"  - {agent_obj.company}: \"{reply}\"")


if __name__ == "__main__":
    run_demo()
