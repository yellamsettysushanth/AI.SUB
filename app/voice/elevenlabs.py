"""The official ElevenLabs API. The key stays on the server."""
import logging
import re
import time

import httpx

from ..errors import AppError

log = logging.getLogger(__name__)
VOICE_ID = re.compile(r"^[A-Za-z0-9]{10,40}$")
# Used until ElevenLabs has been asked what the model can do.
DEFAULT_MODEL = {"style": False, "speaker_boost": False, "max_characters": 5000}
SPEED = (0.7, 1.2)


class ProviderError(AppError):
    """`detail` is for the admin only."""

    def __init__(self, code, message, status=502, detail=""):
        super().__init__(code, message, status)
        self.detail = detail


class ElevenLabs:
    def __init__(self, key: str, url: str):
        self._http = httpx.Client(base_url=url, headers={"xi-api-key": key}, timeout=httpx.Timeout(30, read=180))
        self._models: tuple[float, list] = (0.0, [])

    # ---------- speech ----------
    def speech(self, voice_id: str, text: str, model: str, settings: dict, before: str, after: str) -> bytes:
        body = {"text": text, "model_id": model, "voice_settings": settings}
        if before:
            body["previous_text"] = before
        if after:
            body["next_text"] = after
        for attempt in range(4):
            try:
                response = self._http.post(f"/v1/text-to-speech/{voice_id}", params={"output_format": "mp3_44100_128"}, json=body)
            except httpx.ConnectError:
                if attempt < 3:
                    time.sleep(2 ** attempt)
                    continue
                raise ProviderError("provider_offline", "The voice service can't be reached. Try again in a moment.", 503)
            except httpx.HTTPError as err:
                # The request may have been processed (and paid for), so it is not sent a second time.
                raise ProviderError("provider_timeout", "The voice service took too long to answer. Try again.", 504, type(err).__name__)
            # Busy or briefly unavailable: nothing was generated, so trying again is safe.
            if attempt < 3 and (response.status_code in (502, 503) or (response.status_code == 429 and "quota" not in response.text)):
                time.sleep(2 ** attempt)
                continue
            if not response.is_success:
                raise self._error(response)
            if "audio" not in response.headers.get("content-type", "") or len(response.content) < 200:
                raise ProviderError("provider_bad_audio", "The voice service didn't return any sound. Try again.", 502, "no audio in the answer")
            return response.content
        raise AssertionError("unreachable")

    # ---------- information ----------
    def _get(self, path: str, **params):
        try:
            response = self._http.get(path, params=params, timeout=20)
        except httpx.HTTPError:
            raise ProviderError("provider_offline", "The voice service can't be reached. Try again in a moment.", 503)
        if not response.is_success:
            raise self._error(response)
        return response.json()

    def models(self) -> list:
        if time.time() - self._models[0] > 3600:
            self._models = (time.time(), self._get("/v1/models"))
        return self._models[1]

    def abilities(self, model: str) -> dict:
        """What this model supports, as reported by ElevenLabs. The page only shows controls that work."""
        try:
            info = next((m for m in self.models() if m.get("model_id") == model), None)
        except AppError as err:
            log.warning("Could not ask ElevenLabs about its models: %s", getattr(err, "detail", "") or err.message)
            self._models = (time.time() - 3540, [])           # ask again in a minute
            info = None
        if not info:
            return DEFAULT_MODEL
        return {"style": bool(info.get("can_use_style")), "speaker_boost": bool(info.get("can_use_speaker_boost")),
                "max_characters": int(info.get("maximum_text_length_per_request") or 5000)}

    def voice(self, voice_id: str) -> dict:
        data = self._get(f"/v1/voices/{voice_id}")
        return {"voice_id": data["voice_id"], "name": data.get("name", ""), "preview_url": data.get("preview_url")}

    def preview(self, url: str) -> bytes:
        if not url.startswith("https://") and not url.startswith(str(self._http.base_url)):
            raise ProviderError("no_preview", "There is no preview for this voice.", 404)
        try:
            response = httpx.get(url, timeout=30, follow_redirects=True)       # without the API key
        except httpx.HTTPError:
            raise ProviderError("provider_offline", "The preview can't be loaded right now.", 503)
        if not response.is_success or len(response.content) > 10_000_000:
            raise ProviderError("no_preview", "There is no preview for this voice.", 404)
        return response.content

    def search(self, text: str, library: bool) -> list[dict]:
        if library:
            found = self._get("/v1/shared-voices", search=text, page_size=20).get("voices", [])
        else:
            found = self._get("/v2/voices", search=text, page_size=20).get("voices", [])
        return [{"voice_id": v["voice_id"], "name": v.get("name", ""), "owner_id": v.get("public_owner_id"),
                 "description": (v.get("description") or "")[:240], "preview_url": v.get("preview_url")} for v in found]

    def add_from_library(self, owner_id: str, voice_id: str, name: str) -> str:
        try:
            response = self._http.post(f"/v1/voices/add/{owner_id}/{voice_id}", json={"new_name": name}, timeout=30)
        except httpx.HTTPError:
            raise ProviderError("provider_offline", "The voice service can't be reached. Try again in a moment.", 503)
        if not response.is_success:
            raise self._error(response)
        return response.json()["voice_id"]

    def account(self) -> dict:
        data = self._get("/v1/user/subscription")
        return {"tier": data.get("tier"), "used": data.get("character_count"), "limit": data.get("character_limit"),
                "resets_at": data.get("next_character_count_reset_unix")}

    @staticmethod
    def _error(response) -> ProviderError:
        code = message = ""
        try:
            detail = response.json().get("detail")
            if isinstance(detail, dict):
                code = str(detail.get("status") or detail.get("code") or "")
                message = str(detail.get("message") or "")
            else:
                message = str(detail or "")
        except (ValueError, AttributeError):
            pass
        for_admin = f"ElevenLabs {response.status_code} {code} {message}".strip()[:500]
        log.error(for_admin)
        status = response.status_code
        if "quota" in code:
            return ProviderError("provider_quota", "Voice generation is paused because the service has used up its allowance. Try again later.", 503, for_admin)
        if status == 401 or status == 403 or status == 402:
            return ProviderError("provider_access", "This voice can't be used right now. The site owner has been told why.", 503, for_admin)
        if status == 404 or "voice_not_found" in code:
            return ProviderError("provider_voice", "This voice is not available. Choose another one.", 503, for_admin)
        if status == 429:
            return ProviderError("provider_busy", "The voice service is busy. Try again in a minute.", 503, for_admin)
        return ProviderError("provider_failed", "The voice service could not create this recording. Try again.", 502, for_admin)
