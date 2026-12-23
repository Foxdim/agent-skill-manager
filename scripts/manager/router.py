"""Local, deterministic skill matching. No network, skill execution or persistent index."""

import itertools
import re
import unicodedata

from .core import (SKILL_NAME_RE, emit_json, fail, load_catalog, load_manifest,
                   load_project_file, resolve_root, safe_target)

DOMAINS = {
    "frontend": "arayuz frontend html css dashboard responsive ui tailwind bootstrap blade",
    "backend": "backend api sunucu endpoint auth",
    "database": "database sql postgres mysql sqlite veritabani migration",
    "testing": "test pytest jest unittest vitest",
    "design-review": "critique audit accessibility erisilebilirlik a11y",
    "3d-graphics": "threejs webgl webgpu shader shaders glsl gltf glb blender 3d webxr r3f drei rapier tsl gltfloader orbitcontrols buffergeometry shadermaterial meshstandardmaterial gltfexporter css2drenderer css3drenderer effectcomposer",
    "game-development": "game games gameplay playtest hud arcade vfx oyun oyunu oyuna oyunda oyununa oyununda oyunumu oyunun oyununun oynanis",
    "automation": "playwright selenium scraping otomasyon automation",
    "cms": "wordpress elementor cms",
    "seo": "seo hreflang sitemap",
    "media-tts": "tts seslendirme konusma speech",
    "image-generation": "imagegen brandkit logo gorsel",
    "typography": "typography readability tipografi okunabilirlik font",
    "performance": "performance optimize performans hizlandir",
    "animation": "animation gsap motion animasyon transition",
}
INTENTS = {"build": "build create implement tasarla tasarlamak olustur yap gelistir",
           "fix": "fix repair duzelt onar", "redesign": "redesign yenile modernize",
           "review": "review audit incele degerlendir"}
FRAMEWORKS = set("react vue nuxt nextjs svelte angular django laravel blade wordpress tailwind bootstrap threejs flutter".split())
DESIGN = set("astra-html-design ui-ux-pro-max impeccable frontend-design gpt-taste high-end-visual-design brandkit design-taste-frontend website minimalist-ui".split())
SUPPORT = set("adapt polish optimize typeset clarify harden animate".split())
SIMPLE = re.compile(r"\b(typos?|yazim hatasi\w*|rename variable|degisken adi\w* degistir|version bump|surum guncelle|git status)\b")


def normalize(text):
    text = unicodedata.normalize("NFKD", text.casefold().replace("\u0131", "i"))
    return "".join(c for c in text if not unicodedata.combining(c))


def words(text):
    text = re.sub(r"\bthree(?:\.js| js| fiber)\b", "threejs", normalize(text))
    return set(re.findall(r"[a-z0-9]+", text))


def cues(tokens, mapping):
    return {key for key, aliases in mapping.items() if tokens.intersection(aliases.split())}


def frontmatter(path):
    if not path.is_file() or path.is_symlink():
        return {}
    with path.open(encoding="utf-8-sig", errors="replace") as f:
        lines = f.read(16384).splitlines()
    data = {}
    if lines and lines[0].strip() == "---":
        for line in lines[1:]:
            if line.strip() in ("---", "..."):
                break
            if line.startswith((" ", "\t")):
                continue
            key, _, value = line.partition(":")
            data[key.strip()] = value.strip().strip("\"'")
    return data


def records(args, *, catalog_only=False):
    root = resolve_root(args)
    catalog = {s["name"]: s for s in load_catalog()}
    manifest = load_manifest(root)["skills"]
    installed = set()
    if root.is_dir():
        installed = {p.name for p in root.iterdir() if SKILL_NAME_RE.fullmatch(p.name) and not p.is_symlink()
                     and (p / "SKILL.md").is_file() and not (p / "SKILL.md").is_symlink()}
    result = {}
    for name in sorted(installed | (set(catalog) if catalog_only else set())):
        target = safe_target(root, name)
        meta = catalog.get(name, {})
        front = frontmatter(target / "SKILL.md") if name in installed else {}
        summary = meta.get("summary") or front.get("description", "")
        def values(field, default=()):
            if field in meta:
                return meta[field]
            if front.get(field):
                return [v.strip(" []\"'") for v in front[field].split(",") if v.strip()]
            return sorted(default)
        keywords = values("keywords")
        tokens = words(" ".join([name, summary, *keywords]))
        result[name] = {
            "name": name, "path": target.as_posix(), "installed": name in installed,
            "inCatalog": name in catalog, "managed": bool(manifest.get(name, {}).get("repo")),
            "domains": values("domains", cues(tokens, DOMAINS)), "keywords": keywords,
            "frameworks": values("frameworks", tokens & FRAMEWORKS), "intents": values("intents"),
            "summary": summary, "role": meta.get("role", front.get("role", "supporting" if name in SUPPORT else "primary")),
            "priority": meta.get("priority", 0), "targets": meta.get("install", {}).get("targets", []),
            "conflicts": values("conflicts"), "compatibleWith": values("compatibleWith"),
        }
    return result


