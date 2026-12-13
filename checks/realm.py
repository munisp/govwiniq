"""Disposable Keycloak client and realm for the loopback integration drill only."""

import json, os

client = os.environ["FIXTURE_CLIENT"]


def mapper(name, kind, config):
    return dict(
        name=name,
        protocol="openid-connect",
        protocolMapper="oidc-" + kind + "-mapper",
        config={"access.token.claim": "true", **config},
    )


mappers = [mapper("audience", "audience", {"included.client.audience": "govwiniq"})]
for name, value in [("tenant", "qa"), ("resource_access.govwiniq.roles", '["reader"]')]:
    mappers.append(
        mapper(
            name,
            "hardcoded-claim",
            {
                "claim.name": name,
                "claim.value": value,
                "jsonType.label": "JSON" if value.startswith("[") else "String",
            },
        )
    )
print(
    json.dumps(
        dict(
            realm="govwiniq-qa",
            enabled=True,
            clients=[
                dict(
                    clientId="govwiniq",
                    secret=client,
                    enabled=True,
                    serviceAccountsEnabled=True,
                    standardFlowEnabled=False,
                    directAccessGrantsEnabled=False,
                    publicClient=False,
                    protocol="openid-connect",
                    protocolMappers=mappers,
                )
            ],
        )
    )
)
