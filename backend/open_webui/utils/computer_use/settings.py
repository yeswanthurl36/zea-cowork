"""Computer Use settings (model roles, privacy, retention) and the per-task metrics behind the diagnostics page."""

from __future__ import annotations

import json
import time

from open_webui.utils.computer_use.fallback import MAX_CHAIN, is_free_model

# Password managers and credential prompts are never captured unless the user removes them from the list.
DEFAULT_EXCLUDED = [
    '1Password',
    'Bitwarden',
    'KeePass',
    'Dashlane',
    'LastPass',
    'Proton Pass',
    'Credential Manager',
    'Windows Security',
]

DEFAULTS = {
    'enabled': True,  # the Beta switch: when off, the server refuses tasks and external-agent actions
    'planner_model': '',  # drives the steps and reads the screen; empty = the model chosen for the task
    'decision_model': '',  # checks results; empty = same as the planner
    'fallback_models': [],  # tried in this order when a model is rate limited or its free usage is used up
    'free_models_only': False,  # refuse any model whose id does not end in :free (OpenRouter's free models)
    'confirm_every': False,
    'use_ocr': True,
    'risk_check': False,  # a model also reads each step and may ask you first; one extra model call per step
    'retention_days': 30,  # 0 keeps history until the user deletes it
    'excluded_apps': list(
        DEFAULT_EXCLUDED
    ),  # a window whose title contains any of these is never captured and stops the task
}
MAX_EXCLUDED = 30


class SettingsError(ValueError):
    pass


def clean_settings(raw, known_models: set | None = None) -> dict:
    if not isinstance(raw, dict):
        raise SettingsError('Settings must be an object')
    out = dict(DEFAULTS)
    for key in ('planner_model', 'decision_model'):
        value = raw.get(key, '')
        if not isinstance(value, str) or len(value) > 200:
            raise SettingsError(f'{key} must be a model id')
        if value and known_models is not None and value not in known_models:
            raise SettingsError(f'Unknown model "{value[:60]}"')
        out[key] = value
    for key in ('enabled', 'confirm_every', 'use_ocr', 'free_models_only', 'risk_check'):
        if key in raw:
            if not isinstance(raw[key], bool):
                raise SettingsError(f'{key} must be true or false')
            out[key] = raw[key]
    if 'fallback_models' in raw:
        models = raw['fallback_models']
        if not isinstance(models, list) or len(models) > MAX_CHAIN - 1:
            raise SettingsError(f'fallback_models must be a list of at most {MAX_CHAIN - 1} model ids')
        cleaned_models = []
        for item in models:
            if not isinstance(item, str) or not 1 <= len(item) <= 200:
                raise SettingsError('Each fallback model must be a model id')
            if known_models is not None and item not in known_models:
                raise SettingsError(f'Unknown model "{item[:60]}"')
            cleaned_models.append(item)
        out['fallback_models'] = list(dict.fromkeys(cleaned_models))
    if out['free_models_only']:
        paid = [
            m
            for m in (out['planner_model'], out['decision_model'], *out['fallback_models'])
            if m and not is_free_model(m)
        ]
        if paid:
            raise SettingsError(
                f'"{paid[0][:60]}" is not a free model, and "free models only" is on. '
                'Choose models whose id ends in :free, or turn that setting off.'
            )
    if 'retention_days' in raw:
        days = raw['retention_days']
        if isinstance(days, bool) or not isinstance(days, int) or not 0 <= days <= 365:
            raise SettingsError('retention_days must be a whole number from 0 to 365')
        out['retention_days'] = days
    if 'excluded_apps' in raw:
        apps = raw['excluded_apps']
        if not isinstance(apps, list) or len(apps) > MAX_EXCLUDED:
            raise SettingsError(f'excluded_apps must be a list of at most {MAX_EXCLUDED} window titles')
        cleaned = []
        for item in apps:
            if not isinstance(item, str) or not 1 <= len(item.strip()) <= 80:
                raise SettingsError('Each excluded application needs 1 to 80 characters')
            cleaned.append(item.strip())
        out['excluded_apps'] = list(dict.fromkeys(cleaned))
    return out


def merge_saved(saved) -> dict:
    """The stored settings over the defaults, tolerant of missing or damaged data."""
    try:
        return clean_settings({**DEFAULTS, **(saved if isinstance(saved, dict) else {})})
    except SettingsError:
        return dict(DEFAULTS)


# ------------------------------------------------------------------ metrics


class Metrics:
    """What one task cost. Contains numbers only: no screenshots, no typed text."""

    KEYS = ('model_calls', 'model_ms', 'tokens_in', 'tokens_out', 'observations', 'observe_ms', 'ocr_ms')

    def __init__(self):
        self.data = {key: 0 for key in self.KEYS}
        self.data.update(actions=0, failed_actions=0, act_ms=0, started=int(time.time()))

    def model_call(self, ms: int, usage: dict | None):
        self.data['model_calls'] += 1
        self.data['model_ms'] += int(ms)
        usage = usage if isinstance(usage, dict) else {}
        self.data['tokens_in'] += int(usage.get('prompt_tokens') or usage.get('input_tokens') or 0)
        self.data['tokens_out'] += int(usage.get('completion_tokens') or usage.get('output_tokens') or 0)

    def event(self, event: dict):
        kind = event.get('type')
        if kind == 'observation':
            obs = event['observation']
            self.data['observations'] += 1
            self.data['observe_ms'] += int(obs.get('observe_ms') or 0)
            self.data['ocr_ms'] += int(obs.get('ocr_ms') or 0)
        elif kind == 'action' and event.get('status') in ('done', 'failed'):
            self.data['actions'] += 1
            self.data['act_ms'] += int(event.get('act_ms') or 0)
            if event['status'] == 'failed':
                self.data['failed_actions'] += 1

    def dumps(self) -> str:
        return json.dumps(self.data)


def summarize(rows: list[tuple[str, str, str]]) -> dict:
    """rows: (status, mode, metrics_json) of a user's finished tasks."""
    total = {key: 0 for key in Metrics.KEYS + ('actions', 'failed_actions', 'act_ms')}
    by_status: dict[str, int] = {}
    for status, _mode, raw in rows:
        by_status[status] = by_status.get(status, 0) + 1
        try:
            data = json.loads(raw or '{}')
        except ValueError:
            continue
        for key in total:
            total[key] += int(data.get(key) or 0)
    finished = sum(by_status.get(s, 0) for s in ('completed', 'failed', 'stopped', 'needs_input'))

    def avg(value, count):
        return round(value / count) if count else None

    return {
        'tasks': len(rows),
        'by_status': by_status,
        'success_rate': round(by_status.get('completed', 0) / finished, 3) if finished else None,
        'actions': total['actions'],
        'failed_actions': total['failed_actions'],
        'retry_rate': round(total['failed_actions'] / total['actions'], 3) if total['actions'] else None,
        'avg_model_ms': avg(total['model_ms'], total['model_calls']),
        'avg_observe_ms': avg(total['observe_ms'], total['observations']),
        'avg_act_ms': avg(total['act_ms'], total['actions']),
        'avg_ocr_ms': avg(total['ocr_ms'], total['observations']),
        'model_calls': total['model_calls'],
        'tokens_in': total['tokens_in'],
        'tokens_out': total['tokens_out'],
        # Zea has no price table for provider models, so no cost is invented.
        'estimated_cost': None,
    }
