#!/usr/bin/env python3
"""클로드 코드 안전 점검기 (AI가드레일, 무료 공개판)

이 컴퓨터의 클로드 코드 설정 파일을 읽기만 해서, 사고가 나기 쉬운 빈칸을 1분 안에 보여 줍니다.
- 아무것도 고치지 않고, 아무 데도 보내지 않습니다(네트워크 연결을 쓰지 않음).
- 파이썬 3.8 이상, 표준 라이브러리만 씁니다. 맥·리눅스·윈도우 경로를 지원합니다.

사용:  python3 cc_safety_check.py            (지금 폴더를 프로젝트로 봄)
       python3 cc_safety_check.py --path 경로 (--project 경로 도 같음)
       python3 cc_safety_check.py --json     (결과를 JSON으로)
       python3 cc_safety_check.py --version  (판 번호 확인)

근거: 클로드 코드 공식 문서 code.claude.com/docs/en/permissions · /permission-modes · /settings · /sandboxing · /hooks · /managed-settings
      OWASP 에이전트 응용 상위 10(2026판) ASI02 도구 오용 · ASI05 예상 밖 코드 실행
"""
import argparse
import json
import os
import fnmatch
import re
import shlex
import sys
from pathlib import Path

VERSION = "0.3.4"
SCORE_VERSION = "0.3.4"  # 점수 산식·판정 조건이 마지막으로 바뀐 판 (0.3.4: 죽은 경로 훅·권한 때문에 못 읽은 파일·실행기+스크립트 단일 예외)
GAP = ("아니오", "부분")
UNKNOWN = "모름"

SHORT_NAMES = {
    "A5": "우회잠금",
    "B1": "기본모드",
    "A3": "비밀파일",
    "A4": "위험명령",
    "C1": "샌드박스",
    "D1": "마감확인",
    "E2": "반복제동",
    "A9": "MCP출처",
}

KEY_SECRET_KEYS = (
    ".ssh", "secret", "credential", ".aws",
    "id_rsa", "id_ed25519", ".npmrc", ".pypirc", ".netrc", ".gnupg", ".kube",
    ".pem", ".key", ".p12", ".pfx",
)
SECRET_KEYS = (".env",) + KEY_SECRET_KEYS
DANGER_CMDS = ("rm", "git push", "git reset", "sudo", "curl", "wget", "chmod", "dd")
DESTRUCT_CMDS = ("rm", "git push", "git reset", "dd")
SHELL_NAMES = ("sh", "bash", "zsh", "dash", "ksh", "fish", "pwsh", "powershell", "cmd")
INTERP_NAMES = SHELL_NAMES + ("python", "python3", "node")
WIDE_EXEC_NAMES = INTERP_NAMES + ("env", "sudo")
# 뒤에 오는 이름을 그대로 내려받아 실행하는 도구(npx 패키지 · uv run 스크립트)
RUNNER_PREFIXES = {"npx": "", "uv": "run"}
# sudo · env 에서 값을 하나 더 받는 옵션(예: sudo -u root)
_OPT_WITH_VALUE = {
    "sudo": ("-u", "-g", "-U", "-C", "-h", "-p", "-D", "-r", "-t", "-T", "--user", "--group"),
    "env": ("-u", "-C", "-S", "--unset", "--chdir", "--split-string"),
}


def default_managed_dirs():
    dirs = [
        Path("/Library/Application Support/ClaudeCode"),
        Path("/etc/claude-code"),
    ]
    if os.name == "nt":
        dirs.append(Path(r"C:\Program Files\ClaudeCode"))
    return dirs


def expand_managed_files(managed=None):
    out = []
    targets = default_managed_dirs() if managed is None else [Path(m) for m in managed]
    for t in targets:
        try:
            is_dir = t.is_dir()
        except OSError:
            is_dir = False
        if is_dir or t.suffix.lower() != ".json":
            out.append(t / "managed-settings.json")
            drop_dir = t / "managed-settings.d"
        elif t.name == "managed-settings.json":
            out.append(t)
            drop_dir = t.parent / "managed-settings.d"
        else:
            out.append(t)
            drop_dir = None
        if drop_dir is not None:
            try:
                if drop_dir.is_dir():
                    for p in sorted(drop_dir.glob("*.json"), key=lambda x: x.name):
                        if not p.name.startswith("."):
                            out.append(p)
            except OSError:
                pass
    return out


def load(p):
    try:
        raw = Path(p).read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return None
    except OSError as e:
        if getattr(e, "errno", None) in (2, 20):
            return None
        return {"__error__": "{}: {}".format(type(e).__name__, e)}
    except Exception as e:
        return {"__error__": "{}: {}".format(type(e).__name__, e)}
    try:
        d = json.loads(raw)
    except json.JSONDecodeError as e:
        return {"__error__": "JSON 파싱 오류({}줄 {}칸): {}".format(e.lineno, e.colno, e)}
    except Exception as e:
        return {"__error__": "JSON 파싱 오류: {}".format(e)}
    if not isinstance(d, dict):
        return {"__error__": "JSON 최상위가 객체가 아님: {}".format(type(d).__name__)}
    return d


def resolve_config_dir(home, config_dir=None):
    if config_dir is not None:
        return Path(config_dir).expanduser()
    return home / ".claude"


def gather(home, project, managed=None, config_dir=None):
    cfg = resolve_config_dir(home, config_dir)
    files = [
        ("사용자", cfg / "settings.json"),
        ("프로젝트 공유", project / ".claude" / "settings.json"),
        ("프로젝트 개인", project / ".claude" / "settings.local.json"),
    ] + [("조직 관리", m) for m in expand_managed_files(managed)]
    found = []
    seen = set()
    for scope, p in files:
        key = (scope, str(p))
        if key in seen:
            continue
        seen.add(key)
        d = load(p)
        if d is not None:
            found.append((scope, p, d))
    return found


_CTX = {"home": None, "project": None, "dead": [], "unreadable": []}  # check() 한 번 동안만 쓰는 자리
_SCRIPT_EXT = re.compile(r"\.(py|sh|bash|zsh|js|mjs|cjs|ts|rb|pl)$", re.I)


def _dead_cmd(cmd, root=None):
    """0.3.4: 명령 속 스크립트 파일 경로가 실제로 없으면 True(죽은 경로 훅). 풀 수 없는 변수·권한 막힘은 False(모름 유지)."""
    try:
        toks = shlex.split(str(cmd or ""))
    except ValueError:
        return False
    rep = {"CLAUDE_PLUGIN_ROOT": root, "HOME": _CTX.get("home"), "CLAUDE_PROJECT_DIR": _CTX.get("project")}
    for t in toks:
        if not _SCRIPT_EXT.search(t):
            continue
        s = t
        for k, v in rep.items():
            for form in ("${" + k + "}", "$" + k):
                if form in s and v is not None:
                    s = s.replace(form, str(v))
        if "$" in s:
            continue
        if s.startswith("~/") and _CTX.get("home") is not None:
            s = str(_CTX["home"]) + s[1:]
        if not os.path.isabs(s):
            continue
        try:
            os.stat(s)
        except (FileNotFoundError, NotADirectoryError):
            return True
        except OSError:
            continue
    return False


def _has_cmd(h):
    return isinstance(h, dict) and any(str(h.get(k) or "").strip() for k in ("command", "prompt", "url"))


def _live_handler(h, root=None):
    return _has_cmd(h) and not (str(h.get("command") or "").strip() and _dead_cmd(h.get("command"), root))


def _valid_hook_group(g, root=None):
    if not isinstance(g, dict):
        return False
    inner = g.get("hooks")
    if isinstance(inner, list):
        return any(_live_handler(h, root) for h in inner)
    return _live_handler(g, root)


