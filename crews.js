// 기수 설정(start~end: 이 기간에 올린 글·영상만 센다, 시작일부터 7일씩 주차)과 크루 명단(공개 정보만) — 운영진 화면이 고치는 파일 (collector와 화면이 같이 읽는다)
//   code   : 크루 탭 주소(#code)와 잠금 파일 이름. 크루에게 나간 뒤에는 바꾸지 않는다
//   nick   : 화면에 보이는 이름. 실명·연락처는 넣지 않는다 (공개 저장소)
//   blog   : 네이버 블로그 아이디, youtube: 유튜브 @핸들 (없으면 "")
// 주간 목표·활동 지역·크루 비밀번호·피드백은 secure/store.enc(관리자 비밀번호로 잠김)에 있다 → 운영진 화면에서 고친다
const CONFIG = {
 "cohort": {
  "name": "테스트 0기",
  "start": "2026-12-14",
  "end": "2027-01-16",
  "perMiss": 5000,
  "depositCap": 250000
 },
 "crews": [
  {
   "code": "b324cf",
   "nick": "네오비",
   "blog": "neovoll",
   "youtube": "@THENEOB"
  },
  {
   "code": "229406",
   "nick": "부동산이즈",
   "blog": "budongsanis",
   "youtube": "@neob_zip"
  },
  {
   "code": "ef5609",
   "nick": "곽*나",
   "blog": "activovida",
   "youtube": "@RealEstate-AI-Crew"
  }
 ]
};
