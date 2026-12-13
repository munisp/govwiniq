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
                if c["name"] == "advisor" and "deploy/qwen-private.yaml" in args:
                    assert any(m["name"] == "trust" for m in c["volumeMounts"])
                if c["name"] == "inference":
                    assert "nvidia.com/gpu" in c["resources"]["limits"]
                    assert x["spec"]["template"]["spec"]["nodeSelector"]["govwiniq-pool"] == "inference"
        print("PASS", schedule, len(docs))