def relation(a, b):
    if b["name"] in a["conflicts"] or a["name"] in b["conflicts"]:
        return "conflict", "explicit conflict"
    if a["name"] in DESIGN and b["name"] in DESIGN:
        return "conflict", "competing design directions"
    if b["name"] in a["compatibleWith"] or a["name"] in b["compatibleWith"]:
        return "compatible", "declared compatible"
    return "compatible", "no declared conflict"


def score(record, query, routing):
    evidence = []
    terms = words(query)
    domains = cues(terms, DOMAINS) | terms
    explicit = record["name"] in normalize(query).split()
    is_3d = "3d-graphics" in domains or "threejs" in routing.get("frameworks", [])
    # Do not route generic UI, audio or testing requests to game specialists.
    if not explicit:
        if "threejs" in record["frameworks"] and not is_3d:
            evidence.append("no 3D context")
        if "game-development" in record["domains"] and "game-development" not in domains:
            evidence.append("no game context")
        if evidence:
            return {"name": record["name"], "role": record["role"], "installed": record["installed"],
                    "score": 0, "reasons": evidence}
    value = 0
    if "3d-assets" in record["domains"]:
        # Finding a ready-made asset is different from loading or generating one.
        asset = terms & {"model", "models", "modeli", "glb", "gltf", "asset", "assets", "varlik", "paketi", "pack", "packs"}
        discovery = terms & {"cc0", "indir", "bul", "ara", "download", "free", "ucretsiz", "hazir", "find", "search"}
        pack = terms & {"pack", "packs", "paketi"} and terms & {"asset", "assets", "game", "oyun"}
        context = is_3d or terms & {"unity", "godot", "cc0"} or "game-development" in domains
        if "3dassets" in terms or (context and (pack or (asset and discovery))):
            evidence.append("3D asset discovery")
            value += 20
        elif not explicit:
            return {"name": record["name"], "role": record["role"], "installed": record["installed"],
                    "score": 0, "reasons": ["no asset discovery request"]}
    for key, tokens, weight in (("keywords", terms, 4), ("frameworks", terms, 5), ("domains", domains, 3)):
        matches = {normalize(t) for t in record[key]} & tokens
        if matches:
            evidence.append(f"{key}: {', '.join(sorted(matches))}")
            value += len(matches) * weight
    if explicit:
        evidence.append("explicit skill name")
        value += 50
    elif words(record["name"]) & terms - {"3d"}:
        evidence.append("name overlap")
        value += 3
    overlap = words(record["summary"]) & terms - {"make", "with", "this", "build", "create", "design", "bir", "icin"}
    if any(len(t) > 3 for t in overlap):
        value += 1
        evidence.append("summary overlap")
    if value:
        if set(record["intents"]) & (terms | cues(terms, INTENTS)):
            value += 2
            evidence.append("intent match")
        if record["name"] in routing.get("prefer", []):
            value += 5
            evidence.append("project preference")
        if set(record["frameworks"]) & set(routing.get("frameworks", [])):
            value += 3
            evidence.append("project framework")
    return {"name": record["name"], "role": record["role"], "installed": record["installed"],
            "score": value, "reasons": evidence}


