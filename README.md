# 네오비 AI 러닝크루 보드

크루들의 네이버 블로그·유튜브 발행을 매일 밤 자동 집계하는 보드입니다.
- 종합 탭: 크루 전체 발행·주차별 그래프·최근 발행 (누구나)
- 크루 탭: 글·영상 목록, 이웃·방문자·조회수 그래프 (누구나) + 본인 비밀번호로 목표·달성률·남은 보증금·미션·피드백
- 운영진 탭(`#admin`): 관리자 비밀번호로 전체 현황, 목표·지역·크루 비밀번호, 회차별 피드백·미션, 크루 추가·삭제·아이디 변경

## 처음 설정 (한 번)
1. Settings → Pages: Branch `main` / `/ (root)` 저장
2. Settings → Actions → General → Workflow permissions: **Read and write** 저장
3. Settings → Secrets and variables → Actions → New secret: 이름 `ADMIN_PASSWORD`, 값은 운영진 비밀번호(12자 이상 권장)
4. Actions → "매일 러닝 기록 집계" → Run workflow (첫 실행 때 `secure/store.enc`가 만들어집니다)
5. GitHub Settings(개인) → Developer settings → Fine-grained tokens: 이 저장소만, Contents·Actions 읽기·쓰기 → 운영진 화면 저장 칸에 붙여 넣기
6. 보드 `#admin`에서 로그인 → 크루별 목표·지역·비밀번호(8자 이상) 입력 → 저장

크루 비밀번호는 카톡 등으로 본인에게만 따로 알려 주세요.
