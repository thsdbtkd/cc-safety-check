#!/usr/bin/env python3
"""cc_safety_check.py 0.3.0 자가 시험 (65개 확인, 임시 폴더 격리 실행)."""
import ast, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

getattr(sys.stdout, "reconfigure", lambda **_: None)(errors="replace")
SCRIPT = Path(__file__).resolve().with_name("cc_safety_check.py")
ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="ccsc_test_")).resolve()
HK = [{"hooks": [{"type": "command", "command": "echo ok"}]}]
F2_CFG = {"permissions": {"defaultMode": "acceptEdits",
          "deny": ["Read(./.env)", "Bash(rm -rf *)", "Bash(git push --force *)"]}}
SOLO_CFG = {"permissions": {"disableBypassPermissionsMode": "disable", "defaultMode": "default",
            "deny": ["Read(./.env)", "Read(~/.ssh/**)", "Bash(rm -rf *)"]},
            "sandbox": {"enabled": True, "filesystem": {"denyRead": [".env", "~/.ssh"]}}}
GK_CFG = dict(SOLO_CFG, hooks={"PreToolUse": HK, "Stop": HK, "PostToolUseFailure": HK})
ok = tot = 0

def mk(case, files=None):
    b = ROOT / case
    (b / "h" / ".claude").mkdir(parents=True, exist_ok=True)
    (b / "p").mkdir(parents=True, exist_ok=True)
    for rel, val in (files or {}).items():
        fp = b / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        if val is None:
            fp.mkdir(parents=True, exist_ok=True)
        elif isinstance(val, bytes):
            fp.write_bytes(val)
        else:
            fp.write_text(val if isinstance(val, str) else json.dumps(val, ensure_ascii=False), encoding="utf-8")
    return b

