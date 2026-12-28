"""Centralized Google Gemini AI service using the official google-genai SDK.

Architectural Guarantees:
1. Strict Separation: Mathematical ratios, indicators, and scores are calculated deterministically in Python.
   Gemini is used solely for grounded narrative synthesis, commentary, and structured prose.
2. Configured Model Cascade & Availability: Uses settings.GEMINI_MODEL as primary and explicitly configured
   fallback models, enforces HTTP timeout, short-circuits permanent config/auth errors, and skips models
   proven unavailable by actual API responses.
3. Structured Output Validation: Validates Gemini JSON against agent-specific Pydantic schemas before returning;
   malformed or non-dict payloads trigger clean deterministic fallback with model_name="None".
4. Secret Safety: API keys and credentials are never returned in API responses or sanitized error logs.
"""

import datetime
import inspect
import json
import os
import re
import time
from typing import Any, Dict, List, Optional, Tuple, Type
from pydantic import BaseModel, ValidationError
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.schemas.agents import strip_gemini_wrapper_metadata
from backend.app.services.orchestration.state import GEMINI_CONCURRENCY_SEMAPHORE
from backend.app.services.provider_governance import (
    gemini_quota_manager,
    is_caller_authorized_for_gemini,
    record_provider_event,
    scrub_sensitive_text,
)

try:
    from google import genai
    from google.genai import types
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False
    types = None
    logger.warning("google-genai package not installed or failed to import.")


_SECRET_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z_\-]{10,}"),
    re.compile(r"([?&]key=)[^&\s\"']+"),
    re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE),
]


def _sanitize_error_message(raw_msg: str) -> str:
    msg = str(raw_msg or "")
    for pat in _SECRET_PATTERNS:
        if pat.groups:
            msg = pat.sub(r"\1[REDACTED]", msg)
        else:
            msg = pat.sub("[REDACTED]", msg)
    return " ".join(msg.split())[:160]


