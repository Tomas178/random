"""Versioned prompt templates (assistant/prompts/<name>_v<N>.j2), rendered with Jinja."""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"  # assistant/prompts/


class PromptLibrary:
    """Versioned prompt templates in assistant/prompts/<name>_v<N>.j2."""

    def __init__(self, directory: Path = PROMPT_DIR) -> None:
        # The templates are plain-text instructions for the model, not HTML: HTML-escaping would corrupt
        # them, and no retrieved or user text is rendered through Jinja (it goes into the model input,
        # fenced by ContextFormatter). So autoescape stays off on purpose.
        self._env = Environment(  # nosec B701
            loader=FileSystemLoader(str(directory)),
            undefined=StrictUndefined,
            trim_blocks=True,
            lstrip_blocks=True,
            keep_trailing_newline=False,
            autoescape=False,
        )

    @staticmethod
    def template_id(name: str, version: int) -> str:
        return f"{name}_v{version}"

    def render(self, name: str, version: int, **context: object) -> str:
        return self._env.get_template(f"{self.template_id(name, version)}.j2").render(**context).strip()
