# tovs2-insta: 인스타 0시 자동 게시

- `queue/2026-12-20/` 처럼 날짜 폴더에 대표 확인을 마친 게시물만 넣는다.
- 사진 여러 장(.jpg) = 카드 묶음(최대 10장, 이름 순), 영상(.mp4) 1개 = 릴스. `caption.txt`에 캡션.
- 같은 날 여러 편이면 날짜 폴더 안에 하위 폴더(1, 2 …)로 나눈다.
- 비밀값: `IG_TOKEN`(인스타 접속 키, GitHub Settings → Secrets → Actions).