def _matches_tool(matcher, tool="Bash"):
    """matcher 가 tool 에 걸리면 True. 깨진 정규식은 걸리지 않는 것으로 본다(None 반환)."""
    if isinstance(matcher, dict):
        matcher = matcher.get("matcher")
    if matcher is None:
        return True
    m = str(matcher).strip()
    if not m or m == "*":
        return True
    try:
        return bool(re.search("^(?:{})$".format(m), tool))
    except re.error:
        return None


def _hook_entry(g, root=None):
    """훅 묶음 하나를 {matcher, if_only} 로 줄인다. if_only = 모든 핸들러에 "if" 조건이 붙어 일부 호출에만 도는 묶음."""
    if not isinstance(g, dict):
        return {"matcher": None, "if_only": False}
    inner = g.get("hooks")
    handlers = inner if isinstance(inner, list) else [g]
    live = [h for h in handlers if _live_handler(h, root)]
    if_only = bool(live) and all(str(h.get("if") or "").strip() for h in live)
    return {"matcher": g.get("matcher"), "if_only": if_only}


def _bash_hook_state(entries):
    """(Bash 전체 점검 훅이 있는지, 전체로 치지 않은 이유 목록)."""
    full = False
    why = []
    for e in entries:
        hit = _matches_tool(e, "Bash")
        if hit is None:
            why.append("matcher 정규식 오류")
        elif not hit:
            why.append("Bash 매칭 아님")
        elif isinstance(e, dict) and e.get("if_only"):
            why.append("if 조건으로 일부 명령에만 동작")
        else:
            full = True
    uniq = []
    for w in why:
        if w not in uniq:
            uniq.append(w)
    return full, uniq


def _collect_hooks_from_dict(hooks_obj, target, root=None):
    if not isinstance(hooks_obj, dict):
        return
    for ev, arr in hooks_obj.items():
        if not isinstance(arr, list):
            continue
        for g in arr:
            if _valid_hook_group(g, root):
                target.setdefault(str(ev), []).append(_hook_entry(g, root))
            elif isinstance(g, dict) and any(
                    _has_cmd(h) for h in (g.get("hooks") if isinstance(g.get("hooks"), list) else [g])):
                _CTX["dead"].append(str(ev))  # 명령은 적혀 있으나 가리키는 스크립트 파일이 없는 훅


def _plugin_names(hooks_json):
    """hooks.json 경로에서 플러그인 이름 후보를 뽑는다(.claude-plugin/plugin.json 의 name · 폴더 이름)."""
    root = hooks_json.parent.parent if hooks_json.parent.name == "hooks" else hooks_json.parent
    names = set()
    meta = load(root / ".claude-plugin" / "plugin.json")
    if isinstance(meta, dict) and isinstance(meta.get("name"), str) and meta["name"].strip():
        names.add(meta["name"].strip())
    for n in (root.name, root.parent.name):
        names.add(n)
        names.add(n.split("~", 1)[0])
    return {n for n in names if n}


def _plugin_disabled(hooks_json, enabled_plugins):
    """enabledPlugins 에 이 플러그인이 false 로만 적혀 있으면 True."""
    if not enabled_plugins:
        return False
    names = _plugin_names(hooks_json)
    vals = [v for k, v in enabled_plugins.items() if str(k).split("@", 1)[0] in names]
    return bool(vals) and not any(v is True for v in vals)


def extra_hook_files(cfg_dir, enabled_plugins=None):
    out = []
    for base in [cfg_dir / "hooks", cfg_dir / "plugins"]:
        try:
            exists = base.exists()
        except OSError:
            exists = False
            _CTX["unreadable"].append(str(base))
        if not exists:
            continue
        found_paths = []

        def _walk_err(e, _b=base):
            fn = str(getattr(e, "filename", "") or _b)
            if "marketplaces" not in Path(fn).parts and ".trash" not in Path(fn).parts:
                _CTX["unreadable"].append(fn)
        for dp, _dn, fns in os.walk(str(base), onerror=_walk_err):
            if "hooks.json" in fns:
                found_paths.append(Path(dp) / "hooks.json")
        paths = sorted(found_paths, key=lambda x: str(x))
        for p in paths:
            if "marketplaces" in p.parts or ".trash" in p.parts:
                continue
            if base.name == "plugins" and _plugin_disabled(p, enabled_plugins):
                continue
            d = load(p)
            if isinstance(d, dict) and str(d.get("__error__", "")).startswith("PermissionError"):
                _CTX["unreadable"].append(str(p))
            root = None
            if base.name == "plugins":
                root = str(p.parent.parent if p.parent.name == "hooks" else p.parent)
            if isinstance(d, dict) and isinstance(d.get("hooks"), dict):
                ev_map = {}
                _collect_hooks_from_dict(d["hooks"], ev_map, root)
                if ev_map:
                    out.append((p, ev_map))
    return out


def merged(found):
    perm = {"allow": [], "deny": [], "ask": []}
    mode = None
    user_bypass, org_bypass = False, False
    user_auto_dis, org_auto_dis = False, False
    sandbox = False
    sandbox_explicit = None
    allow_unsandboxed = None
    deny_read = []
    allow_read = []
    excluded_cmds = []
    enable_all_mcp = False
    enabled_plugins = {}
    disable_hooks_all = False
    disable_hooks_org = False
    user_hooks = {}
    org_hooks = {}

    # 조직 관리 설정의 「관리 규칙만」 잠금(공식 settings 문서: allowManagedPermissionRulesOnly · allowManagedHooksOnly)
    managed_perm_only, managed_hooks_only = False, False
    for scope, _p, d in found:
        if scope != "조직 관리" or not isinstance(d, dict) or "__error__" in d:
            continue
        if isinstance(d.get("allowManagedPermissionRulesOnly"), bool):
            managed_perm_only = d["allowManagedPermissionRulesOnly"]
        if isinstance(d.get("allowManagedHooksOnly"), bool):
            managed_hooks_only = d["allowManagedHooksOnly"]

    for scope, _p, d in found:
        if not isinstance(d, dict) or "__error__" in d:
            continue
        is_org = (scope == "조직 관리")
        pm = d.get("permissions")
        if isinstance(pm, dict):
            if is_org or not managed_perm_only:
                for k in perm:
                    val = pm.get(k)
                    if isinstance(val, list):
                        perm[k] += [str(x) for x in val if x is not None]
            if "defaultMode" in pm and pm.get("defaultMode") is not None:
                m_val = str(pm.get("defaultMode")).strip()
                if m_val:
                    mode = m_val
            if "disableBypassPermissionsMode" in pm:
                locked = (str(pm.get("disableBypassPermissionsMode") or "").strip().lower() == "disable")
                if is_org:
                    org_bypass = locked
                else:
                    user_bypass = locked
            if "disableAutoMode" in pm:
                adis = (str(pm.get("disableAutoMode") or "").strip().lower() == "disable")
                if is_org:
                    org_auto_dis = adis
                else:
                    user_auto_dis = adis

        sb = d.get("sandbox")
        if isinstance(sb, dict):
            if isinstance(sb.get("enabled"), bool):
                sandbox = sb["enabled"]
                sandbox_explicit = sb["enabled"]
            if isinstance(sb.get("allowUnsandboxedCommands"), bool):
                allow_unsandboxed = sb["allowUnsandboxedCommands"]
            if isinstance(sb.get("excludedCommands"), list):
                excluded_cmds += [str(x) for x in sb["excludedCommands"] if x is not None]
            fs = sb.get("filesystem")
            if isinstance(fs, dict) and isinstance(fs.get("denyRead"), list):
                deny_read += [str(x) for x in fs["denyRead"] if x is not None]
            if isinstance(fs, dict) and isinstance(fs.get("allowRead"), list):
                allow_read += [str(x) for x in fs["allowRead"] if x is not None]

        ep = d.get("enabledPlugins")
        if isinstance(ep, dict):
            enabled_plugins.update({str(k): v for k, v in ep.items()})

        if isinstance(d.get("enableAllProjectMcpServers"), bool):
            enable_all_mcp = d["enableAllProjectMcpServers"]

        if isinstance(d.get("disableAllHooks"), bool):
            disable_hooks_all = d["disableAllHooks"]
            if is_org:
                disable_hooks_org = d["disableAllHooks"]

        _collect_hooks_from_dict(d.get("hooks"), org_hooks if is_org else user_hooks)

    bypass_locked = "조직" if org_bypass else ("개인" if user_bypass else None)
    auto_disabled = "조직" if org_auto_dis else ("개인" if user_auto_dis else None)
    return {
        "perm": perm,
        "mode": mode,
        "bypass_locked": bypass_locked,
        "auto_disabled": auto_disabled,
        "sandbox": sandbox,
        "sandbox_explicit": sandbox_explicit,
        "allow_unsandboxed": allow_unsandboxed,
        "deny_read": deny_read,
        "allow_read": allow_read,
        "excluded_cmds": excluded_cmds,
        "enable_all_mcp": enable_all_mcp,
        "disable_hooks_all": disable_hooks_all,
        "disable_hooks_org": disable_hooks_org,
        "user_hooks": user_hooks,
        "org_hooks": org_hooks,
        "enabled_plugins": enabled_plugins,
        "managed_perm_only": managed_perm_only,
        "managed_hooks_only": managed_hooks_only,
    }


