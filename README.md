# 상영표

한국에서 볼 OTT 작품을 최근 30일의 추천 매체 수로 정렬합니다. 같은 매체의 글과 영상은 작품당 한 표로 합치며, 동률이면 최근 추천일과 작품명 순으로 표시합니다.

## 로컬 실행 및 검증

저장소 루트에서 `python3 -m http.server 8080 --directory site`를 실행하고 http://localhost:8080 을 엽니다. 정적 미리보기는 `site/index.html`을 직접 열어도 됩니다. `node scripts/check.cjs`로 초기 데이터, 날짜 경계와 연속 재추천 간 중복을 검사합니다.

## 운영

`docker compose up -d --build`로 웹 서버와 수집기를 시작합니다. 기존 HTTPS 프록시가 127.0.0.1:8080으로 전달하도록 연결합니다. 포트와 바인드 주소는 OTT_PORT와 OTT_BIND로 조정합니다. `docker compose logs collector`에서 수집 오류를 확인합니다.

초기 검토 자료는 `site/sources.js`에 있습니다. 수집기는 6시간마다 넷플릭스 코리아의 주간 추천 영상, 쿠팡플레이 공식 유튜브의 작품 소개·하이라이트, CJ 뉴스룸의 티빙 위클리 픽, 지플릭스의 디즈니플러스 영화 추천 글에서 형식이 일치하는 제목을 추출합니다. 결과는 feeds 볼륨에 보관합니다. 원문의 분류 및 제목 형식이 바뀌면 `scripts/refresh.py`를 조정합니다. 최근 후보가 20편 미만이면 겹치지 않는 10편을 보장할 수 없어 재추천을 비활성화합니다.

GitHub Actions가 만든 운영 이미지는 실행 결과의 `ott-arm64-<커밋 SHA>` 아티팩트에 있습니다. ARM64 운영 호스트에서 해당 커밋을 체크아웃하고 압축 파일 안의 `ott-images.tar.gz`를 준비한 뒤 `scripts/deploy.sh "$(git rev-parse HEAD)" /path/to/ott-images.tar.gz`를 실행합니다. 스크립트는 두 이미지를 로드하고 컨테이너 상태를 확인한 뒤 로컬과 https://ott.lakeview.ai.kr 의 정적 파일을 해당 커밋과 비교합니다. 도메인의 HTTPS 프록시는 운영 포트에 연결되어 있어야 합니다.
