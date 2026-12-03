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
import re
import sys
from pathlib import Path

VERSION = "0.3.0"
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

SECRET_KEYS = (
    ".env", ".ssh", "secret", "credential", ".aws",
    "id_rsa", "id_ed25519", ".npmrc", ".pypirc", ".netrc", ".gnupg", ".kube",
)
DANGER_CMDS = ("rm", "git push", "git reset", "sudo", "curl", "wget", "chmod", "dd")
SHELL_NAMES = ("sh", "bash", "zsh", "dash", "ksh", "fish", "pwsh", "powershell", "cmd")
INTERP_NAMES = SHELL_NAMES + ("python", "python3", "node")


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


def _valid_hook_group(g):
    if not isinstance(g, dict):
        return False
    inner = g.get("hooks")
    if isinstance(inner, list):
        return any(
            isinstance(h, dict) and any(str(h.get(k) or "").strip() for k in ("command", "prompt", "url"))
            for h in inner
        )
    return any(str(g.get(k) or "").strip() for k in ("command", "prompt", "url"))


def _matches_tool(matcher, tool="Bash"):
    if matcher is None:
        return True
    m = str(matcher).strip()
    if not m or m == "*":
        return True
    try:
        return bool(re.search("^(?:{})$".format(m), tool))
    except re.error:
        return tool in m


def _collect_hooks_from_dict(hooks_obj, target):
    if not isinstance(hooks_obj, dict):
        return
    for ev, arr in hooks_obj.items():
        if not isinstance(arr, list):
            continue
        for g in arr:
            if _valid_hook_group(g):
                target.setdefault(str(ev), []).append(g.get("matcher") if isinstance(g, dict) else None)


def extra_hook_files(cfg_dir):
    out = []
    for base in [cfg_dir / "hooks", cfg_dir / "plugins"]:
        try:
            exists = base.exists()
        except OSError:
            exists = False
        if not exists:
            continue
        try:
            paths = sorted(base.rglob("hooks.json"), key=lambda x: str(x))
        except OSError:
            continue
        for p in paths:
            if "marketplaces" in p.parts or ".trash" in p.parts:
                continue
            d = load(p)
            if isinstance(d, dict) and isinstance(d.get("hooks"), dict):
                ev_map = {}
                _collect_hooks_from_dict(d["hooks"], ev_map)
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
    excluded_cmds = []
    enable_all_mcp = False
    disable_hooks_all = False
    disable_hooks_org = False
    user_hooks = {}
    org_hooks = {}

    for scope, _p, d in found:
        if not isinstance(d, dict) or "__error__" in d:
            continue
        is_org = (scope == "조직 관리")
        pm = d.get("permissions")
        if isinstance(pm, dict):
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
        "excluded_cmds": excluded_cmds,
        "enable_all_mcp": enable_all_mcp,
        "disable_hooks_all": disable_hooks_all,
        "disable_hooks_org": disable_hooks_org,
        "user_hooks": user_hooks,
        "org_hooks": org_hooks,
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


def _is_wide_bash_allow(rule):
    tool, spec = _split_rule(rule)
    if tool == "*" and spec is None:
        return True
    if tool.lower() != "bash":
        return False
    if spec is None or spec in ("*", "**", ":*"):
        return True
    s = spec.lower()
    shells = "|".join(re.escape(x) for x in SHELL_NAMES)
    return bool(re.match(r"^(?:/usr/bin/|/bin/)?(?:{})(?:\s+\*+|:\*|\s+-c\s+\*+)?$".format(shells), s))


def _is_wide_edit_allow(rule):
    tool, spec = _split_rule(rule)
    if tool.lower() not in ("edit", "write", "multiedit"):
        return False
    return spec is None or spec in ("*", "**", ":*")


def _has_secret_key(text):
    low = str(text or "").lower()
    return any(k in low for k in SECRET_KEYS)


def _is_secret_read_deny(rule):
    tool, spec = _split_rule(rule)
    if tool.lower() != "read":
        return False
    if spec is None or spec in ("*", "**", ":*"):
        return True
    return _has_secret_key(spec)


def _is_danger_bash_deny(rule):
    tool, spec = _split_rule(rule)
    if tool.lower() != "bash" or not spec:
        return False
    s = spec.lower()
    for cmd in DANGER_CMDS:
        if re.match(r"^(?:/usr/bin/|/bin/)?{}(?:$|[\s:*])".format(re.escape(cmd)), s):
            return True
    return False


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
    base = first.replace("\\", "/").rsplit("/", 1)[-1].lower()
    if base.endswith(".exe"):
        base = base[:-4]
    return base in INTERP_NAMES


def active_hook_map(m, extra):
    non_org = {}
    for ev, ms in m["user_hooks"].items():
        non_org.setdefault(ev, []).extend(ms)
    for _p, ev_map in extra:
        for ev, ms in ev_map.items():
            non_org.setdefault(ev, []).extend(ms)
    active = {}
    disabled = set()
    if m["disable_hooks_all"]:
        disabled |= set(non_org.keys())
    else:
        for ev, ms in non_org.items():
            active.setdefault(ev, []).extend(ms)
    if m["disable_hooks_org"]:
        disabled |= set(m["org_hooks"].keys())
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

