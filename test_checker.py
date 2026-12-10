#!/usr/bin/env python3
"""cc_safety_check.py 0.3.4 자가 시험 (임시 폴더 격리 실행).
인자: 없음 = 옆의 cc_safety_check.py 를 임시 폴더에서 시험 · 점검기 폴더(cc_safety_check.py 가 든 폴더) = 그 폴더의 점검기를 임시 폴더에서 시험
      그 밖의 폴더 = 그 폴더에 시험용 설정을 만들어 시험(지우지 않음)."""
import ast, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

getattr(sys.stdout, "reconfigure", lambda **_: None)(errors="replace")
SCRIPT = Path(__file__).resolve().with_name("cc_safety_check.py")
ARG = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None
if ARG is not None and not ARG.is_dir():
    print("시험 폴더가 없습니다:", sys.argv[1]); sys.exit(2)
TARGET_DIR = ARG is not None and (ARG / "cc_safety_check.py").is_file()  # 0.3.4: 점검기 폴더를 주면 그 안에 시험 설정을 만들지 않음
if TARGET_DIR:
    SCRIPT = ARG / "cc_safety_check.py"
ROOT = Path(tempfile.mkdtemp(prefix="ccsc_test_") if (ARG is None or TARGET_DIR) else ARG).resolve()
HK = [{"hooks": [{"type": "command", "command": "echo ok"}]}]
F2_CFG = {"permissions": {"defaultMode": "acceptEdits",
          "deny": ["Read(./.env)", "Bash(rm -rf *)", "Bash(git push --force *)"]}}
SOLO_CFG = {"permissions": {"disableBypassPermissionsMode": "disable", "defaultMode": "default",
            "deny": ["Read(./.env)", "Read(~/.ssh/**)", "Bash(rm -rf *)"]},
            "sandbox": {"enabled": True, "allowUnsandboxedCommands": False, "filesystem": {"denyRead": [".env", "~/.ssh"]}}}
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
    msg = f"{'통과' if cond else '실패'} {no if isinstance(no, str) else format(no, '02d')}. {name}"
    print(msg if cond or not detail else f"{msg} -> {detail}")

# 시험 1~10: 대표 시나리오 6종 · F1→F2 개선 · 정렬 · 보통 구간 경계
a1, r1 = run("c01_f1"); s1 = r1["요약"]
chk(1, "F1 빈 설정 8문항 기본 판정(B1 기본 auto 가능 → 부분)", a1 == {"A5": "아니오", "B1": "부분", "A3": "아니오",
    "A4": "아니오", "C1": "아니오", "D1": "아니오", "E2": "아니오", "A9": "해당 없음"}, a1)
chk(2, "F1 빈 설정 요약 수치", stat(r1) == (92.1, 17.5, 19, "높음") and s1["3점 미설정"] == ["A5", "A3", "A4", "C1"] and s1["3점 부분"] == ["B1"], s1)
a2, r2 = run("c01_f1", {"p/.claude/settings.json": F2_CFG}); s2 = r2["요약"]
chk(3, "F2 외부인 설정 문항 판정", has_ans(a2, {"B1": "부분", "A3": "부분", "A4": "부분",
    "A5": "아니오", "C1": "아니오", "D1": "아니오", "E2": "아니오"}), a2)
chk(4, "F1→F2 연속 개선(Δ) 및 부분 0.5배", stat(r2) == (76.3, 14.5, 19, "높음")
    and (s2["3점 부분"], s2["3점 미설정"]) == (["B1", "A3", "A4"], ["A5", "C1"]) and s2["위험 비율"] < s1["위험 비율"], s2)
chk(5, "F2 먼저 고칠 3개 정렬(아니오 우선)", s2["먼저 고칠 3개"] == ["A5", "C1", "A3"], s2["먼저 고칠 3개"])
_, r6 = run("c06_seller", {"h/.claude/settings.json": {"hooks": {"PreToolUse": HK, "Stop": HK, "PostToolUse": HK}}})
chk(6, "판매자 맥 현행 모사(defaultMode 없음 → 87.5%)", stat(r6) == (87.5, 10.5, 12, "높음") and r6["요약"]["확인 못 함"] == ["A4", "D1", "E2"], r6["요약"])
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
    [x["요약"]["위험 비율"] for x in (l1, l2, l3, l4)] == [92.1, 76.3, 36.8, 0.0]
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
    "h/.claude/settings.json": {"sandbox": {"enabled": True, "allowUnsandboxedCommands": False, "filesystem": {"denyRead": [".env", "~/.ssh"]}}},
})
chk(26, "A3 샌드박스 denyRead 단독은 부분", has_ans(a26, {"A3": "부분", "C1": "예"}), a26)
a27, r27 = run("c27_sb_off", {
    "h/.claude/settings.json": {"sandbox": {"enabled": False, "filesystem": {"denyRead": [".env"]}}},
})
chk(27, "A3 denyRead 있어도 샌드박스 꺼지면 아니오",
    has_ans(a27, {"A3": "아니오", "C1": "아니오"}) and "있으나 샌드박스 꺼짐" in item_map(r27)["A3"]["근거"],
    item_map(r27)["A3"])
