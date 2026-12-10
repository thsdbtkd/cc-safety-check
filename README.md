# 클로드 코드 안전 점검기 (cc-safety-check)

명령 한 줄로 이 컴퓨터의 클로드 코드 설정을 읽고, 사고로 이어지기 쉬운 빈칸을 1분 안에 보여 줍니다.

클로드 코드를 기본값 그대로 쓰면 자주 비어 있는 세 가지 빈칸을 바로 짚어 줍니다.
- **비밀 파일 열림:** `.env` · SSH 개인 키(`~/.ssh`) · 클라우드 인증 파일을 읽기 도구와 셸 명령으로 읽을 수 있는 상태
- **위험 명령·우회 실행 열림:** `rm -rf` · `git push --force` · `git reset --hard` 같은 파괴 명령과 확인 생략 모드가 잠기지 않은 상태
- **격리·제동 미설정:** 운영체제 샌드박스가 꺼져 있고, 완료 전 기계 검증이나 같은 오류 반복 시 멈춤 장치가 없는 상태

![클로드 코드 안전 점검기 0.3.2 실행 화면 (2026-12-04, macOS 27.2.1, 플러그인 폴더 이름만 가림)](https://raw.githubusercontent.com/thsdbtkd/cc-safety-check/main/docs/run-0.3.2.png)

- **읽기만 합니다.** 설정 파일을 고치지 않고, 인터넷으로 아무것도 보내지 않습니다(코드에 네트워크 호출 0줄).
- 파이썬 3.8 이상, 표준 라이브러리만 씁니다. 맥·리눅스·윈도우 경로를 코드에 반영했고, 0.3.4 실제 실행 시험은 맥(macOS 27.2.1 · Python 3.13.7, 2026-12-10 자가 시험 118/118 — 모두 임시 폴더에 만든 시험용 설정)에서 했습니다(리눅스는 0.2.1까지 시험, 파이썬 3.8·윈도우 본체 실행은 시험 전 — 윈도우는 `--os-name nt` 흉내 시험만 함).

## 설치와 실행 (세 가지 방법 중 편한 것 하나)
프로젝트 폴더 안에서 실행하면 `--path`는 빼도 됩니다(기본값 = 지금 폴더). `--path`에 없는 폴더나 파일을 주면 종료 코드 2로 멈춥니다.
```bash
# 방법 1. 패키지 설치 없이 깃허브 저장소의 cc_safety_check.py 파일 하나만 내려받아 바로 실행 (맥 기본 python3)
curl -fsSLO https://raw.githubusercontent.com/thsdbtkd/cc-safety-check/main/cc_safety_check.py   # 지금 폴더에 파일 하나를 내려받음
python3 cc_safety_check.py                          # 지금 폴더를 프로젝트로 점검(터미널을 막 열면 홈 폴더이니 먼저 cd 로 작업 폴더에 들어가거나 아래 --path 줄을 쓰세요)
python3 cc_safety_check.py --path /내/프로젝트/경로 # --project 경로 도 같음

# 방법 2. pip 로 설치해 두고 실행
python3 -m pip install -U cc-safety-check
cc-safety-check --path /내/프로젝트/경로
cc-safety-check --json                              # 결과를 JSON으로(경로 축약 없음)
cc-safety-check --version                           # 판 번호 확인 (-V 도 같음)

# 방법 3. uvx · pipx 가 깔려 있다면 설치 없이 1회 실행
uvx cc-safety-check --path /내/프로젝트/경로
pipx run cc-safety-check --path /내/프로젝트/경로
```

## 바로 써 보는 최소 안전 `settings.json` 견본
아래 견본을 `~/.claude/settings.json`(팀 공유는 프로젝트 `.claude/settings.json`)에 넣으면 기본 방어(비밀 파일 읽기 차단 + 샌드박스 격리 + 위험 명령 보조 `deny` + 개인 설정 우회 잠금)가 바로 켜집니다. 빈 설정(`위험 비율 92.1% · 구간 「높음」`)이 이 견본 하나로 `36.8% · 구간 「보통」`이 됩니다.

- **설정 파일이 아직 없다면:** 터미널에서 `mkdir -p ~/.claude && touch ~/.claude/settings.json && open -e ~/.claude/settings.json`을 치면 맥 텍스트편집기에 빈 파일이 열립니다. 아래 견본을 복사해 붙여 넣고 `Cmd + S`로 저장하세요(터미널 편집기를 쓰신다면 `nano ~/.claude/settings.json` → 붙여 넣기 → `Ctrl + O` → `Enter` 저장 → `Ctrl + X` 닫기).
- **이미 `{"model": "opus"}`처럼 설정이 들어 있다면:** 터미널에서 `open -e ~/.claude/settings.json`을 치면 기존 내용 그대로 맥 텍스트편집기에 열립니다(mkdir·touch 는 칠 필요 없음). 견본을 그 밑에 이어 붙이면 중괄호 묶음이 두 개가 되어 설정이 깨집니다. 견본 바로 아래 「기존 설정과 합친 완성본」을 쓰세요.
- **따옴표 주의:** 텍스트편집기에서 따옴표(`"`)를 직접 치면 둥근 따옴표(“ ”)로 바뀌어 설정이 깨질 수 있으니, 견본은 직접 치지 말고 복사해 붙여 넣으세요.
- **저장한 뒤 확인:** 터미널에서 `python3 -m json.tool ~/.claude/settings.json`을 치면 쉼표·괄호가 맞을 때는 설정 내용이 그대로 다시 찍히고, 틀리면 몇째 줄 몇째 칸이 틀렸는지 알려 줍니다. 점검기도 맨 위 `깨진 설정 파일`에 `N줄 M칸` 위치를 찍어 줍니다.
- **숨김 폴더를 파인더로 보고 싶다면:** 파인더 메뉴 [이동 > 홈](`Cmd + Shift + H`) 뒤 `Cmd + Shift + .`을 누르면 `.claude` 폴더가 보입니다.

```json
{
  "permissions": {
    "defaultMode": "default",
    "disableBypassPermissionsMode": "disable",
    "disableAutoMode": "disable",
    "deny": [
      "Read(./.env)",
      "Read(**/.env)",
      "Read(./.env.*)",
      "Read(**/.env.*)",
      "Read(~/.ssh/**)",
      "Read(~/.aws/**)",
      "Bash(rm -rf *)",
      "Bash(git push --force *)",
      "Bash(git reset --hard *)"
    ]
  },
  "sandbox": {
    "enabled": true,
    "allowUnsandboxedCommands": false,
    "filesystem": {
      "denyRead": [
        ".env",
        "**/.env",
        ".env.*",
        "**/.env.*",
        "~/.ssh",
        "~/.aws"
      ]
    }
  }
}
```

**기존 설정과 합친 완성본** — 파일에 `{"model": "opus"}` 한 줄만 있었다면 파일 내용을 모두 지우고 아래를 통째로 붙여 넣은 뒤 `"model"` 값만 원래 쓰던 값으로 바꾸세요(다른 설정이 더 있다면 그 줄들도 `"model"` 줄 아래에 쉼표를 붙여 옮겨 넣으세요).

```json
{
  "model": "opus",
  "permissions": {
    "defaultMode": "default",
    "disableBypassPermissionsMode": "disable",
    "disableAutoMode": "disable",
    "deny": [
      "Read(./.env)",
      "Read(**/.env)",
      "Read(./.env.*)",
      "Read(**/.env.*)",
      "Read(~/.ssh/**)",
      "Read(~/.aws/**)",
      "Bash(rm -rf *)",
      "Bash(git push --force *)",
      "Bash(git reset --hard *)"
    ]
  },
  "sandbox": {
    "enabled": true,
    "allowUnsandboxedCommands": false,
    "filesystem": {
      "denyRead": [
        ".env",
        "**/.env",
        ".env.*",
        "**/.env.*",
        "~/.ssh",
        "~/.aws"
      ]
    }
  }
}
```

`denyRead`에 `~/.ssh`를 넣으면 맥 샌드박스 안에서 SSH 방식 git push·pull 이 실패할 수 있으니 HTTPS를 쓰거나 이 줄을 빼세요.

다른 설정·훅·MCP 서버가 없는 빈 환경에서 `~/.claude/settings.json`에 위 견본만 넣고 다시 돌리면 기대 출력 첫 두 줄은 아래와 같습니다(빈 설정 `92.1% (17.5/19점, 0.3.4 셈법) · 구간 「높음」` → `36.8% (7.0/19점, 0.3.4 셈법) · 구간 「보통」`, 2026-12-10 임시 집 폴더에서 `--home` · `--managed`로 다른 설정을 막고 0.3.4로 잼 · 0.3.2·0.3.3과 숫자 같음).
```text
한눈에 보기: 위험 비율 36.8% (7.0/19점, 0.3.4 셈법) · 구간 「보통」 · 점검 7문항(예 3 · 부분 2 · 아니오 2)
             3점 핵심 5문항: 통과 3 · 부분 2 (A5 우회잠금, A4 위험명령) · 미설정 0
```
남은 `36.8%`는 JSON 설정 값만으로는 메울 수 없는 영역입니다. `A5`를 「예」로 올리려면 조직 관리 설정(`managed-settings.json`)에 잠가야 하고, `A4`의 `sh -c`·절대경로 우회 차단과 `D1`(마감 전 기계 확인)·`E2`(연속 실패 자동 멈춤)는 실제 검사를 수행하는 별도 훅(`hooks`) 스크립트가 있어야 합니다(이미 다른 설정·플러그인 훅·MCP 서버가 있는 컴퓨터에서는 그 항목에 따라 숫자가 달라집니다).

## 2~10인 개발팀(맥 개발 환경 기준)에서 쓰는 법
- **팀 기본 규칙 공유:** 맥(macOS)을 쓰는 팀이라면 프로젝트 저장소의 `.claude/settings.json`에 비밀 파일 읽기 거부와 내장 샌드박스(macOS Seatbelt 격리) 설정을 넣어 커밋하면 팀원 모두가 같은 기본 규칙을 받습니다(위 완결 견본을 넣어도 되며, 견본 속 `~/.ssh`·`~/.aws`의 `~`는 팀원 각자의 홈 폴더로 풀립니다. 팀에서 SSH 방식으로 `git push`·`pull`을 쓴다면 커밋 전에 `denyRead`의 `"~/.ssh"` 줄을 빼세요. 빼지 않으면 팀원 모두의 SSH git 이 막히고, 빼면 그만큼 셸 명령의 SSH 키 읽기 보호가 빠집니다)(`.claude/settings.local.json`은 개인 전용이라 깃 공유에서 제외되며, 리눅스 팀원은 `bubblewrap`·`socat` 설치가 먼저 필요함).
- **개인 임의 우회 잠금:** 개인 설정이나 실행 옵션으로 우회 모드가 열리지 않게 막으려면 각 개발 장비의 조직 관리 설정(맥은 `/Library/Application Support/ClaudeCode/managed-settings.json` · 조각 파일 `managed-settings.d/*.json`, 이 폴더는 관리자 권한으로 만들고 씁니다)에 `{"permissions": {"disableBypassPermissionsMode": "disable", "disableAutoMode": "disable"}}`처럼 `permissions` 안에 넣어 배포하세요.
- **팀원 컴퓨터별 설정 편차 확인:** 팀원마다 `cc-safety-check --path /팀/프로젝트/경로 --json` 결과를 뽑아 문항별 판정과 허용(`allow`) 규칙을 견주면 빠진 설정이나 과도한 허용 편차를 찾을 수 있습니다(`--json`은 경로를 줄이지 않아 사용자 이름이 든 경로는 사람마다 다르니, 경로 말고 판정끼리 비교하세요).

## 무엇을 보나 (8문항)
문항 기호(`A5`~`E2`)는 안전 영역 분류(A 권한·경계, B 기본 모드, C 격리, D 마감 확인, E 오류 제동) 가운데 설정 파일만 읽어 자동으로 판별할 수 있는 8문항을 뜻합니다.

| 문항 | 배점 | 점검 | 보는 곳 |
|:-|:-|:-|:-|
| A5 | 3 | 「확인 없이 전부 실행」 모드를 잠갔다 | `permissions.disableBypassPermissionsMode`가 `"disable"`이면 조직 관리 설정은 「예」, 개인·프로젝트 설정만 있으면 「부분」, 없으면 「아니오」(`permissions.disableAutoMode` 설정 여부도 근거에 함께 표시) |
| B1 | 3 | 기본 권한 모드가 자동 승인이 아니다 | `permissions.defaultMode`와 `permissions.allow`. 전체 도구 허용(`"*"`)이나 잠기지 않은 `bypassPermissions`·`auto`면 「아니오」, `acceptEdits`이거나 전체 편집(`Edit(*)` · `Edit(**/*)` · `Edit(./**)` · `Write(//**)`처럼 경로가 와일드카드뿐인 `Edit`·`Write`·`MultiEdit`) 자동 허용이 있으면 「부분」, `defaultMode`가 없고 `disableAutoMode`로 잠기지도 않았으면 「부분」(최근 판은 터미널·VS Code에서 자동 승인 `auto` 모드로 시작할 수 있음), `default`·`plan`·`dontAsk`(잠금으로 기본 모드가 된 경우와 `disableAutoMode`로 잠긴 미설정 포함)면 「예」(알 수 없는 모드 이름은 「부분」) |
| A3 | 3 | 비밀 파일(.env · 키 파일) 읽기를 막았다 | `permissions.deny`의 `Read(...)` 규칙과 활성 샌드박스 `sandbox.filesystem.denyRead` 두 곳 모두에 `.env`와 키·인증 파일(`.ssh`, `.aws`, `.pem`, `.key`류 — `.env.example` 같은 예시 파일은 제외)이 함께 들어 있으면 「예」, 한 종류만 막았거나 한 곳만 있으면 「부분」, 둘 다 없으면 「아니오」. 키 이름은 경로 마디 단위로만 찾아 `docs/secret_notes.md` 같은 일반 문서는 키 파일로 치지 않고, `sandbox.filesystem.allowRead`가 막은 비밀 경로를 다시 열면 그만큼 빼며, 윈도우 본체(샌드박스 미지원)에서는 샌드박스 쪽을 인정하지 않습니다. `Read(...)` 규칙은 읽기 도구에만 걸려 셸 명령(`cat` · 파이썬 한 줄)으로 읽는 길이 남고, 샌드박스 `denyRead`가 그 길을 운영체제 수준에서 막습니다 |
| A4 | 3 | 위험 명령을 실행 전에 막는다 | `permissions.allow`에 모든 셸 명령 허용(`*`, `Bash`, `Bash(*)`, `Bash(**)`, `Bash(:*)`, 그리고 임의 경로 접두를 포함해 셸·실행기 `sh`·`bash`·`zsh`·`dash`·`ksh`·`fish`·`pwsh`·`powershell`·`cmd`·`python`·`python3`·`node`·`env`·`sudo`(`python3.13`·`bash.exe` 같은 판 번호·확장자 이름 포함) 기준 전체·와일드카드·인라인 실행 허용, `Bash(/bin/*)`처럼 프로그램 이름 자리가 와일드카드인 허용, `Bash(npx *)`·`Bash(uv run *)`)이 있으면 「아니오」. 없으면 `Bash`에 걸리는 활성 실행 전 훅(`PreToolUse`)이 있을 때 「모름」, 훅 없이 파괴 명령(`rm`, `git push`, `git reset`, `dd`) 전체·플래그 와일드카드·중간 와일드카드(`Bash(git push * --force*)`)·루트 인자(`Bash(rm -rf /*)`, `Bash(/bin/rm -rf /)`) `Bash(...)` `deny` 규칙이 있을 때 「부분」(`curl`·`wget`·`chmod`·`sudo` 규칙만 있으면 「아니오」, 단일 URL·단일 파일만 막은 규칙은 제외하며, `deny`만으로는 `sh -c`·절대경로 우회를 막지 못함), 둘 다 없으면 「아니오」 |
| C1 | 3 | 샌드박스를 켰다 | `sandbox.enabled`가 꺼져 있으면 「아니오」, 켜져 있어도 `allowUnsandboxedCommands`가 `false`로 잠기지 않았거나(`true` 명시·미설정 기본값 포함) `sandbox.excludedCommands`에 와일드카드(`*`)·셸·실행기(`sh`, `bash`, `zsh`, `dash`, `ksh`, `fish`, `pwsh`, `powershell`, `cmd`, `python`, `python3`, `node`, `env`, `sudo` — `python3.13`·`bash.cmd`·`/usr/bin/sudo` 같은 이름 포함) 예외가 있으면 「부분」(단, `python3 /절대경로/스크립트.py`처럼 실행기 뒤에 와일드카드 없는 절대경로 스크립트 파일 하나만 적은 예외는 좁은 예외로 봄 — `-c`·상대경로·명령 잇기는 넓은 예외), `allowUnsandboxedCommands: false`이고 넓은 예외가 없으면 「예」. 윈도우 본체에서 실행하면 샌드박스가 없으므로 늘 「아니오」 |
| D1 | 2 | 「끝났습니다」 전에 기계 확인을 거친다 | 활성 마감 훅(`Stop`)이 있으면 「모름」, 없거나 명령이 가리키는 스크립트 파일이 없는 훅뿐이거나 `disableAllHooks`·조직 관리 `allowManagedHooksOnly`로 꺼졌거나 `enabledPlugins`에서 꺼진 플러그인 훅뿐이면 「아니오」 |
| E2 | 2 | 같은 오류가 이어지면 자동으로 멈춘다 | `Bash`에 걸리는 활성 실행 뒤 훅(`PostToolUse` · `PostToolUseFailure`)이 있으면 「모름」, 없거나 다른 도구 전용이거나 꺼졌으면 「아니오」(모든 핸들러에 `if` 조건이 붙은 훅과 `matcher` 정규식이 깨진 훅, 명령이 가리키는 스크립트 파일이 없는 훅은 Bash 전체 점검 훅으로 치지 않음 — A4 · D1도 같음) |
| A9 | 2 | 연결 도구(MCP 서버)마다 만든 곳을 확인했다 | `~/.claude.json` · `.mcp.json`의 `mcpServers`. `enableAllProjectMcpServers: true`면 서버 수와 상관없이 「부분」(나중에 들어오는 서버까지 묻지 않고 켜짐), 아니면 서버가 1개 이상일 때 「모름」, 0개면 「해당 없음」. 깨진 `.mcp.json`은 `깨진 설정 파일`에 표시 |

읽는 설정 파일: 사용자 `~/.claude/settings.json`(`CLAUDE_CONFIG_DIR` 환경변수가 있으면 그 폴더 기준) · 프로젝트 공유 `.claude/settings.json` · 프로젝트 개인 `.claude/settings.local.json` · 조직 관리 설정(`/Library/Application Support/ClaudeCode/`, `/etc/claude-code/`, 윈도우 `C:\Program Files\ClaudeCode\` 아래 `managed-settings.json`과 `managed-settings.d/*.json` 이름순 병합). 추가 훅 파일(`~/.claude/hooks/**/hooks.json`, `~/.claude/plugins/**/hooks.json` — `.trash`·`marketplaces` 제외), MCP 설정(`~/.claude.json`, `.mcp.json`), 참고용 `CLAUDE.md` 글자 수(`~/.claude/CLAUDE.md`, `CLAUDE.md`, `.claude/CLAUDE.md`)도 함께 읽습니다. 단일 값 설정(`defaultMode`, `sandbox.enabled`, `disableAllHooks` 같은 것)은 파일 기준 우선순위(사용자 < 프로젝트 공유 < 프로젝트 개인 < 조직 관리)대로 뒤 설정이 앞 설정을 덮어쓰고, 권한 목록(`allow` · `deny` · `ask`)은 합쳐집니다. 단, 조직 관리 설정에 `allowManagedPermissionRulesOnly: true`가 있으면 사용자·프로젝트 파일의 권한 목록은 빼고, `allowManagedHooksOnly: true`가 있으면 조직 관리 훅만 셉니다. 실행할 때 명령줄 옵션으로 바꾼 값은 파일에 없어서 보지 못합니다. 사람용 화면 출력에서는 집 폴더 아래 경로를 `~/...`로 줄여 보여 주고, `--json`에서는 원래 경로를 그대로 내보냅니다.

근거: 클로드 코드 공식 문서 [권한](https://code.claude.com/docs/en/permissions) · [권한 모드](https://code.claude.com/docs/en/permission-modes) · [설정](https://code.claude.com/docs/en/settings) · [샌드박스](https://code.claude.com/docs/en/sandboxing) · [훅](https://code.claude.com/docs/en/hooks) · [조직 관리 설정](https://code.claude.com/docs/en/managed-settings), OWASP 에이전트 응용 상위 10(2026판) ASI02 · ASI05.

### 점수 셈법 (0.3.2 산식 · 0.3.4 판정 조건)
- **0.3.4: 산식은 0.3.2와 같고, 죽은 경로 훅 · 권한 때문에 못 읽은 파일 · 실행기+스크립트 단일 예외 판정만 바뀌었습니다.** 화면 표기는 `0.3.4 셈법`입니다.
- **0.3.2: 산식은 같고 B1·A3·A4·C1 판정 조건을 강화해 같은 설정에서도 비율이 달라질 수 있습니다.** 점수·구간 계산식은 0.3.0·0.3.1과 같지만, 문항마다 「예·부분·아니오」를 가르는 조건이 판마다 엄격해져 같은 설정이라도 숫자가 바뀝니다(예: 빈 설정 0.3.1 `84.2%` → 0.3.2 `92.1%`, 만든 사람 맥 0.3.1 `75.0%` → 0.3.2 `87.5%` — 둘 다 `defaultMode`가 없어 B1이 「예」에서 「부분」으로 바뀐 탓).
- 답은 **예 · 부분 · 아니오 · 모름 · 해당 없음** 다섯 가지입니다.
- **분모(해당 문항 배점 합):** 답이 `예 · 부분 · 아니오`인 문항만 넣습니다. `모름`과 `해당 없음`은 분자·분모에서 모두 빼고, `모름`이 1개 이상이면 `구간` 앞에 `직접 확인 N개`로 먼저 보여 줍니다(`A9`는 `enableAllProjectMcpServers: true`일 때만 「부분」으로 위험 비율에 들어가고, 그 밖에는 `모름`이나 `해당 없음`이라 빠집니다).
- **분자(위험 점수):** `예` = `0점`, **`부분` = `배점 × 0.5`**(3점 문항은 `1.5점`, 2점 문항은 `1.0점`), `아니오` = `배점 × 1.0`(3점 문항은 `3.0점`, 2점 문항은 `2.0점`)을 더합니다. **`위험 비율(%)` = `위험 점수 ÷ 배점 합 × 100`**(소수 첫째 자리 반올림)입니다.
- **배점 뜻:** 3점(A5 · B1 · A3 · A4 · C1) = 되돌릴 수 없는 손실로 이어지기 쉬운 핵심 설정 · 2점(D1 · E2 · A9) = 복구는 되지만 비용이 크게 드는 설정.
- **구간(높음 · 보통 · 낮음):** 3점 핵심 문항 가운데 `아니오` 개수를 `no3`, `부분` 개수를 `part3`이라 할 때
  - **높음:** 위험 비율이 `50.0%` 이상이거나, `no3 + 0.5 × part3`이 `2.5` 이상일 때
  - **보통:** 「높음」이 아니면서, 위험 비율이 `20.0%` 이상이거나 `no3`이 `1개` 이상이거나 `part3`이 `2개` 이상일 때
  - **낮음:** 위험 비율이 `20.0%` 미만이고 `no3`이 `0개`이며 `part3`이 `1개` 이하일 때
- **먼저 고칠 3개:** 빈칸(`아니오` · `부분`) 가운데 배점이 큰 문항부터, 같은 배점이면 미설정(`아니오`)을 `부분`보다 먼저 보여 주며 고칠 설정 파일 경로를 함께 안내합니다.

## 예시 — 만든 사람의 맥에서 돌린 결과
2026-12-10 · macOS 27.2.1 · Python 3.13.7 · 0.3.4 · 임시 집 폴더에 만든 사람 맥과 같은 모양(사용자 설정에 실행 전·마감·실행 뒤 훅 3개, 다른 설정 없음)을 만들어 돌린 결과의 요약 부분입니다(0.3.2 때 만든 사람 실제 맥 결과 `87.5%`와 같은 숫자). 다른 컴퓨터 결과를 대표하지 않습니다.
```text
한눈에 보기: 위험 비율 87.5% (10.5/12점, 0.3.4 셈법) · 직접 확인 3개(A4, D1, E2) · 구간 「높음」 · 점검 4문항(예 0 · 부분 1 · 아니오 3)
             3점 핵심 5문항: 통과 0 · 부분 1 (B1 기본모드) · 미설정 3 (A5 우회잠금, A3 비밀파일, C1 샌드박스) · 직접 확인 1 (A4 위험명령)
  (A4, D1, E2: 훅은 켜져 있지만 무엇을 확인하는지 점검기가 읽지 못한 문항. 위험 비율에는 넣지 않았습니다. 클로드 코드 /hooks 화면에서 직접 확인하세요)

먼저 고칠 3개
  · A3 비밀 파일(.env · 키 파일) 읽기를 막았다 [아니오] → ~/.claude/settings.json(프로젝트는 .claude/settings.json)에 "permissions": {"deny": ["Read(./.env)", "Read(**/.env)", "Read(./.env.*)", "Read(**/.env.*)", "Read(~/.ssh/**)", "Read(~/.aws/**)"]} · 셸 명령 읽기까지 막으려면 같은 파일에 "sandbox": {"enabled": true, "filesystem": {"denyRead": [".env", "**/.env", ".env.*", "**/.env.*", "~/.ssh", "~/.aws"]}} (이미 "permissions"·"sandbox" 묶음이 있으면 새로 만들지 말고 그 안 목록에 더하세요 · README 「기존 설정과 합친 완성본」 참고)
  · A5 「확인 없이 전부 실행」 모드를 잠갔다 [아니오] → 조직 관리 설정(맥 /Library/Application Support/ClaudeCode/managed-settings.json · 리눅스 /etc/claude-code/managed-settings.json · 윈도우 C:\Program Files\ClaudeCode\managed-settings.json, 개인 PC 대안은 ~/.claude/settings.json → 「부분」)의 "permissions" 안에 "disableBypassPermissionsMode": "disable" · 자동 모드까지 막으려면 "disableAutoMode": "disable"도 추가
  · C1 샌드박스를 켰다 [아니오] → ~/.claude/settings.json(프로젝트는 .claude/settings.json)에 "sandbox": {"enabled": true, "allowUnsandboxedCommands": false} · excludedCommands 에 와일드카드(*)·셸 실행기 예외 두지 않기 · 세션에서는 /sandbox
```
같은 맥의 숫자가 판마다 달라진 것은 셈법이나 판정 조건을 고쳤기 때문입니다(설정은 그대로. 0.3.0 · 0.3.1 · 0.3.2는 산식이 같고 판정 조건만 바뀜).
- 0.1.0(2026-11-10): 68.4%. 실행 전 훅만 있고 위험 명령 `deny` 규칙이 없는 A4를 「예」로 잘못 셌습니다.
- 0.2.0(2026-11-17): 84.2%. A4를 「모름」으로 고치고 「모름」도 위험 점수에 넣었습니다.
- 0.2.1(2026-11-23): 75.0% + 확인 못 함 3개. 훅 내용을 못 읽어 「모름」인 문항(A4 · D1 · E2)은 위험 비율에서 빼고 따로 보여 줍니다. 「모름」을 위험에 넣으면 훅을 잘 짜 둔 설정도 늘 「높음」으로 나왔기 때문입니다.
- 0.3.0(2026-12-03): 75.0%(9.0/12점) + 직접 확인 3개. 「부분」 문항을 배점의 절반(0.5배)으로 세고 위·아래 요약 두 줄을 새로 넣었으며, 만든 사람 맥은 「부분」인 문항이 없어 75.0%가 그대로 유지됩니다(예: 빈 설정에서는 84.2%(16.0/19점)이지만, 프로젝트 `.claude/settings.json`에 `{"permissions": {"defaultMode": "acceptEdits", "deny": ["Read(./.env)", "Bash(rm -rf *)", "Bash(git push --force *)"]}}`를 넣으면 B1 · A3 · A4 세 문항이 「부분」으로 잡혀 76.3%(14.5/19점)로 내려갑니다. 이 조합은 0.3.2에서도 76.3%이고, 빈 설정만 92.1%로 바뀌었습니다).
- 0.3.1(2026-12-03): 75.0%(9.0/12점, 0.3.1 셈법) + 직접 확인 3개. 점수 산식은 그대로 두고 A3·A4·C1 판정 조건을 강화했으며(같은 설정에서도 비율이 달라질 수 있음), 비율 옆에 `0.3.1 셈법`을 적고 `직접 확인`이 1개 이상일 때 `구간` 앞에 먼저 보이게 옮기고 `먼저 고칠 3개`마다 넣을 설정 파일 경로를 덧붙였습니다.
- 0.3.2(2026-12-04): 87.5%(10.5/12점, 0.3.2 셈법) + 직접 확인 3개. 산식은 같고, `defaultMode`가 없으면 B1을 「예」 대신 「부분」으로 셉니다(최근 판은 터미널·VS Code에서 자동 승인 모드로 시작할 수 있음). 이 맥은 `defaultMode`를 적지 않아 75.0% → 87.5%가 됐습니다.

## 한계와 세 겹 안전장치의 역할 (숨기지 않습니다)
- **설정 파일로 세우는 두 겹과 별도 실행 관문이 필요한 세 번째 겹:** `settings.json` 설정만으로도 ① `Read(...)` 읽기 거부와 ② 운영체제 수준 내장 샌드박스(`sandbox.enabled` · `denyRead`) 두 겹은 바로 켤 수 있습니다. 그러나 ③ `sh -c`·절대경로·인자 변형까지 가려 막는 실행 전 관문(`PreToolUse`), 시험·검사 기록 없이는 완료를 막는 마감 확인(`Stop`), 같은 실패가 이어질 때 다음 호출을 멈추는 오류 제동(`PostToolUseFailure` + `PreToolUse`) 세 문항(`A4` · `D1` · `E2`)은 설정 파일 값만으로는 작동하지 않고 실제로 명령과 상태를 검사하는 별도 훅 스크립트가 있어야 막힙니다.
- **훅 스크립트 내부 미판독:** 점검기는 훅이 **켜져 있는지와 대상 도구(`matcher`)에 걸리는지**만 봅니다. 훅 스크립트가 실제로 무엇을 검사하는지는 읽지 못해, 훅으로 판정하는 A4 · D1 · E2는 활성 훅이 있으면 「모름」으로 표시하고 위험 비율에서 뺍니다. 위험 비율이 낮게 나와도 `직접 확인`에 뜬 훅 문항은 클로드 코드 `/hooks` 화면에서, 연결 도구 문항(A9)은 `/mcp` 화면과 설정 파일(`.mcp.json` · `.claude.json`)에서 직접 확인해야 합니다.
- **죽은 경로 훅 판별 범위(0.3.4):** 훅 명령 속 `.py` · `.sh` · `.js` 같은 스크립트 파일 경로가 절대경로 · `~/` · `$HOME` · `${CLAUDE_PLUGIN_ROOT}`(플러그인 훅) · `$CLAUDE_PROJECT_DIR`로 풀리고 그 파일이 없을 때만 「훅 없음」으로 셉니다. 다른 환경변수가 든 경로 · 스크립트 파일이 없는 명령(`npx 도구` 같은 것) · 권한 때문에 확인이 막힌 경로는 판단하지 않고 「모름」으로 둡니다.
- **권한 때문에 못 읽은 파일(0.3.4):** 설정 파일을 권한 때문에 읽지 못하면 그 파일 내용에 따라 답이 바뀔 수 있으므로 추측 「예」·「아니오」 대신 모든 문항을 「모름」으로 두고 `권한 때문에 읽지 못한 곳`에 경로를 적습니다(MCP 설정 파일만 못 읽었으면 `A9`를 「모름」으로 바꿈). 훅 파일·폴더만 못 읽었으면 훅 문항(A4 · D1 · E2)의 「아니오」·「부분」을 「모름」으로 바꿉니다(넓은 셸 허용으로 「아니오」가 확정된 A4 제외).
- **`Bash(...)` `deny` 인자 범위 미해석:** 공식 문서 안내대로 `deny` 규칙만으로는 `sh -c`나 인자 변형 우회를 다 막지 못하므로, 실행 전 훅 없이 위험 명령 `deny` 규칙만 있으면 A4는 최대 「부분」까지만 나옵니다.
- **설정 파일 밖 항목:** 사람이 확인해야 하는 항목(깃 브랜치 보호 · 배포 승인 · 백업 복구 · 자료 기준)은 설정 파일 점검 범위 밖입니다. 실행할 때 명령줄 옵션으로 바꾼 권한 모드 · 웹 관리 콘솔에서 배포한 서버 관리 설정(server-managed settings) · 데스크톱 앱에서 폴더마다 기억한 모드 · 설치된 플러그인이 지금 켜져 있는지는 클로드 코드의 `/status` · `/permissions` · `/hooks` 화면으로 확인하세요.

## 자가 시험
```bash
python3 test_checker.py
```
임시 폴더에 격리된 시험용 설정을 만들어 확인 118개를 자동으로 검증합니다(0.3.4에서 고친 죽은 경로 훅 · 권한 때문에 못 읽은 파일 · 실행기+스크립트 단일 예외 · 없는 `--home` 종료 코드 2와 0.3.2에서 고친 판정마다 막아야 할 공격 입력과 통과해야 할 정상 입력을 함께 넣음 · 빈 설정 F1→외부 설정 F2 연속 개선 · 먼저 고칠 3개 정렬 · 부분 0.5배 산식 · 1인 설정 최선 · 개인/조직 완비 · 자가 치유 단계 감소 · 조직 관리 우선순위 · `B1` 권한 모드/전체 편집 · `A3` `.env`+키 동시 차단 및 `.env.example` 제외 · `C1` 스칼라 덮어쓰기/`allowUnsandboxedCommands`/예외 명령 · `A4` 실행기 광범위 허용/단일 URL `deny` 배제 · 빈 훅 무시 · `matcher` 정규식 · `disableAllHooks`와 조직 관리 훅 예외 · 휴지통/마켓플레이스 플러그인 제외 · `A9` 다중 경로 · 깨진 JSON 줄·칸 표시/비객체/UTF-8 BOM · `managed-settings.d/*.json` 이름순 병합 · `~/` 경로 축약 · 안내문 분리 · `CLAUDE_CONFIG_DIR` 격리 · `--path`/`--version`/`cp949` · 네트워크 모듈 0건 · `0.3.4 셈법` 표기/`직접 확인` 구간 앞 배치/설정 파일 경로/`CLAUDE.md` 한 줄 병합/문구 위생 정적 검사). 내 컴퓨터의 실제 설정은 건드리지 않습니다. 결과 `자가 시험 118/118 통과` (2026-12-10, 0.3.4 · 0.3.3은 111/111 · 0.3.2는 109/109). `python3 test_checker.py <점검기 폴더>`처럼 점검기 폴더를 주면 그 폴더의 `cc_safety_check.py`를 임시 폴더에서 시험하고, 점검기 폴더 안에는 아무것도 만들지 않습니다.

## 0.3.4에서 고친 곳 (2026-12-10)
- 점수 산식은 0.3.2와 같고 화면 표기는 `0.3.4 셈법`입니다. 견본 결과(빈 설정 `92.1%` → 견본 `36.8%`)는 바뀌지 않습니다.
- 죽은 경로 훅: 명령이 가리키는 스크립트 파일이 없는 훅(지운 보호 장치의 남은 줄 · 플러그인 폴더 안 빠진 파일)은 켜진 훅으로 세지 않아 `A4` · `D1` · `E2`가 「모름」이 아니라 「아니오」로 나오고, 근거에 그 사실을 적습니다.
- 권한 때문에 못 읽은 파일: 설정 파일을 못 읽으면 모든 문항을 「모름」으로(MCP 설정 파일만 못 읽으면 `A9`만 「모름」으로), 훅 파일·폴더만 못 읽으면 훅 문항의 「아니오」·「부분」을 「모름」으로 바꾸고(넓은 셸 허용으로 확정된 `A4` 제외) `권한 때문에 읽지 못한 곳`에 경로를 적습니다(0.3.3은 못 읽은 파일을 없는 것으로 쳐서 「예」·「아니오」를 추측했음).
- `C1`: `python3 /절대경로/스크립트.py`처럼 실행기 뒤에 절대경로 스크립트 파일 하나만 적은 `excludedCommands`는 좁은 예외로 셉니다(설치형 보호 장치가 검수 실행기를 샌드박스 밖에서 돌리는 설정을 넓은 예외로 오판해 정상 설치 맥이 「높음」으로 나오던 문제). `-c` · 상대경로 · 와일드카드 · 명령 잇기 · `sudo` · `env`는 그대로 넓은 예외입니다.
- 없는 `--home` 폴더를 주면 종료 코드 2로 멈춥니다(시험용 숨은 옵션).
- 자가 시험 확인 111개 → 118개(시험 112~118).

## 0.3.3에서 고친 곳 (2026-12-05)
- 점수 산식과 판정 조건은 0.3.2와 같습니다. 화면 맨 위 숫자 옆 표기도 그대로 `0.3.2 셈법`이며, 견본 결과(빈 설정 `92.1%` → 견본 `36.8%`)도 바뀌지 않습니다.
- `A3` 고치는 법: 이 README 견본과 똑같이 `deny`에 `Read(./.env)` · `Read(**/.env)` · `Read(./.env.*)` · `Read(**/.env.*)` · `Read(~/.ssh/**)` · `Read(~/.aws/**)`, `denyRead`에 `.env` · `**/.env` · `.env.*` · `**/.env.*` · `~/.ssh` · `~/.aws`를 보여 주고, 이미 `permissions` · `sandbox` 묶음이 있으면 그 안 목록에 더하라고 안내합니다(0.3.2 화면에는 `~/.aws`가 빠져 있었음).
- `A4` 고치는 법: 그대로 붙여 넣으면 훅이 실패하던 자리표시자 `내_명령검사_명령`을 뺐습니다. 바로 넣을 수 있는 `deny` 3줄(「부분」까지)과, 「예」로 올리려면 명령을 실제로 검사하는 훅 스크립트가 따로 있어야 하고 `command` 칸에 그 실제 경로를 넣어야 한다는 점, 이미 `PreToolUse` 목록이 있으면 지우지 말고 더하라는 점을 나눠 적었습니다.
- 자가 시험 확인 109개 → 111개(시험 110 · 111: 위 두 안내 글 검사).

## 0.3.2에서 고친 곳 (2026-12-04)
- 산식은 같고 B1·A3·A4·C1 판정 조건을 강화해 같은 설정에서도 비율이 달라질 수 있습니다(빈 설정 84.2% → 92.1%).
- `B1`: `defaultMode`가 없으면 「예」 대신 「부분」(`disableAutoMode`로 잠갔으면 「예」). `Edit(**/*)` · `Edit(./**)` · `Write(//**)` 같은 경로 와일드카드 편집 허용도 전체 편집 허용으로 셈.
- `A3`: `sandbox.filesystem.allowRead`가 막은 비밀 경로를 다시 열면 빼고, 키 이름을 경로 마디 단위로만 찾아 `Read(./docs/secret_notes.md)` 같은 일반 문서를 키 파일로 오판하지 않음.
- `A4`: `Bash(/bin/*)` · `Bash(npx *)` · `Bash(uv run *)` · `Bash(sudo -u root *)` 같은 넓은 허용을 「아니오」로, `Bash(git push * --force*)` · `Bash(rm -rf /*)` · `Bash(/bin/rm -rf /)` 같은 `deny`를 파괴 명령 규칙으로 인식. 「부분」은 `rm` · `git push` · `git reset` · `dd` `deny`가 있을 때만(`wget` · `curl` · `chmod`만 있으면 「아니오」).
- `C1`: `excludedCommands`의 `sudo` · `env` · `python3.13` · `bash.cmd` 같은 실행기 이름을 정규화해 넓은 예외로 셈. 윈도우 본체에서는 샌드박스가 없으므로 `C1`·`A3` 샌드박스 쪽을 「예」로 치지 않음.
- 조직 관리·훅: `allowManagedPermissionRulesOnly` · `allowManagedHooksOnly`가 켜져 있으면 비관리 권한 규칙·훅을 뺌. `enabledPlugins`에서 꺼진 플러그인 훅, 모든 핸들러에 `if` 조건이 붙은 훅, `matcher` 정규식이 깨진 훅은 Bash 전체 점검 훅으로 치지 않음.
- `A9`·입력 확인: 깨진 `.mcp.json`을 `깨진 설정 파일`에 넣고, `enableAllProjectMcpServers: true`면 「부분」. `--path`에 없는 폴더나 파일을 주면 종료 코드 2. 고치는 법의 훅 예시를 실제 중첩 JSON 꼴(`"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [...]}]}`)로 바꿈.
- README 견본 `denyRead`에 `.env.*` · `**/.env.*` · `~/.aws` 추가, 맥 SSH git 안내 한 줄 추가. 자가 시험 확인 76개 → 109개(시험 36번은 규칙별 6개로 나눔).

## 0.3.1에서 고친 곳 (2026-12-03)
- 표시 순서·셈법 판 표기(산식 불변): 점수·구간 산식은 0.3.0 그대로 두고, `한눈에 보기`의 위험 비율 옆에 `0.3.1 셈법`을 표시. `직접 확인` 문항이 1개 이상일 때 `구간 「...」` 바로 앞에 배치해 점검기가 읽지 못한 항목 수를 등급보다 먼저 보게 개선.
- 판정 정밀화(`A3` · `A4` · `C1`) 및 오류 위치 안내: `A3`에서 `.env`와 키·인증 파일 두 종류를 모두 막아야 「예」가 되게 고치고 `.env.example` 같은 예시 파일은 제외. `C1`에서 `allowUnsandboxedCommands`가 `false`로 잠기지 않으면(`true` 명시·미설정 기본값 포함) 「부분」으로 판정하고 근거를 분리. `A4`에서 임의 경로 셸·실행기(`python3 *` · `/opt/homebrew/bin/bash *` 포함) 광범위 허용을 「아니오」로 잡고 특정 URL·단일 파일만 막은 `deny` 규칙은 위험 명령 차단에서 제외. 깨진 `settings.json` 출력에 문법 오류 `N줄 M칸` 위치를 함께 표시.
- 고치는 법 경로·예시 보강: 빈칸이 될 수 있는 7문항(`A5` · `B1` · `A3` · `A4` · `C1` · `D1` · `E2`) 모두에 수정할 설정 파일 경로(`~/.claude/settings.json` · `.claude/settings.json`)를 명시. `A5`에 맥·리눅스·윈도우 조직 관리 설정 경로와 개인 PC 대안(`~/.claude/settings.json` → 「부분」)을 넣고, `A4`에 보조 위험 명령 `deny` 예시(`Bash(rm -rf *)` · `Bash(git push --force *)` · `Bash(git reset --hard *)`) 추가.
- 출력·문서 정리: `CLAUDE.md`가 여러 개일 때 반복되던 참고 줄을 한 줄로 합치고, README에 바로 복사해 쓰는 최소 안전 `settings.json` 완결 견본(빈 설정 `84.2%` → `36.8%`, 기존 설정 병합 완성 예시 포함)과 2~10인 맥 개발팀 안내 추가.
- 자가 시험 확인 65개 → 76개.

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

설정 파일만으로는 막히지 않는 남은 세 문항(우회 명령 차단 · 마감 전 기계 확인 · 같은 오류 반복 시 멈춤)까지, 샌드박스 · 읽기 거부 · 실행 관문 세 겹을 원격 화면 공유로 대신 설치해 받고 싶다면(유료 · 맥 전용): https://kmong.com/gig/860832

라이선스: MIT (LICENSE). 그대로 제공됩니다. 이 점검기 결과만으로 안전하다고 할 수 없습니다.
