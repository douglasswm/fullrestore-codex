"""Terraform file normalization helpers.

These helpers apply lightweight, safe normalization to AI-generated
Terraform file sets before plan/apply execution.
"""

from __future__ import annotations

import re

_TERRAFORM_BLOCK_START_RE = re.compile(r"\bterraform\b\s*{", re.IGNORECASE)


def _find_matching_brace(text: str, opening_brace_idx: int) -> int:
    """Return index of matching closing brace for the opening brace."""
    depth = 0
    for idx in range(opening_brace_idx, len(text)):
        char = text[idx]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return idx
    return -1


def _strip_required_providers_terraform_blocks(content: str) -> str:
    """Remove terraform blocks that contain required_providers."""
    if not content.strip():
        return content

    out_parts: list[str] = []
    cursor = 0

    while True:
        match = _TERRAFORM_BLOCK_START_RE.search(content, cursor)
        if not match:
            out_parts.append(content[cursor:])
            break

        block_start = match.start()
        opening_brace_idx = match.end() - 1
        block_end = _find_matching_brace(content, opening_brace_idx)
        if block_end == -1:
            # Unbalanced content: keep remainder unchanged.
            out_parts.append(content[cursor:])
            break

        block_content = content[block_start : block_end + 1]
        if "required_providers" in block_content:
            out_parts.append(content[cursor:block_start])
        else:
            out_parts.append(content[cursor : block_end + 1])
        cursor = block_end + 1

    return "".join(out_parts).strip()


def normalize_terraform_files(terraform_files: dict[str, str]) -> dict[str, str]:
    """Normalize Terraform files to avoid known multi-file conflicts.

    Current normalization:
    - If both `main.tf` and `provider.tf` define `required_providers`, remove
      the duplicate terraform block(s) from `provider.tf`.
    """
    normalized = dict(terraform_files)
    main_tf = normalized.get("main.tf", "")
    provider_tf = normalized.get("provider.tf", "")

    if main_tf and provider_tf and "required_providers" in main_tf and "required_providers" in provider_tf:
        cleaned_provider_tf = _strip_required_providers_terraform_blocks(provider_tf)
        if cleaned_provider_tf:
            normalized["provider.tf"] = cleaned_provider_tf
        else:
            normalized.pop("provider.tf", None)

    return normalized

