from __future__ import annotations

import json
import subprocess
from typing import Any

import report_parser.client as client_module
from report_parser import LLMConfig, SshCurlLLMClient


def test_ssh_curl_client_posts_ollama_generate_body(monkeypatch: Any) -> None:
    captured: dict[str, Any] = {}

    def fake_run(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        captured["args"] = args
        captured["kwargs"] = kwargs
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=0,
            stdout=json.dumps({"response": "yes"}),
            stderr="",
        )

    monkeypatch.setattr(client_module.subprocess, "run", fake_run)
    config = LLMConfig(
        provider="ollama",
        transport="ssh-curl",
        ssh_host="gs-02",
        base_url="http://172.16.255.22:11434",
        endpoint_path="/api/generate",
        model="gemma4:e2b",
        response_format_mode="none",
    )

    completion = SshCurlLLMClient(config).complete(
        system_prompt="",
        user_prompt="Enthält der Befund eine läsion?.\n\nBefund:\nPolyp.",
        response_schema={},
    )

    command = captured["args"][0]
    payload = json.loads(captured["kwargs"]["input"])
    assert command[0:2] == ["ssh", "gs-02"]
    assert "curl -sS -X POST http://172.16.255.22:11434/api/generate" in command[2]
    assert "--data-binary @-" in command[2]
    assert payload == {
        "model": "gemma4:e2b",
        "stream": False,
        "prompt": "Enthält der Befund eine läsion?.\n\nBefund:\nPolyp.",
        "options": {"temperature": 0.0},
    }
    assert completion.content == "yes"
