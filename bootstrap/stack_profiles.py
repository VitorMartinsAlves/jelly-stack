"""Quality and language profile provisioning."""
from __future__ import annotations

import copy

from stack_api import Api, ApiError, arr_request


def _filter_quality_items(items: list[dict], max_resolution: int) -> tuple[list[dict], list[tuple[int, int]]]:
    filtered: list[dict] = []
    allowed: list[tuple[int, int]] = []
    for item in items:
        cloned = copy.deepcopy(item)
        quality = cloned.get("quality")
        if isinstance(quality, dict):
            resolution = int(quality.get("resolution") or 0)
            enabled = 0 < resolution <= max_resolution
            cloned["allowed"] = enabled
            if enabled:
                allowed.append((resolution, int(quality.get("id") or cloned.get("id") or 0)))
        elif isinstance(cloned.get("items"), list):
            children, child_allowed = _filter_quality_items(
                cloned["items"], max_resolution
            )
            cloned["items"] = children
            cloned["allowed"] = bool(child_allowed)
            allowed.extend(child_allowed)
        filtered.append(cloned)
    return filtered, allowed


def ensure_radarr_language_profiles(api: Api) -> None:
    """Create non-destructive Portuguese-BR profiles for 1080p and 4K."""
    profiles = arr_request(api, "/qualityprofile")
    if not profiles:
        raise ApiError("Radarr has no quality profiles to use as templates")

    existing_names = {
        str(profile.get("name", "")).casefold() for profile in profiles
    }
    template = next(
        (profile for profile in profiles if "1080" in str(profile.get("name", ""))),
        profiles[0],
    )

    for max_resolution, suffix in ((1080, "1080p"), (2160, "4K")):
        name = f"Português (Brasil) - {suffix}"
        if name.casefold() in existing_names:
            continue

        items, allowed = _filter_quality_items(
            template.get("items") or [], max_resolution
        )
        if not allowed:
            continue
        profile = copy.deepcopy(template)
        profile.pop("id", None)
        profile["name"] = name
        profile["language"] = {"id": 30, "name": "Portuguese (Brazil)"}
        profile["items"] = items
        profile["cutoff"] = max(allowed)[1]
        arr_request(api, "/qualityprofile", "POST", profile)
        existing_names.add(name.casefold())



def ensure_sonarr_language_profiles(api: Api) -> None:
    """Create Portuguese quality profiles using Sonarr v4 Custom Formats."""
    profiles = arr_request(api, "/qualityprofile")
    if not profiles:
        raise ApiError("Sonarr has no quality profiles to use as templates")

    custom_format_name = "Jelly Stack - Portuguese Audio"
    custom_formats = arr_request(api, "/customformat")
    custom_format = next(
        (
            item for item in custom_formats
            if str(item.get("name", "")).casefold() == custom_format_name.casefold()
        ),
        None,
    )

    if custom_format is None:
        # Sonarr requires specification fields in the full schema format
        # (a list of Field resources), not a simplified {"value": ...} object.
        specification_schemas = arr_request(api, "/customformat/schema")
        language_schema = next(
            (
                item for item in specification_schemas
                if str(item.get("implementation", "")).casefold()
                == "languagespecification"
            ),
            None,
        )
        if not isinstance(language_schema, dict):
            raise ApiError("Sonarr does not expose the Language Custom Format schema")

        specifications = []
        for language_id, language_name in (
            (18, "Portuguese"),
            (33, "Portuguese (Brazil)"),
        ):
            specification = copy.deepcopy(language_schema)
            specification["name"] = language_name
            specification["negate"] = False
            specification["required"] = False
            fields = specification.get("fields")
            if not isinstance(fields, list):
                raise ApiError("Sonarr Language Custom Format schema has invalid fields")
            value_field = next(
                (field for field in fields if field.get("name") == "value"),
                None,
            )
            if value_field is None:
                raise ApiError("Sonarr Language Custom Format schema has no value field")
            value_field["value"] = language_id
            specifications.append(specification)

        custom_format = arr_request(
            api,
            "/customformat",
            "POST",
            {
                "id": 0,
                "name": custom_format_name,
                "includeCustomFormatWhenRenaming": False,
                "specifications": specifications,
            },
        )
        if not isinstance(custom_format, dict) or not custom_format.get("id"):
            custom_formats = arr_request(api, "/customformat")
            custom_format = next(
                (
                    item for item in custom_formats
                    if str(item.get("name", "")).casefold() == custom_format_name.casefold()
                ),
                None,
            )

    if not isinstance(custom_format, dict) or not custom_format.get("id"):
        raise ApiError("Sonarr could not create or find its Portuguese Custom Format")

    custom_format_id = int(custom_format["id"])
    existing_names = {
        str(profile.get("name", "")).casefold() for profile in profiles
    }
    template = next(
        (profile for profile in profiles if "1080" in str(profile.get("name", ""))),
        profiles[0],
    )

    for max_resolution, suffix in ((1080, "1080p"), (2160, "4K")):
        name = f"Português (Brasil) - {suffix}"
        if name.casefold() in existing_names:
            continue

        items, allowed = _filter_quality_items(
            template.get("items") or [], max_resolution
        )
        if not allowed:
            continue

        profile = copy.deepcopy(template)
        profile.pop("id", None)
        profile["name"] = name
        profile["items"] = items
        format_items = copy.deepcopy(profile.get("formatItems") or [])
        portuguese_item = next(
            (
                item for item in format_items
                if int(item.get("format") or 0) == custom_format_id
            ),
            None,
        )
        if portuguese_item is None:
            format_items.append(
                {
                    "format": custom_format_id,
                    "name": custom_format_name,
                    "score": 100,
                }
            )
        else:
            portuguese_item["name"] = custom_format_name
            portuguese_item["score"] = 100

        profile["formatItems"] = format_items
        profile["minFormatScore"] = 100
        profile["cutoffFormatScore"] = 100
        profile["minUpgradeFormatScore"] = max(
            1, int(profile.get("minUpgradeFormatScore") or 0)
        )
        profile["cutoff"] = max(allowed)[1]
        arr_request(api, "/qualityprofile", "POST", profile)
        existing_names.add(name.casefold())


