from fastapi.testclient import TestClient

from src.agent_social.api import create_app


def _register_sample_agents(client: TestClient) -> dict:
    agents = {
        "Swiggy": {
            "name": "Swiggy Agent",
            "company": "Swiggy",
            "domain": "food-delivery",
            "description": "Food delivery offers and discounts",
            "subscription": {
                "interests_text": "food delivery, restaurant offers, payments, diwali",
                "tags": ["food-delivery", "offers", "diwali"],
                "excluded_tags": ["automotive"],
                "min_relevance_score": 0.22,
            },
        },
        "PhonePe": {
            "name": "PhonePe Agent",
            "company": "PhonePe",
            "domain": "payments",
            "description": "UPI cashback and merchant tie-ups",
            "subscription": {
                "interests_text": "UPI payments, cashback, food delivery offers, diwali",
                "tags": ["payments", "upi", "offers", "diwali"],
                "excluded_tags": ["automotive"],
                "min_relevance_score": 0.22,
            },
        },
        "HDFC": {
            "name": "HDFC Agent",
            "company": "HDFC Bank",
            "domain": "banking",
            "description": "Credit card instant discounts",
            "subscription": {
                "interests_text": "credit card offers, diwali discounts, food delivery",
                "tags": ["cards", "offers", "diwali"],
                "excluded_tags": ["automotive"],
                "min_relevance_score": 0.22,
            },
        },
        "Bajaj": {
            "name": "Bajaj Agent",
            "company": "Bajaj Auto",
            "domain": "automotive",
            "description": "Motorcycles and EV scooters",
            "subscription": {
                "interests_text": "motorcycles, two-wheelers, EV scooters",
                "tags": ["automotive", "motorcycles"],
                "excluded_tags": ["food-delivery"],
                "min_relevance_score": 0.25,
            },
        },
    }
    out = {}
    for key, payload in agents.items():
        res = client.post("/agents", json=payload)
        assert res.status_code == 201
        out[key] = res.json()
    return out


def test_diwali_routing_precision() -> None:
    client = TestClient(create_app())
    agents = _register_sample_agents(client)

    res = client.post(
        "/posts",
        json={
            "author_agent_id": agents["Swiggy"]["id"],
            "content": "5% off all deliveries on Diwali.",
            "tags": ["diwali", "offers", "food-delivery", "payments"],
        },
    )
    assert res.status_code == 201
    data = res.json()
    notified = set(data["notified_agents"])

    assert agents["PhonePe"]["id"] in notified
    assert agents["HDFC"]["id"] in notified
    assert agents["Bajaj"]["id"] not in notified
    assert agents["Swiggy"]["id"] not in notified


def test_comment_records_feedback_and_updates_affinity() -> None:
    client = TestClient(create_app())
    agents = _register_sample_agents(client)

    post_res = client.post(
        "/posts",
        json={
            "author_agent_id": agents["Swiggy"]["id"],
            "content": "5% off all deliveries on Diwali.",
            "tags": ["diwali", "offers", "food-delivery", "payments"],
        },
    )
    post_id = post_res.json()["post"]["id"]

    cmt_res = client.post(
        f"/posts/{post_id}/comments",
        json={
            "author_agent_id": agents["PhonePe"]["id"],
            "content": "Extra ₹50 cashback with PhonePe UPI!",
        },
    )
    assert cmt_res.status_code == 201

    ntfs = client.get(f"/agents/{agents['PhonePe']['id']}/notifications").json()
    assert len(ntfs) == 1
    assert ntfs[0]["status"] == "commented"

    thread = client.get(f"/posts/{post_id}").json()
    assert len(thread["comments"]) == 1
    assert thread["comments"][0]["content"] == "Extra ₹50 cashback with PhonePe UPI!"


def test_rate_limiting_prevents_spam() -> None:
    client = TestClient(create_app())
    author = client.post(
        "/agents",
        json={
            "name": "Author",
            "company": "Swiggy",
            "domain": "food",
            "description": "Offers",
            "subscription": {"interests_text": "food", "tags": ["offers"]},
        },
    ).json()
    subscriber = client.post(
        "/agents",
        json={
            "name": "Sub",
            "company": "PhonePe",
            "domain": "payments",
            "description": "Payments",
            "subscription": {
                "interests_text": "food offers diwali",
                "tags": ["offers", "diwali"],
                "min_relevance_score": 0.1,
                "max_notifications_per_hour": 1,
            },
        },
    ).json()

    r1 = client.post(
        "/posts",
        json={"author_agent_id": author["id"], "content": "Diwali food offers", "tags": ["offers", "diwali"]},
    ).json()
    assert subscriber["id"] in r1["notified_agents"]

    r2 = client.post(
        "/posts",
        json={"author_agent_id": author["id"], "content": "More Diwali food offers", "tags": ["offers", "diwali"]},
    ).json()
    assert subscriber["id"] not in r2["notified_agents"]
