# 클로드 코드 안전 점검기 (cc-safety-check)

명령 한 줄로 이 컴퓨터의 클로드 코드 설정을 읽고, 사고가 나기 쉬운 빈칸을 1분 안에 보여 줍니다.

- **읽기만 합니다.** 설정 파일을 고치지 않고, 인터넷으로 아무것도 보내지 않습니다(코드에 네트워크 호출 0줄).
- 파이썬 3.8 이상, 표준 라이브러리만 씁니다. 맥·리눅스·윈도우 경로를 코드에 반영했고, 0.3.0 실제 실행 시험은 맥(macOS 27.2.1 · Python 3.13.7, 자가 시험 65/65)에서 했습니다(리눅스는 0.2.1까지 시험, 파이썬 3.8·윈도우 본체 실행은 시험 전).

```bash
# 바로 실행 (설치 없이 1회 실행)
uvx cc-safety-check --path /내/프로젝트/경로
pipx run cc-safety-check --path /내/프로젝트/경로

# 설치 뒤 실행
python3 -m pip install cc-safety-check
cc-safety-check                          # 지금 폴더를 프로젝트로 점검
cc-safety-check --path /내/프로젝트/경로 # --project 경로 도 같음
cc-safety-check --json                   # 결과를 JSON으로(경로 축약 없음)
cc-safety-check --version                # 판 번호 확인 (-V 도 같음)
```
설치 없이 파일 하나만 받아 써도 됩니다: `python3 cc_safety_check.py --path /내/프로젝트/경로`

## 무엇을 보나 (8문항)
| 문항 | 배점 | 점검 | 보는 곳 |
|:-|:-|:-|:-|
| A5 | 3 | 「확인 없이 전부 실행」 모드를 잠갔다 | `permissions.disableBypassPermissionsMode`가 `"disable"`이면 조직 관리 설정은 「예」, 개인·프로젝트 설정만 있으면 「부분」, 없으면 「아니오」(`permissions.disableAutoMode` 설정 여부도 근거에 함께 표시) |
| B1 | 3 | 기본 권한 모드가 자동 승인이 아니다 | `permissions.defaultMode`와 `permissions.allow`. 전체 도구 허용(`"*"`)이나 잠기지 않은 `bypassPermissions`·`auto`면 「아니오」, `acceptEdits`이거나 전체 편집(`Edit`·`Write`·`MultiEdit` 와일드카드) 자동 허용이 있으면 「부분」, 미설정·`default`·`plan`·`dontAsk`(잠금으로 기본 모드가 된 경우 포함)면 「예」(알 수 없는 모드 이름은 「부분」) |
| A3 | 3 | 비밀 파일(.env · 키 파일) 읽기를 막았다 | `permissions.deny`의 `Read(...)` 비밀 경로 규칙과 `sandbox.filesystem.denyRead`(샌드박스가 켜져 있을 때만 인정). 둘 다 있으면 「예」, 하나만 있으면 「부분」, 둘 다 없으면 「아니오」. `Read(...)` 규칙은 읽기 도구에만 걸려 셸 명령(`cat` · 파이썬 한 줄)으로 읽는 길이 남고, 샌드박스 `denyRead`가 그 길을 운영체제 수준에서 막습니다 |
| A4 | 3 | 위험 명령을 실행 전에 막는다 | `permissions.allow`에 모든 셸 명령 허용(`*`, `Bash`, `Bash(*)`, `Bash(**)`, `Bash(:*)`, 그리고 `/bin/`·`/usr/bin/` 같은 경로 접두를 포함해 `sh`·`bash`·`zsh`·`dash`·`ksh`·`fish`·`pwsh`·`powershell`·`cmd` 셸 이름 기준 `Bash(셸)`·`Bash(셸 *)`·`Bash(셸:*)`·`Bash(셸 -c *)`)이 있으면 「아니오」. 없으면 `Bash`에 걸리는 활성 실행 전 훅(`PreToolUse`)이 있을 때 「모름」, 훅 없이 위험 명령(`rm`, `git push`, `git reset`, `sudo`, `curl`, `wget`, `chmod`, `dd`) `Bash(...)` `deny` 규칙만 있을 때 「부분」(`deny`만으로는 `sh -c`·절대경로 우회를 막지 못함), 둘 다 없으면 「아니오」 |
| C1 | 3 | 샌드박스를 켰다 | `sandbox.enabled`가 꺼져 있으면 「아니오」, 켜져 있어도 `sandbox.excludedCommands`에 와일드카드(`*`)나 셸·실행기(`sh`, `bash`, `zsh`, `dash`, `ksh`, `fish`, `pwsh`, `powershell`, `cmd`, `python`, `python3`, `node`) 예외가 있으면 「부분」, 넓은 예외 없이 켜져 있으면 「예」(`allowUnsandboxedCommands` 설정 여부도 함께 표시) |
| D1 | 2 | 「끝났습니다」 전에 기계 확인을 거친다 | 활성 마감 훅(`Stop`)이 있으면 「모름」, 없거나 `disableAllHooks`로 꺼졌으면 「아니오」 |
| E2 | 2 | 같은 오류가 이어지면 자동으로 멈춘다 | `Bash`에 걸리는 활성 실행 뒤 훅(`PostToolUse` · `PostToolUseFailure`)이 있으면 「모름」, 없거나 다른 도구 전용이거나 `disableAllHooks`로 꺼졌으면 「아니오」 |
| A9 | 2 | 연결 도구(MCP 서버)마다 만든 곳을 확인했다 | `~/.claude.json` · `.mcp.json`의 `mcpServers`. 서버가 1개 이상 있으면 「모름」(`enableAllProjectMcpServers: true`면 근거에 자동 승인 주의 표시), 0개면 「해당 없음」 |