class GeminiService:
    """Manages AI requests to Google Gemini with bounded retries, model cascade, and strict schema validation."""

    def __init__(self):
        self._unavailable_models: Dict[str, str] = {}
        self._verified_models: set[str] = set()
        self._client_timeout_seconds: Optional[int] = None
        self._init_client()

    def _init_client(self):
        self.api_key = settings.GEMINI_API_KEY or os.environ.get("GEMINI_API_KEY", "")
        self.primary_model = (settings.GEMINI_MODEL or "gemini-3.5-flash-lite").strip()
        self.fallback_model = (settings.GEMINI_FALLBACK_MODEL or "gemini-3.5-flash").strip()
        timeout_sec = max(1, int(getattr(settings, "GEMINI_TIMEOUT_SECONDS", 30) or 30))
        self._client_timeout_seconds = timeout_sec
        self._client = None

        if GENAI_AVAILABLE and self.api_key:
            try:
                if types is not None and hasattr(types, "HttpOptions"):
                    http_opts = types.HttpOptions(timeout=timeout_sec * 1000)
                    self._client = genai.Client(api_key=self.api_key, http_options=http_opts)
                else:
                    self._client = genai.Client(api_key=self.api_key)
            except Exception as e:
                logger.error(f"Failed to initialize google.genai Client: {type(e).__name__}")

    def get_candidate_models(self) -> List[str]:
        """Returns deduplicated ordered models starting with settings.GEMINI_MODEL and prioritizing explicit GEMINI_FALLBACK_MODELS."""
        primary = (settings.GEMINI_MODEL or self.primary_model or "").strip()
        fallback_single = (settings.GEMINI_FALLBACK_MODEL or "").strip()
        fallback_list_raw = getattr(settings, "GEMINI_FALLBACK_MODELS", "") or ""
        extra = [m.strip() for m in str(fallback_list_raw).split(",") if m and m.strip()]

        ordered: List[str] = []
        for candidate in [primary, *extra, fallback_single]:
            if candidate and candidate not in ordered:
                ordered.append(candidate)
        return ordered

    @property
    def is_configured(self) -> bool:
        """Returns True if Gemini client is active with an API key."""
        current_key = settings.GEMINI_API_KEY or os.environ.get("GEMINI_API_KEY", "")
        if not current_key:
            return False
        timeout_sec = max(1, int(getattr(settings, "GEMINI_TIMEOUT_SECONDS", 15) or 15))
        if (
            self._client is None
            or current_key != getattr(self, "api_key", "")
            or timeout_sec != self._client_timeout_seconds
        ):
            self._init_client()
        return bool(self._client is not None and self.api_key)

    @staticmethod
    def _classify_api_error(exc: Exception) -> str:
        """Classifies provider exceptions into PERMANENT_AUTH, MODEL_UNAVAILABLE, RATE_LIMIT, or TRANSIENT."""
        status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
        msg_upper = str(exc).upper()

        if (
            status_code in (401, 403)
            or "API_KEY_INVALID" in msg_upper
            or "API KEY NOT VALID" in msg_upper
            or "PERMISSION_DENIED" in msg_upper
            or "UNAUTHENTICATED" in msg_upper
        ):
            return "PERMANENT_AUTH"

        if (
            status_code == 404
            or "NOT_FOUND" in msg_upper
            or "IS NOT FOUND" in msg_upper
            or "NOT SUPPORTED" in msg_upper
            or "MODEL_NOT_FOUND" in msg_upper
        ):
            return "MODEL_UNAVAILABLE"

        if status_code == 429 or "RESOURCE_EXHAUSTED" in msg_upper or "RATE LIMIT" in msg_upper or "QUOTA" in msg_upper:
            return "RATE_LIMIT"

        if status_code == 400 and "JSON" in msg_upper:
            return "PERMANENT_BAD_REQUEST"

        if "TIMEOUT" in msg_upper or "TIMED OUT" in msg_upper or "DEADLINE_EXCEEDED" in msg_upper:
            return "TIMEOUT"

        return "TRANSIENT"

    @staticmethod
    def _extract_retry_after_seconds(exc: Exception) -> Optional[int]:
        """Extracts optional Retry-After seconds from SDK exception attributes or message text."""
        try:
            resp = getattr(exc, "response", None)
            headers = getattr(resp, "headers", None) if resp is not None else None
            if headers and "retry-after" in {str(k).lower() for k in headers.keys()}:
                for k, v in headers.items():
                    if str(k).lower() == "retry-after":
                        val = int(float(str(v).strip()))
                        if val > 0:
                            return val
        except Exception:
            pass
        m = re.search(r"retry\s*(?:after|in)\s*(\d+(?:\.\d+)?)\s*s", str(exc), re.IGNORECASE)
        if m:
            try:
                val = int(float(m.group(1)))
                return max(1, val)
            except ValueError:
                return None
        return None

    def verify_model_availability(self, model_name: str, force_probe: bool = False) -> Tuple[bool, Optional[str]]:
        """Verifies configured model availability through actual SDK metadata API if client is configured."""
        if not self.is_configured:
            return False, "Gemini API key is not configured."
        if not force_probe and model_name in self._verified_models:
            return True, None
        if not force_probe and model_name in self._unavailable_models:
            return False, self._unavailable_models[model_name]

        try:
            if hasattr(self._client, "models") and hasattr(self._client.models, "get"):
                self._client.models.get(model=model_name)
                self._verified_models.add(model_name)
                return True, None
            return True, None
        except Exception as e:
            kind = self._classify_api_error(e)
            clean_err = _sanitize_error_message(f"{type(e).__name__}: {e}")
            if kind in ("MODEL_UNAVAILABLE", "PERMANENT_AUTH"):
                self._unavailable_models[model_name] = clean_err
                return False, clean_err
            return True, None

    @staticmethod
    def _build_fallback_response(
        fallback_data: Dict[str, Any],
        reason: str,
        attempted_models: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
        fallback = dict(fallback_data)
        fallback.update({
            "ai_available": False,
            "model_name": "None",
            "analysis_mode": "DETERMINISTIC_FALLBACK",
            "generated_at": now_iso,
            "fallback_reason": _sanitize_error_message(reason),
            "execution_status": "FALLBACK",
        })
        if attempted_models:
            fallback["attempted_models"] = list(attempted_models)
        return fallback

    def generate_json_interpretation(
        self,
        prompt: str,
        system_instruction: str,
        fallback_data: Dict[str, Any],
        response_schema: Optional[Type[BaseModel]] = None,
    ) -> Dict[str, Any]:
        """
        Calls Gemini with configured model cascade and optional strict Pydantic output validation.
        Never returns a Gemini model name when ai_available is False.
        """
        now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
        self.primary_model = (settings.GEMINI_MODEL or self.primary_model).strip()

        if not getattr(settings, "GEMINI_ENABLED", True):
            record_provider_event("gemini", "structured_interpretation", "DISABLED", error_category="GEMINI_DISABLED_BY_CONFIG")
            return self._build_fallback_response(
                fallback_data=fallback_data,
                reason="Gemini AI provider disabled by runtime configuration (GEMINI_ENABLED=false).",
            )

        auth_ok, auth_reason = is_caller_authorized_for_gemini()
        if not auth_ok:
            record_provider_event("gemini", "structured_interpretation", "RESTRICTED", error_category="ACADEMIC_DEMO_AI_RESTRICTED")
            return self._build_fallback_response(
                fallback_data=fallback_data,
                reason=auth_reason or "Gemini AI restricted to authorized academic demonstration accounts.",
            )

        if not self.is_configured:
            return self._build_fallback_response(
                fallback_data=fallback_data,
                reason="Gemini API key is not configured. Running in deterministic mode.",
            )

        quota_ok, quota_reason = gemini_quota_manager.check_and_reserve()
        if not quota_ok:
            record_provider_event("gemini", "structured_interpretation", "QUOTA_BLOCKED", error_category=quota_reason)
            return self._build_fallback_response(
                fallback_data=fallback_data,
                reason=quota_reason or "Gemini quota budget exceeded. Deterministic fallback active.",
            )

        scrubbed_prompt, _ = scrub_sensitive_text(prompt)
        candidate_models = self.get_candidate_models()
        retries = max(0, int(getattr(settings, "GEMINI_MAX_RETRIES", 2) or 0))
        last_error_reason = ""
        attempted_models: List[str] = []

        for model_candidate in candidate_models:
            if model_candidate in self._unavailable_models:
                last_error_reason = f"Model {model_candidate} unavailable: {self._unavailable_models[model_candidate]}"
                continue

            attempted_models.append(model_candidate)
            delay = 1.0

            for attempt in range(retries + 1):
                if attempt > 0 or len(attempted_models) > 1:
                    sub_ok, sub_reason = gemini_quota_manager.check_and_reserve()
                    if not sub_ok:
                        record_provider_event("gemini", "structured_interpretation", "QUOTA_BLOCKED", model_name=model_candidate, error_category=sub_reason)
                        last_error_reason = sub_reason or last_error_reason
                        return self._build_fallback_response(
                            fallback_data=fallback_data,
                            reason=last_error_reason or "Gemini quota budget exceeded during retry/fallback.",
                            attempted_models=attempted_models,
                        )
                t_call_start = time.monotonic()
                try:
                    config_kwargs: Dict[str, Any] = {
                        "system_instruction": system_instruction,
                        "response_mime_type": "application/json",
                        "temperature": 0.2,
                    }
                    if types is not None and hasattr(types, "GenerateContentConfig"):
                        config = types.GenerateContentConfig(**config_kwargs)
                    else:
                        config = config_kwargs

                    response = self._client.models.generate_content(
                        model=model_candidate,
                        contents=scrubbed_prompt,
                        config=config,
                    )
                    call_latency_ms = int((time.monotonic() - t_call_start) * 1000)

                    raw_text = response.text.strip() if getattr(response, "text", None) else ""
                    if not raw_text:
                        raise ValueError("Empty response received from Gemini.")

                    # Strip markdown code fences if a model wraps JSON despite response_mime_type
                    if raw_text.startswith("```"):
                        raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.IGNORECASE).strip()

                    parsed = json.loads(raw_text)
                    if not isinstance(parsed, dict):
                        raise ValueError(f"Expected JSON object from Gemini, got {type(parsed).__name__}.")

                    if response_schema is not None:
                        cleaned_payload = strip_gemini_wrapper_metadata(parsed)
                        validated = response_schema.model_validate(cleaned_payload)
                        result_payload = validated.model_dump()
                    else:
                        result_payload = dict(parsed)

                    self._verified_models.add(model_candidate)
                    usage_meta = getattr(response, "usage_metadata", None)
                    token_usage: Optional[Dict[str, Optional[int]]] = None
                    if usage_meta is not None:
                        pt = getattr(usage_meta, "prompt_token_count", None)
                        ct = getattr(usage_meta, "candidates_token_count", None)
                        tt = getattr(usage_meta, "total_token_count", None)
                        if pt is not None or ct is not None or tt is not None:
                            token_usage = {
                                "prompt_tokens": int(pt) if pt is not None else None,
                                "completion_tokens": int(ct) if ct is not None else None,
                                "total_tokens": int(tt) if tt is not None else None,
                            }
                            gemini_quota_manager.record_tokens(token_usage.get("total_tokens"))

                    record_provider_event(
                        "gemini",
                        "structured_interpretation",
                        "SUCCESS",
                        model_name=model_candidate,
                        latency_ms=call_latency_ms,
                        prompt_tokens=token_usage.get("prompt_tokens") if token_usage else None,
                        completion_tokens=token_usage.get("completion_tokens") if token_usage else None,
                        total_tokens=token_usage.get("total_tokens") if token_usage else None,
                    )

                    result_payload.update({
                        "ai_available": True,
                        "model_name": model_candidate,
                        "analysis_mode": "GEMINI_INTERPRETATION",
                        "generated_at": now_iso,
                        "fallback_reason": None,
                        "execution_status": "SUCCESS",
                    })
                    if token_usage is not None:
                        result_payload["token_usage"] = token_usage
                    return result_payload

                except (json.JSONDecodeError, ValidationError, ValueError) as val_err:
                    call_latency_ms = int((time.monotonic() - t_call_start) * 1000)
                    err_msg = _sanitize_error_message(f"{type(val_err).__name__}: {val_err}")
                    last_error_reason = f"Malformed or invalid Gemini schema from {model_candidate}: {err_msg}"
                    logger.warning(f"Rejected malformed Gemini payload from {model_candidate}: {err_msg}")
                    record_provider_event(
                        "gemini",
                        "structured_interpretation",
                        "FAILED",
                        model_name=model_candidate,
                        error_category="SCHEMA_VALIDATION_REJECTED",
                        latency_ms=call_latency_ms,
                    )
                    # Try next fallback model without spinning retries on the same malformed output
                    break

                except Exception as e:
                    call_latency_ms = int((time.monotonic() - t_call_start) * 1000)
                    err_kind = self._classify_api_error(e)
                    retry_after_sec = self._extract_retry_after_seconds(e)
                    status_code = getattr(e, "code", None) or getattr(e, "status_code", None)
                    err_msg = _sanitize_error_message(f"{type(e).__name__}: {e}")
                    last_error_reason = f"{err_kind} on {model_candidate}: {err_msg}"
                    logger.warning(
                        f"Gemini call to {model_candidate} (attempt {attempt + 1}/{retries + 1}, {err_kind}) failed."
                    )

                    if err_kind == "RATE_LIMIT" and retry_after_sec:
                        gemini_quota_manager.set_retry_after(retry_after_sec)

                    record_provider_event(
                        "gemini",
                        "structured_interpretation",
                        "RATE_LIMITED" if err_kind == "RATE_LIMIT" else ("TIMEOUT" if err_kind == "TIMEOUT" else "FAILED"),
                        model_name=model_candidate,
                        error_category=err_kind,
                        http_status=int(status_code) if isinstance(status_code, int) else None,
                        latency_ms=call_latency_ms,
                        retry_after_seconds=retry_after_sec,
                    )

                    if err_kind == "PERMANENT_AUTH":
                        # Do not retry or exhaust other models on invalid credentials
                        return self._build_fallback_response(
                            fallback_data=fallback_data,
                            reason=last_error_reason,
                            attempted_models=attempted_models,
                        )

                    if err_kind in ("MODEL_UNAVAILABLE", "PERMANENT_BAD_REQUEST"):
                        if err_kind == "MODEL_UNAVAILABLE":
                            self._unavailable_models[model_candidate] = err_msg
                        break

                    if err_kind == "TIMEOUT":
                        # Do not wait another full timeout window retrying the exact same stalled model
                        break

                    if attempt < retries:
                        sleep_for = min(float(retry_after_sec), 4.0) if (err_kind == "RATE_LIMIT" and retry_after_sec) else min(delay, 3.0)
                        time.sleep(sleep_for)
                        delay *= 2
                    else:
                        break

        logger.error(f"All configured Gemini models fell back deterministically. Reason: {last_error_reason}")
        return self._build_fallback_response(
            fallback_data=fallback_data,
            reason=last_error_reason or "All configured Gemini models unavailable. Deterministic metrics preserved.",
            attempted_models=attempted_models,
        )

    def call_structured_interpretation(
        self,
        prompt: str,
        system_instruction: str,
        fallback_data: Dict[str, Any],
        response_schema: Optional[Type[BaseModel]] = None,
    ) -> Dict[str, Any]:
        """
        Invokes generate_json_interpretation safely (preserving monkeypatch signature compatibility)
        and validates AI-returned payloads against `response_schema`.
        """
        try:
            sig = inspect.signature(self.generate_json_interpretation)
            accepts_schema = (
                "response_schema" in sig.parameters
                or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
            )
        except (TypeError, ValueError):
            accepts_schema = False

        acquired = GEMINI_CONCURRENCY_SEMAPHORE.acquire(timeout=15.0)
        if not acquired:
            return self._build_fallback_response(
                fallback_data=fallback_data,
                reason="CONCURRENCY_BUSY_FALLBACK: Gemini shared concurrency limit reached.",
            )

        try:
            if accepts_schema:
                raw = self.generate_json_interpretation(
                    prompt=prompt,
                    system_instruction=system_instruction,
                    fallback_data=fallback_data,
                    response_schema=response_schema,
                )
            else:
                raw = self.generate_json_interpretation(
                    prompt=prompt,
                    system_instruction=system_instruction,
                    fallback_data=fallback_data,
                )
        finally:
            GEMINI_CONCURRENCY_SEMAPHORE.release()

        if not isinstance(raw, dict):
            return self._build_fallback_response(
                fallback_data=fallback_data,
                reason=f"Expected dict from Gemini wrapper, got {type(raw).__name__}.",
            )

        if response_schema is not None and raw.get("ai_available"):
            try:
                cleaned = strip_gemini_wrapper_metadata(raw)
                validated = response_schema.model_validate(cleaned)
                merged = validated.model_dump()
                for k in (
                    "ai_available",
                    "model_name",
                    "analysis_mode",
                    "generated_at",
                    "fallback_reason",
                    "execution_status",
                    "token_usage",
                ):
                    if k in raw:
                        merged[k] = raw[k]
                merged.setdefault("analysis_mode", "GEMINI_INTERPRETATION")
                merged.setdefault("execution_status", "SUCCESS")
                merged.setdefault("fallback_reason", None)
                return merged
            except ValidationError as val_err:
                reason = f"Schema validation failed on AI payload: {_sanitize_error_message(str(val_err))}"
                logger.warning(reason)
                return self._build_fallback_response(
                    fallback_data=fallback_data,
                    reason=reason,
                )

        if not raw.get("ai_available", False):
            raw["model_name"] = "None"
            raw.setdefault("analysis_mode", "DETERMINISTIC_FALLBACK")
            raw.setdefault("execution_status", "FALLBACK")

        return raw


gemini_service = GeminiService()