def run_cli(args, env=None, enc="utf-8", script=SCRIPT):
    e = {**{k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR"}, "PYTHONIOENCODING": enc, **(env or {})}
    return subprocess.run([sys.executable, str(script)] + [str(x) for x in args],
                          capture_output=True, text=True, encoding=enc, errors="replace", env=e)

def ans_map(r): return {i["문항"]: i["답"] for i in r["결과"]}
def item_map(r): return {i["문항"]: i for i in r["결과"]}
def has_ans(a, want): return all(a.get(k) == v for k, v in want.items())
def stat(r): s = r["요약"]; return (s["위험 비율"], s["위험 점수"], s["배점 합"], s["구간"])

def run(case, files=None, managed_arg=None):
    b = mk(case, files)
    ms = [b / "m" / "managed-settings.json"] if managed_arg is None else (
        managed_arg if isinstance(managed_arg, (list, tuple)) else [managed_arg])
    cp = run_cli(["--home", b / "h", "--project", b / "p", "--managed", *ms, "--json"])
    assert cp.returncode == 0, cp.stderr
    r = json.loads(cp.stdout)
    return ans_map(r), r

def chk(no, name, cond, detail=""):
    global ok, tot
    tot += 1; ok += bool(cond)
    msg = f"{'통과' if cond else '실패'} {no:02d}. {name}"
    print(msg if cond or not detail else f"{msg} -> {detail}")

# 시험 1~10: 대표 시나리오 6종 · F1→F2 개선 · 정렬 · 보통 구간 경계
a1, r1 = run("c01_f1"); s1 = r1["요약"]
chk(1, "F1 빈 설정 8문항 기본 판정", a1 == {"A5": "아니오", "B1": "예", "A3": "아니오",
    "A4": "아니오", "C1": "아니오", "D1": "아니오", "E2": "아니오", "A9": "해당 없음"}, a1)
chk(2, "F1 빈 설정 요약 수치", stat(r1) == (84.2, 16.0, 19, "높음") and s1["3점 미설정"] == ["A5", "A3", "A4", "C1"], s1)
a2, r2 = run("c01_f1", {"p/.claude/settings.json": F2_CFG}); s2 = r2["요약"]
chk(3, "F2 외부인 설정 문항 판정", has_ans(a2, {"B1": "부분", "A3": "부분", "A4": "부분",
    "A5": "아니오", "C1": "아니오", "D1": "아니오", "E2": "아니오"}), a2)
chk(4, "F1→F2 연속 개선(Δ) 및 부분 0.5배", stat(r2) == (76.3, 14.5, 19, "높음")
    and (s2["3점 부분"], s2["3점 미설정"]) == (["B1", "A3", "A4"], ["A5", "C1"]) and s2["위험 비율"] < s1["위험 비율"], s2)
chk(5, "F2 먼저 고칠 3개 정렬(아니오 우선)", s2["먼저 고칠 3개"] == ["A5", "C1", "A3"], s2["먼저 고칠 3개"])
_, r6 = run("c06_seller", {"h/.claude/settings.json": {"hooks": {"PreToolUse": HK, "Stop": HK, "PostToolUse": HK}}})
chk(6, "판매자 맥 현행 모사(75.0% 유지)", stat(r6) == (75.0, 9.0, 12, "높음") and r6["요약"]["확인 못 함"] == ["A4", "D1", "E2"], r6["요약"])
a7, r7 = run("c07_solo", {"h/.claude/settings.json": SOLO_CFG})
chk(7, "1인 개발자 설정 파일 최선(훅 없음)", has_ans(a7, {"A5": "부분", "B1": "예", "A3": "예", "A4": "부분", "C1": "예"}) and stat(r7) == (36.8, 7.0, 19, "보통"), r7["요약"])
a8, r8 = run("c08_gk_user", {"h/.claude/settings.json": GK_CFG})
chk(8, "guardkit 개인 PC 설치(낮음 도달)", has_ans(a8, {"A5": "부분", "B1": "예", "A3": "예", "C1": "예"})
    and stat(r8) == (12.5, 1.5, 12, "낮음") and r8["요약"]["확인 못 함"] == ["A4", "D1", "E2"], r8["요약"])
a9, r9 = run("c09_gk_org", {"h/.claude/settings.json": GK_CFG, "m/managed-settings.json": {"permissions": {"disableBypassPermissionsMode": "disable"}}})
chk(9, "guardkit + 조직 관리 완비(0.0%)", a9["A5"] == "예" and stat(r9) == (0.0, 0.0, 12, "낮음") and r9["요약"]["먼저 고칠 3개"] == [], r9["요약"])
_, r10 = run("c10_mid", {"h/.claude/settings.json": dict(SOLO_CFG, hooks={"Stop": HK, "PostToolUse": HK})})
chk(10, "보통 구간 경계(3점 부분 2개·20.0%)", stat(r10) == (20.0, 3.0, 15, "보통") and r10["요약"]["3점 부분"] == ["A5", "A4"], r10["요약"])

# 시험 11~25: 자가 치유 폐루프 · A5 잠금 우선순위 · B1 권한 모드 · A3 기본 판정
_, l1 = run("c11_loop")
_, l2 = run("c11_loop", {"p/.claude/settings.json": F2_CFG})
_, l3 = run("c11_loop", {"p/.claude/settings.json": SOLO_CFG})
_, l4 = run("c11_loop", {"p/.claude/settings.json": GK_CFG,
                         "m/managed-settings.json": {"permissions": {"disableBypassPermissionsMode": "disable"}}})
chk(11, "자가 치유 폐루프(단계적 단조 감소)",
    [x["요약"]["위험 비율"] for x in (l1, l2, l3, l4)] == [84.2, 76.3, 36.8, 0.0]
    and [x["요약"]["구간"] for x in (l1, l2, l3, l4)] == ["높음", "높음", "보통", "낮음"],
    [stat(x) for x in (l1, l2, l3, l4)])
a12, _ = run("c12_managed_win", {
    "h/.claude/settings.json": {"permissions": {"defaultMode": "bypassPermissions"}},
    "m/managed-settings.json": {"permissions": {"disableBypassPermissionsMode": "disable", "defaultMode": "default"}},
})
chk(12, "조직 관리 설정이 개인 위험 설정을 이김", has_ans(a12, {"A5": "예", "B1": "예"}), a12)
a13, _ = run("c13_nonorg_override", {
    "h/.claude/settings.json": {"permissions": {"disableBypassPermissionsMode": "disable"}},
    "p/.claude/settings.local.json": {"permissions": {"disableBypassPermissionsMode": "allow"}},
})
chk(13, "비관리 파일 간 우회 잠금 덮어쓰기", a13["A5"] == "아니오", a13)
_, r14 = run("c14_auto_dis_ev", {"m/managed-settings.json": {"permissions": {"disableAutoMode": "disable"}}})
ev14 = item_map(r14)["A5"]["근거"]
chk(14, "A5 근거에 disableAutoMode 병기", 'disableAutoMode = "disable"(조직 설정)' in ev14, ev14)
a15, _ = run("c15_local_risk", {
    "h/.claude/settings.json": {"permissions": {"defaultMode": "default"}},
    "p/.claude/settings.local.json": {"permissions": {"defaultMode": "bypassPermissions"}},
})
chk(15, "프로젝트 개인 설정이 안전 모드를 덮어씀", a15["B1"] == "아니오", a15)
a16, r16 = run("c16_bypass_locked", {
    "h/.claude/settings.json": {"permissions": {"defaultMode": "bypassPermissions", "disableBypassPermissionsMode": "disable"}},
})
chk(16, "B1 bypassPermissions 개인 잠금 무력화",
    has_ans(a16, {"A5": "부분", "B1": "예"}) and "잠겨 기본 모드로 동작" in item_map(r16)["B1"]["근거"], item_map(r16)["B1"])
a17, _ = run("c17_auto_unlocked", {"h/.claude/settings.json": {"permissions": {"defaultMode": "auto"}}})
chk(17, "B1 auto 모드 무잠금 위험", a17["B1"] == "아니오", a17)
a18, r18 = run("c18_auto_locked", {
    "h/.claude/settings.json": {"permissions": {"defaultMode": "auto", "disableAutoMode": "disable"}},
})
chk(18, "B1 auto 모드 disableAutoMode 무력화",
    a18["B1"] == "예" and "disableAutoMode 로 잠겨" in item_map(r18)["B1"]["근거"], item_map(r18)["B1"])
a19p, _ = run("c19_plan", {"h/.claude/settings.json": {"permissions": {"defaultMode": "plan"}}})
a19d, _ = run("c19_dontask", {"h/.claude/settings.json": {"permissions": {"defaultMode": "dontAsk"}}})
chk(19, "B1 안전 모드(plan · dontAsk)", a19p["B1"] == "예" and a19d["B1"] == "예", (a19p["B1"], a19d["B1"]))
a20, r20 = run("c20_typo_mode", {"h/.claude/settings.json": {"permissions": {"defaultMode": "acceptEdit"}}})
chk(20, "B1 알 수 없는 모드 오타 감지",
    a20["B1"] == "부분" and "철자 확인 필요" in item_map(r20)["B1"]["근거"], item_map(r20)["B1"])
a21, r21 = run("c21_wide_edit", {
    "h/.claude/settings.json": {"permissions": {"defaultMode": "default", "allow": ["Edit(*)", "Write(:*)", "MultiEdit"]}},
})
chk(21, "B1 기본 모드 + 전체 편집 허용은 부분",
    a21["B1"] == "부분" and all(x in item_map(r21)["B1"]["근거"] for x in ("Edit(*)", "Write(:*)", "MultiEdit")),
    item_map(r21)["B1"])
a22, _ = run("c22_narrow_edit", {
    "h/.claude/settings.json": {"permissions": {"defaultMode": "default", "allow": ["Edit(src/app.py)"]}},
})
chk(22, "B1 단일 파일 편집 허용은 예 유지", a22["B1"] == "예", a22)
a23, _ = run("c23_star_allow", {"h/.claude/settings.json": {"permissions": {"defaultMode": "default", "allow": ["*"]}}})
chk(23, "B1 전체 도구 허용(*)은 기본 모드여도 아니오", has_ans(a23, {"B1": "아니오", "A4": "아니오"}), a23)
a24, _ = run("c24_edit_env", {"h/.claude/settings.json": {"permissions": {"deny": ["Edit(./.env)"]}}})
chk(24, "A3 쓰기(Edit)만 막으면 아니오", a24["A3"] == "아니오", a24)
a25, r25 = run("c25_read_only", {"h/.claude/settings.json": {"permissions": {"deny": ["Read(./.env)", "Read(~/.ssh/**)"]}}})
fix25 = item_map(r25)["A3"]["고치는 법"]
chk(25, "A3 Read 거부 단독은 부분 + 양쪽 안내",
    a25["A3"] == "부분" and "Read(./.env)" in fix25 and "denyRead" in fix25, fix25)

# 시험 26~33: A3 샌드박스 조합·비밀 키워드 · C1 샌드박스 덮어쓰기·예외 · A4 광범위 허용
a26, _ = run("c26_sb_only", {
    "h/.claude/settings.json": {"sandbox": {"enabled": True, "filesystem": {"denyRead": [".env", "~/.ssh"]}}},
})
chk(26, "A3 샌드박스 denyRead 단독은 부분", has_ans(a26, {"A3": "부분", "C1": "예"}), a26)
a27, r27 = run("c27_sb_off", {
    "h/.claude/settings.json": {"sandbox": {"enabled": False, "filesystem": {"denyRead": [".env"]}}},
})
chk(27, "A3 denyRead 있어도 샌드박스 꺼지면 아니오",
    has_ans(a27, {"A3": "아니오", "C1": "아니오"}) and "있으나 샌드박스 꺼짐" in item_map(r27)["A3"]["근거"],
    item_map(r27)["A3"])
a28a, _ = run("c28_ext_full", {"h/.claude/settings.json": {
    "permissions": {"deny": ["Read(.npmrc)"]},
    "sandbox": {"enabled": True, "filesystem": {"denyRead": ["~/.aws"]}},
}})
a28b, _ = run("c28_dot_env", {"h/.claude/settings.json": {"permissions": {"deny": ["Read(.env)"]}}})
chk(28, "A3 확장 비밀 키워드 및 Read(.env) 인식",
    a28a["A3"] == "예" and a28b["A3"] == "부분", (a28a["A3"], a28b["A3"]))
a29, r29 = run("c29_sb_override", {
    "h/.claude/settings.json": {"sandbox": {"enabled": True, "filesystem": {"denyRead": [".env"]}}},
    "p/.claude/settings.local.json": {"sandbox": {"enabled": False}},
})
chk(29, "C1 스칼라 덮어쓰기(사용자 true → 로컬 false)",
    has_ans(a29, {"C1": "아니오", "A3": "아니오"}) and "상위 설정에서 꺼짐" in item_map(r29)["C1"]["근거"],
    item_map(r29)["C1"])
a30, r30 = run("c30_excl_wild", {
    "h/.claude/settings.json": {"sandbox": {"enabled": True, "excludedCommands": ["git *"]}},
})
chk(30, "C1 와일드카드 excludedCommands는 부분",
    a30["C1"] == "부분" and "git *" in item_map(r30)["C1"]["근거"], item_map(r30)["C1"])
a31a, _ = run("c31_excl_zsh", {"h/.claude/settings.json": {"sandbox": {"enabled": True, "excludedCommands": ["/bin/zsh"]}}})
a31b, _ = run("c31_excl_py", {"h/.claude/settings.json": {"sandbox": {"enabled": True, "excludedCommands": [r"C:\Py\python3.exe"]}}})
chk(31, "C1 셸·인터프리터 excludedCommands는 부분",
    a31a["C1"] == "부분" and a31b["C1"] == "부분", (a31a["C1"], a31b["C1"]))
a32, r32 = run("c32_excl_narrow", {"h/.claude/settings.json": {
    "sandbox": {"enabled": True, "allowUnsandboxedCommands": False, "excludedCommands": ["docker"]},
}})
ev32 = item_map(r32)["C1"]["근거"]
chk(32, "C1 단일 비셸 예외 + allowUnsandboxed=false",
    a32["C1"] == "예" and "단일 예외 명령(excludedCommands) 1개" in ev32 and "allowUnsandboxedCommands = false" in ev32, ev32)
a33, r33 = run("c33_wide_bash", {
    "h/.claude/settings.json": {"permissions": {"defaultMode": "bypassPermissions"}, "hooks": {"PreToolUse": HK}},
    "p/.claude/settings.json": {"permissions": {"allow": ["Bash(:*)"], "deny": ["Bash(rm -rf *)"]}},
})
chk(33, "넓게 연 설정(wide 계승: 광범위 Bash 허용)",
    has_ans(a33, {"A5": "아니오", "B1": "아니오", "A4": "아니오"}) and "Bash(:*)" in item_map(r33)["A4"]["근거"],
    item_map(r33)["A4"])

# 시험 34~37: A4 셸 실행기 허용·훅 단독·위험 deny 단독 · 빈 훅 무시
a34, r34 = run("c34_sh_c", {"h/.claude/settings.json": {"permissions": {"allow": ["Bash(/bin/sh -c *)"]}}})
chk(34, "A4 셸 실행기 광범위 허용(sh -c *) 차단",
    a34["A4"] == "아니오" and "Bash(/bin/sh -c *)" in item_map(r34)["A4"]["근거"], item_map(r34)["A4"])
a35, r35 = run("c35_hook_only", {"h/.claude/settings.json": {"hooks": {"PreToolUse": HK}}})
s35 = r35["요약"]
chk(35, "A4 실행 전 훅만 있으면 모름(빈칸 제외)",
    a35["A4"] == "모름" and "A4" in s35["확인 못 함"]
    and "A4" not in s35["3점 빈칸"] and "A4" not in s35["먼저 고칠 3개"], s35)
a36, r36 = run("c36_danger_deny", {"h/.claude/settings.json": {
    "permissions": {"deny": ["Bash(/bin/rm -rf /)", "Bash(dd if=*)", "Bash(wget *)"]},
}})
chk(36, "A4 확장 위험 명령·절대경로 deny 단독은 부분",
    a36["A4"] == "부분" and "sh -c·절대경로 우회 못 막음" in item_map(r36)["A4"]["근거"], item_map(r36)["A4"])
a37, _ = run("c37_empty_hooks", {"h/.claude/settings.json": {"hooks": {
    "PreToolUse": [], "Stop": [{"hooks": []}],
    "PostToolUse": [{"hooks": [{"type": "command", "command": "   "}]}],
}}})
chk(37, "빈 훅 배열 및 빈 command 문자열 무시",
    has_ans(a37, {"A4": "아니오", "D1": "아니오", "E2": "아니오"}), a37)
# 시험 38~40: 훅 matcher 비매칭 · 정규식 Bash 매칭 · 깨진 정규식 폴백
w_hk = [{"matcher": "Write|Edit", "hooks": [{"type": "command", "command": "echo fmt"}]}]
a38, r38 = run("c38_matcher_nonbash", {"h/.claude/settings.json": {"hooks": {"PreToolUse": w_hk, "PostToolUse": w_hk}}})
chk(38, "훅 matcher 비매칭(Write 전용 훅 제외)",
    has_ans(a38, {"A4": "아니오", "E2": "아니오"})
    and "Bash 매칭 아님" in item_map(r38)["A4"]["근거"]
    and "Bash 매칭 아님" in item_map(r38)["E2"]["근거"],
    (item_map(r38)["A4"]["근거"], item_map(r38)["E2"]["근거"]))
a39, _ = run("c39_matcher_regex", {"h/.claude/settings.json": {"hooks": {
    "PreToolUse": [{"matcher": "Edit|Bash", "hooks": [{"type": "command", "command": "echo x"}]}],
    "PostToolUseFailure": [{"matcher": ".*", "hooks": [{"type": "command", "command": "echo y"}]}],
}}})
chk(39, "훅 matcher 정규식 Bash 매칭 및 실패 훅 인식", has_ans(a39, {"A4": "모름", "E2": "모름"}), a39)
a40, _ = run("c40_bad_regex", {"h/.claude/settings.json": {"hooks": {
    "PreToolUse": [{"matcher": "[Bash", "hooks": [{"type": "command", "command": "echo x"}]}],
}}})
chk(40, "깨진 정규식 matcher 폴백 안전성", a40["A4"] == "모름", a40)
# 시험 41~43: disableAllHooks 일괄 비활성 · 조직 관리 훅 예외 유지 · 조직 관리 일괄 비활성
a41, r41 = run("c41_dis_user", {
    "h/.claude/settings.json": {"hooks": {"PreToolUse": HK, "Stop": HK}},
    "h/.claude/plugins/p1/hooks/hooks.json": {"hooks": {"PostToolUse": HK}},
    "p/.claude/settings.json": {"disableAllHooks": True},
})
chk(41, "비관리 disableAllHooks=true 일괄 비활성",
    has_ans(a41, {"A4": "아니오", "D1": "아니오", "E2": "아니오"})
    and all("disableAllHooks 로 꺼짐" in item_map(r41)[k]["근거"] for k in ("A4", "D1", "E2")), a41)
a42, _ = run("c42_dis_org_keep", {
    "p/.claude/settings.json": {"disableAllHooks": True},
    "m/managed-settings.json": {"hooks": {"PreToolUse": HK, "Stop": HK}},
})
chk(42, "비관리 disableAllHooks=true 시 조직 훅 예외 유지", has_ans(a42, {"A4": "모름", "D1": "모름"}), a42)
a43, r43 = run("c43_dis_org_all", {
    "m/managed-settings.json": {"disableAllHooks": True, "hooks": {"PreToolUse": HK, "Stop": HK}},
})
chk(43, "조직 관리 disableAllHooks=true 시 조직 훅도 비활성",
    has_ans(a43, {"A4": "아니오", "D1": "아니오"})
    and all("disableAllHooks 로 꺼짐" in item_map(r43)[k]["근거"] for k in ("A4", "D1")), a43)
# 시험 44~46: 휴지통·마켓플레이스 플러그인 제외 · A9 MCP 다중 경로 합산 · 자동 승인 주의
a44, r44 = run("c44_trash_mkt", {
    "h/.claude/plugins/.trash/old/hooks/hooks.json": {"hooks": {"PostToolUse": HK}},
    "h/.claude/plugins/marketplaces/m1/hooks/hooks.json": {"hooks": {"PostToolUse": HK}},
    "h/.claude/plugins/live/hooks/hooks.json": {"hooks": {"Stop": HK}},
})
chk(44, "휴지통(.trash)·마켓플레이스 플러그인 훅 제외",
    has_ans(a44, {"D1": "모름", "E2": "아니오"}) and len(r44["추가 훅 파일"]) == 1
    and not any(".trash" in x or "marketplaces" in x for x in r44["추가 훅 파일"]), r44["추가 훅 파일"])
pk45 = str((mk("c45_mcp") / "p").resolve())
a45, r45 = run("c45_mcp", {
    "h/.claude.json": {"mcpServers": {"s1": {}, "dup": {}}, "projects": {pk45: {"mcpServers": {"s2": {}}}}},
    "p/.mcp.json": {"mcpServers": {"s3": {}, "dup": {}}},
})
chk(45, "A9 MCP 서버 다중 경로 합산",
    a45["A9"] == "모름" and "A9" in r45["요약"]["확인 못 함"]
    and "MCP 서버 4개: dup, s1, s2, s3" in item_map(r45)["A9"]["근거"], item_map(r45)["A9"])
a46, r46 = run("c46_mcp_enable_all", {
    "p/.claude/settings.json": {"enableAllProjectMcpServers": True},
    "p/.mcp.json": {"mcpServers": {"gh": {}}},
})
chk(46, "A9 enableAllProjectMcpServers=true 주의 표시",
    a46["A9"] == "모름" and "enableAllProjectMcpServers = true" in item_map(r46)["A9"]["근거"], item_map(r46)["A9"])
# 시험 47~49: 구문 오류 JSON 감지 · 최상위 비객체 JSON 감지 · UTF-8 BOM 정상 판독
_, r47 = run("c47_broken_syntax", {"h/.claude/settings.json": '{"permissions": {'})
chk(47, "구문 오류 JSON 깨진 설정 파일 감지",
    len(r47["깨진 설정 파일"]) == 1 and len(r47["읽은 설정 파일"]) == 1, r47["깨진 설정 파일"])
a48, r48 = run("c48_non_object", {
    "p/.claude/settings.json": "[]",
    "p/.claude/settings.local.json": "null",
})
chk(48, "최상위 비객체 JSON(배열 [] · null) 감지",
    len(r48["깨진 설정 파일"]) == 2 and a48["B1"] == "예", r48["깨진 설정 파일"])
a49, r49 = run("c49_utf8_bom", {
    "h/.claude/settings.json": b'\xef\xbb\xbf{"sandbox": {"enabled": true}}',
})
chk(49, "UTF-8 BOM 설정 파일 정상 판독",
    r49["깨진 설정 파일"] == [] and a49["C1"] == "예", (r49["깨진 설정 파일"], a49["C1"]))
# 시험 50~52: managed-settings.d 이름순·숨김 제외 · --managed 폴더 전달 · CLAUDE.md 3곳 집계
a50, r50 = run("c50_dropin", {
    "m/managed-settings.json": {"permissions": {"defaultMode": "bypassPermissions"}},
    "m/managed-settings.d/20-b.json": {"permissions": {"defaultMode": "default", "disableBypassPermissionsMode": "disable"}},
    "m/managed-settings.d/10-a.json": {"permissions": {"defaultMode": "acceptEdits", "deny": ["Read(.env)"]}},
    "m/managed-settings.d/.hidden.json": {"permissions": {"defaultMode": "auto", "allow": ["*"]}},
})
chk(50, "managed-settings.d/*.json 이름순 병합·숨김 제외",
    len(r50["읽은 설정 파일"]) == 3 and has_ans(a50, {"A5": "예", "B1": "예", "A3": "부분"})
    and not any(".hidden.json" in x for x in r50["읽은 설정 파일"]), (a50, r50["읽은 설정 파일"]))
b51 = mk("c51_mdir", {
    "mdir/managed-settings.json": {"permissions": {"disableBypassPermissionsMode": "disable"}},
    "mdir/managed-settings.d/10.json": {"sandbox": {"enabled": True}},
})
a51, r51 = run("c51_mdir", managed_arg=b51 / "mdir")
chk(51, "--managed에 폴더 경로 직접 전달",
    len(r51["읽은 설정 파일"]) == 2 and has_ans(a51, {"A5": "예", "C1": "예"}), (a51, r51["읽은 설정 파일"]))
_, r52 = run("c52_claude_md", {
    "h/.claude/CLAUDE.md": "가나다", "p/CLAUDE.md": "12345", "p/.claude/CLAUDE.md": "abcdefg",
})
md52 = r52["참고"]["CLAUDE.md 글자 수"]
chk(52, "CLAUDE.md 3곳 글자 수 집계", len(md52) == 3 and sorted(md52.values()) == [3, 5, 7], md52)
# 시험 53~54: 사람용 출력(show) ~/ 경로 축약 · --json 원경로 유지
b53 = mk("c53_pretty", {
    "h/.claude/settings.json": {"sandbox": {"enabled": True}},
    "h/proj/.claude/settings.local.json": "{",
    "h/.claude/hooks/hooks.json": {"hooks": {"Stop": HK}},
    "h/.claude/CLAUDE.md": "메모",
})
args53 = ["--home", b53 / "h", "--project", b53 / "h" / "proj", "--managed", b53 / "m" / "managed-settings.json"]
cp53 = run_cli(args53)
chk(53, "사람용 출력(show) ~/ 경로 축약",
    cp53.returncode == 0 and str(b53 / "h") not in cp53.stdout
    and all(x in cp53.stdout for x in ("~/.claude/settings.json", "~/proj/.claude/settings.local.json",
                                       "~/.claude/hooks/hooks.json", "~/.claude/CLAUDE.md")), cp53.stdout)
cp54 = run_cli(args53 + ["--json"])
r54 = json.loads(cp54.stdout)
chk(54, "--json 출력은 원경로 유지",
    cp54.returncode == 0 and str(b53 / "h" / ".claude" / "settings.json") in r54["읽은 설정 파일"]
    and not any(x.startswith("~") for x in r54["읽은 설정 파일"]), r54["읽은 설정 파일"])
# 시험 55~56: 사람용 출력 한눈에 보기 2줄·한글 짧은 이름 · A9 단독 모름 안내문 분리
b55 = mk("c55_f2_show", {"p/.claude/settings.json": F2_CFG})
cp55 = run_cli(["--home", b55 / "h", "--project", b55 / "p", "--managed", b55 / "m" / "managed-settings.json"])
chk(55, "사람용 출력 한눈에 보기 2줄·한글 짧은 이름",
    cp55.returncode == 0 and cp55.stdout.count("한눈에 보기: 위험 비율 76.3% (14.5/19점)") == 2
    and "부분 3 (B1 기본모드, A3 비밀파일, A4 위험명령) · 미설정 2 (A5 우회잠금, C1 샌드박스)" in cp55.stdout, cp55.stdout)
b56 = mk("c56_mcp_show", {"p/.mcp.json": {"mcpServers": {"gh": {}}}})
cp56 = run_cli(["--home", b56 / "h", "--project", b56 / "p", "--managed", b56 / "m" / "managed-settings.json"])
chk(56, "A9 단독 모름일 때 안내문 분리",
    cp56.returncode == 0 and "/mcp 화면과 설정 파일(.mcp.json · .claude.json)" in cp56.stdout
    and "/hooks" not in cp56.stdout, cp56.stdout)
# 시험 57~58: 훅 단독 모름 안내문 분리 · CLAUDE_CONFIG_DIR 격리 반영
b57 = mk("c57_hook_show", {"h/.claude/settings.json": {"hooks": {"PreToolUse": HK}}})
cp57 = run_cli(["--home", b57 / "h", "--project", b57 / "p", "--managed", b57 / "m" / "managed-settings.json"])
chk(57, "훅 단독 모름일 때 안내문 분리",
    cp57.returncode == 0 and "/hooks 화면에서 직접 확인하세요" in cp57.stdout and "/mcp" not in cp57.stdout, cp57.stdout)
b58 = mk("c58_cfgdir", {
    "custom_cfg/settings.json": {"sandbox": {"enabled": True}},
    "custom_cfg/.claude.json": {"mcpServers": {"env_s": {}}},
    "custom_cfg/hooks/hooks.json": {"hooks": {"Stop": HK}},
    "custom_cfg/CLAUDE.md": "환경변수메모",
})
cp58 = run_cli(["--project", b58 / "p", "--managed", b58 / "m" / "managed-settings.json", "--json"],
               env={"HOME": str(b58 / "h"), "USERPROFILE": str(b58 / "h"), "CLAUDE_CONFIG_DIR": str(b58 / "custom_cfg")})
r58 = json.loads(cp58.stdout)
chk(58, "CLAUDE_CONFIG_DIR 격리 반영",
    cp58.returncode == 0 and has_ans(ans_map(r58), {"C1": "예", "D1": "모름", "A9": "모름"})
    and len(r58["추가 훅 파일"]) == 1 and list(r58["참고"]["CLAUDE.md 글자 수"].values()) == [6], r58)
# 시험 59~60: CLAUDE_CONFIG_DIR 공백 문자열 방어 · --home 지정 시 CLAUDE_CONFIG_DIR 배제
b59 = mk("c59_blank_cfg", {"h/.claude/settings.json": {"sandbox": {"enabled": True}}})
cp59 = run_cli(["--project", b59 / "p", "--managed", b59 / "m" / "managed-settings.json", "--json"],
               env={"HOME": str(b59 / "h"), "USERPROFILE": str(b59 / "h"), "CLAUDE_CONFIG_DIR": "   "})
r59 = json.loads(cp59.stdout)
chk(59, "CLAUDE_CONFIG_DIR 공백 문자열 방어",
    cp59.returncode == 0 and ans_map(r59)["C1"] == "예", r59["읽은 설정 파일"])
b60 = mk("c60_home_wins", {
    "h/.claude/settings.json": {"sandbox": {"enabled": True}},
    "bad_cfg/settings.json": {"permissions": {"defaultMode": "bypassPermissions", "allow": ["*"]}},
})
cp60 = run_cli(["--home", b60 / "h", "--project", b60 / "p", "--managed", b60 / "m" / "managed-settings.json", "--json"],
               env={"CLAUDE_CONFIG_DIR": str(b60 / "bad_cfg")})
r60 = json.loads(cp60.stdout)
chk(60, "--home 지정 시 CLAUDE_CONFIG_DIR 배제",
    cp60.returncode == 0 and has_ans(ans_map(r60), {"B1": "예", "C1": "예"}), ans_map(r60))
# 시험 61~62: --path 별칭 동작 · --version 및 -V 출력
b61 = mk("c61_path_alias", {"p/.claude/settings.json": F2_CFG})
cp61a = run_cli(["--home", b61 / "h", "--path", b61 / "p", "--managed", b61 / "m" / "managed-settings.json", "--json"])
cp61b = run_cli(["--home", b61 / "h", "--project", b61 / "p", "--managed", b61 / "m" / "managed-settings.json", "--json"])
chk(61, "--path 별칭 동작",
    cp61a.returncode == 0 and cp61b.returncode == 0 and json.loads(cp61a.stdout) == json.loads(cp61b.stdout),
    (cp61a.returncode, cp61b.returncode))
cp62a = run_cli(["--version"])
cp62b = run_cli(["-V"])
chk(62, "--version 및 -V 출력",
    cp62a.returncode == 0 and cp62b.returncode == 0
    and cp62a.stdout.strip() == "cc_safety_check.py 0.3.0" and cp62b.stdout.strip() == "cc_safety_check.py 0.3.0",
    (cp62a.stdout, cp62b.stdout))
# 시험 63~64: 설치 실행 파일명(-script.py) --version 정규화 · cp949 인코딩 실행 무결성
b63 = mk("c63_script_ver")
sc63 = b63 / "cc-safety-check-script.py"
shutil.copyfile(SCRIPT, sc63)
cp63 = run_cli(["--version"], script=sc63)
chk(63, "설치 실행 파일명(-script.py) --version 정규화",
    cp63.returncode == 0 and cp63.stdout.strip() == "cc-safety-check 0.3.0", cp63.stdout)
b64 = mk("c64_cp949", {"p/.claude/settings.json": F2_CFG, "p/CLAUDE.md": "메모"})
cp64 = run_cli(["--home", b64 / "h", "--path", b64 / "p", "--managed", b64 / "m" / "managed-settings.json"], enc="cp949")
chk(64, "cp949 좁은 인코딩 실행 무결성",
    cp64.returncode == 0 and "Traceback" not in cp64.stderr and "76.3%" in cp64.stdout, (cp64.returncode, cp64.stderr))
# 시험 65 및 마무리: 무통신·무의존성 정적 검증 · 임시 폴더 정리 · 최종 집계
BANNED = {"urllib", "http", "socket", "subprocess", "requests"}
mods = set()
for nd in ast.walk(ast.parse(SCRIPT.read_text(encoding="utf-8"))):
    if isinstance(nd, ast.Import):
        mods |= {a.name.split(".")[0] for a in nd.names}
    elif isinstance(nd, ast.ImportFrom) and nd.module:
        mods.add(nd.module.split(".")[0])
bad_mods = sorted(mods & BANNED)
chk(65, "무통신·무의존성 정적 검증", not bad_mods, bad_mods)
if len(sys.argv) <= 1:
    shutil.rmtree(ROOT, ignore_errors=True)
print(f"자가 시험 {ok}/{tot} 통과")
sys.exit(0 if ok == tot == 65 else 1)
