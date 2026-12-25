"""Validate bounded PCM recordings and store only a fresh WAV header and samples."""

import wave
from pathlib import Path
from uuid import uuid4

from flask import current_app


class InvalidVoice(ValueError):
    pass


def save_voice(upload):
    if not upload or not upload.filename:
        return None
    try:
        with wave.open(upload.stream, "rb") as source:
            channels, width, rate, frames = source.getparams()[:4]
            if (channels not in (1, 2) or width != 2 or not 8000 <= rate <= 48000
                    or not 0 < frames <= 60 * rate or frames * channels * width > 4_000_000):
                raise InvalidVoice("Use a 16-bit PCM WAV recording up to 60 seconds and 4 MB.")
            samples = source.readframes(frames)
            if len(samples) != frames * channels * width:
                raise InvalidVoice("The recording is incomplete. Record it again.")
    except (wave.Error, EOFError, OSError, ValueError) as exc:
        if isinstance(exc, InvalidVoice):
            raise
        raise InvalidVoice("Choose a readable PCM WAV recording or use Record voice message.") from exc
    path = Path(current_app.config["UPLOAD_FOLDER"]) / f"{uuid4().hex}.wav"
    try:
        with wave.open(str(path), "wb") as output:
            output.setparams((channels, width, rate, frames, "NONE", "not compressed"))
            output.writeframes(samples)
    except OSError:
        path.unlink(missing_ok=True)
        raise
    return path