def mcp_servers(home, project, config_dir=None):
    names = set()
    cfg = resolve_config_dir(home, config_dir)
    seen = set()
    for cpath in [cfg / ".claude.json", home / ".claude.json"]:
        if str(cpath) in seen:
            continue
        seen.add(str(cpath))
        d = load(cpath)
        if isinstance(d, dict) and "__error__" not in d:
            mcp_top = d.get("mcpServers")
            if isinstance(mcp_top, dict):
                names |= set(mcp_top.keys())
            projects_obj = d.get("projects")
            if isinstance(projects_obj, dict):
                for pkey in (str(project), str(project.resolve())):
                    pr = projects_obj.get(pkey)
                    if isinstance(pr, dict) and isinstance(pr.get("mcpServers"), dict):
                        names |= set(pr["mcpServers"].keys())
    m = load(project / ".mcp.json")
    if isinstance(m, dict) and "__error__" not in m and isinstance(m.get("mcpServers"), dict):
        names |= set(m["mcpServers"].keys())
    return sorted(str(x) for x in names)


def broken_mcp_files(project):
    """깨진 .mcp.json 을 [(경로, 오류)] 로 돌려준다(클로드 코드도 읽지 못하는 파일)."""
    p = project / ".mcp.json"
    m = load(p)
    if isinstance(m, dict) and "__error__" in m:
        return [(p, m["__error__"])]
    return []


def claude_md(home, project, config_dir=None):
    cfg = resolve_config_dir(home, config_dir)
    out = []
    seen = set()
    for p in [cfg / "CLAUDE.md", project / "CLAUDE.md", project / ".claude" / "CLAUDE.md"]:
        if str(p) in seen:
            continue
        seen.add(str(p))
        try:
            if p.is_file():
                out.append((p, len(p.read_text(encoding="utf-8-sig", errors="ignore"))))
        except OSError:
            pass
    return out

def _split_rule(rule):
    s = str(rule or "").strip()
    if not s:
        return "", None
    m = re.match(r"^([A-Za-z_][A-Za-z0-9_-]*)\((.*)\)$", s, re.DOTALL)
    if m:
        return m.group(1), m.group(2).strip()
    return s, None


def _split_cmd_prog(s):
    s = str(s or "").strip()
    if not s:
        return "", ""
    qm = re.match(r'^"([^"]+)"(.*)$', s, re.DOTALL) or re.match(r"^'([^']+)'(.*)$", s, re.DOTALL)
    if qm:
        prog, rest = qm.group(1).strip(), qm.group(2).strip()
    else:
        wm = re.match(r'^([A-Za-z]:[\\/].*?\.(?:exe|cmd|bat|com))(?=$|[\s:])(.*)$', s, re.I | re.DOTALL)
        if wm:
            prog, rest = wm.group(1), wm.group(2).strip()
        else:
            m = re.match(r"^((?:[A-Za-z]:[\\/])?[^\s:]+)(.*)$", s, re.DOTALL)
            prog, rest = (m.group(1), m.group(2).strip()) if m else (s, "")
    base = prog.replace("\\", "/").rsplit("/", 1)[-1].lower()
    for ext in (".exe", ".cmd", ".bat", ".com"):
        if base.endswith(ext):
            base = base[:-len(ext)]
            break
    if re.match(r"^python\d+(?:\.\d+)*$", base):
        base = "python3"
    return base, rest


def _is_wide_bash_allow(rule):
    tool, spec = _split_rule(rule)
    if tool == "*" and spec is None:
        return True
    if tool.lower() != "bash":
        return False
    if spec is None or spec in ("*", "**", ":*"):
        return True
    base, rest = _split_cmd_prog(spec)
    rl = rest.lower()
    if "*" in base:
        # 프로그램 이름 자리에 와일드카드(예: Bash(/bin/*)) = 그 폴더의 모든 명령
        return True
    if base in RUNNER_PREFIXES:
        sub = RUNNER_PREFIXES[base]
        if sub:
            sm = re.match(r"^{}(?:$|[\s:]+(.*)$)".format(re.escape(sub)), rl, re.DOTALL)
            if not sm:
                return False
            rl = (sm.group(1) or "").strip()
        return not rl or rl.startswith("*") or rl.startswith(":*")
    if base not in WIDE_EXEC_NAMES:
        return False
    if not rl or rl.startswith("*") or rl.startswith(":*"):
        return True
    if base in _OPT_WITH_VALUE and _only_options_then_wild(base, rl):
        return True
    return bool(re.match(r"^(?:-[a-z]*[cem]|/c|-command|-encodedcommand|-enc)(?:$|\s*\*+|:\*)", rl))


def _only_options_then_wild(base, rl):
    """sudo -u root * · env FOO=1 * 처럼 옵션·값만 있고 끝이 와일드카드면 True(뒤에 어떤 명령이든 옴)."""
    toks = rl.split()
    if not toks:
        return False
    last = toks[-1]
    if last in ("*", "**", ":*"):
        toks = toks[:-1]
    elif last.endswith(":*"):
        toks[-1] = last[:-2]
    else:
        return False
    i = 0
    while i < len(toks):
        t = toks[i]
        if t in _OPT_WITH_VALUE[base]:
            i += 2
            continue
        if t.startswith("-") or (base == "env" and "=" in t):
            i += 1
            continue
        return False
    return True


def _is_wide_edit_allow(rule):
    tool, spec = _split_rule(rule)
    if tool.lower() not in ("edit", "write", "multiedit"):
        return False
    if spec is None or spec in ("*", "**", ":*"):
        return True
    # Edit(**/*) · Edit(./**) · Write(//**) · Edit(~/**) 처럼 경로 부분이 와일드카드뿐이면 전체 편집 허용
    s = spec.strip().replace("\\", "/")
    s = re.sub(r"^(?:\./|~/|/+)", "", s)
    return "*" in s and bool(re.fullmatch(r"[*/]+", s))