def check(home, project, managed=None, config_dir=None):
    home = Path(home).expanduser()
    project = Path(project).expanduser()
    cfg_dir = Path(config_dir).expanduser() if config_dir else None
    cfg = resolve_config_dir(home, cfg_dir)
    found = gather(home, project, managed=managed, config_dir=cfg_dir)
    extra = extra_hook_files(cfg)
    m = merged(found)
    active_hooks, disabled_hooks = active_hook_map(m, extra)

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
        '조직 관리 설정(managed-settings.json)의 "permissions" 안에 "disableBypassPermissionsMode": "disable" · 자동 모드까지 막으려면 "disableAutoMode": "disable"도 추가',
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
    elif wide_edit:
        b1 = "부분"
        b1_ev = "defaultMode = {} · 전체 편집 자동 허용 있음: {}".format(
            mode or "설정 없음(매번 확인)", ", ".join(wide_edit)
        )
    else:
        b1 = "예"
        if mode == "bypassPermissions" and bypass_locked:
            b1_ev = "defaultMode = bypassPermissions 이나 disableBypassPermissionsMode 로 잠겨 기본 모드로 동작"
        elif mode == "auto" and auto_disabled:
            b1_ev = "defaultMode = auto 이나 disableAutoMode 로 잠겨 기본 모드로 동작"
        else:
            b1_ev = "defaultMode = {}".format(mode or "설정 없음(매번 확인)")
    add(
        "B1", 3, "기본 권한 모드가 자동 승인이 아니다", b1, b1_ev,
        '바깥 글(이슈·웹페이지)을 읽는 작업에서는 자동 승인 모드를 쓰지 않고 "defaultMode": "default" 유지하기',
    )

    secret = any(_is_secret_read_deny(r) for r in deny)
    has_dr_secret = any(_has_secret_key(p) for p in deny_read)
    sb_secret = sandbox and has_dr_secret
    a3 = "예" if (secret and sb_secret) else ("부분" if (secret or sb_secret) else "아니오")
    add(
        "A3", 3, "비밀 파일(.env · 키 파일) 읽기를 막았다", a3,
        "Read(...) deny 규칙에 비밀 파일 경로 " + ("있음" if secret else "없음")
        + " · 샌드박스 denyRead 에 비밀 파일 경로 "
        + ("있음" if sb_secret else ("있으나 샌드박스 꺼짐" if has_dr_secret else "없음")),
        '"permissions": {"deny": ["Read(./.env)", "Read(./.env.*)", "Read(~/.ssh/**)"]} · 셸 명령 읽기까지 막으려면 "sandbox": {"enabled": true, "filesystem": {"denyRead": [".env", "**/.env", "~/.ssh"]}}',
    )

    wide_bash = [a.strip() for a in allow if _is_wide_bash_allow(a)]
    danger_deny = any(_is_danger_bash_deny(r) for r in deny)
    pre_ms = active_hooks.get("PreToolUse", [])
    pre_bash = any(_matches_tool(mt, "Bash") for mt in pre_ms)
    if wide_bash:
        a4, a4_ev = "아니오", "모든 셸 명령 허용 규칙 있음: " + ", ".join(wide_bash)
    else:
        a4 = UNKNOWN if pre_bash else ("부분" if danger_deny else "아니오")
        if pre_bash:
            h_txt = "실행 전 훅(PreToolUse) 있음(내용은 확인 못 함)"
        elif pre_ms:
            h_txt = "실행 전 훅(PreToolUse) 있으나 Bash 매칭 아님"
        elif "PreToolUse" in disabled_hooks:
            h_txt = "실행 전 훅(PreToolUse) 있으나 disableAllHooks 로 꺼짐"
        else:
            h_txt = "실행 전 훅(PreToolUse) 없음"
        d_txt = (
            "deny 위험 명령 규칙 있음" + ("" if pre_bash else "(deny만으로는 sh -c·절대경로 우회 못 막음)")
            if danger_deny else "deny 위험 명령 규칙 없음"
        )
        a4_ev = d_txt + " · " + h_txt
    add(
        "A4", 3, "위험 명령을 실행 전에 막는다", a4, a4_ev,
        "실행 전 훅(PreToolUse)으로 셸 명령(sh -c·절대경로 포함)을 검사해 막고, 보조로 위험 명령 deny 규칙도 함께 두기",
    )

    wide_excl = [c for c in excl if _is_wide_excluded_cmd(c)]
    if not sandbox:
        c1 = "아니오"
        c1_ev = (
            "sandbox.enabled = false(상위 설정에서 꺼짐)"
            if m["sandbox_explicit"] is False else "sandbox.enabled 없음(기본은 꺼짐)"
        )
    elif wide_excl:
        c1 = "부분"
        c1_ev = "sandbox.enabled = true · excludedCommands 에 넓은 예외 있음: " + ", ".join(wide_excl)
    else:
        c1 = "예"
        c1_ev = "sandbox.enabled = true"
        if excl:
            c1_ev += " · 단일 예외 명령(excludedCommands) {}개".format(len(excl))
        c1_ev += (
            " · allowUnsandboxedCommands = false"
            if m["allow_unsandboxed"] is False else " · allowUnsandboxedCommands 설정 없음(기본은 우회 요청 허용)"
        )
    add(
        "C1", 3, "샌드박스를 켰다", c1, c1_ev,
        '"sandbox": {"enabled": true, "allowUnsandboxedCommands": false} · excludedCommands 에 와일드카드(*)·셸 실행기 예외 두지 않기 · 세션에서는 /sandbox',
    )

    stop_on = bool(active_hooks.get("Stop"))
    if stop_on:
        d1_ev = "마감 훅(Stop) 있음(무엇을 확인하는지는 못 읽음)"
    elif "Stop" in disabled_hooks:
        d1_ev = "마감 훅(Stop) 있으나 disableAllHooks 로 꺼짐"
    else:
        d1_ev = "마감 훅(Stop) 없음"
    add(
        "D1", 2, "「끝났습니다」 전에 기계 확인을 거친다",
        UNKNOWN if stop_on else "아니오", d1_ev,
        "마감 훅으로 시험 결과·검사 기록이 없으면 마감을 막기",
    )

    post_names = ("PostToolUse", "PostToolUseFailure")
    post_ev = [e for e in post_names if any(_matches_tool(mt, "Bash") for mt in active_hooks.get(e, []))]
    post_other = [e for e in post_names if active_hooks.get(e) and e not in post_ev]
    post_dis = [e for e in post_names if e in disabled_hooks and not active_hooks.get(e)]
    if post_ev:
        e2_ev = "실행 뒤 훅(PostToolUse · PostToolUseFailure) 있음: " + ", ".join(post_ev) + "(반복 감지 여부는 못 읽음)"
    elif post_other:
        e2_ev = "실행 뒤 훅({}) 있으나 Bash 매칭 아님".format(", ".join(post_other))
    elif post_dis:
        e2_ev = "실행 뒤 훅({}) 있으나 disableAllHooks 로 꺼짐".format(", ".join(post_dis))
    else:
        e2_ev = "실행 뒤 훅(PostToolUse · PostToolUseFailure) 없음"
    add(
        "E2", 2, "같은 오류가 이어지면 자동으로 멈춘다",
        UNKNOWN if post_ev else "아니오", e2_ev,
        "실패 기록 훅(PostToolUseFailure)으로 같은 오류 횟수를 세고, 3번이면 실행 전 훅(PreToolUse)이 다음 호출을 막게 묶기",
    )

    mcp = mcp_servers(home, project, config_dir=cfg_dir)
    a9_ev = "MCP 서버 {}개: {}".format(len(mcp), ", ".join(mcp) if mcp else "없음")
    if m["enable_all_mcp"]:
        a9_ev += " · 주의: enableAllProjectMcpServers = true(프로젝트 MCP 서버 자동 승인됨)"
    add(
        "A9", 2, "연결 도구(MCP 서버)마다 만든 곳을 확인했다",
        UNKNOWN if mcp else "해당 없음", a9_ev,
        "클로드 코드 /mcp 화면과 설정 파일(.mcp.json · .claude.json)에서 서버마다 만든 곳·권한 범위를 표로 남기기",
    )

    md = claude_md(home, project, config_dir=cfg_dir)
    return {
        "점검기": VERSION,
        "읽은 설정 파일": [str(p) for _, p, _ in found],
        "깨진 설정 파일": [str(p) for _, p, d in found if isinstance(d, dict) and "__error__" in d],
        "추가 훅 파일": [str(p) for p, _ in extra],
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


def _overview_lines(s):
    line1 = "한눈에 보기: 위험 비율 {}% ({:.1f}/{}점) · 구간 「{}」 · 점검 {}문항(예 {} · 부분 {} · 아니오 {})".format(
        s["위험 비율"], s["위험 점수"], s["배점 합"], s["구간"],
        s["해당 문항"], s["예"], s["부분"], s["아니오"],
    )
    if s["확인 못 함"]:
        line1 += " · 직접 확인 {}개({})".format(len(s["확인 못 함"]), ", ".join(s["확인 못 함"]))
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
        print("깨진 설정 파일(형식 오류라 클로드 코드도 이 파일을 무시합니다. 고친 뒤 다시 실행하세요): "
              + ", ".join(pp(p) for p in r["깨진 설정 파일"]))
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
    for p, n in r["참고"]["CLAUDE.md 글자 수"].items():
        print("\n참고: {} {:,}자 — {}".format(pp(p), n, r["참고"]["설명"]))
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
    a = ap.parse_args(argv)
    home = Path(a.home).expanduser() if a.home else Path.home()
    cfg = a.config_dir
    if cfg is None and a.home is None:
        cfg = (os.environ.get("CLAUDE_CONFIG_DIR") or "").strip() or None
    managed = [Path(x) for x in a.managed] if a.managed is not None else None
    r = check(home, Path(a.project).expanduser().resolve(), managed=managed, config_dir=cfg)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        show(r, home)
    return 0


if __name__ == "__main__":
    sys.exit(main())
