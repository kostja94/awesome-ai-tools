from __future__ import annotations

import argparse
import html
import json
import os
import re
import runpy
import stat
import sys
from collections import OrderedDict
from pathlib import Path

import yaml

if __name__ == "__main__" and sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from registry_path import REGISTRY, registry_path
from section_guides import load_guides, validate_guides
from purpose_projection import audit as audit_purpose_projection, RESEARCH_REFERENCE_SECTION
from zh_localization import description as zh_description, load_locale, validate_locale


ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "catalog" / "selection.yaml"
ALLOWED_TYPES = {
    "product", "model-version"
}
DEFAULT_EXCLUDED_STATUSES = {"inactive", "shutdown", "acquired", "discontinued", "merged", "unknown"}

def load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def load_entities(registry: Path) -> dict[str, dict]:
    entities: dict[str, dict] = {}
    for path in sorted((registry / "data" / "entities").glob("*/*.json")):
        entity = json.loads(path.read_text(encoding="utf-8"))
        entities[entity["id"]] = entity
    return entities


def command_bootstrap(args: argparse.Namespace) -> int:
    """Initialize an unpublished selection once. Never reconstruct it from rendered text."""
    if CATALOG.exists():
        if args.force:
            print("--force cannot replace a curated selection", file=sys.stderr)
            return 1
        current = load_yaml(CATALOG)
        if (current.get("sections") == [] and current.get("publish_ready") is False
                and current.get("schema") == "awesome-selection/v2"):
            print("No selections yet. Add reviewed registry_id entries to catalog/selection.yaml.")
            return 0
        return command_check(args)
    CATALOG.parent.mkdir(parents=True, exist_ok=True)
    selection = dict(schema="awesome-selection/v2", registry_root=REGISTRY,
                     publish_ready=False, sections=[], exclusions=[], unresolved=[])
    with CATALOG.open("x", encoding="utf-8") as stream:
        yaml.safe_dump(selection, stream, allow_unicode=True, sort_keys=False)
    print("Created empty selection. Add reviewed IDs and section guides before publication.")
    return 0


def validate(selection: dict, entities: dict[str, dict]) -> tuple[list[str], list[str], list[tuple[dict, dict]]]:
    errors: list[str] = []
    warnings: list[str] = []
    selected: list[tuple[dict, dict]] = []
    seen: dict[str, str] = {}
    research_seen: set[tuple[str, str]] = set()
    if not selection.get("sections"):
        errors.append("An empty unpublished catalog cannot be rendered or published")
    errors.extend(validate_guides(load_guides(), selection))

    if selection.get("schema") not in {"awesome-selection/v1", "awesome-selection/v2"}:
        errors.append("selection schema must be awesome-selection/v1 or v2")
    for section in selection.get("sections") or []:
        title = section.get("title")
        if not title:
            errors.append("section missing title")
            continue
        if selection.get("schema") == "awesome-selection/v2" and not (section.get("group_id") and section.get("group_title")):
            errors.append(f"{title}: section missing group metadata")
        for item in section.get("items") or []:
            rid = item.get("registry_id")
            if not rid:
                errors.append(f"{title}: item missing registry_id")
                continue
            if item.get("reference_only") is True:
                key = (rid, section["id"])
                if RESEARCH_REFERENCE_SECTION.get(rid) != section["id"] or key in research_seen:
                    errors.append(f"invalid or duplicate research reference: {rid} in {title}")
                    continue
                research_seen.add(key)
            else:
                if rid in seen:
                    errors.append(f"duplicate registry_id {rid!r} in {seen[rid]!r} and {title!r}")
                    continue
                seen[rid] = title
            entity = entities.get(rid)
            if not entity:
                errors.append(f"{title}: unknown registry_id {rid!r}")
                continue
            if item.get("reference_only") is True and not any(
                f.get("sources") and re.search(r"research|deepsearch|literature", str(f.get("value", "")), re.I)
                for f in entity.get("facts", [])
            ):
                errors.append(f"research reference lacks sourced Registry research evidence: {rid}")
            if entity.get("type") not in ALLOWED_TYPES:
                errors.append(f"{title}: {rid} has non-display type {entity.get('type')!r}")
            if entity.get("status") in DEFAULT_EXCLUDED_STATUSES and not item.get("include_inactive_reason"):
                errors.append(f"{title}: {rid} status={entity.get('status')} requires include_inactive_reason")
            if not entity.get("websites"):
                warnings.append(f"{title}: {rid} has no website")
            description = entity.get("description")
            if not isinstance(description, str) or not description.strip():
                errors.append(f"{title}: {rid} requires an objective Registry description before publication")
            selected.append((section, entity))

    unresolved = selection.get("unresolved") or []
    if selection.get("schema") == "awesome-selection/v2":
        for rid, current, allowed in audit_purpose_projection(selection, entities):
            errors.append(f"{rid}: purpose/section mismatch {current} -> {allowed}")
    if unresolved:
        warnings.append(f"{len(unresolved)} unresolved legacy entries block publish")
    return errors, warnings, selected