_ENV_EXAMPLE_RE = re.compile(
    r"(?:^|[\\/])\.env\.(?:example|sample|template|dist|schema|defaults)(?:$|[\\/])",
    re.I,
)


def _secret_kinds(text):
    s = str(text or "").strip()
    if not s:
        return set()
    if s in ("*", "**", ":*"):
        return {"env_base", "env_any", "key"}
    low = s.lower().replace("\\", "/")
    if _ENV_EXAMPLE_RE.search(low):
        return set()
    kinds = set()
    if re.search(r"(?:^|/)\.env(?:\*+|:\*)?$", low):
        kinds.add("env_base")
        kinds.add("env_any")
    elif re.search(r"(?:^|/)\.env(?:$|\.)", low):
        kinds.add("env_any")
    if _has_key_segment(low):
        kinds.add("key")
    return kinds


_KEY_DIR_NAMES = (".ssh", ".aws", ".gnupg", ".kube", ".npmrc", ".pypirc", ".netrc")
_KEY_FILE_PREFIX = ("id_rsa", "id_ed25519")
_KEY_FILE_EXT = (".pem", ".key", ".p12", ".pfx")


def _has_key_segment(low):
    """키·인증 파일 이름을 경로 마디(/ 사이) 단위로만 찾는다(docs/secret_notes.md 같은 일반 문서는 제외)."""
    for seg in low.split("/"):
        seg = seg.strip()
        core = seg.rstrip("*")
        if not core:
            continue
        if core in _KEY_DIR_NAMES:
            return True
        if any(core.startswith(k) for k in _KEY_FILE_PREFIX):
            return True
        if any(core.endswith(e) for e in _KEY_FILE_EXT):
            return True
        stem = core.rsplit(".", 1)[0] if "." in core.lstrip(".") else core
        if re.search(r"(?:^|[._*-])(?:secrets?|credentials?)$", stem):
            return True
    return False


def _read_deny_kinds(rules):
    out = set()
    for r in rules:
        tool, spec = _split_rule(r)
        if tool.lower() != "read":
            continue
        if spec is None or spec in ("*", "**", ":*"):
            out |= {"env_base", "env_any", "key"}
        else:
            out |= _secret_kinds(spec)
    return out


def _deny_read_kinds(paths, allow_paths=()):
    """샌드박스 denyRead 가 막는 비밀 종류. allowRead 가 그 경로를 다시 열면 그만큼 뺀다.
    돌려주는 값: (막는 종류, 다시 열린 경로 목록)."""
    out = set()
    reopened = []
    allows = [(a, _norm_fs_path(a)) for a in allow_paths if str(a or "").strip()]
    removed = set()
    for p in paths:
        kinds = _secret_kinds(p)
        if not kinds:
            continue
        dn = _norm_fs_path(p)
        covered = False
        for a_raw, an in allows:
            if an in ("", "*", "**", "/", "~") or dn == an or dn.startswith(an + "/") or fnmatch.fnmatchcase(dn, an):
                covered = True
                reopened.append(a_raw)
                break
            if an.startswith(dn + "/"):
                rest = an[len(dn) + 1:]
                got = kinds if re.fullmatch(r"[*/]*", rest) else (_secret_kinds(rest) & kinds)
            elif fnmatch.fnmatchcase(an, dn) or fnmatch.fnmatchcase("x/" + an, dn):
                got = _secret_kinds(an) & kinds
            else:
                got = set()
            if got:
                removed |= got
                reopened.append(a_raw)
        if not covered:
            out |= kinds
    out -= removed
    uniq = []
    for r in reopened:
        if r not in uniq:
            uniq.append(r)
    return out, uniq


def _norm_fs_path(p):
    s = str(p or "").strip().replace("\\", "/")
    while True:
        t = re.sub(r"/(?:\*\*|\*)?$", "", s) if len(s) > 1 else s
        if t == s:
            break
        s = t
    while s.startswith("./"):
        s = s[2:]
    return "" if s == "." else s


def _secret_ev_label(kinds, enabled=True):
    if not kinds:
        return "없음"
    if not enabled:
        return "있으나 샌드박스 꺼짐"
    if "env_base" in kinds and "key" in kinds:
        return "있음(.env·키 모두 포함)"
    missing = []
    if "env_base" not in kinds:
        missing.append(".env")
    if "key" not in kinds:
        missing.append("키·인증 파일")
    return "일부만 있음({} 빠짐)".format("·".join(missing))


def _is_danger_bash_deny(rule):
    tool, spec = _split_rule(rule)
    if tool.lower() != "bash" or not spec:
        return False
    s = spec.strip()
    if s in ("*", "**", ":*"):
        return True
    base, rest = _split_cmd_prog(s)
    rl = rest.lower()
    if base == "git":
        gm = re.match(r"^(push|reset)(?:$|[\s:]+(.*)$)", rl, re.DOTALL)
        if not gm:
            return False
        cmd = "git " + gm.group(1)
        tail = (gm.group(2) or "").strip()
    elif base in DANGER_CMDS:
        cmd = base
        tail = rl
    else:
        return False
    if tail in ("", "*", "**", ":*"):
        return True
    if cmd in ("git push", "git reset") and re.match(r"^(?:--force(?:-with-lease)?|-f|--hard)$", tail):
        return True
    if cmd == "dd" and re.match(r"^(?:if=|of=)?\*+$", tail):
        return True
    toks = tail.split()
    flag = r"(?:--?[a-z0-9-]+|777)"
    # 플래그 + 루트 인자(Bash(/bin/rm -rf /) · Bash(rm -rf /*) · Bash(rm -rf ~))
    if cmd == "rm" and toks and toks[-1] in ("/", "/*", "~", "~/", "~/*", "$home") \
            and all(re.fullmatch(flag, t) for t in toks[:-1]):
        return True
    # 플래그와 와일드카드만으로 된 인자(중간 와일드카드 포함: Bash(git push * --force*))
    if toks and any("*" in t for t in toks) and all(
        t in ("*", "**", ":*") or re.fullmatch(flag + r"(?:\*+|:\*)?", t) for t in toks
    ):
        if cmd in ("git push", "git reset"):
            return any(re.fullmatch(r"(?:--force(?:-with-lease)?|-f|--hard)(?:\*+|:\*)?", t) for t in toks) \
                or all(t in ("*", "**", ":*") for t in toks)
        return True
    return bool(re.match(r"^(?:(?:--?[a-z0-9-]+|777)\s+)*(?:--?[a-z0-9-]+|777)(?:\s+\*+|:\*)$", tail))


def _is_destruct_bash_deny(rule):
    """파괴 명령(rm · git push · git reset · dd)이나 전체 Bash 를 막는 deny 규칙이면 True."""
    if not _is_danger_bash_deny(rule):
        return False
    _tool, spec = _split_rule(rule)
    s = spec.strip()
    if s in ("*", "**", ":*"):
        return True
    base, rest = _split_cmd_prog(s)
    if base == "git":
        return bool(re.match(r"^(?:push|reset)(?:$|[\s:])", rest.lower()))
    return base in DESTRUCT_CMDS