def recommend(args, skills, agent, routing):
    query = args.query
    simple = bool(SIMPLE.search(normalize(query)))
    result = {"query": query, "agent": agent, "simple": simple, "primary": None, "supports": [], "excluded": []}
    if simple:
        result["note"] = "routine task: no skill needed"
        return result
    ranked = []
    for name, record in skills.items():
        if name in routing.get("exclude", []) or (record["targets"] and agent not in record["targets"]):
            result["excluded"].append({"name": name, "reason": "project or agent restriction"})
            continue
        ranked.append(score(record, query, routing))
    ranked.sort(key=lambda s: (-s["score"], not s["installed"], -skills[s["name"]]["priority"], s["name"]))
    primary = next((s for s in ranked if s["score"] and s["role"] == "primary"), None)
    if not primary:
        result["note"] = "no matching primary skill"
        return result
    result["primary"] = primary
    chosen = [skills[primary["name"]]]
    supports = [s for s in ranked if s["role"] == "supporting"]
    supports.sort(key=lambda s: (not s["score"], relation(chosen[0], skills[s["name"]])[1] != "declared compatible"))
    for item in [*supports, *(s for s in ranked if s["role"] != "supporting")]:
        candidate = skills[item["name"]]
        if item == primary:
            continue
        pairs = [relation(c, candidate) for c in chosen]
        conflict = next((why for status, why in pairs if status == "conflict"), None)
        if conflict and item["score"]:
            result["excluded"].append({"name": item["name"], "reason": conflict})
        if conflict or item["role"] != "supporting" or len(chosen) == 3:
            continue
        if pairs[0][1] == "declared compatible":
            item["reasons"].append("declared compatible")
        elif not item["score"]:
            continue
        result["supports"].append(item)
        chosen.append(candidate)
    return result


def run(args):
    project = load_project_file()[0] if args.project else {}
    agent = project.get("agent", args.agent or "kilo")
    routing = project.get("routing", {})
    skills = records(args, catalog_only=args.command != "scan")
    if args.command == "scan":
        payload = {"agent": agent, "root": str(resolve_root(args)), "skills": list(skills.values())}
        lines = [f"{n}: {'managed' if s['managed'] else 'manual'} [{', '.join(s['domains'])}]" for n, s in skills.items()]
    elif args.command == "recommend":
        payload = recommend(args, skills, agent, routing)
        lines = [payload["note"]] if not payload["primary"] else []
        for item in [payload["primary"], *payload["supports"]]:
            if item:
                origin = "installed" if item["installed"] else "catalog only"
                lines.append(f"{item['role']}: {item['name']} ({origin}, score {item['score']}) - {', '.join(item['reasons'])}")
    elif args.command == "explain":
        if args.name not in skills:
            fail(f"unknown skill: {args.name}")
        s = skills[args.name]
        supported = not s["targets"] or agent in s["targets"]
        reasons = ["Evidence score, not a probability."]
        if not supported:
            reasons.append(f"catalog does not declare support for {agent}")
        if args.name in routing.get("exclude", []):
            reasons.append("excluded by project preferences")
        matches = [score(s, args.query, routing)] if args.query else []
        payload = {**s, "agent": agent, "agentSupport": supported, "reasons": reasons, "matches": matches}
        lines = [f"{args.name}: {s['role']} [{', '.join(s['domains'])}]", *reasons]
        if matches:
            lines.extend(matches[0]["reasons"])
    else:
        names = sorted(set(args.names or [n for n, s in skills.items() if s["installed"]]))
        for name in names:
            if name not in skills:
                fail(f"unknown skill: {name}")
        results, lines = [], []
        for a, b in itertools.combinations(names, 2):
            status, why = relation(skills[a], skills[b])
            if args.names or status == "conflict":
                results.append({"pair": [a, b], "relation": status, "reason": why})
                lines.append(f"{a} / {b}: {status} ({why})")
        payload = {"skills": names, "results": results}
    if args.json:
        emit_json(payload)
    else:
        print("\n".join(lines) or "no results")


def register(sub, add_target_flags):
    for name, description in (("scan", "scan installed metadata"), ("recommend", "rank local skills and catalog candidates"),
                              ("explain", "explain a skill match"), ("conflicts", "compare skill compatibility")):
        parser = sub.add_parser(name, help=description)
        add_target_flags(parser)
        if name == "recommend":
            parser.add_argument("query")
        elif name == "explain":
            parser.add_argument("name")
            parser.add_argument("query", nargs="?")
        elif name == "conflicts":
            parser.add_argument("names", nargs="*")
        parser.add_argument("--json", action="store_true")
        parser.set_defaults(func=run)
