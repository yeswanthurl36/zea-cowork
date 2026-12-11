"""Source-delivery routing for normal application/code-generation requests."""

import re

_GENERATE = re.compile(
    r'\b(?:build|create|generate|implement|write|develop|make|redesign|fix|rewrite|produce|return|provide|show|give|add)\b',
    re.I,
)
_TARGET = re.compile(
    r'\b(?:source\s+code|code|next[.\s-]?js|react|website|web\s*app|application|app|landing\s*page|e[- ]?commerce|pos|point\s+of\s+sale|dashboard|frontend|backend|checkout|component|script|program)\b',
    re.I,
)
_EXECUTE = re.compile(
    r'\b(?:run|execute|calculate|analy[sz]e|test)\b.{0,60}\b(?:python|code|script|data|csv|spreadsheet)\b', re.I
)
_SOURCE_EXPLICIT = re.compile(r'\b(?:generate|write|return|provide|show|give)\b.{0,70}\b(?:source\s+)?code\b', re.I)
_FENCE = re.compile(r'(?ms)^[ \t]{0,3}(`{3,}|~{3,})([^\r\n]*)\r?\n(.*?)^[ \t]{0,3}\1[ \t]*\r?$')
_SHELL = {'bash', 'sh', 'shell', 'powershell', 'ps1', 'cmd', 'console', 'terminal', 'zsh', 'fish', 'text', 'plaintext'}

SOURCE_PROMPT = (
    'SOURCE DELIVERY MODE: Write actual complete code in your visible assistant reply, not in an interpreter tool. '
    'Use separate Markdown fences with relative filenames (for example ```tsx filename=app/page.tsx). '
    'For a Next.js app include the complete package.json, layout, page, styles and referenced modules. '
    'For other languages use the requested language and real filename. Do not substitute shell commands, summaries, '
    'placeholder comments or ellipses for source. Never claim a filesystem location, build, deployment or successful '
    'execution unless verified. If the output budget is limited, return a complete minimal implementation first '
    'and clearly identify remaining files.'
)

NO_SOURCE_NOTICE = (
    '\n\n> **Zea Cowork — source delivery incomplete.** This response did not contain a complete source-code block. '
    'A description or terminal command is not a generated project. Regenerate the answer in Source mode or ask '
    'for one complete named file at a time. No build has been verified.'
)


def is_source_request(text: str | None, explicit: bool = False) -> bool:
    if explicit:
        return True
    text = text or ''
    if _EXECUTE.search(text) and not _SOURCE_EXPLICIT.search(text):
        return False
    return bool(_GENERATE.search(text) and _TARGET.search(text))


def has_source_block(text: str) -> bool:
    for match in _FENCE.finditer(text or ''):
        info = match.group(2).strip().split()
        if not info or (
            info[0].lower() in _SHELL
            and not any(
                part.startswith('filename=') and part.lower().endswith(('.sh', '.ps1', '.bat', '.cmd'))
                for part in info[1:]
            )
        ):
            continue
        code = match.group(3).strip()
        if code and not re.fullmatch(r'(?:\.\.\.|(?:\s*(?://|#|<!--).*\n?)*)', code):
            return True
    return False


_REPAIR = re.compile(r'\b(?:fix|repair|solve|resolve|correct|debug|patch|update|modify|change)\b', re.I)
_REPAIR_TARGET = re.compile(
    r'\b(?:error|issue|bug|artifact|code|file|website|page|preview|this|it|existing|problem|syntax|crash|dependency)\b',
    re.I,
)
_NAMED_FENCE = re.compile(r'(?m)^ {0,3}(?:`{3,}|~{3,})[^\r\n]*(?:filename|file|path)\s*=')

REPAIR_PROMPT = (
    'EXISTING ARTIFACT REPAIR: Modify the existing project, rather than creating a different project. '
    'Return the COMPLETE corrected contents of only files that need changing, using exactly the same relative '
    'filename in each Markdown code fence. Preserve existing features and unrelated files. '
    'Do not respond with only an explanation or commands. Zea automatically merges completed named files into '
    'the open artifact and revalidates it. Do not claim validation succeeded unless verified.'
)


def is_artifact_repair_request(text: str | None, previous_assistant_text: list[str], explicit: bool = False) -> bool:
    text = text or ''
    if not (_REPAIR.search(text) and _REPAIR_TARGET.search(text)):
        return False
    return explicit or any(_NAMED_FENCE.search(item or '') for item in previous_assistant_text[-12:])