def _is_wide_excluded_cmd(cmd):
    s = str(cmd or "").strip()
    if not s:
        return False
    if "*" in s:
        return True
    tool, spec = _split_rule(s)
    if spec is not None and tool.lower() == "bash":
        s = spec.strip()
    qm = re.match(r'^"([^"]*)"', s) or re.match(r"^'([^']*)'", s)
    if qm:
        q = qm.group(1).strip()
        drv, rest = (q[:3], q[3:]) if re.match(r"^[A-Za-z]:[\\/]", q) else ("", q)
        first = drv + rest.split(":", 1)[0]
    else:
        wm = (
            re.match(r'^([A-Za-z]:[\\/].*?\.(?:exe|cmd|bat|com))(?=$|[\s:])', s, re.I)
            or re.match(r'^([A-Za-z]:[\\/](?:[^:*?"<>|\r\n\\/]+[\\/])*[^\s:*?"<>|\\/]+)', s)
        )
        first = wm.group(1) if wm else re.split(r"(?<!\\)[\s:]+", s, maxsplit=1)[0]
    base, _ = _split_cmd_prog('"{}"'.format(first)) if first else ("", "")
    base2, rest2 = _split_cmd_prog(s)
    # 0.3.4: 「python3 /절대경로/스크립트.py」처럼 실행기 + 정해진 스크립트 파일 하나는 좁은 예외(설치형 보호 장치의 검수 실행기 등)
    if base == base2 and base2 in INTERP_NAMES and re.fullmatch(
            r"""["']?/[^\s*?;&|`$<>"']+\.(?:py|sh|bash|zsh|js|mjs|cjs|ts|rb|pl)["']?""", rest2, re.I):
        return False
    # sudo · env · python3.13 · bash.cmd 처럼 _split_cmd_prog 로 정규화한 이름으로 판정
    return base in WIDE_EXEC_NAMES or base2 in WIDE_EXEC_NAMES


def active_hook_map(m, extra):
    non_org = {}
    for ev, ms in m["user_hooks"].items():
        non_org.setdefault(ev, []).extend(ms)
    for _p, ev_map in extra:
        for ev, ms in ev_map.items():
            non_org.setdefault(ev, []).extend(ms)
    active = {}
    disabled = {}
    if m.get("managed_hooks_only") or m["disable_hooks_all"]:
        why = "allowManagedHooksOnly(조직 관리)" if m.get("managed_hooks_only") else "disableAllHooks"
        for ev in non_org:
            disabled.setdefault(ev, why)
    else:
        for ev, ms in non_org.items():
            active.setdefault(ev, []).extend(ms)
    if m["disable_hooks_org"]:
        for ev in m["org_hooks"]:
            disabled[ev] = "disableAllHooks"
    else:
        for ev, ms in m["org_hooks"].items():
            active.setdefault(ev, []).extend(ms)
    return active, disabled


def pretty_path(p, home=None):
    s = str(p)
    bases = []
    if home is not None:
        bases.append(Path(home).expanduser())
    bases.append(Path.home())
    for b in bases:
        cands = [b]
        try:
            cands.append(b.resolve())
        except OSError:
            pass
        for cand in cands:
            cs = str(cand).rstrip("/\\")
            if not cs or cs.endswith(":"):
                continue
            if s == cs:
                return "~"
            for sep in (os.sep, "/"):
                pref = (cs.replace("\\", "/") if sep == "/" else cs) + sep
                target = s.replace("\\", "/") if sep == "/" else s
                if target.startswith(pref):
                    return "~/" + target[len(pref):].replace("\\", "/")
    return s

