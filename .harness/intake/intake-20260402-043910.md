# codeweather — Git History Code Weather Forecast

Git 저장소의 커밋 이력을 분석하여 각 모듈의 "날씨"를 예보하는 CLI 도구.

## Core Features

1. **git log 분석기**: 최근 N일간 커밋 이력을 파싱하여 모듈별 변경 빈도, 라인 수 변화, 커밋 수를 수집
2. **날씨 분류 엔진**: 모듈 상태를 날씨 메타포로 분류
   - ☀️ Sunny: 안정적, 변경 적음
   - 🌤️ Partly Cloudy: 소폭 변경
   - ☁️ Cloudy: 중간 수준 변경
   - 🌧️ Rainy: 잦은 변경, 주의 필요
   - ⛈️ Stormy: 매우 잦은 변경 + 큰 diff, 위험 신호
3. **CLI 출력**: Rich 라이브러리를 사용한 터미널 대시보드
   - 모듈별 날씨 아이콘 + 변경 통계
   - 전체 프로젝트 "오늘의 날씨" 요약
4. **리포트 저장**: JSON 파일로 분석 결과 저장

## Technical Requirements

- Python 3.11+
- CLI: click
- 터미널 UI: rich
- Git 파싱: subprocess로 `git log --numstat` 실행
- 테스트: pytest
- 패키지 구조: `codeweather/` 패키지

## Commands

```
codeweather forecast [--days 30] [--path .]   # 날씨 예보 출력
codeweather report [--output report.json]      # JSON 리포트 저장
```
