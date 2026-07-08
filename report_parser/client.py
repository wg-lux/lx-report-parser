from __future__ import annotations

import json
import os
import shlex
import subprocess
import urllib.error
import urllib.request
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, SecretStr


LLMProvider = Literal["ollama", "openai-compatible"]
LLMTransport = Literal["http", "ssh-curl"]
ResponseFormatMode = Literal["none", "json_object", "json_schema"]


class LLMConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: LLMProvider = "ollama"
    transport: LLMTransport = "http"
    base_url: str = "http://localhost:11434"
    model: str = "llama3.1"
    ssh_host: str | None = None
    api_key: SecretStr | str | None = None
    api_key_env: str | None = None
    endpoint_path: str | None = None
    timeout_seconds: float = Field(default=60.0, gt=0)
    temperature: float = Field(default=0.0, ge=0.0)
    max_tokens: int | None = Field(default=None, gt=0)
    response_format_mode: ResponseFormatMode = "json_schema"
    extra_headers: dict[str, str] = Field(default_factory=dict)
    extra_body: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_env(cls) -> "LLMConfig":
        api_key = os.environ.get("REPORT_PARSER_LLM_API_KEY") or os.environ.get(
            "OPENAI_API_KEY"
        )
        return cls(
            provider=os.environ.get("REPORT_PARSER_LLM_PROVIDER", "ollama"),
            transport=os.environ.get("REPORT_PARSER_LLM_TRANSPORT", "http"),
            base_url=os.environ.get(
                "REPORT_PARSER_LLM_BASE_URL", "http://localhost:11434"
            ),
            model=os.environ.get("REPORT_PARSER_LLM_MODEL", "llama3.1"),
            ssh_host=os.environ.get("REPORT_PARSER_LLM_SSH_HOST") or None,
            api_key=api_key,
            endpoint_path=os.environ.get("REPORT_PARSER_LLM_ENDPOINT_PATH") or None,
        )

    def resolved_endpoint(self) -> str:
        path = self.endpoint_path
        if path is None:
            path = "/api/chat" if self.provider == "ollama" else "/v1/chat/completions"
        if not path.startswith("/"):
            path = f"/{path}"
        return f"{self.base_url.rstrip('/')}{path}"

    def resolved_api_key(self) -> str | None:
        if self.api_key_env:
            env_value = os.environ.get(self.api_key_env)
            if env_value:
                return env_value
        if self.api_key is None:
            return None
        if isinstance(self.api_key, SecretStr):
            return self.api_key.get_secret_value()
        return self.api_key


class LLMCompletion(BaseModel):
    model_config = ConfigDict(extra="ignore")

    content: str
    provider: str
    model: str
    endpoint: str
    response_id: str | None = None
    usage: dict[str, Any] | None = None
    raw_response: dict[str, Any] | None = None


class LLMClient(Protocol):
    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any],
    ) -> LLMCompletion: ...


