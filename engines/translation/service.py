"""Translation execution and immutable translation revision storage."""

import asyncio
import json
import math
import uuid
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from core.languages import normalize_language_code
from core.speech import TranscriptResult
from core.translation import TranslationResult, TranslationSegment
from engines.speech import service as transcript_service
from engines.translation.adaptation import (
    DialogueAdaptationProvider,
    OllamaDialogueAdaptationProvider,
)
from engines.translation.openai_compatible import OpenAICompatibleTranslationProvider
from engines.translation.provider import ArgosTranslationProvider, TranslationProvider


class TranslationError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


def _get_provider() -> TranslationProvider:
    """Resolve the configured translation adapter without coupling the pipeline to it."""
    import os

    selected = os.getenv("DUBX_TRANSLATION_PROVIDER", "argos").strip().casefold()
    if selected == "argos":
        return ArgosTranslationProvider()
    if selected in {"openai", "openai-compatible"}:
        return OpenAICompatibleTranslationProvider()
    raise TranslationError(
        f"Unknown translation provider {selected!r}. Choose 'argos' or 'openai-compatible'.",
        503,
    )


@lru_cache(maxsize=1)
def _get_adaptation_provider() -> DialogueAdaptationProvider:
    return OllamaDialogueAdaptationProvider()


def _translation_dir(media_id: str) -> Path:
    try:
        project_dir = transcript_service._project_dir(media_id)
    except transcript_service.TranscriptionError as exc:
        raise TranslationError(str(exc), exc.status_code) from exc
    directory = project_dir / "artifacts" / "translations"
    if not directory.resolve().is_relative_to(project_dir.resolve()):
        raise TranslationError("Invalid translation path.", 400)
    return directory


def _save_revision(
    directory: Path, result: TranslationResult, *, parent_id: str | None
) -> dict[str, object]:
    directory.mkdir(parents=True, exist_ok=True)
    revision_id = str(uuid.uuid4())
    destination = directory / f"{revision_id}.json"
    temporary = directory / f".{revision_id}.partial"
    payload = result.model_dump(mode="json")
    payload.update(
        translation_id=revision_id,
        parent_id=parent_id,
        created_at=datetime.now(UTC).isoformat(),
    )
    try:
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return payload


def _find_revision(directory: Path, translation_id: str) -> Path:
    try:
        canonical = str(uuid.UUID(translation_id))
    except ValueError as exc:
        raise TranslationError("Invalid translation identifier.", 400) from exc
    if canonical != translation_id:
        raise TranslationError("Invalid translation identifier.", 400)
    path = directory / f"{canonical}.json"
    if not path.is_file() or not path.resolve().is_relative_to(directory.resolve()):
        raise TranslationError("Translation not found.", 404)
    return path