읽는 설정 파일: 사용자 `~/.claude/settings.json`(`CLAUDE_CONFIG_DIR` 환경변수가 있으면 그 폴더 기준) · 프로젝트 공유 `.claude/settings.json` · 프로젝트 개인 `.claude/settings.local.json` · 조직 관리 설정(`/Library/Application Support/ClaudeCode/`, `/etc/claude-code/`, 윈도우 `C:\Program Files\ClaudeCode\` 아래 `managed-settings.json`과 `managed-settings.d/*.json` 이름순 병합). 추가 훅 파일(`~/.claude/hooks/**/hooks.json`, `~/.claude/plugins/**/hooks.json` — `.trash`·`marketplaces` 제외), MCP 설정(`~/.claude.json`, `.mcp.json`), 참고용 `CLAUDE.md` 글자 수(`~/.claude/CLAUDE.md`, `CLAUDE.md`, `.claude/CLAUDE.md`)도 함께 읽습니다. 단일 값 설정(`defaultMode`, `sandbox.enabled`, `disableAllHooks` 같은 것)은 파일 기준 우선순위(사용자 < 프로젝트 공유 < 프로젝트 개인 < 조직 관리)대로 뒤 설정이 앞 설정을 덮어쓰고, 권한 목록(`allow` · `deny` · `ask`)은 합쳐집니다. 실행할 때 명령줄 옵션으로 바꾼 값은 파일에 없어서 보지 못합니다. 사람용 화면 출력에서는 집 폴더 아래 경로를 `~/...`로 줄여 보여 주고, `--json`에서는 원래 경로를 그대로 내보냅니다.

근거: 클로드 코드 공식 문서 [권한](https://code.claude.com/docs/en/permissions) · [권한 모드](https://code.claude.com/docs/en/permission-modes) · [설정](https://code.claude.com/docs/en/settings) · [샌드박스](https://code.claude.com/docs/en/sandboxing) · [훅](https://code.claude.com/docs/en/hooks) · [조직 관리 설정](https://code.claude.com/docs/en/managed-settings), OWASP 에이전트 응용 상위 10(2026판) ASI02 · ASI05.

### 점수 셈법 (0.3.0)
- 답은 **예 · 부분 · 아니오 · 모름 · 해당 없음** 다섯 가지입니다.
- **분모(해당 문항 배점 합):** 답이 `예 · 부분 · 아니오`인 문항만 넣습니다. `모름`과 `해당 없음`은 분자·분모에서 모두 빼고, `모름`은 `직접 확인 N개`로 따로 보여 줍니다(`A9`는 `모름`이나 `해당 없음`만 나와 위험 비율에는 들어가지 않습니다).
- **분자(위험 점수):** `예` = `0점`, **`부분` = `배점 × 0.5`**(3점 문항은 `1.5점`, 2점 문항은 `1.0점`), `아니오` = `배점 × 1.0`(3점 문항은 `3.0점`, 2점 문항은 `2.0점`)을 더합니다. **`위험 비율(%)` = `위험 점수 ÷ 배점 합 × 100`**(소수 첫째 자리 반올림)입니다.
- **배점 뜻:** 3점(A5 · B1 · A3 · A4 · C1) = 되돌릴 수 없는 손실로 이어지기 쉬운 핵심 설정 · 2점(D1 · E2 · A9) = 복구는 되지만 비용이 크게 드는 설정.
- **구간(높음 · 보통 · 낮음):** 3점 핵심 문항 가운데 `아니오` 개수를 `no3`, `부분` 개수를 `part3`이라 할 때
  - **높음:** 위험 비율이 `50.0%` 이상이거나, `no3 + 0.5 × part3`이 `2.5` 이상일 때
  - **보통:** 「높음」이 아니면서, 위험 비율이 `20.0%` 이상이거나 `no3`이 `1개` 이상이거나 `part3`이 `2개` 이상일 때
  - **낮음:** 위험 비율이 `20.0%` 미만이고 `no3`이 `0개`이며 `part3`이 `1개` 이하일 때
- **먼저 고칠 3개:** 빈칸(`아니오` · `부분`) 가운데 배점이 큰 문항부터, 같은 배점이면 미설정(`아니오`)을 `부분`보다 먼저 보여 줍니다.

## 예시 — 만든 사람의 맥에서 돌린 결과
2026-12-03 · macOS 27.2.1 · Python 3.13.7 · 0.3.0 · 만든 사람 자기 맥 1대 결과입니다. 다른 컴퓨터 결과를 대표하지 않습니다.
```text
한눈에 보기: 위험 비율 75.0% (9.0/12점) · 구간 「높음」 · 점검 4문항(예 1 · 부분 0 · 아니오 3) · 직접 확인 3개(A4, D1, E2)
             3점 핵심 5문항: 통과 1 · 부분 0 · 미설정 3 (A5 우회잠금, A3 비밀파일, C1 샌드박스) · 직접 확인 1 (A4 위험명령)
  (A4, D1, E2: 훅은 켜져 있지만 무엇을 확인하는지 점검기가 읽지 못한 문항. 위험 비율에는 넣지 않았습니다. 클로드 코드 /hooks 화면에서 직접 확인하세요)

먼저 고칠 3개
  · A3 비밀 파일(.env · 키 파일) 읽기를 막았다 [아니오] → "permissions": {"deny": ["Read(./.env)", "Read(./.env.*)", "Read(~/.ssh/**)"]} · 셸 명령 읽기까지 막으려면 "sandbox": {"enabled": true, "filesystem": {"denyRead": [".env", "**/.env", "~/.ssh"]}}
  · A5 「확인 없이 전부 실행」 모드를 잠갔다 [아니오] → 조직 관리 설정(managed-settings.json)의 "permissions" 안에 "disableBypassPermissionsMode": "disable" · 자동 모드까지 막으려면 "disableAutoMode": "disable"도 추가
  · C1 샌드박스를 켰다 [아니오] → "sandbox": {"enabled": true, "allowUnsandboxedCommands": false} · excludedCommands 에 와일드카드(*)·셸 실행기 예외 두지 않기 · 세션에서는 /sandbox
```
같은 맥의 숫자가 판마다 달라진 것은 셈법을 고쳤기 때문입니다(설정은 그대로).
- 0.1.0(2026-11-10): 68.4%. 실행 전 훅만 있고 위험 명령 `deny` 규칙이 없는 A4를 「예」로 잘못 셌습니다.
- 0.2.0(2026-11-17): 84.2%. A4를 「모름」으로 고치고 「모름」도 위험 점수에 넣었습니다.
- 0.2.1(2026-11-23): 75.0% + 확인 못 함 3개. 훅 내용을 못 읽어 「모름」인 문항(A4 · D1 · E2)은 위험 비율에서 빼고 따로 보여 줍니다. 「모름」을 위험에 넣으면 훅을 잘 짜 둔 설정도 늘 「높음」으로 나왔기 때문입니다.
- 0.3.0(2026-12-03): 75.0%(9.0/12점) + 직접 확인 3개. 「부분」 문항을 배점의 절반(0.5배)으로 세고 위·아래 요약 두 줄을 새로 넣었으며, 만든 사람 맥은 「부분」인 문항이 없어 75.0%가 그대로 유지됩니다(예: 빈 설정에서는 84.2%(16.0/19점)이지만, 프로젝트 설정에 `acceptEdits`와 `Read(./.env)` · 위험 명령 `Bash(...)` `deny` 규칙을 넣으면 세 문항이 「부분」으로 잡혀 76.3%(14.5/19점)로 내려갑니다).

## 한계 (숨기지 않습니다)
- 훅이 **켜져 있는지와 대상 도구(`matcher`)에 걸리는지**만 봅니다. 훅 스크립트가 실제로 무엇을 검사하는지는 읽지 못해, 훅으로 판정하는 A4 · D1 · E2는 활성 훅이 있으면 「모름」으로 표시하고 위험 비율에서 뺍니다. 위험 비율이 낮게 나와도 `직접 확인`에 뜬 훅 문항은 클로드 코드 `/hooks` 화면에서, 연결 도구 문항(A9)은 `/mcp` 화면과 설정 파일(`.mcp.json` · `.claude.json`)에서 직접 확인해야 합니다.
- `Bash(...)` `deny` 규칙의 인자 넓이까지는 해석하지 않습니다. 공식 문서 안내대로 `deny` 규칙만으로는 `sh -c`나 인자 변형 우회를 다 막지 못하므로, 실행 전 훅 없이 위험 명령 `deny` 규칙만 있으면 A4는 최대 「부분」까지만 나옵니다.
- 사람이 확인해야 하는 항목(깃 브랜치 보호 · 배포 승인 · 백업 복구 · 자료 기준)은 설정 파일 점검 범위 밖입니다.
- 설정 파일로 알 수 없는 것(실행할 때 명령줄 옵션으로 바꾼 권한 모드 · 데스크톱 앱에서 폴더마다 기억한 모드 · 설치된 플러그인이 지금 켜져 있는지)은 클로드 코드의 `/status` · `/hooks` 화면으로 확인하세요.

## 자가 시험
```bash
python3 test_checker.py
```
임시 폴더에 격리된 시험용 설정을 만들어 확인 65개를 자동으로 검증합니다(빈 설정 F1→외부 설정 F2 연속 개선 · 먼저 고칠 3개 정렬 · 부분 0.5배 산식 · 1인 설정 최선 · 개인/조직 완비 · 자가 치유 단계 감소 · 조직 관리 우선순위 · `B1` 권한 모드/전체 편집 · `A3` 읽기 규칙과 샌드박스 조합 · `C1` 스칼라 덮어쓰기와 예외 명령 · `A4` 광범위 허용/위험 명령 `deny` · 빈 훅 무시 · `matcher` 정규식 · `disableAllHooks`와 조직 관리 훅 예외 · 휴지통/마켓플레이스 플러그인 제외 · `A9` 다중 경로 · 깨진/비객체/UTF-8 BOM JSON · `managed-settings.d/*.json` 이름순 병합 · `~/` 경로 축약 · 안내문 분리 · `CLAUDE_CONFIG_DIR` 격리 · `--path`/`--version`/`cp949` · 네트워크 모듈 0건 정적 검사). 내 컴퓨터의 실제 설정은 건드리지 않습니다. 결과 `자가 시험 65/65 통과` (2026-12-03, 0.3.0).

## 0.3.0에서 고친 곳 (2026-12-03)
- 점수 셈법·구간·정렬: 「부분」 문항을 배점 전부가 아닌 절반(0.5배)으로 계산. 구간 기준을 다듬어 개인 설정 잠금(「부분」 1개)만 남은 개인 컴퓨터에서도 나머지를 갖추면 「낮음」이 나오게 조정. 화면 위·아래에 `한눈에 보기` 요약 두 줄(점수·진척·3점 핵심 5문항 짧은 이름)을 넣고, `먼저 고칠 3개`에서 같은 배점이면 미설정(「아니오」)을 「부분」보다 먼저 표시.
- A4: 실행 전 훅 없이 위험 명령 `Bash(...)` `deny` 규칙만 있으면 「예」 → 「부분」(`deny`만으로는 `sh -c`·절대경로 우회를 막지 못함). `Bash(**)`·`Bash(:*)`·`Bash(sh -c *)` 같은 넓은 허용과 `git reset`·`wget`·`chmod`·`dd` 위험 명령 판별 추가.
- B1 · C1: `B1`에서 `acceptEdits`와 전체 편집(`Edit`·`Write`·`MultiEdit` 와일드카드) 자동 허용을 「부분」으로 나누고, 전체 도구 허용(`"*"`)과 `disableAutoMode` 잠금을 반영. `C1`에서 뒤 설정 파일의 `sandbox.enabled: false` 덮어쓰기를 반영하고, `excludedCommands`에 와일드카드(`*`)나 셸·실행기 예외(윈도우 공백·따옴표 경로 포함)가 있으면 「예」 → 「부분」.
- 훅 판정(`disableAllHooks` · `matcher`): 빈 훅 배열(`[]`)과 빈 명령을 건너뛰고, 마켓플레이스(`marketplaces`) 폴더를 제외. `disableAllHooks: true`면 비관리 훅을 꺼진 것으로 보되 조직 관리 훅은 조직 관리 설정에서 끈 경우에만 비활성 처리. `PreToolUse`·`PostToolUse`·`PostToolUseFailure`의 `matcher` 정규식이 `Bash`에 걸릴 때만 셸 점검 훅으로 인정.
- 설정 경로·깨진 파일·안내 분리: `managed-settings.d/*.json` 조각 설정 이름순 병합, 윈도우 조직 관리 경로(`C:\Program Files\ClaudeCode`), `CLAUDE_CONFIG_DIR` 환경변수 지원. UTF-8 BOM 파일을 읽고, 구문 오류나 최상위가 객체가 아닌 JSON(`[]`·`null`)을 `깨진 설정 파일`로 표시. `A9` 안내문을 `/hooks`와 분리해 `/mcp` 화면·설정 파일(`.mcp.json` · `.claude.json`) 확인으로 바로잡음.
- 명령줄·출력 안전성: `--path` 별칭과 `--version`(`-V`) 옵션 추가, 사람용 화면 출력에서 집 폴더 경로 `~/` 축약, `cp949` 같은 좁은 인코딩 환경 출력 오류 방지.
- 자가 시험 확인 37개 → 65개.

## 0.2.1에서 고친 곳 (2026-11-23)
- 위험 비율: 「모름」을 분자·분모에서 빼고 「확인 못 함 N개」로 따로 표시. 3점 빈칸·구간·먼저 고칠 3개는 「아니오·부분」만으로 셈.
- A3: `Read(` 거부 규칙만 있으면 「예」 → 「부분」. 샌드박스를 켜고 `sandbox.filesystem.denyRead` 에도 비밀 경로가 있어야 「예」(Read 규칙은 셸 명령으로 읽는 길을 막지 못함). 고치는 법에 샌드박스 denyRead 예시 추가.
- E2: 실행 뒤 훅(PostToolUse)만 셌음 → 실패 기록 훅(PostToolUseFailure)도 셈. 고치는 법을 「실패 기록 훅으로 세고 실행 전 훅이 막게 묶기」로.
- 패키지 정보: 라이선스 표기를 SPDX 문자열("MIT")로 바꿈.
- 자가 시험 확인 28개 → 37개.

## 0.2.0에서 고친 곳 (2026-11-17)
- A4: 실행 전 훅만 있고 위험 명령 deny 규칙이 없으면 「예」 → 「모름」.
- A5: 조직 관리 설정에 있으면 「예」, 개인·프로젝트 설정에만 있으면 「부분」(점수에는 빈칸으로 셈). 고치는 법에 `disableAutoMode` 추가.
- 기본 권한 모드: 처음 찾은 값 대신 공식 우선순위대로 뒤 설정이 이김.
- A3: `Read(` 로 시작하는 deny 규칙만 셈(쓰기만 막으면 「아니오」).
- 휴지통(`.trash`)에 든 플러그인 훅은 세지 않음.

## 만든 사람 · 연락처
AI가드레일 · 오류 제보와 개선 의견은 이 저장소의 Issues(https://github.com/thsdbtkd/cc-safety-check/issues)로 남겨 주세요.

라이선스: MIT (LICENSE). 그대로 제공됩니다. 이 점검기 결과만으로 안전하다고 할 수 없습니다.