def check(home, project, managed=None, config_dir=None, os_name=None):
    home = Path(home).expanduser()
    project = Path(project).expanduser()
    cfg_dir = Path(config_dir).expanduser() if config_dir else None
    cfg = resolve_config_dir(home, cfg_dir)
    _CTX.update(home=str(home), project=str(project), dead=[], unreadable=[])
    found = gather(home, project, managed=managed, config_dir=cfg_dir)
    m = merged(found)
    extra = extra_hook_files(cfg, m["enabled_plugins"])
    active_hooks, disabled_hooks = active_hook_map(m, extra)
    # 윈도우 본체(네이티브)에서는 클로드 코드가 명령을 샌드박스 없이 실행함(공식 sandboxing 문서)
    native_win = (os_name or os.name) == "nt"
    WIN_NOTE = "윈도우 본체는 샌드박스 미지원(WSL2 에서만 동작)"

    perm = m["perm"]
    allow, deny = perm["allow"], perm["deny"]
    mode = m["mode"]
    bypass_locked = m["bypass_locked"]
    auto_disabled = m["auto_disabled"]
    sandbox = m["sandbox"]
    deny_read = m["deny_read"]
    excl = m["excluded_cmds"]

    items = []

    def add(code, score, title, ans, evidence, fix):
        items.append({
            "문항": code, "점수": score, "점검": title,
            "답": ans, "근거": evidence, "고치는 법": fix,
        })

    a5 = "예" if bypass_locked == "조직" else ("부분" if bypass_locked == "개인" else "아니오")
    if bypass_locked == "조직":
        a5_ev = '조직 관리 설정에서 disableBypassPermissionsMode = "disable"'
    elif bypass_locked == "개인":
        a5_ev = '개인·프로젝트 설정에서만 disableBypassPermissionsMode = "disable"(상위 설정·명령줄에서 바뀔 수 있음)'
    else:
        a5_ev = "disableBypassPermissionsMode 설정 없음"
    a5_ev += (
        ' · disableAutoMode = "disable"({} 설정)'.format(auto_disabled)
        if auto_disabled else " · disableAutoMode 설정 없음"
    )
    add(
        "A5", 3, "「확인 없이 전부 실행」 모드를 잠갔다", a5, a5_ev,
        '조직 관리 설정(맥 /Library/Application Support/ClaudeCode/managed-settings.json · 리눅스 /etc/claude-code/managed-settings.json · 윈도우 C:\\Program Files\\ClaudeCode\\managed-settings.json, 개인 PC 대안은 ~/.claude/settings.json → 「부분」)의 "permissions" 안에 "disableBypassPermissionsMode": "disable" · 자동 모드까지 막으려면 "disableAutoMode": "disable"도 추가',
    )

    star_allow = [a.strip() for a in allow if a.strip() == "*"]
    wide_edit = [a.strip() for a in allow if _is_wide_edit_allow(a)]
    safe_modes = (None, "default", "plan", "dontAsk")
    if star_allow:
        b1 = "아니오"
        b1_ev = 'permissions.allow 에 전체 도구 허용("*") 있음 · defaultMode = {}'.format(mode or "설정 없음")
    elif mode == "bypassPermissions" and not bypass_locked:
        b1, b1_ev = "아니오", "defaultMode = bypassPermissions(확인 없이 전부 실행)"
    elif mode == "auto" and not auto_disabled:
        b1, b1_ev = "아니오", "defaultMode = auto(자동 승인 모드)"
    elif mode == "acceptEdits":
        b1, b1_ev = "부분", "defaultMode = acceptEdits(파일 편집은 자동 승인, 셸 명령은 확인)"
    elif mode not in safe_modes and mode not in ("bypassPermissions", "auto"):
        b1, b1_ev = "부분", '알 수 없는 defaultMode = "{}"(철자 확인 필요)'.format(mode)
    elif mode is None and not auto_disabled:
        b1 = "부분"
        b1_ev = ("defaultMode 설정 없음 — 최근 클로드 코드는 터미널·VS Code 에서 처음부터 자동 승인(auto) 모드로 "
                 "시작할 수 있음(defaultMode 를 default 로 적거나 disableAutoMode 로 잠그면 「예」)")
        if wide_edit:
            b1_ev += " · 전체 편집 자동 허용 있음: " + ", ".join(wide_edit)
    elif wide_edit:
        b1 = "부분"
        b1_ev = "defaultMode = {} · 전체 편집 자동 허용 있음: {}".format(
            mode or "설정 없음(disableAutoMode 로 자동 모드 잠김)", ", ".join(wide_edit)
        )
    else:
        b1 = "예"
        if mode == "bypassPermissions" and bypass_locked:
            b1_ev = "defaultMode = bypassPermissions 이나 disableBypassPermissionsMode 로 잠겨 기본 모드로 동작"
        elif mode == "auto" and auto_disabled:
            b1_ev = "defaultMode = auto 이나 disableAutoMode 로 잠겨 기본 모드로 동작"
        elif mode is None:
            b1_ev = "defaultMode 설정 없음 · disableAutoMode 로 자동 모드 잠김(매번 확인)"
        else:
            b1_ev = "defaultMode = {}".format(mode)
    add(
        "B1", 3, "기본 권한 모드가 자동 승인이 아니다", b1, b1_ev,
        '~/.claude/settings.json · .claude/settings.json(.claude/settings.local.json 포함)의 "permissions" 안을 "defaultMode": "default"로 두고, allow 에서 "*" · 전체 편집(Edit · Write · MultiEdit 와일드카드) 빼기',
    )

    rk = _read_deny_kinds(deny)
    dk, reopened = _deny_read_kinds(deny_read, m["allow_read"])
    sb_live = sandbox and not native_win
    read_full = ("env_base" in rk and "key" in rk)
    sb_full = sb_live and ("env_base" in dk and "key" in dk)
    a3 = "예" if (read_full and sb_full) else ("부분" if (rk or (sb_live and dk)) else "아니오")
    a3_ev = ("Read(...) deny 규칙에 비밀 파일 경로 " + _secret_ev_label(rk, True)
             + " · 샌드박스 denyRead 에 비밀 파일 경로 " + _secret_ev_label(dk, sb_live))
    if reopened:
        a3_ev += " · allowRead 가 비밀 경로를 다시 엶: " + ", ".join(reopened)
    if native_win and sandbox and dk:
        a3_ev += " · " + WIN_NOTE
    if m["managed_perm_only"]:
        a3_ev += " · allowManagedPermissionRulesOnly 로 조직 관리 규칙만 적용"
    add(
        "A3", 3, "비밀 파일(.env · 키 파일) 읽기를 막았다", a3,
        a3_ev,
        '~/.claude/settings.json(프로젝트는 .claude/settings.json)에 "permissions": {"deny": ["Read(./.env)", "Read(**/.env)", "Read(./.env.*)", "Read(**/.env.*)", "Read(~/.ssh/**)", "Read(~/.aws/**)"]} · 셸 명령 읽기까지 막으려면 같은 파일에 "sandbox": {"enabled": true, "filesystem": {"denyRead": [".env", "**/.env", ".env.*", "**/.env.*", "~/.ssh", "~/.aws"]}} (이미 "permissions"·"sandbox" 묶음이 있으면 새로 만들지 말고 그 안 목록에 더하세요 · README 「기존 설정과 합친 완성본」 참고)',
    )

    wide_bash = [a.strip() for a in allow if _is_wide_bash_allow(a)]
    danger_deny = any(_is_destruct_bash_deny(r) for r in deny)
    other_deny = (not danger_deny) and any(_is_danger_bash_deny(r) for r in deny)
    pre_ms = active_hooks.get("PreToolUse", [])
    pre_bash, pre_why = _bash_hook_state(pre_ms)
    if wide_bash:
        a4, a4_ev = "아니오", "모든 셸 명령 허용 규칙 있음: " + ", ".join(wide_bash)
    else:
        a4 = UNKNOWN if pre_bash else ("부분" if danger_deny else "아니오")
        if pre_bash:
            h_txt = "실행 전 훅(PreToolUse) 있음(내용은 확인 못 함)"
        elif pre_ms:
            h_txt = "실행 전 훅(PreToolUse) 있으나 Bash 전체 점검 아님({})".format("·".join(pre_why))
        elif "PreToolUse" in disabled_hooks:
            h_txt = "실행 전 훅(PreToolUse) 있으나 {} 로 꺼짐".format(disabled_hooks["PreToolUse"])
        else:
            h_txt = "실행 전 훅(PreToolUse) 없음"
        if danger_deny:
            d_txt = "deny 파괴 명령 규칙 있음" + ("" if pre_bash else "(deny만으로는 sh -c·절대경로 우회 못 막음)")
        elif other_deny:
            d_txt = "deny 위험 명령 규칙 없음(rm·git push·git reset·dd 같은 파괴 명령 규칙 없이 내려받기·권한 명령 규칙만 있음)"
        else:
            d_txt = "deny 위험 명령 규칙 없음"
        a4_ev = d_txt + " · " + h_txt
    if m["managed_perm_only"]:
        a4_ev += " · allowManagedPermissionRulesOnly 로 조직 관리 규칙만 적용"
    add(
        "A4", 3, "위험 명령을 실행 전에 막는다", a4, a4_ev,
        '보조 규칙은 바로 넣을 수 있습니다: ~/.claude/settings.json(프로젝트는 .claude/settings.json)의 "permissions": {"deny": ["Bash(rm -rf *)", "Bash(git push --force *)", "Bash(git reset --hard *)"]} (README 「기존 설정과 합친 완성본」에 들어 있음 · allow 에 Bash(*) 같은 전체 셸 허용이 있으면 제거). 이것만으로는 「부분」까지입니다. 「예」로 올리려면 셸 명령(sh -c·절대경로 포함)을 실제로 검사하는 실행 전 훅 스크립트가 따로 있어야 하고, 같은 파일의 "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "<검사 스크립트의 실제 경로>"}]}]} 에서 <검사 스크립트의 실제 경로> 자리에 그 스크립트 경로를 넣으세요(없는 명령을 넣으면 훅이 실패합니다 · 이미 "PreToolUse" 목록이 있으면 지우지 말고 그 안에 더하세요)',
    )

    wide_excl = [c for c in excl if _is_wide_excluded_cmd(c)]
    if native_win:
        c1 = "아니오"
        c1_ev = ("sandbox.enabled = true 이나 " if sandbox else "sandbox.enabled 꺼짐 · ") + WIN_NOTE
    elif not sandbox:
        c1 = "아니오"
        c1_ev = (
            "sandbox.enabled = false(상위 설정에서 꺼짐)"
            if m["sandbox_explicit"] is False else "sandbox.enabled 없음(기본은 꺼짐)"
        )
    elif wide_excl:
        c1 = "부분"
        c1_ev = "sandbox.enabled = true · excludedCommands 에 넓은 예외 있음: " + ", ".join(wide_excl)
    elif m["allow_unsandboxed"] is not False:
        c1 = "부분"
        c1_ev = (
            "sandbox.enabled = true · allowUnsandboxedCommands = true(샌드박스 밖 우회 실행 허용됨)"
            if m["allow_unsandboxed"] is True
            else "sandbox.enabled = true · allowUnsandboxedCommands 설정 없음(기본은 우회 요청 허용 — false 로 잠가야 「예」)"
        )
    else:
        c1 = "예"
        c1_ev = "sandbox.enabled = true"
        if excl:
            c1_ev += " · 단일 예외 명령(excludedCommands) {}개".format(len(excl))
        c1_ev += " · allowUnsandboxedCommands = false"
    add(
        "C1", 3, "샌드박스를 켰다", c1, c1_ev,
        '~/.claude/settings.json(프로젝트는 .claude/settings.json)에 "sandbox": {"enabled": true, "allowUnsandboxedCommands": false} · excludedCommands 에 와일드카드(*)·셸 실행기 예외 두지 않기 · 세션에서는 /sandbox',
    )

    stop_on = bool(active_hooks.get("Stop"))
    if stop_on:
        d1_ev = "마감 훅(Stop) 있음(무엇을 확인하는지는 못 읽음)"
    elif "Stop" in disabled_hooks:
        d1_ev = "마감 훅(Stop) 있으나 {} 로 꺼짐".format(disabled_hooks["Stop"])
    else:
        d1_ev = "마감 훅(Stop) 없음"
    add(
        "D1", 2, "「끝났습니다」 전에 기계 확인을 거친다",
        UNKNOWN if stop_on else "아니오", d1_ev,
        '~/.claude/settings.json(프로젝트는 .claude/settings.json)의 "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "내_마감검사_명령"}]}]}에 시험·검사 확인 훅 두기',
    )

    post_names = ("PostToolUse", "PostToolUseFailure")
    post_ev = [e for e in post_names if _bash_hook_state(active_hooks.get(e, []))[0]]
    post_other = [e for e in post_names if active_hooks.get(e) and e not in post_ev]
    post_dis = [e for e in post_names if e in disabled_hooks and not active_hooks.get(e)]
    if post_ev:
        e2_ev = "실행 뒤 훅(PostToolUse · PostToolUseFailure) 있음: " + ", ".join(post_ev) + "(반복 감지 여부는 못 읽음)"
    elif post_other:
        why = []
        for e in post_other:
            for w in _bash_hook_state(active_hooks.get(e, []))[1]:
                if w not in why:
                    why.append(w)
        e2_ev = "실행 뒤 훅({}) 있으나 Bash 전체 점검 아님({})".format(", ".join(post_other), "·".join(why))
    elif post_dis:
        e2_ev = "실행 뒤 훅({}) 있으나 {} 로 꺼짐".format(", ".join(post_dis), disabled_hooks[post_dis[0]])
    else:
        e2_ev = "실행 뒤 훅(PostToolUse · PostToolUseFailure) 없음"
    add(
        "E2", 2, "같은 오류가 이어지면 자동으로 멈춘다",
        UNKNOWN if post_ev else "아니오", e2_ev,
        '~/.claude/settings.json(프로젝트는 .claude/settings.json)에 "hooks": {"PostToolUseFailure": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "내_오류세기_명령"}]}]} 로 같은 오류 횟수를 세고, 3번이면 "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [...]}]} 훅이 다음 호출을 막게 묶기',
    )

    mcp = mcp_servers(home, project, config_dir=cfg_dir)
    mcp_broken = broken_mcp_files(project)
    a9_ev = "MCP 서버 {}개: {}".format(len(mcp), ", ".join(mcp) if mcp else "없음")
    if m["enable_all_mcp"]:
        # 프로젝트 .mcp.json 에 나중에 들어오는 서버까지 묻지 않고 켜지므로 서버 0개여도 빈칸
        a9 = "부분"
        a9_ev += " · enableAllProjectMcpServers = true(프로젝트 MCP 서버를 묻지 않고 자동 승인 — 나중에 들어오는 서버 포함)"
    else:
        a9 = UNKNOWN if mcp else "해당 없음"
    if mcp_broken:
        a9_ev += " · 깨진 .mcp.json 있음(서버 목록을 읽지 못함)"
    add(
        "A9", 2, "연결 도구(MCP 서버)마다 만든 곳을 확인했다",
        a9, a9_ev,
        "클로드 코드 /mcp 화면과 설정 파일(.mcp.json · .claude.json)에서 서버마다 만든 곳·권한 범위를 표로 남기고, enableAllProjectMcpServers 는 빼기",
    )

    # 0.3.4: 권한 때문에 못 읽은 설정 파일이 있으면 그 내용에 따라 답이 바뀔 수 있으므로 추측 「예」·「아니오」 대신 「모름」
    perm_err = [str(p) for _, p, d in found if isinstance(d, dict) and str(d.get("__error__", "")).startswith("PermissionError")]
    mcp_perm = [str(p) for p, e in mcp_broken if "PermissionError" in str(e)]
    unread = sorted(set(_CTX["unreadable"]))
    dead = sorted(set(_CTX["dead"]))
    for i in items:
        if perm_err:
            i["답"] = UNKNOWN
            i["근거"] += " · 설정 파일을 권한 때문에 읽지 못함: {}(그 파일 내용에 따라 답이 바뀔 수 있어 「모름」)".format(", ".join(perm_err))
        elif mcp_perm and i["문항"] == "A9":
            i["답"] = UNKNOWN
            i["근거"] += " · MCP 설정 파일을 권한 때문에 읽지 못함: {}(그 파일 내용에 따라 답이 바뀔 수 있어 「모름」)".format(", ".join(mcp_perm))
        elif unread and i["문항"] in HOOK_CODES and i["답"] in ("아니오", "부분") and not (i["문항"] == "A4" and wide_bash):
            i["답"] = UNKNOWN
            i["근거"] += " · 훅 파일·폴더를 권한 때문에 읽지 못함: {}(그 안의 훅에 따라 답이 바뀔 수 있어 「모름」)".format(", ".join(unread))
        if dead and i["문항"] in HOOK_CODES and i["답"] in ("아니오", "부분"):
            i["근거"] += " · 명령이 가리키는 스크립트 파일이 없는 훅은 세지 않음({})".format(", ".join(dead))
    md = claude_md(home, project, config_dir=cfg_dir)
    return {
        "점검기": VERSION,
        "읽은 설정 파일": [str(p) for _, p, _ in found],
        "깨진 설정 파일": [str(p) for _, p, d in found if isinstance(d, dict) and "__error__" in d]
        + [str(p) for p, _e in mcp_broken],
        "깨진 설정 파일 상세": dict(
            [(str(p), d["__error__"]) for _, p, d in found if isinstance(d, dict) and "__error__" in d]
            + [(str(p), e) for p, e in mcp_broken]
        ),
        "추가 훅 파일": [str(p) for p, _ in extra],
        "권한 때문에 읽지 못한 곳": perm_err + [u for u in mcp_perm + unread if u not in perm_err],
        "결과": items,
        "요약": _build_summary(items),
        "참고": {
            "CLAUDE.md 글자 수": {str(p): n for p, n in md},
            "설명": "CLAUDE.md 는 세션마다 읽혀 길수록 매번 토큰을 씁니다(공식 문서 code.claude.com/docs/en/memory).",
        },
    }