def render_documents(selection: dict, selected: list[tuple[dict, dict]]) -> dict[str, str]:
    locale = load_locale()
    # Every Chinese description must be reviewed and approved against the
    # current Registry entity before it can render; unreviewed candidates
    # block publication instead of degrading to a link-only entry.
    locale_errors = validate_locale(selection, locale, strict=True)
    if locale_errors:
        raise ValueError(f"Chinese publication blocked: {len(locale_errors)} locale errors; first: {locale_errors[0]}")
    grouped: OrderedDict[tuple[str, str], list[dict]] = OrderedDict()
    guides = load_guides().get("sections", {})
    section_ids = {}
    section_group_ids = {}
    for section, entity in selected:
        grouped.setdefault((section.get("group_title", ""), section["title"]), []).append(entity)
        section_ids[(section.get("group_title", ""), section["title"])] = section["id"]
        section_group_ids[(section.get("group_title", ""), section["title"])] = section.get("group_id")

    def entry(entity: dict, *, chinese: bool = False) -> str:
        site = (entity.get("websites") or [""])[0]
        name = entity["name"]
        line = f"- [{name}]({site})" if site else f"- **{name}**"
        prose = zh_description(locale, entity["id"]) if chinese else entity.get("description")
        if prose:
            clean_prose = re.sub(r"\.{2,}$", ".", prose.strip())
            line += f" - {clean_prose}"
        return line

    body = [
        "[English](README.md) | [中文](README-CN.md)",
        "",
        "# Awesome AI Tools: Curated AI Products & Infrastructure Directory",
        "",
        "[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)",
        "[![GitHub stars](https://img.shields.io/github/stars/kostja94/awesome-ai-tools)](https://github.com/kostja94/awesome-ai-tools/stargazers)",
        "[![Last commit](https://img.shields.io/github/last-commit/kostja94/awesome-ai-tools)](https://github.com/kostja94/awesome-ai-tools/commits/main)",
        "",
        "> A curated directory of active AI models, developer tools, agents, and applications backed by **AI Product Registry** facts.",
        "",
        "- **Verified inclusion:** Every entry maps to an active Registry entity (or explicitly documented exception); inactive, shutdown, and unverified entries are excluded.",
        "- **How to browse:** Jump to a category below, browse the flat [Product Index](INDEX.md), or switch to [中文版](README-CN.md).",
        "- **Editorial disclosure:** Curated by Kostja (Alignify); inclusion, ordering, and optional section reading guides are editorial choices, separate from Registry product facts.",
        "",
        "## Contents",
        "",
    ]
    body_cn = [
        "[English](README.md) | 中文",
        "",
        "# Awesome AI Tools：精选 AI 产品与基础设施目录",
        "",
        "[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)",
        "[![GitHub stars](https://img.shields.io/github/stars/kostja94/awesome-ai-tools)](https://github.com/kostja94/awesome-ai-tools/stargazers)",
        "[![Last commit](https://img.shields.io/github/last-commit/kostja94/awesome-ai-tools)](https://github.com/kostja94/awesome-ai-tools/commits/main)",
        "",
        "> 由 **AI Product Registry** 客观事实驱动的精选 AI 模型、开发工具、Agent 与应用目录。",
        "",
        "- **实体核验收录：** 每条收录均绑定 Registry 核验实体，默认过滤已关停、收购或状态未明的工具。",
        "- **浏览方式：** 按下方分类快速跳转，或查看平铺总表 [Product Index](INDEX.md) / [English](README.md)。",
        "- **编辑披露：** 本目录由 Kostja（Alignify）维护，收录、排序与章节延伸阅读导览属于独立编辑选择，区别于 Registry 产品事实。",
        "",
        "## 目录",
        "",
    ]
    index = ["# Product Index", "", "Quick reference index of selected products.", "", "| Product | Category | Status |", "|---|---|---|"]
    toc_en: list[str] = []
    toc_cn: list[str] = []
    group_links_en: list[str] = []
    group_links_cn: list[str] = []
    seen_groups: set[str] = set()
    for group, title in grouped:
        sid = section_ids[(group, title)]
        gid = section_group_ids[(group, title)]
        if group and gid not in seen_groups:
            group_links_en.append(f"[{group}](#group-{gid})")
            group_links_cn.append(f"[{locale['groups'][gid]}](#group-{gid})")
            toc_en.append(f"- [{group}](#group-{gid})")
            toc_cn.append(f"- [{locale['groups'][gid]}](#group-{gid})")
            seen_groups.add(gid)
        indent = "  " if group else ""
        toc_en.append(f"{indent}- [{title}](#section-{sid})")
        toc_cn.append(f"{indent}- [{locale['sections'][sid]}](#section-{sid})")
    if group_links_en:
        body += [" · ".join(group_links_en), ""]
        body_cn += [" · ".join(group_links_cn), ""]
    body += [f"<details>", f"<summary>Browse all {len(grouped)} sections</summary>", ""] + toc_en + ["", "</details>", ""]
    body_cn += [f"<details>", f"<summary>展开全部 {len(grouped)} 个子分类目录</summary>", ""] + toc_cn + ["", "</details>", ""]
    last_group = None
    for (group, title), entities in grouped.items():
        if group and group != last_group:
            gid = section_group_ids[(group, title)]
            body += [f'<a id="group-{gid}"></a>', "", f"## {group}", ""]
            body_cn += [f'<a id="group-{gid}"></a>', "", f"## {locale['groups'][gid]}", ""]
        heading = "###" if group else "##"
        guide = guides.get(section_ids[(group, title)], {})
        sid = section_ids[(group, title)]
        body += [f'<a id="section-{sid}"></a>', "", f"{heading} {title}", ""]
        body_cn += [f'<a id="section-{sid}"></a>', "", f"{heading} {locale['sections'][sid]}", ""]
        if guide.get("en"):
            body += [guide["en"], ""]
        if guide.get("zh"):
            body_cn += [guide["zh"], ""]
        body += [entry(e) for e in entities] + [""]
        body_cn += [entry(e, chinese=True) for e in entities] + [""]
        last_group = group
        for entity in entities:
            site = (entity.get("websites") or [""])[0]
            name = f"[{entity['name']}]({site})" if site else entity["name"]
            index.append(f"| {name} | {title} | {entity.get('status', '')} |")
    body += [
        "---", "", "## About & Contributing", "",
        "Curated and maintained by **[Kostja](https://alignify.co)**. Product facts are maintained in AI Product Registry; inclusion and placement are editorial choices for this list.", "",
        "To suggest a tool or correction, please review the naming and verification rules in [CONTRIBUTING.md](CONTRIBUTING.md) before opening a [GitHub Issue](https://github.com/kostja94/awesome-ai-tools/issues) or emailing **zyjstc@gmail.com**.", "",
        "## License", "", "This project is licensed under the [MIT License](LICENSE).", "",
        "## Acknowledgments", "", "Thanks to contributors and the AI community for their support and feedback.", "",
    ]
    body_cn += [
        "---", "", "## 关于与贡献", "",
        "本目录由 **[Kostja](https://alignify.co)** 整理维护。产品事实在 AI Product Registry 中维护；本清单的收录与栏目位置属于编辑选择。", "",
        "如需推荐新工具或提交勘误，请先阅读 [CONTRIBUTING.md](CONTRIBUTING.md) 中的命名与核验规范，再通过 [GitHub Issues](https://github.com/kostja94/awesome-ai-tools/issues) 或 **zyjstc@gmail.com** 提交。", "",
        "## 许可证", "", "本项目采用 [MIT 许可证](LICENSE)。", "",
        "## 致谢", "", "感谢贡献者与 AI 社区的支持和反馈。", "",
    ]
    return {
        "README.md": "\n".join(body).rstrip() + "\n",
        "README-CN.md": "\n".join(body_cn).rstrip() + "\n",
        "INDEX.md": "\n".join(index).rstrip() + "\n",
    }


