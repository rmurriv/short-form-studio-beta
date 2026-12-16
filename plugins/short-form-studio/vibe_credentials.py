"""Private keys shared by setup and runtime. Values are parsed as data, never sourced."""
import os
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = Path.home() / '.config/vibe-editing'
KEYS_FILE = CONFIG / 'keys.env'
FIELDS = (
    'ASSEMBLYAI_API_KEY', 'GEMINI_API_KEY', 'GROQ_API_KEY',
    'TOPAZ_API_KEY', 'BUFFER_TOKEN', 'BUFFER_CHANNEL_ID',
    'SUPABASE_URL', 'SUPABASE_KEY', 'SUPABASE_BUCKET',
)

# Retain previously saved optional-helper values without asking new editors for them.
# Saving another key must never erase an existing user's private configuration.
LEGACY_FIELDS = ('ANTHROPIC_API_KEY', 'EDITORIAL_BRAIN_READ_KEY',
                 'EDITORIAL_BRAIN_FUNCTION_URL', 'EDITORIAL_BRAIN_PROJECT_REF')


def read_values(path):
    values = {}
    if not Path(path).is_file():
        return values
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        name, value = line.removeprefix('export ').split('=', 1)
        name, value = name.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        if name in (*FIELDS, *LEGACY_FIELDS) and value and not value.startswith(('PASTE', 'YOUR_', '<')):
            values[name] = value
    return values


def load_keys():
    load_local_settings()
    # Explicit process environment wins; user's private file wins over legacy local config.
    for path in (KEYS_FILE, ROOT / 'config/keys.env'):
        for name, value in read_values(path).items():
            if not os.environ.get(name):
                os.environ[name] = value


def load_local_settings():
    """Honor this installation's explicitly selected free transcription route.

    Short-Form Studio patch: local Whisper is the default, so no cloud transcription key
    is ever required. A settings file can still choose another backend explicitly."""
    os.environ.setdefault('VIBE_TRANSCRIPTION_BACKEND', 'local')
    os.environ.setdefault('VIBE_WHISPER_MODEL', 'small')
    path = ROOT.parents[1] / '.vibe-editing/settings.json'
    if not path.exists():
        return {}
    settings = json.loads(path.read_text())
    backend = settings.get('transcription_backend', 'assemblyai')
    if backend not in ('assemblyai', 'groq', 'local'):
        raise ValueError('Unsupported transcription backend in local settings.')
    os.environ.setdefault('VIBE_TRANSCRIPTION_BACKEND', backend)
    if settings.get('whisper_model_path'):
        os.environ.setdefault('VIBE_WHISPER_MODEL', settings['whisper_model_path'])
    return settings