def _read_revision(path: Path) -> tuple[TranslationResult, dict[str, object]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        revision = {
            "translation_id": data.pop("translation_id"),
            "parent_id": data.pop("parent_id", None),
            "created_at": data.pop("created_at", None),
        }
        return TranslationResult.model_validate(data), revision
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise TranslationError("A stored translation is unreadable.", 500) from exc


async def translate_transcript(
    media_id: str, transcript_id: str, target_language: str
) -> dict[str, object]:
    try:
        target_language = normalize_language_code(target_language)
    except ValueError as exc:
        raise TranslationError(str(exc), 422) from exc
    try:
        stored = transcript_service.get_transcript(media_id, transcript_id)
    except transcript_service.TranscriptionError as exc:
        raise TranslationError(str(exc), exc.status_code) from exc

    transcript = TranscriptResult.model_validate(
        {
            key: value
            for key, value in stored.items()
            if key not in {"transcript_id", "parent_id", "created_at"}
        }
    )
    source_language = transcript.language
    if not source_language:
        raise TranslationError(
            "The source transcript has no language. Re-transcribe it with an explicit language.",
            422,
        )
    try:
        source_language = normalize_language_code(source_language)
    except ValueError as exc:
        raise TranslationError(f"Invalid source language code: {exc}", 422) from exc
    if source_language == target_language:
        raise TranslationError("Source and target languages must be different.", 422)

    provider = _get_provider()

    async def translate_one(index: int, segment) -> TranslationSegment:
        try:
            translated = await asyncio.to_thread(
                provider.translate,
                segment.text,
                source_language=source_language,
                target_language=target_language,
            )
        except RuntimeError as exc:
            raise TranslationError(str(exc), 503 if "not installed" in str(exc) else 422) from exc
        except Exception as exc:
            raise TranslationError(f"Translation failed for segment {index}: {exc}") from exc
        return TranslationSegment(
            source_segment_index=index,
            start=segment.start,
            end=segment.end,
            source_text=segment.text,
            translated_text=translated,
            speaker_id=segment.speaker_id,
        )

    segments = await asyncio.gather(
        *(translate_one(index, segment) for index, segment in enumerate(transcript.segments))
    )
    result = TranslationResult(
        media_id=media_id,
        source_transcript_id=transcript_id,
        source_language=source_language,
        target_language=target_language,
        provider=provider.name,
        segments=segments,
    )
    return _save_revision(_translation_dir(media_id), result, parent_id=None)


def list_translations(media_id: str) -> list[dict[str, object]]:
    directory = _translation_dir(media_id)
    if not directory.exists():
        return []
    summaries = []
    for path in directory.glob("*.json"):
        result, revision = _read_revision(_find_revision(directory, path.stem))
        summaries.append(
            {
                **revision,
                "source_transcript_id": result.source_transcript_id,
                "source_language": result.source_language,
                "target_language": result.target_language,
                "segment_count": len(result.segments),
            }
        )
    return sorted(summaries, key=lambda item: (item["created_at"] or "", item["translation_id"]))


def get_translation(media_id: str, translation_id: str) -> dict[str, object]:
    directory = _translation_dir(media_id)
    result, revision = _read_revision(_find_revision(directory, translation_id))
    return {**result.model_dump(mode="json"), **revision}


def assess_dialogue_fit(
    media_id: str, translation_id: str, max_characters_per_second: float
) -> dict[str, object]:
    """Report a configurable character budget for each fixed dialogue window."""
    if not math.isfinite(max_characters_per_second) or max_characters_per_second <= 0:
        raise TranslationError("Maximum characters per second must be positive.", 422)

    translation = get_translation(media_id, translation_id)
    segments = []
    for segment in translation["segments"]:
        duration = segment["end"] - segment["start"]
        character_count = len(segment["translated_text"])
        character_budget = max(1, math.floor(duration * max_characters_per_second))
        over_budget = max(0, character_count - character_budget)
        segments.append(
            {
                "source_segment_index": segment["source_segment_index"],
                "start": segment["start"],
                "end": segment["end"],
                "speaker_id": segment["speaker_id"],
                "translated_text": segment["translated_text"],
                "character_count": character_count,
                "character_budget": character_budget,
                "characters_over_budget": over_budget,
                "over_budget": over_budget > 0,
            }
        )
    return {
        "translation_id": translation_id,
        "max_characters_per_second": max_characters_per_second,
        "segments": segments,
    }



async def adapt_dialogue(
    media_id: str,
    translation_id: str,
    max_characters_per_second: float,
    context: str | None = None,
) -> dict[str, object]:
    """Adapt over-budget lines and save the accepted suggestions as a child revision."""
    if not math.isfinite(max_characters_per_second) or max_characters_per_second <= 0:
        raise TranslationError("Maximum characters per second must be positive.", 422)

    translation = get_translation(media_id, translation_id)
    provider = _get_adaptation_provider()
    adapted_segments: list[TranslationSegment] = []

    for index, item in enumerate(translation["segments"]):
        duration = item["end"] - item["start"]
        budget = max(1, math.floor(duration * max_characters_per_second))
        current_text = item["translated_text"]
        if len(current_text) <= budget:
            adapted_segments.append(TranslationSegment.model_validate(item))
            continue
        try:
            candidate = await asyncio.to_thread(
                provider.adapt,
                current_text,
                target_language=translation["target_language"],
                max_characters=budget,
                context=context,
            )
        except RuntimeError as exc:
            message = str(exc)
            status = 503 if "Could not reach Ollama" in message else 422
            raise TranslationError(message, status) from exc
        except Exception as exc:
            raise TranslationError(f"Dialogue adaptation failed for segment {index}: {exc}") from exc

        if len(candidate) > budget:
            raise TranslationError(
                f"Adapted segment {index} is still over budget "
                f"({len(candidate)} characters; maximum {budget}). No revision was saved.",
                422,
            )
        adapted_segments.append(
            TranslationSegment.model_validate({**item, "translated_text": candidate})
        )

    parent_id = translation_id
    updated = TranslationResult.model_validate(
        {key: value for key, value in translation.items()
         if key not in {"translation_id", "parent_id", "created_at"}}
    ).model_copy(
        update={
            "segments": adapted_segments,
            "adaptation_provider": provider.name,
        }
    )
    return _save_revision(_translation_dir(media_id), updated, parent_id=parent_id)


def revise_translation(
    media_id: str, translation_id: str, segments: list[TranslationSegment]
) -> dict[str, object]:
    directory = _translation_dir(media_id)
    parent_path = _find_revision(directory, translation_id)
    parent, _ = _read_revision(parent_path)
    if len(segments) != len(parent.segments):
        raise TranslationError("Edited translations must preserve the source segment count.", 422)
    for index, (edited, original) in enumerate(zip(segments, parent.segments, strict=True)):
        if (
            edited.source_segment_index != original.source_segment_index
            or edited.start != original.start
            or edited.end != original.end
            or edited.source_text != original.source_text
            or edited.speaker_id != original.speaker_id
        ):
            raise TranslationError(
                f"Source alignment and speaker metadata cannot be changed (segment {index}).",
                422,
            )
    updated = parent.model_copy(update={"segments": segments})
    return _save_revision(directory, updated, parent_id=translation_id)
