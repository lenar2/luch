"""Merge E1 hints into a copy of the existing 30-skill registry.

The active skills owner supplies bindings exported by core_content_workflow.mjs.
This only enriches selection guidance; never touches available tools, F-ID
ownership, permission grants, user messages or runtime state.
"""
import copy


def merge_content_skill_bindings(registry, bindings):
    result = copy.deepcopy(registry)
    profiles = {profile["id"]: profile for profile in result["profiles"]}
    expected = {"luch-instagram-intelligence", "luch-content-intelligence"}
    if set(bindings) != expected or not expected.issubset(profiles):
        raise ValueError("content_skill_registry_changed")
    for skill_id, binding in bindings.items():
        profile = profiles[skill_id]
        if not set(binding.get("requirements", ())).issubset(profile["requirements"]):
            raise ValueError("content_skill_requirement_changed")
        for field, values in (("tools", [binding["tool_prefix"]]), ("triggers", binding["triggers"])):
            for value in values:
                if value not in profile[field]:
                    profile[field].append(value)
    return result