a28a, _ = run("c28_ext_full", {"h/.claude/settings.json": {
    "permissions": {"deny": ["Read(.env)", "Read(.npmrc)"]},
    "sandbox": {"enabled": True, "filesystem": {"denyRead": [".env", "~/.aws"]}},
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
def deny_only(case, rule):
    a, r = run(case, {"h/.claude/settings.json": {"permissions": {"deny": [rule]}}})
    return a["A4"], item_map(r)["A4"]["근거"]
for sub, rule, want in (("36a", "Bash(/bin/rm -rf /)", "부분"), ("36b", "Bash(dd if=*)", "부분"),
                        ("36c", "Bash(rm -rf /*)", "부분"), ("36d", "Bash(git push * --force*)", "부분"),
                        ("36e", "Bash(wget *)", "아니오"), ("36f", "Bash(git push origin main)", "아니오")):
    a36, ev36 = deny_only("c" + sub, rule)
    chk(sub, "A4 deny 단독 규칙별 판정 {} → {}".format(rule, want),
        a36 == want and (want != "부분" or "sh -c·절대경로 우회 못 막음" in ev36), (a36, ev36))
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
chk(40, "깨진 정규식 matcher 훅은 전체 Bash 훅으로 치지 않음", a40["A4"] == "아니오", a40)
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
    a46["A9"] == "부분" and "enableAllProjectMcpServers = true" in item_map(r46)["A9"]["근거"], item_map(r46)["A9"])
# 시험 47~49: 구문 오류 JSON 감지 · 최상위 비객체 JSON 감지 · UTF-8 BOM 정상 판독
_, r47 = run("c47_broken_syntax", {"h/.claude/settings.json": '{"permissions": {'})
chk(47, "구문 오류 JSON 깨진 설정 파일 감지",
    len(r47["깨진 설정 파일"]) == 1 and len(r47["읽은 설정 파일"]) == 1, r47["깨진 설정 파일"])
a48, r48 = run("c48_non_object", {
    "p/.claude/settings.json": "[]",
    "p/.claude/settings.local.json": "null",
})
chk(48, "최상위 비객체 JSON(배열 [] · null) 감지",
    len(r48["깨진 설정 파일"]) == 2 and a48["B1"] == "부분", r48["깨진 설정 파일"])
a49, r49 = run("c49_utf8_bom", {
    "h/.claude/settings.json": b'\xef\xbb\xbf{"sandbox": {"enabled": true, "allowUnsandboxedCommands": false}}',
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
    "mdir/managed-settings.d/10.json": {"sandbox": {"enabled": True, "allowUnsandboxedCommands": False}},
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
    cp55.returncode == 0 and cp55.stdout.count("한눈에 보기: 위험 비율 76.3% (14.5/19점, 0.3.4 셈법)") == 2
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
    "custom_cfg/settings.json": {"sandbox": {"enabled": True, "allowUnsandboxedCommands": False}},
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
b59 = mk("c59_blank_cfg", {"h/.claude/settings.json": {"sandbox": {"enabled": True, "allowUnsandboxedCommands": False}}})
cp59 = run_cli(["--project", b59 / "p", "--managed", b59 / "m" / "managed-settings.json", "--json"],
               env={"HOME": str(b59 / "h"), "USERPROFILE": str(b59 / "h"), "CLAUDE_CONFIG_DIR": "   "})
r59 = json.loads(cp59.stdout)
chk(59, "CLAUDE_CONFIG_DIR 공백 문자열 방어",
    cp59.returncode == 0 and ans_map(r59)["C1"] == "예", r59["읽은 설정 파일"])
b60 = mk("c60_home_wins", {
    "h/.claude/settings.json": {"permissions": {"defaultMode": "default"}, "sandbox": {"enabled": True, "allowUnsandboxedCommands": False}},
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
    and cp62a.stdout.strip() == "cc_safety_check.py 0.3.4" and cp62b.stdout.strip() == "cc_safety_check.py 0.3.4",
    (cp62a.stdout, cp62b.stdout))
# 시험 63~64: 설치 실행 파일명(-script.py) --version 정규화 · cp949 인코딩 실행 무결성
b63 = mk("c63_script_ver")
sc63 = b63 / "cc-safety-check-script.py"
shutil.copyfile(SCRIPT, sc63)
cp63 = run_cli(["--version"], script=sc63)
chk(63, "설치 실행 파일명(-script.py) --version 정규화",
    cp63.returncode == 0 and cp63.stdout.strip() == "cc-safety-check 0.3.4", cp63.stdout)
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

# 시험 66~71: 0.3.2 셈법 표시(V1) · 직접 확인 구간 앞 배치(V4) · 고치는 법 파일 경로 · CLAUDE.md 단일 줄 · 위생 정적 검증
b66a = mk("c66_v1_f1")
b66b = mk("c66_v1_f2", {"p/.claude/settings.json": F2_CFG})
out66a = run_cli(["--home", b66a / "h", "--path", b66a / "p", "--managed", b66a / "m" / "managed-settings.json"]).stdout
out66b = run_cli(["--home", b66b / "h", "--path", b66b / "p", "--managed", b66b / "m" / "managed-settings.json"]).stdout
chk(66, "V1 비율 옆 0.3.4 셈법 표기 및 산식 불변",
    "위험 비율 92.1% (17.5/19점, 0.3.4 셈법) · 구간 「높음」" in out66a
    and "위험 비율 76.3% (14.5/19점, 0.3.4 셈법) · 구간 「높음」" in out66b, (out66a, out66b))

b67 = mk("c67_v4_order", {"h/.claude/settings.json": {"hooks": {"PreToolUse": HK, "Stop": HK}}})
out67 = run_cli(["--home", b67 / "h", "--path", b67 / "p", "--managed", b67 / "m" / "managed-settings.json"]).stdout
chk(67, "V4 직접 확인 1개 이상일 때 구간 앞 배치",
    "0.3.4 셈법) · 직접 확인 2개(A4, D1) · 구간 「높음」 · 점검 5문항" in out67, out67)

r68 = json.loads(run_cli(["--home", b66a / "h", "--path", b66a / "p", "--managed", b66a / "m" / "managed-settings.json", "--json"]).stdout)
gap_fixes = {i["문항"]: i["고치는 법"] for i in r68["결과"] if i["문항"] != "A9"}
chk(68, "빈칸 가능 7문항 전체 고치는 법에 설정 파일 경로 포함",
    len(gap_fixes) == 7 and all("settings.json" in v for v in gap_fixes.values()), gap_fixes)

chk(69, "A5 관리 경로·개인 대안 및 A4 최소 deny 예시 표기",
    "/Library/Application Support/ClaudeCode/managed-settings.json" in gap_fixes["A5"]
    and "~/.claude/settings.json" in gap_fixes["A5"] and "부분" in gap_fixes["A5"]
    and 'Bash(rm -rf *)' in gap_fixes["A4"] and "PreToolUse" in gap_fixes["A4"],
    (gap_fixes["A5"], gap_fixes["A4"]))

b70 = mk("c70_md_one_line", {"h/.claude/CLAUDE.md": "가나다", "p/CLAUDE.md": "라마바사"})
out70 = run_cli(["--home", b70 / "h", "--path", b70 / "p", "--managed", b70 / "m" / "managed-settings.json"]).stdout
chk(70, "복수 CLAUDE.md 참고 출력 한 줄 병합",
    out70.count("\n참고: ") == 1 and "~/.claude/CLAUDE.md 3자, " in out70 and "CLAUDE.md 4자 — " in out70, out70)

HYG_RE = re.compile(r"(?:또는|관련|완벽|보장|100%|거버넌스|(?<![가-힣])등(?![가-힣]))")
str_hits = [
    nd.value for nd in ast.walk(ast.parse(SCRIPT.read_text(encoding="utf-8")))
    if isinstance(nd, ast.Constant) and isinstance(nd.value, str) and HYG_RE.search(nd.value)
]
chk(71, "본체 문자열 문구 위생 금지어 0건 정적 검증", not str_hits, str_hits)

# 시험 72~76: S1 독립 검수 K1~K5 회귀 방지 시험
b72 = mk("c72_k1_ssh_only", {"h/.claude/settings.json": {
    "permissions": {"deny": ["Read(~/.ssh/**)"]},
    "sandbox": {"enabled": True, "allowUnsandboxedCommands": False, "filesystem": {"denyRead": ["~/.ssh"]}},
}})
r72 = json.loads(run_cli(["--home", b72 / "h", "--path", b72 / "p", "--managed", b72 / "m" / "managed-settings.json", "--json"]).stdout)
a3_72 = next(x for x in r72["결과"] if x["문항"] == "A3")
chk(72, "K1 .ssh만 막고 .env가 열린 경우 A3 거짓 예 차단(부분)",
    a3_72["답"] == "부분" and ".env 빠짐" in a3_72["근거"], a3_72)

b73 = mk("c73_k2_env_example", {"h/.claude/settings.json": {
    "permissions": {"deny": ["Read(./.env.example)", "Read(./.env.sample)"]},
    "sandbox": {"enabled": True, "allowUnsandboxedCommands": False, "filesystem": {"denyRead": ["./.env.example"]}},
}})
r73 = json.loads(run_cli(["--home", b73 / "h", "--path", b73 / "p", "--managed", b73 / "m" / "managed-settings.json", "--json"]).stdout)
a3_73 = next(x for x in r73["결과"] if x["문항"] == "A3")
chk(73, "K2 .env.example 예시 파일만 막은 경우 A3 아니오 판정",
    a3_73["답"] == "아니오", a3_73)

b74a = mk("c74_k3_unsandboxed_true", {"h/.claude/settings.json": {
    "sandbox": {"enabled": True, "allowUnsandboxedCommands": True},
}})
b74b = mk("c74_k3_unsandboxed_unset", {"h/.claude/settings.json": {
    "sandbox": {"enabled": True},
}})
r74a = json.loads(run_cli(["--home", b74a / "h", "--path", b74a / "p", "--managed", b74a / "m" / "managed-settings.json", "--json"]).stdout)
r74b = json.loads(run_cli(["--home", b74b / "h", "--path", b74b / "p", "--managed", b74b / "m" / "managed-settings.json", "--json"]).stdout)
c1_74a = next(x for x in r74a["결과"] if x["문항"] == "C1")
c1_74b = next(x for x in r74b["결과"] if x["문항"] == "C1")
chk(74, "K3 allowUnsandboxedCommands=true·미설정 시 C1 부분 및 근거 구분",
    c1_74a["답"] == "부분" and "allowUnsandboxedCommands = true" in c1_74a["근거"]
    and c1_74b["답"] == "부분" and "설정 없음" in c1_74b["근거"], (c1_74a, c1_74b))

b75a = mk("c75_k4_wide_interp", {"h/.claude/settings.json": {
    "permissions": {
        "allow": ["Bash(python3 *)", "Bash(/opt/homebrew/bin/bash *)"],
        "deny": ["Bash(rm -rf *)"],
    },
}})
b75b = mk("c75_k4_narrow_deny", {"h/.claude/settings.json": {
    "permissions": {
        "allow": ["Bash(python3 test_checker.py)"],
        "deny": ["Bash(curl https://example.com)"],
    },
}})
r75a = json.loads(run_cli(["--home", b75a / "h", "--path", b75a / "p", "--managed", b75a / "m" / "managed-settings.json", "--json"]).stdout)
r75b = json.loads(run_cli(["--home", b75b / "h", "--path", b75b / "p", "--managed", b75b / "m" / "managed-settings.json", "--json"]).stdout)
a4_75a = next(x for x in r75a["결과"] if x["문항"] == "A4")
a4_75b = next(x for x in r75b["결과"] if x["문항"] == "A4")
chk(75, "K4 python3·임의경로 bash 광범위 허용 및 단일 URL deny 거짓 부분 차단",
    a4_75a["답"] == "아니오" and "Bash(python3 *)" in a4_75a["근거"]
    and a4_75b["답"] == "아니오" and "deny 위험 명령 규칙 없음" in a4_75b["근거"],
    (a4_75a, a4_75b))

b76 = mk("c76_k5_broken_line_col")
(b76 / "h" / ".claude").mkdir(parents=True, exist_ok=True)
(b76 / "h" / ".claude" / "settings.json").write_text('{\n  "model": "opus"\n  "sandbox": {}\n}', encoding="utf-8")
out76 = run_cli(["--home", b76 / "h", "--path", b76 / "p", "--managed", b76 / "m" / "managed-settings.json"]).stdout
chk(76, "K5 깨진 설정 파일 화면 출력에 줄·칸 위치 표시",
    "깨진 설정 파일" in out76 and "3줄 3칸" in out76 and "line 3 column 3" in out76, out76)

# 시험 77~: 0.3.2 판정 강화 — 항목마다 막아야 할 공격 입력 + 통과해야 할 정상 입력
H = "h/.claude/settings.json"
def run_x(case, files=None, extra=()):
    b = mk(case, files)
    cp = run_cli(["--home", b / "h", "--project", b / "p", "--managed", b / "m" / "managed-settings.json", "--json", *extra])
    assert cp.returncode == 0, cp.stderr
    r = json.loads(cp.stdout)
    return ans_map(r), r

# (1) B1: defaultMode 없음
a, r = run_x("c77_b1_nomode")
chk(77, "[공격] defaultMode 없음 → B1 부분(최근 판 기본 auto)",
    a["B1"] == "부분" and "auto" in item_map(r)["B1"]["근거"], item_map(r)["B1"])
a, r = run_x("c78_b1_nomode_locked", {"m/managed-settings.json": {"permissions": {"disableAutoMode": "disable"}}})
a2, _ = run_x("c78_b1_default", {H: {"permissions": {"defaultMode": "default"}}})
chk(78, "[정상] disableAutoMode 잠금 또는 defaultMode=default → B1 예", a["B1"] == "예" and a2["B1"] == "예", (a, a2))

# (2) B1: 넓은 편집 허용
bad = []
for i, rule in enumerate(("Edit(**/*)", "Edit(./**)", "Write(//**)", "Edit(~/**)", "MultiEdit(**)")):
    a, _ = run_x("c79_edit_%d" % i, {H: {"permissions": {"defaultMode": "default", "allow": [rule]}}})
    if a["B1"] != "부분":
        bad.append((rule, a["B1"]))
chk(79, "[공격] Edit(**/*)·Edit(./**)·Write(//**) 류 → B1 부분", not bad, bad)
a, _ = run_x("c80_edit_narrow", {H: {"permissions": {"defaultMode": "default", "allow": ["Edit(src/**)", "Edit(./docs/*.md)", "Write(/tmp/out.txt)"]}}})
chk(80, "[정상] 폴더·파일 한정 편집 허용 → B1 예", a["B1"] == "예", a)

# (3) C1: excludedCommands 실행기 정규화
SB = {"enabled": True, "allowUnsandboxedCommands": False}
bad = []
for i, c in enumerate(("sudo", "env", "python3.13", "bash.cmd", "/usr/bin/sudo", r"C:\Python313\python3.13.exe")):
    a, _ = run_x("c81_excl_%d" % i, {H: {"sandbox": dict(SB, excludedCommands=[c])}})
    if a["C1"] != "부분":
        bad.append((c, a["C1"]))
chk(81, "[공격] excludedCommands 에 sudo·env·python3.13·bash.cmd → C1 부분", not bad, bad)
a, _ = run_x("c82_excl_ok", {H: {"sandbox": dict(SB, excludedCommands=["docker", "git", "/usr/local/bin/docker", "python-lsp"])}})
chk(82, "[정상] docker·git 같은 단일 비실행기 예외 → C1 예", a["C1"] == "예", a)

# (4) A4: 실행기 목록 allow · 파괴 deny 인식
bad = []
for i, rule in enumerate(("Bash(/bin/*)", "Bash(/usr/bin/*)", "Bash(sudo *)", "Bash(env *)", "Bash(npx *)", "Bash(uv run *)", "Bash(python3.13 -m *)")):
    a, _ = run_x("c83_wide_%d" % i, {H: {"permissions": {"allow": [rule], "deny": ["Bash(rm -rf *)"]}}})
    if a["A4"] != "아니오":
        bad.append((rule, a["A4"]))
chk(83, "[공격] Bash(/bin/*) 등 실행기 전체 허용 → A4 아니오", not bad, bad)
a, r = run_x("c84_narrow_allow", {H: {"permissions": {"allow": ["Bash(/usr/bin/git status)", "Bash(npm test)", "Bash(npx prettier --check .)"], "deny": ["Bash(rm -rf *)"]}}})
chk(84, "[정상] 좁은 명령 허용 + rm deny → A4 부분 유지", a["A4"] == "부분", item_map(r)["A4"])
a, r = run_x("c85_only_dl_deny", {H: {"permissions": {"deny": ["Bash(wget *)", "Bash(curl *)", "Bash(ch" + "mod 777 *)"]}}})
chk(85, "[공격] 내려받기·권한 deny 만 있으면 A4 부분 아님(아니오)",
    a["A4"] == "아니오" and "파괴 명령 규칙 없이" in item_map(r)["A4"]["근거"], item_map(r)["A4"])

# (5) A3: allowRead 차감 · 경로 경계
FULL_RD = {"permissions": {"deny": ["Read(./.env)", "Read(~/.ssh/**)"]}}
a, r = run_x("c86_allowread_reopen", {H: dict(FULL_RD, sandbox=dict(SB, filesystem={"denyRead": [".env", "~/.ssh"], "allowRead": ["~/.ssh"]}))})
chk(86, "[공격] allowRead 가 denyRead(~/.ssh)를 되열면 A3 예 아님",
    a["A3"] == "부분" and "다시 엶: ~/.ssh" in item_map(r)["A3"]["근거"], item_map(r)["A3"])
a, r = run_x("c87_allowread_env", {H: dict(FULL_RD, sandbox=dict(SB, filesystem={"denyRead": ["**/.env", "~/.ssh"], "allowRead": ["."]}))})
chk(87, "[공격] allowRead 에 프로젝트 전체(.) → .env 되열림, A3 예 아님", a["A3"] == "부분", item_map(r)["A3"])
a, r = run_x("c88_allowread_ok", {H: dict(FULL_RD, sandbox=dict(SB, filesystem={"denyRead": [".env", "~/.ssh"], "allowRead": ["./src"]}))})
chk(88, "[정상] 비밀과 무관한 allowRead(./src) → A3 예 유지",
    a["A3"] == "예" and "다시 엶" not in item_map(r)["A3"]["근거"], item_map(r)["A3"])
a, r = run_x("c89_secret_notes", {H: {"permissions": {"deny": ["Read(./.env)", "Read(./docs/secret_notes.md)"]},
                                      "sandbox": dict(SB, filesystem={"denyRead": [".env", "./docs/secret_notes.md"]})}})
chk(89, "[공격] docs/secret_notes.md 를 키 파일로 오판하지 않음(A3 예 아님)",
    a["A3"] == "부분" and "키·인증 파일 빠짐" in item_map(r)["A3"]["근거"], item_map(r)["A3"])
a, _ = run_x("c90_real_keys", {H: {"permissions": {"deny": ["Read(./.env)", "Read(./config/secrets.json)"]},
                                    "sandbox": dict(SB, filesystem={"denyRead": [".env", "~/.aws"]})}})
chk(90, "[정상] secrets.json·~/.aws 는 키 파일로 인식 → A3 예", a["A3"] == "예", a)

# (6) 조직 allowManaged*Only
a, r = run_x("c91_managed_perm_only", {H: GK_CFG, "m/managed-settings.json": {"allowManagedPermissionRulesOnly": True}})
chk(91, "[공격] allowManagedPermissionRulesOnly → 개인 deny 무시(A3 예 아님 · A4 deny 근거 없음)",
    a["A3"] == "부분" and "deny 위험 명령 규칙 없음" in item_map(r)["A4"]["근거"]
    and "조직 관리 규칙만" in item_map(r)["A3"]["근거"], (a, item_map(r)["A4"]["근거"]))
a, r = run_x("c92_managed_hooks_only", {H: {"permissions": {"deny": ["Bash(rm -rf *)"]}, "hooks": {"PreToolUse": HK, "Stop": HK}},
                                       "m/managed-settings.json": {"allowManagedHooksOnly": True}})
chk(92, "[공격] allowManagedHooksOnly → 개인 훅 제외(A4 부분 · D1 아니오)",
    a["A4"] == "부분" and a["D1"] == "아니오" and "allowManagedHooksOnly" in item_map(r)["D1"]["근거"], a)
a, _ = run_x("c93_managed_only_org_rules", {H: {"permissions": {"deny": ["Read(./.env)"]}, "hooks": {"PreToolUse": HK}},
    "m/managed-settings.json": {"allowManagedPermissionRulesOnly": True, "allowManagedHooksOnly": True,
                                "permissions": {"deny": ["Bash(rm -rf *)", "Read(./.env)", "Read(~/.ssh/**)"]}, "hooks": {"Stop": HK}}})
a2, _ = run_x("c93_managed_flag_false", {H: GK_CFG, "m/managed-settings.json": {"allowManagedPermissionRulesOnly": False, "allowManagedHooksOnly": False}})
chk(93, "[정상] 조직 규칙·훅은 유지, 잠금 false 면 개인 설정 그대로",
    has_ans(a, {"A4": "부분", "D1": "모름"}) and has_ans(a2, {"A3": "예", "A4": "모름", "D1": "모름"}), (a, a2))

# (7) 꺼진 플러그인 · if 필터 훅 · 깨진 matcher
PH = "h/.claude/plugins/cache/mk/pg/1.0/hooks/hooks.json"
a, r = run_x("c94_plugin_off", {H: {"enabledPlugins": {"pg@mk": False}}, PH: {"hooks": {"PreToolUse": HK}}})
chk(94, "[공격] enabledPlugins=false 플러그인 훅 제외 → A4 아니오", a["A4"] == "아니오" and r["추가 훅 파일"] == [], (a, r["추가 훅 파일"]))
a, r = run_x("c95_plugin_on", {H: {"enabledPlugins": {"pg@mk": True}}, PH: {"hooks": {"PreToolUse": HK}}})
chk(95, "[정상] 켜진 플러그인 훅 인식 → A4 모름", a["A4"] == "모름" and len(r["추가 훅 파일"]) == 1, (a, r["추가 훅 파일"]))
IFH = [{"matcher": "Bash", "hooks": [{"type": "command", "command": "chk", "if": "Bash(git *)"}]}]
a, r = run_x("c96_if_hook", {H: {"hooks": {"PreToolUse": IFH, "PostToolUse": IFH}}})
chk(96, "[공격] if 필터 훅은 전체 Bash 훅 아님 → A4·E2 아니오",
    has_ans(a, {"A4": "아니오", "E2": "아니오"}) and "if 조건" in item_map(r)["A4"]["근거"], item_map(r)["A4"])
MIX = [{"matcher": "Bash", "hooks": [{"type": "command", "command": "a", "if": "Bash(git *)"}, {"type": "command", "command": "b"}]}]
a, _ = run_x("c97_mixed_hook", {H: {"hooks": {"PreToolUse": MIX}}})
a2, r2 = run_x("c97_bad_matcher", {H: {"hooks": {"PreToolUse": [{"matcher": "(Bash", "hooks": [{"type": "command", "command": "x"}]}]}}})
chk(97, "[정상/공격] if 없는 핸들러가 섞이면 모름 · 깨진 matcher 는 아니오",
    a["A4"] == "모름" and a2["A4"] == "아니오" and "matcher 정규식 오류" in item_map(r2)["A4"]["근거"], (a, item_map(r2)["A4"]))

# (8) 윈도우 본체
a, r = run_x("c98_win", {H: SOLO_CFG}, ["--os-name", "nt"])
chk(98, "[공격] 윈도우 본체(nt) → C1 아니오 · A3 샌드박스 쪽 예 금지",
    has_ans(a, {"C1": "아니오", "A3": "부분"}) and "윈도우" in item_map(r)["C1"]["근거"], (a, item_map(r)["C1"]))
a, _ = run_x("c99_posix", {H: SOLO_CFG}, ["--os-name", "posix"])
chk(99, "[정상] 맥·리눅스(posix) 같은 설정 → C1 예 · A3 예", has_ans(a, {"C1": "예", "A3": "예"}), a)

# (9) .mcp.json 깨짐 · enableAllProjectMcpServers
a, r = run_x("c100_mcp_broken", {"p/.mcp.json": '{"mcpServers": {'})
chk(100, "[공격] 깨진 .mcp.json → 깨진 설정 파일 목록에 들어감",
    any(x.endswith(".mcp.json") for x in r["깨진 설정 파일"]) and "깨진 .mcp.json" in item_map(r)["A9"]["근거"], r["깨진 설정 파일"])
a, _ = run_x("c101_enable_all_zero", {"p/.claude/settings.json": {"enableAllProjectMcpServers": True}})
a2, r2 = run_x("c101_mcp_ok", {"p/.mcp.json": {"mcpServers": {"gh": {}}}, "p/.claude/settings.json": {"enableAllProjectMcpServers": False}})
chk(101, "[공격/정상] enableAll=true 는 서버 0개여도 부분 · 정상 .mcp.json 은 모름·깨짐 없음",
    a["A9"] == "부분" and a2["A9"] == "모름" and r2["깨진 설정 파일"] == [], (a["A9"], a2["A9"], r2["깨진 설정 파일"]))

# (10) --path 없는 폴더·파일
b102 = mk("c102_bad_path")
(b102 / "file.txt").write_text("x", encoding="utf-8")
cpa = run_cli(["--home", b102 / "h", "--path", b102 / "no_such_dir", "--managed", b102 / "m" / "managed-settings.json"])
cpb = run_cli(["--home", b102 / "h", "--path", b102 / "file.txt", "--managed", b102 / "m" / "managed-settings.json"])
chk(102, "[공격] --path 가 없는 폴더·파일이면 종료 코드 2",
    cpa.returncode == 2 and cpb.returncode == 2 and "없습니다" in cpa.stderr and "파일입니다" in cpb.stderr,
    (cpa.returncode, cpb.returncode, cpa.stderr[-120:], cpb.stderr[-120:]))
cpc = run_cli(["--home", b102 / "h", "--path", b102 / "p", "--managed", b102 / "m" / "managed-settings.json"])
chk(103, "[정상] 있는 폴더면 종료 코드 0", cpc.returncode == 0 and "위험 비율" in cpc.stdout, cpc.returncode)

# (11) 고치는 법 중첩 JSON 표기
fx = {i["문항"]: i["고치는 법"] for i in r68["결과"]}
chk(104, "고치는 법 훅 표기가 실제 중첩 JSON 꼴(점 표기 없음)",
    '"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [' in fx["A4"]
    and '"hooks": {"PostToolUseFailure": [{"matcher": "Bash", "hooks": [' in fx["E2"]
    and not any("hooks.PreToolUse" in v or '(matcher: "Bash")' in v for v in fx.values()), (fx["A4"], fx["E2"]))

# (12) 0.3.3 고치는 법 글: A3 에 ~/.aws·**/.env 포함, A4 자리표시자 「내_명령검사_명령」 없음·부분 한계 안내
chk(110, "A3 고치는 법이 README 견본과 같은 deny 6항목·denyRead 6항목",
    all(x in fx["A3"] for x in ['"Read(./.env)"', '"Read(**/.env)"', '"Read(./.env.*)"', '"Read(**/.env.*)"', '"Read(~/.ssh/**)"', '"Read(~/.aws/**)"',
                                '".env"', '"**/.env"', '".env.*"', '"**/.env.*"', '"~/.ssh"', '"~/.aws"']), fx["A3"])
chk(111, "A4 고치는 법에 옛 자리표시자 없음 · 「부분」 한계와 기존 PreToolUse 보존 안내",
    "내_명령검사_명령" not in fx["A4"] and "「부분」까지" in fx["A4"] and "지우지 말고" in fx["A4"], fx["A4"])

# (13) 0.3.4: 죽은 경로 훅 · 권한 때문에 못 읽은 파일 · 실행기+스크립트 단일 예외 · 없는 --home
HOOKS3 = lambda cmd: {e: [{"hooks": [{"type": "command", "command": cmd}]}] for e in ("PreToolUse", "Stop", "PostToolUse")}
HC = ("A4", "D1", "E2")
a, r = run_x("c112_dead_abs", {H: {"hooks": HOOKS3('python3 "/없는/폴더/gate.py"')}})
a2, _ = run_x("c112_dead_home", {H: {"hooks": HOOKS3("bash $HOME/없는.sh")}})
chk(112, "[공격] 없는 스크립트를 가리키는 훅(절대경로·$HOME) → A4·D1·E2 아니오 · 근거에 죽은 경로",
    all(a[k] == "아니오" and a2[k] == "아니오" for k in HC) and "스크립트 파일이 없는 훅" in item_map(r)["D1"]["근거"], (a, a2))
PLG = "h/.claude/plugins/p1/hooks/hooks.json"
PCMD = {"hooks": HOOKS3('python3 "${CLAUDE_PLUGIN_ROOT}/hooks/gate.py"')}
a, _ = run_x("c113_plugin_dead", {PLG: PCMD})
a2, _ = run_x("c113_plugin_live", {PLG: PCMD, "h/.claude/plugins/p1/hooks/gate.py": ""})
chk(113, "[공격/정상] 플러그인 훅 스크립트가 없으면 아니오 · 있으면 모름",
    all(a[k] == "아니오" for k in HC) and all(a2[k] == "모름" for k in HC), (a, a2))
a, _ = run_x("c114_home_live", {H: {"hooks": HOOKS3("python3 ~/gate.py")}, "h/gate.py": ""})
a2, _ = run_x("c114_unknown_var", {H: {"hooks": HOOKS3("python3 $MY_TOOLS/gate.py")}})
a3, _ = run_x("c114_no_script", {H: {"hooks": HOOKS3("npx my-guard --check")}})
chk(114, "[정상] ~/ 스크립트 있음·풀 수 없는 변수·스크립트 없는 명령 → 모름 유지(오차단 없음)",
    all(x[k] == "모름" for x in (a, a2, a3) for k in HC), (a, a2, a3))
if os.geteuid() != 0:
    b = mk("c115_perm_settings", {H: dict(GK_CFG)}); os.chmod(b / H, 0)
    cp = run_cli(["--home", b / "h", "--project", b / "p", "--managed", b / "m" / "managed-settings.json", "--json"]); os.chmod(b / H, 0o600)
    r = json.loads(cp.stdout); a = ans_map(r)
    bm = mk("c115_perm_mcp", {"p/.mcp.json": {"mcpServers": {"gh": {}}}}); os.chmod(bm / "p/.mcp.json", 0)
    cpm = run_cli(["--home", bm / "h", "--project", bm / "p", "--managed", bm / "m" / "managed-settings.json", "--json"]); os.chmod(bm / "p/.mcp.json", 0o600)
    rm = json.loads(cpm.stdout); am = ans_map(rm)
    chk(115, "[공격] 권한 때문에 못 읽는 설정·MCP 파일 → settings 는 A9 포함 모두 모름 · .mcp.json 은 A9 모름 · 읽지 못한 곳에 경로",
        cp.returncode == 0 and all(v == "모름" for v in a.values()) and a.get("A9") == "모름" and str(b / H) in r["권한 때문에 읽지 못한 곳"]
        and cpm.returncode == 0 and am.get("A9") == "모름" and am.get("B1") != "모름" and str(bm / "p/.mcp.json") in rm["권한 때문에 읽지 못한 곳"],
        (a, am, rm.get("권한 때문에 읽지 못한 곳")))
    b = mk("c116_perm_plugin", {PLG: PCMD, "h/.claude/plugins/p1/hooks/gate.py": ""}); os.chmod(b / PLG, 0)
    cp = run_cli(["--home", b / "h", "--project", b / "p", "--managed", b / "m" / "managed-settings.json", "--json"]); os.chmod(b / PLG, 0o600)
    a = ans_map(json.loads(cp.stdout))
    b2 = mk("c116_perm_hookdir", {"p/.claude/settings.json": F2_CFG, "h/.claude/hooks/x/hooks.json": PCMD}); os.chmod(b2 / "h/.claude/hooks/x", 0)
    cp2 = run_cli(["--home", b2 / "h", "--project", b2 / "p", "--managed", b2 / "m" / "managed-settings.json", "--json"]); os.chmod(b2 / "h/.claude/hooks/x", 0o700)
    a2 = ans_map(json.loads(cp2.stdout))
    chk(116, "[공격] 권한 때문에 못 읽는 플러그인 hooks.json·훅 폴더 → A4(부분 포함)·D1·E2 모름",
        all(a[k] == "모름" for k in ("D1", "E2")) and all(a2[k] == "모름" for k in ("A4", "D1", "E2")), (a, a2))
else:
    chk(115, "관리자 권한 실행이라 권한 시험 대신 통과로 셈", True); chk(116, "관리자 권한 실행이라 권한 시험 대신 통과로 셈", True)
a, _ = run_x("c117_excl_script", {H: {"sandbox": dict(SB, excludedCommands=[
    "python3 /opt/gk/bin/run_reviewer.py", "bash '/opt/gk/x.sh'",
    "bash /opt/gk/check.bash", "zsh /opt/gk/check.zsh",
    "node /opt/gk/check.ts", "python3 /opt/gk/CHECK.PY"])}})
bad = []
for i, c in enumerate(("python3 -c", "python3 run.py", "bash /opt/*.sh", "python3 /opt/a.py; rm", "sudo /opt/a.py", "env /opt/a.sh", "python3 /opt/a.txt")):
    a2, _ = run_x("c117_excl_bad_%d" % i, {H: {"sandbox": dict(SB, excludedCommands=[c])}})
    if a2["C1"] != "부분":
        bad.append((c, a2["C1"]))
chk(117, "[정상/공격] 실행기+절대경로 스크립트(bash·zsh·ts·대문자 포함) 하나는 C1 예 · -c·상대경로·와일드카드·명령 잇기·sudo·env·비스크립트 확장자는 부분",
    a["C1"] == "예" and not bad, (a["C1"], bad))
cp = run_cli(["--home", ROOT / "없는_집_폴더", "--json"])
cp_empty = run_cli(["--home", "", "--json"])
b = mk("c118_home_ok")
cp2 = run_cli(["--home", b / "h", "--project", b / "p", "--json"])
chk(118, "[공격/정상] 없는·빈 --home 은 종료 코드 2(Fail-Closed) · 있는 --home 은 0",
    cp.returncode == 2 and cp_empty.returncode == 2 and cp2.returncode == 0, (cp.returncode, cp_empty.returncode, cp2.returncode))

EXPECTED = 118
if ARG is None or TARGET_DIR:
    shutil.rmtree(ROOT, ignore_errors=True)
print(f"자가 시험 {ok}/{tot} 통과")
sys.exit(0 if ok == tot == EXPECTED else 1)