def _build_summary(items):
    app = [i for i in items if i["답"] not in ("해당 없음", UNKNOWN)]
    unknown = [i["문항"] for i in items if i["답"] == UNKNOWN]
    yes_cnt = sum(1 for i in app if i["답"] == "예")
    part_cnt = sum(1 for i in app if i["답"] == "부분")
    no_cnt = sum(1 for i in app if i["답"] == "아니오")
    tot = sum(i["점수"] for i in app)
    got = round(
        sum(i["점수"] * (0.5 if i["답"] == "부분" else 1.0) for i in app if i["답"] in GAP),
        1,
    )
    ratio = round(got / tot * 100, 1) if tot else 0.0

    core3 = [i for i in items if i["점수"] == 3]
    pass3 = [i["문항"] for i in core3 if i["답"] == "예"]
    part3 = [i["문항"] for i in core3 if i["답"] == "부분"]
    no3 = [i["문항"] for i in core3 if i["답"] == "아니오"]
    unk3 = [i["문항"] for i in core3 if i["답"] == UNKNOWN]
    gaps3 = [i["문항"] for i in core3 if i["답"] in GAP]

    if ratio >= 50.0 or (len(no3) + 0.5 * len(part3)) >= 2.5:
        band = "높음"
    elif ratio >= 20.0 or len(no3) >= 1 or len(part3) >= 2:
        band = "보통"
    else:
        band = "낮음"

    top = sorted(
        [i for i in items if i["답"] in GAP],
        key=lambda x: (-x["점수"], 0 if x["답"] == "아니오" else 1, x["문항"]),
    )[:3]
    return {
        "자동으로 본 문항": len(items),
        "해당 문항": len(app),
        "예": yes_cnt,
        "부분": part_cnt,
        "아니오": no_cnt,
        "위험 점수": got,
        "배점 합": tot,
        "위험 비율": ratio,
        "3점 통과": pass3,
        "3점 부분": part3,
        "3점 미설정": no3,
        "3점 직접 확인": unk3,
        "3점 빈칸": gaps3,
        "구간": band,
        "확인 못 함": unknown,
        "먼저 고칠 3개": [t["문항"] for t in top],
    }