class HttpLLMClient:
    def __init__(self, config: LLMConfig):
        self.config = config

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any],
    ) -> LLMCompletion:
        endpoint = self.config.resolved_endpoint()
        body = self._build_request_body(system_prompt, user_prompt, response_schema)
        headers = self._build_headers()

        request = urllib.request.Request(
            endpoint,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )

        try:
            with urllib.request.urlopen(
                request, timeout=self.config.timeout_seconds
            ) as response:
                response_payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"LLM API request failed with HTTP {exc.code}: {detail}"
            ) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"LLM API request failed: {exc.reason}") from exc

        content = self._extract_content(response_payload)
        usage = response_payload.get("usage")
        response_id = response_payload.get("id")

        return LLMCompletion(
            content=content,
            provider=self.config.provider,
            model=self.config.model,
            endpoint=endpoint,
            response_id=response_id,
            usage=usage if isinstance(usage, dict) else None,
            raw_response=response_payload,
        )

    def _build_headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            **self.config.extra_headers,
        }
        api_key = self.config.resolved_api_key()
        if api_key:
            headers.setdefault("Authorization", f"Bearer {api_key}")
        return headers

    def _build_request_body(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any],
    ) -> dict[str, Any]:
        if self.config.provider == "ollama":
            if self._uses_ollama_generate_endpoint():
                prompt = "\n\n".join(
                    part.strip()
                    for part in (system_prompt, user_prompt)
                    if part.strip()
                )
                body = {
                    "model": self.config.model,
                    "stream": False,
                    "prompt": prompt,
                    "options": {"temperature": self.config.temperature},
                }
                if self.config.response_format_mode == "json_schema":
                    body["format"] = response_schema
                elif self.config.response_format_mode == "json_object":
                    body["format"] = "json"
                body.update(self.config.extra_body)
                return body

            body: dict[str, Any] = {
                "model": self.config.model,
                "stream": False,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "options": {"temperature": self.config.temperature},
            }
            if self.config.response_format_mode == "json_schema":
                body["format"] = response_schema
            elif self.config.response_format_mode == "json_object":
                body["format"] = "json"
            body.update(self.config.extra_body)
            return body

        body = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": self.config.temperature,
        }
        if self.config.max_tokens is not None:
            body["max_tokens"] = self.config.max_tokens
        if self.config.response_format_mode == "json_schema":
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "ReportParseResult",
                    "schema": response_schema,
                    "strict": False,
                },
            }
        elif self.config.response_format_mode == "json_object":
            body["response_format"] = {"type": "json_object"}
        body.update(self.config.extra_body)
        return body

    def _extract_content(self, response_payload: dict[str, Any]) -> str:
        if self.config.provider == "ollama":
            message = response_payload.get("message")
            if isinstance(message, dict) and isinstance(message.get("content"), str):
                return message["content"]
            if isinstance(response_payload.get("response"), str):
                return response_payload["response"]
            raise RuntimeError("Ollama response did not contain message.content")

        choices = response_payload.get("choices")
        if isinstance(choices, list) and choices:
            message = (
                choices[0].get("message") if isinstance(choices[0], dict) else None
            )
            if isinstance(message, dict) and isinstance(message.get("content"), str):
                return message["content"]
        raise RuntimeError(
            "OpenAI-compatible response did not contain choices[0].message.content"
        )

    def _uses_ollama_generate_endpoint(self) -> bool:
        return self.config.resolved_endpoint().rstrip("/").endswith("/api/generate")


class SshCurlLLMClient(HttpLLMClient):
    def __init__(self, config: LLMConfig):
        super().__init__(config)
        if not config.ssh_host:
            raise ValueError("ssh_host is required when transport is ssh-curl")

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any],
    ) -> LLMCompletion:
        endpoint = self.config.resolved_endpoint()
        body = self._build_request_body(system_prompt, user_prompt, response_schema)
        headers = self._build_headers()
        response_payload = self._post_json_over_ssh(
            endpoint=endpoint,
            headers=headers,
            body=body,
        )
        content = self._extract_content(response_payload)
        usage = response_payload.get("usage")
        response_id = response_payload.get("id")

        return LLMCompletion(
            content=content,
            provider=self.config.provider,
            model=self.config.model,
            endpoint=endpoint,
            response_id=response_id,
            usage=usage if isinstance(usage, dict) else None,
            raw_response=response_payload,
        )

    def _post_json_over_ssh(
        self,
        *,
        endpoint: str,
        headers: dict[str, str],
        body: dict[str, Any],
    ) -> dict[str, Any]:
        assert self.config.ssh_host is not None
        remote_args = ["curl", "-sS", "-X", "POST", endpoint]
        for key, value in headers.items():
            remote_args.extend(["-H", f"{key}: {value}"])
        remote_args.extend(["--data-binary", "@-"])
        remote_command = " ".join(shlex.quote(part) for part in remote_args)
        command = ["ssh", self.config.ssh_host, remote_command]

        try:
            completed = subprocess.run(
                command,
                input=json.dumps(body, ensure_ascii=False),
                capture_output=True,
                check=False,
                text=True,
                timeout=self.config.timeout_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                f"LLM API request over SSH timed out after "
                f"{self.config.timeout_seconds:g} seconds"
            ) from exc

        if completed.returncode != 0:
            detail = completed.stderr.strip() or completed.stdout.strip()
            raise RuntimeError(
                f"LLM API request over SSH failed with exit "
                f"{completed.returncode}: {detail}"
            )

        try:
            return json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"LLM API request over SSH did not return JSON: "
                f"{completed.stdout[:500]}"
            ) from exc


def build_llm_client(config: LLMConfig) -> LLMClient:
    if config.transport == "ssh-curl":
        return SshCurlLLMClient(config)
    return HttpLLMClient(config)