def run_manager():
    """Resolve the trusted local manager only for render and publish."""
    if os.name != "nt":
        raise RuntimeError("Rendering requires the Windows temporary workspace manager")
    key = "AGENT_TEMP_RUN_MANAGER"
    location = os.environ.get(key)
    if not location:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as env:
                location = winreg.QueryValueEx(env, key)[0]
        except FileNotFoundError:
            pass
    path = Path(location or "")
    if not path.is_absolute() or path.name != "temp_run.py" or not path.is_file():
        raise RuntimeError(f"Set {key} to the absolute path of the trusted temp_run.py")
    if path.resolve() != path or path.is_relative_to(ROOT) or path.drive.startswith("\\\\"):
        raise RuntimeError("Expected an external local workspace manager without redirection")
    return runpy.run_path(str(path))["execute"]


def output_documents(docs: dict[str, str], publish: bool) -> None:
    if set(docs) != {"README.md", "README-CN.md", "INDEX.md"}:
        raise ValueError("Unexpected catalog output set")
    execute = run_manager()
    run = execute(dict(op="new", project="awesome-ai-tools", owner="catalog.py",
                       task="catalog-publish" if publish else "catalog-render",
                       source=str(ROOT), session=os.environ.get("CODEX_THREAD_ID"),
                       retention="delete-on-success" if publish else "delete-daily"))
    auth = dict(path=run["Path"], token=run["Token"])
    work = Path(run["Work"])
    targets = []
    try:
        for name, text in docs.items():
            with (work / name).open("xb") as stream:
                stream.write(text.encode("utf-8"))
        for name, text in docs.items():
            if (work / name).read_bytes() != text.encode("utf-8"):
                raise OSError(f"Preview verification failed for {name}")
        if publish:
            for name in docs:
                target = ROOT / name
                if os.path.lexists(target):
                    info = target.lstat()
                    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                            or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                        raise OSError(f"Unsafe publish destination for {name}")
                targets.append(str(target))
            for name, text in docs.items():
                (ROOT / name).write_bytes(text.encode("utf-8"))
            for name, text in docs.items():
                if (ROOT / name).read_bytes() != text.encode("utf-8"):
                    raise OSError(f"Publication verification failed for {name}")
    except Exception:
        # All preview files are reproducible from the source catalog.
        try:
            execute(dict(op="failed", **auth))
        except Exception as error:
            print(f"Unable to record failure for {work.parent.name}: {error}", file=sys.stderr)
        raise
    execute(dict(op="verified", artifacts=targets, **auth))
    print("published README.md, README-CN.md and INDEX.md" if publish else f"rendered preview to {work}")


