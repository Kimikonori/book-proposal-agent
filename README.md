# 협업 멀티 에이전트 도서 목차 및 출간 기획서 생성 시스템

## 1. 디렉터리 구조
- `server/`: Python(FastAPI) + LangGraph 협업 멀티 에이전트 백엔드 (Google Cloud Run 배포용)
  - `main.py`: FastAPI 진입점 (`/`, `/health`, `/api/graph`, `/api/outline`, `/api/approve`, `/api/outputs/{filename}`)
  - `agent_graph.py`: LangGraph 협업 멀티 에이전트 워크플로우 (`supervisor`, `researcher`, `outline_writer`, `reviewer`, `communicator`, `book_proposal_generator`)
  - `book_proposal.py`: **`book_proposal_generator` 추가 노드** (`is_approved = True` 승인 직후 출간 기획서 + 장별 집필 명세서 생성 및 `./outputs/book_proposal.md` 저장)
  - `llm_client.py`: Gemini API(`google-genai`) 연동 및 구조화 폴백 모듈
  - `config.py`: 환경변수(`GEMINI_API_KEY`, `PORT`, GAS CORS 출처) 관리
  - `Dockerfile`, `requirements.txt`, `.env.example`
- `GAS/`: Google Apps Script 클라이언트 웹앱
  - `code.gs`: `PropertiesService('PYTHON_SERVER_URL')` 조회, `UrlFetchApp` REST 브리지, `doPost(e)` URL 자동 동기화 웹훅
  - `index.html`: Tailwind CSS 대시보드, SVG 멀티 에이전트 그래프 구성도, 시작 시 자동 연결 확인, 연결하기/연결끊기 제어, 초기 Empty State 유지
  - `appsscript.json`: `Asia/Seoul`, `ANYONE_ANONYMOUS`, `script.external_request` 권한
- `docs/시스템_구성도.pptx`: 전체 시스템 구성도·개발환경·각 시스템 설명도 파워포인트 (6슬라이드)
- `.github/workflows/deploy-cloudrun.yml`: Cloud Run 자동 배포 및 `/health` 검증 + GAS URL 웹훅 동기화 워크플로우

## 2. 핵심 그래프 연결 구조
`START` → `supervisor` ⇄ (`researcher` / `outline_writer` / `reviewer`) → `communicator`
- `is_approved = False` → `outline_writer` (피드백 반영 재작성)
- **`is_approved = True` → `book_proposal_generator` → `END`** (`./outputs/book_proposal.md` 저장)

## 3. Google Cloud Run 빠른 배포 방법 (Cloud Shell 또는 gcloud)
```bash
gcloud run deploy book-proposal-multi-agent \
  --source ./server \
  --region asia-northeast3 \
  --allow-unauthenticated \
  --set-env-vars "GEMINI_API_KEY=<YOUR_GEMINI_API_KEY>,GEMINI_MODEL=gemini-2.5-flash"
```
배포 완료 후 출력된 `https://book-proposal-multi-agent-xxxxx.a.run.app` URL을 GAS 웹앱 상단의 **[서버 URL 설정]**에 입력해 저장하면 즉시 연동됩니다.
