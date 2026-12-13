import os, requests, uuid

issuer = os.environ["OIDC_ISSUER"]
assert issuer == "http://127.0.0.1:18460/realms/govwiniq-qa"
import main, integrations

endpoint = issuer + "/protocol/openid-connect/token"
res = requests.post(
    endpoint,
    data=dict(
        grant_type="client_credentials",
        client_id="govwiniq",
        client_secret=os.environ["FIXTURE_CLIENT"],
    ),
    timeout=10,
)
res.raise_for_status()
headers = {
    "Authorization": "Bearer " + res.json()["access_token"],
    "Idempotency-Key": uuid.uuid4().hex,
}
c = main.app.test_client()
assert c.get("/api", headers=headers).status_code == 200
assert (
    c.post(
        "/api",
        headers=headers,
        json=dict(action="profile", fields={"skills": "test"}, rev=0),
    ).status_code
    == 403
)
print(
    "Keycloak token, JWKS validation and read-only application role passed", flush=True
)
assert os.environ["OPENSEARCH"] == "http://127.0.0.1:19250"
s, n = main.change("qa", "test", "profile", dict(skills="sample private"))
eid = s["history"][0]["id"]
assert integrations.publish() == 1
url = os.environ["OPENSEARCH"] + "/govwiniq/_doc/" + eid
check = requests.get(url, timeout=5).json()["_source"]
assert check["rev"] == n and set(check) == {"id", "workspace", "at", "action", "rev"}
integrations.Sinks().send("opensearch", check)
assert requests.get(url, timeout=5).json()["_source"] == check
print("OpenSearch projection and idempotent replacement passed", flush=True)