def command_check(args: argparse.Namespace, render: bool = False, publish: bool = False) -> int:
    selection = load_yaml(CATALOG)
    registry = registry_path(selection, args.registry)
    entities = load_entities(registry)
    errors, warnings, selected = validate(selection, entities)
    for message in warnings:
        print(f"WARN  {message}")
    for message in errors:
        print(f"ERROR {message}")
    print(f"selected={len(selected)} unresolved={len(selection.get('unresolved') or [])} errors={len(errors)} warnings={len(warnings)}")
    if not (render or publish):
        locale_errors = validate_locale(selection, load_locale(), strict=True)
        print(f"chinese_publication_pending={len(locale_errors)}")
    if errors:
        return 1
    if publish and selection.get("publish_ready") is not True:
        print("ERROR publish blocked until catalog publish_ready is explicitly true")
        return 1
    if publish and selection.get("unresolved"):
        print("ERROR publish blocked until unresolved is empty")
        return 1
    if render or publish:
        locale_errors = validate_locale(selection, load_locale(), strict=True)
        if locale_errors:
            for message in locale_errors[:10]:
                print(f"ERROR {message}")
            print(f"ERROR Chinese publication blocked: {len(locale_errors)} locale errors")
            return 1
        output_documents(render_documents(selection, selected), publish)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Awesome AI Tools as a curated Registry projection")
    parser.add_argument("command", choices=("bootstrap", "check", "render", "publish"))
    parser.add_argument("--registry", help="Explicit absolute path to read-only Registry")
    parser.add_argument("--force", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.command == "bootstrap":
        return command_bootstrap(args)
    return command_check(args, render=args.command in {"render", "publish"}, publish=args.command == "publish")


if __name__ == "__main__":
    sys.exit(main())
