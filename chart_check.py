"""Offline staging checks with synthetic image reference. No cluster changes."""

import yaml, subprocess, kubernetes_validate as k


def render(*args):
    return [
        x
        for x in yaml.safe_load_all(
            subprocess.check_output(["helm", "template", "govwiniq", "chart", *args])
        )
        if x
    ]


staging = ["-f", "deploy/staging.yaml"]
for schedule in ("temporal", "cron"):
    for args in (
        [],
        ["--set", "outbox=true"],
        staging,
        staging + ["-f", "deploy/models.yaml"],
        staging
        + [
            "-f",
            "deploy/qwen-private.yaml",
            "--set-string",
            "fluvioConfigSecret=fixture-fluvio,localQwen.dedicatedPool=true",
            "--set-string",
            "localQwen.image=example.invalid/vllm@sha256:" + "0" * 64,
        ],
    ):
        docs = render(*args, "--set", "scheduler=" + schedule)
        for x in docs:
            if x["kind"] not in ["ApisixRoute", "ApisixTls", "Component"]:
                k.validate(x, "1.32.0", strict=True)
            if x["kind"] == "Deployment":
                c = x["spec"]["template"]["spec"]["containers"][0]
                assert ("govwiniq-model-keys" in str(c.get("envFrom"))) == (
                    c["name"] == "advisor"
                )
                assert ("govwiniq-interview-keys" in str(c.get("envFrom"))) == (
                    c["name"] == "api"
                    and any("govwiniq-models" in str(v) for v in c.get("envFrom", []))
                )
                if (
                    c["name"] in ("advisor", "api")
                    and "deploy/qwen-private.yaml" in args
                ):
                    assert any(m["name"] == "trust" for m in c["volumeMounts"])
                if c["name"] == "inference":
                    assert "nvidia.com/gpu" in c["resources"]["limits"]
                    assert (
                        x["spec"]["template"]["spec"]["nodeSelector"]["govwiniq-pool"]
                        == "inference"
                    )
        if "deploy/qwen-private.yaml" in args:
            policy = next(
                d
                for d in docs
                if d["kind"] == "NetworkPolicy"
                and d["spec"]["podSelector"]["matchLabels"].get("role") == "inference"
            )
            assert {
                s["podSelector"]["matchLabels"]["role"]
                for s in policy["spec"]["ingress"][0]["from"]
            } == {"advisor", "api"}
        print("PASS", schedule, len(docs))

prod = [
    "-f",
    "deploy/production.yaml",
    "--set-string",
    "image=registry.example.org/govwiniq@sha256:"
    + "a" * 64
    + ",hostname=pilot.example.org,qwenURL=https://model.example.org/v1,ergoURL=https://provider.example.org/v1,qwenTenants=test,ergoTenants=test",
]
docs = render(*prod)
for x in docs:
    if x["kind"] not in ["ApisixRoute", "ApisixTls", "Component"]:
        k.validate(x, "1.32.0", strict=True)
assert {d["metadata"]["name"] for d in docs if d["kind"] == "Deployment"} == {
    "govwiniq-" + v for v in ("api", "consumer", "advisor", "outbox", "worker")
}
for invalid in [
    "dapr=false",
    "consumer=false",
    "interviewSecret=govwiniq-model-keys",
    "ergoTenants=",
]:
    assert (
        subprocess.run(
            [
                "helm",
                "template",
                "govwiniq",
                "chart",
                *prod,
                "--set-string" if invalid.startswith("ergo") else "--set",
                invalid,
            ],
            capture_output=True,
        ).returncode
        != 0
    )
print("PASS production roles and missing configuration checks")