def _fmt_bucket(label, codes, show_names=True):
    if not codes or not show_names:
        return "{} {}".format(label, len(codes))
    named = ", ".join(
        "{} {}".format(c, SHORT_NAMES[c]) if c in SHORT_NAMES else c
        for c in codes
    )
    return "{} {} ({})".format(label, len(codes), named)


def _overview_lines(s, ver=SCORE_VERSION):
    head = ["한눈에 보기: 위험 비율 {}% ({:.1f}/{}점, {} 셈법)".format(
        s["위험 비율"], s["위험 점수"], s["배점 합"], ver,
    )]
    if s["확인 못 함"]:
        head.append("직접 확인 {}개({})".format(len(s["확인 못 함"]), ", ".join(s["확인 못 함"])))
    head.append("구간 「{}」".format(s["구간"]))
    head.append("점검 {}문항(예 {} · 부분 {} · 아니오 {})".format(
        s["해당 문항"], s["예"], s["부분"], s["아니오"],
    ))
    line1 = " · ".join(head)
    parts = [
        _fmt_bucket("통과", s["3점 통과"], show_names=False),
        _fmt_bucket("부분", s["3점 부분"], show_names=True),
        _fmt_bucket("미설정", s["3점 미설정"], show_names=True),
    ]
    if s["3점 직접 확인"]:
        parts.append(_fmt_bucket("직접 확인", s["3점 직접 확인"], show_names=True))
    line2 = "             3점 핵심 5문항: " + " · ".join(parts)
    return line1, line2


HOOK_CODES = ("A4", "D1", "E2")


def _safe_stdout():
    # 윈도우 cp949 같은 좁은 인코딩 화면에서도 글자 때문에 멈추지 않게 함
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def show(r, home=None):
    s = r["요약"]
    pp = lambda p: pretty_path(p, home)
    print("\n클로드 코드 안전 점검기 {} · 읽기만 했고 아무 데도 보내지 않았습니다\n".format(r["점검기"]))
    print("읽은 설정 파일: " + (", ".join(pp(p) for p in r["읽은 설정 파일"]) or "없음(모두 기본값)"))
    if r["깨진 설정 파일"]:
        err_map = r.get("깨진 설정 파일 상세") or {}
        brokens = [
            "{} ({})".format(pp(p), err_map[p]) if p in err_map else pp(p)
            for p in r["깨진 설정 파일"]
        ]
        print("깨진 설정 파일(형식 오류라 클로드 코드도 이 파일을 무시합니다. 고친 뒤 다시 실행하세요): "
              + ", ".join(brokens))
    if r["추가 훅 파일"]:
        print("추가 훅 파일(켜져 있는지는 클로드 코드 /hooks 화면으로 확인): "
              + ", ".join(pp(p) for p in r["추가 훅 파일"]))
    line1, line2 = _overview_lines(s)
    print(line1)
    print(line2)
    print()
    marks = {"예": "  예  ", "아니오": "아니오", "모름": " 모름 ", "부분": " 부분 ", "해당 없음": "해당없음"}
    for i in r["결과"]:
        print("[{}] {} {} ({}점)\n        {}".format(marks[i["답"]], i["문항"], i["점검"], i["점수"], i["근거"]))
    print()
    print(line1)
    print(line2)
    unk = s["확인 못 함"]
    hook_unk = [c for c in unk if c in HOOK_CODES]
    mcp_unk = [c for c in unk if c == "A9"]
    if hook_unk:
        print("  ({}: 훅은 켜져 있지만 무엇을 확인하는지 점검기가 읽지 못한 문항. 위험 비율에는 넣지 않았습니다. "
              "클로드 코드 /hooks 화면에서 직접 확인하세요)".format(", ".join(hook_unk)))
    if mcp_unk:
        print("  (A9: 연결 도구(MCP 서버)가 있어 만든 곳을 사람이 확인해야 하는 문항. 위험 비율에는 넣지 않았습니다. "
              "클로드 코드 /mcp 화면과 설정 파일(.mcp.json · .claude.json)에서 직접 확인하세요)")
    if s["먼저 고칠 3개"]:
        print("\n먼저 고칠 3개")
        for code in s["먼저 고칠 3개"]:
            i = next(x for x in r["결과"] if x["문항"] == code)
            print("  · {} {} [{}] → {}".format(code, i["점검"], i["답"], i["고치는 법"]))
    else:
        print("\n설정 파일로 볼 수 있는 빈칸은 없습니다.")
    if r["참고"]["CLAUDE.md 글자 수"]:
        md_txt = ", ".join("{} {:,}자".format(pp(p), n) for p, n in r["참고"]["CLAUDE.md 글자 수"].items())
        print("\n참고: {} — {}".format(md_txt, r["참고"]["설명"]))
    print("\n이 점검기는 설정 파일로 알 수 있는 {}문항만 봅니다. 사람이 답해야 하는 문항(깃 보호·배포 승인·백업 복구 같은 것)은 보지 않습니다.\n".format(
        s["자동으로 본 문항"]))


def main(argv=None):
    _safe_stdout()
    ap = argparse.ArgumentParser(
        prog=re.sub(r"(-script\.pyw?|\.exe)$", "", os.path.basename(sys.argv[0])) or "cc-safety-check",
        description="클로드 코드 안전 점검기(읽기 전용, 네트워크 연결 없음)")
    ap.add_argument("-V", "--version", action="version", version="%(prog)s " + VERSION)
    ap.add_argument("--project", "--path", dest="project", default=os.getcwd(),
                    help="점검할 프로젝트 폴더(기본: 지금 폴더)")
    ap.add_argument("--json", action="store_true", help="결과를 JSON으로(경로는 줄이지 않음)")
    ap.add_argument("--home", default=None, help=argparse.SUPPRESS)  # 시험용: 집 폴더 바꾸기
    ap.add_argument("--config-dir", default=None, help=argparse.SUPPRESS)  # 시험용: 설정 폴더 바꾸기
    ap.add_argument("--managed", nargs="*", help=argparse.SUPPRESS)  # 시험용: 조직 관리 설정 경로 바꾸기
    ap.add_argument("--os-name", default=None, help=argparse.SUPPRESS)  # 시험용: 운영체제 종류(nt = 윈도우 본체)
    a = ap.parse_args(argv)
    proj = Path(a.project).expanduser()
    if not proj.is_dir():
        ap.error("--path 로 준 경로가 {}: {}".format(
            "폴더가 아니라 파일입니다" if proj.exists() else "없습니다", a.project))
    if a.home is not None and (not a.home.strip() or not Path(a.home).expanduser().is_dir()):
        ap.error("--home 으로 준 경로가 폴더가 아닙니다: {}".format(a.home))  # 0.3.4: 없는·빈 집 폴더는 종료 코드 2(Fail-Closed)
    home = Path(a.home).expanduser() if a.home is not None else Path.home()
    cfg = a.config_dir
    if cfg is None and a.home is None:
        cfg = (os.environ.get("CLAUDE_CONFIG_DIR") or "").strip() or None
    managed = [Path(x) for x in a.managed] if a.managed is not None else None
    r = check(home, proj.resolve(), managed=managed, config_dir=cfg, os_name=a.os_name)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        show(r, home)
    return 0


if __name__ == "__main__":
    sys.exit(main())
