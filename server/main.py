"""FastAPI 메인 서버 진입점: 협업 멀티 에이전트 + book_proposal_generator API."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from agent_graph import (
    GRAPH_SPEC,
    LANGGRAPH_AVAILABLE,
    BookOutlineState,
    run_approval_workflow,
    run_outline_workflow,
)
from config import ALLOWED_ORIGINS, OUTPUTS_DIR, PORT, SERVICE_NAME, SERVICE_VERSION, is_gemini_configured
from llm_client import get_llm_status


app = FastAPI(
    title="Collaborative Book Outline & Proposal Multi-Agent Server",
    version=SERVICE_VERSION,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SESSIONS: Dict[str, BookOutlineState] = {}


class OutlineRequest(BaseModel):
    topic: str = Field(..., min_length=1, description="도서 주제 또는 사용자 질의")
    target_audience: str = Field(default="", description="타겟 독자 설명")
    user_requirements: str = Field(default="", description="추가 요청사항")
    session_id: Optional[str] = Field(default=None, description="기존 세션 ID (수정 요청 시)")
    user_feedback: str = Field(default="", description="목차 수정 피드백 (is_approved = False)")


class ApproveRequest(BaseModel):
    session_id: Optional[str] = Field(default=None, description="승인 대상 세션 ID")
    topic: str = Field(default="", description="도서 주제 (세션 복구용)")
    target_audience: str = Field(default="", description="타겟 독자 (세션 복구용)")
    outline_md: str = Field(default="", description="사용자가 승인한 최종 outline.md 내용")
    is_approved: bool = Field(default=True, description="최종 목차 승인 여부")


@app.get("/", response_class=HTMLResponse)
def root_status_dashboard() -> str:
    """서버 연결 상태 확인용 시각 대시보드 (3-1 서버 연결 상태 화면)."""
    now_str = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    llm_info = get_llm_status()
    outline_exists = (OUTPUTS_DIR / "outline.md").exists()
    proposal_exists = (OUTPUTS_DIR / "book_proposal.md").exists()
    nodes_html = "".join(
        f'<span style="display:inline-block;padding:6px 12px;margin:4px;border-radius:999px;'
        f'background:{"#eef2ff" if n["category"]!="proposal" else "#dcfce7"};'
        f'color:{"#3730a3" if n["category"]!="proposal" else "#166534"};'
        f'border:1px solid {"#c7d2fe" if n["category"]!="proposal" else "#86efac"};font-weight:600;font-size:13px;">'
        f'{n["label"]}</span>'
        for n in GRAPH_SPEC["nodes"]
    )
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{SERVICE_NAME} — Cloud Run Server Status</title>
  <style>
    body {{ font-family: 'Pretendard', 'Malgun Gothic', sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 32px; }}
    .wrap {{ max-width: 960px; margin: 0 auto; }}
    .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 16px; padding: 24px; margin-bottom: 20px; box-shadow: 0 10px 30px rgba(0,0,0,0.3); }}
    .badge {{ display:inline-flex; align-items:center; gap:8px; background:#064e3b; color:#6ee7b7; border:1px solid #10b981; padding:6px 14px; border-radius:999px; font-weight:700; font-size:14px; }}
    .dot {{ width:10px; height:10px; border-radius:50%; background:#34d399; display:inline-block; }}
    .grid {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap:14px; margin-top:16px; }}
    .metric {{ background:#0f172a; border:1px solid #334155; border-radius:12px; padding:14px; }}
    .label {{ font-size:12px; color:#94a3b8; margin-bottom:6px; }}
    .val {{ font-size:15px; font-weight:700; color:#f8fafc; }}
    code {{ background:#0f172a; padding:3px 7px; border-radius:6px; color:#93c5fd; }}
    ul {{ line-height:1.9; padding-left:20px; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
        <div>
          <h1 style="margin:0 0 6px 0;font-size:24px;">Cloud Run Multi-Agent Server Status</h1>
          <div style="color:#94a3b8;font-size:14px;">협업 멀티 에이전트 도서 목차 및 출간 기획서 생성 서버 ({SERVICE_NAME} v{SERVICE_VERSION})</div>
        </div>
        <div class="badge"><span class="dot"></span> HTTP 200 OK · CONNECTED</div>
      </div>
      <div class="grid">
        <div class="metric"><div class="label">Health Endpoint</div><div class="val"><code>GET /health</code> (OK)</div></div>
        <div class="metric"><div class="label">Graph Engine</div><div class="val">{GRAPH_SPEC["engine"]}</div></div>
        <div class="metric"><div class="label">LLM Mode</div><div class="val">{llm_info["mode"]} ({llm_info["model"]})</div></div>
        <div class="metric"><div class="label">Timestamp</div><div class="val">{now_str}</div></div>
      </div>
    </div>

    <div class="card">
      <h2 style="margin-top:0;font-size:18px;">Multi-Agent Graph Topology (추가 노드 포함)</h2>
      <div>{nodes_html}</div>
      <p style="margin-top:14px;color:#cbd5e1;font-size:14px;">
        핵심 분기 경로: <code>communicator</code> &rarr; <code>is_approved = True</code> &rarr; <code>book_proposal_generator</code> &rarr; <code>END</code>
      </p>
    </div>

    <div class="card">
      <h2 style="margin-top:0;font-size:18px;">API Endpoints &amp; Output Files</h2>
      <ul>
        <li><code>GET /health</code> — GAS 시작 시 자동 연결 및 수동 연결 상태 검증</li>
        <li><code>GET /api/graph</code> — 멀티 에이전트 그래프 구성도 스키마 조회</li>
        <li><code>POST /api/outline</code> — 협업 멀티 에이전트 목차 생성/수정 (<code>./outputs/outline.md</code>)</li>
        <li><code>POST /api/approve</code> — 최종 목차 승인(<code>is_approved = True</code>) 및 출간 기획서 생성 (<code>./outputs/book_proposal.md</code>)</li>
        <li><code>GET /api/outputs/{{filename}}</code> — 저장된 마크다운 산출물 조회
          (현재 상태: <code>outline.md</code>={str(outline_exists)}, <code>book_proposal.md</code>={str(proposal_exists)})</li>
      </ul>
      <div style="font-size:13px;color:#94a3b8;">CORS 허용 출처: <code>https://script.google.com</code>, <code>https://script.googleusercontent.com</code></div>
    </div>
  </div>
</body>
</html>"""


@app.get("/health")
def health_check() -> Dict[str, Any]:
    """시작/수동 연결 확인용 표준 JSON 헬스체크 엔드포인트."""
    return {
        "status": "ok",
        "connected": True,
        "service": SERVICE_NAME,
        "version": SERVICE_VERSION,
        "langgraph_available": LANGGRAPH_AVAILABLE,
        "gemini_configured": is_gemini_configured(),
        "llm": get_llm_status(),
        "graph_nodes": [node["id"] for node in GRAPH_SPEC["nodes"]],
        "outputs": {
            "outline_exists": (OUTPUTS_DIR / "outline.md").exists(),
            "book_proposal_exists": (OUTPUTS_DIR / "book_proposal.md").exists(),
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/graph")
def get_graph_spec() -> Dict[str, Any]:
    """멀티 에이전트 그래프 노드·엣지 구성도 데이터를 반환한다."""
    return {"status": "ok", "graph": GRAPH_SPEC}


@app.post("/api/outline")
def create_or_revise_outline(req: OutlineRequest) -> Dict[str, Any]:
    """협업 멀티 에이전트를 실행해 도서 목차(outline.md)를 생성하거나 피드백을 반영한다."""
    session_id = req.session_id or str(uuid.uuid4())[:8]
    existing = SESSIONS.get(session_id, {})

    initial_state: BookOutlineState = {
        "session_id": session_id,
        "topic": req.topic.strip(),
        "target_audience": req.target_audience.strip() or existing.get("target_audience", ""),
        "user_requirements": req.user_requirements.strip() or existing.get("user_requirements", ""),
        "user_feedback": req.user_feedback.strip(),
        "research_notes": existing.get("research_notes", ""),
        "outline_md": existing.get("outline_md", ""),
        "review_feedback": existing.get("review_feedback", ""),
        "review_passed": False,
        "is_approved": False,
        "iteration_count": existing.get("iteration_count", 0),
        "visited_nodes": ["START"],
        "execution_trace": [],
        "output_files": existing.get("output_files", {}),
    }

    result = run_outline_workflow(initial_state)
    SESSIONS[session_id] = result

    return {
        "status": "ok",
        "stage": "awaiting_approval",
        "session_id": session_id,
        "is_approved": False,
        "topic": result.get("topic", ""),
        "research_notes": result.get("research_notes", ""),
        "outline_md": result.get("outline_md", ""),
        "review_feedback": result.get("review_feedback", ""),
        "iteration_count": result.get("iteration_count", 1),
        "visited_nodes": result.get("visited_nodes", []),
        "execution_trace": result.get("execution_trace", []),
        "output_files": result.get("output_files", {}),
        "llm_mode": result.get("llm_mode", "structured-fallback"),
    }


@app.post("/api/approve")
def approve_outline(req: ApproveRequest) -> Dict[str, Any]:
    """
    사용자가 최종 목차(outline.md)를 승인(is_approved = True)한 직후
    communicator -> book_proposal_generator -> END 를 실행한다.
    """
    if not req.is_approved:
        return {
            "status": "ok",
            "stage": "not_approved",
            "is_approved": False,
            "message": "is_approved가 True일 때만 book_proposal_generator가 실행됩니다.",
        }

    session_id = req.session_id or str(uuid.uuid4())[:8]
    saved_state = dict(SESSIONS.get(session_id, {}))

    topic = req.topic.strip() or saved_state.get("topic", "")
    outline_md = req.outline_md.strip() or saved_state.get("outline_md", "")
    if not outline_md:
        outline_file: Path = OUTPUTS_DIR / "outline.md"
        if outline_file.exists():
            outline_md = outline_file.read_text(encoding="utf-8")

    if not outline_md:
        raise HTTPException(status_code=400, detail="승인할 최종 목차(outline.md)가 없습니다. 먼저 목차를 생성해 주세요.")

    approved_state: BookOutlineState = {
        **saved_state,
        "session_id": session_id,
        "topic": topic or "사용자 도서 기획",
        "target_audience": req.target_audience.strip() or saved_state.get("target_audience", ""),
        "outline_md": outline_md,
        "is_approved": True,
    }

    result = run_approval_workflow(approved_state)
    SESSIONS[session_id] = result

    return {
        "status": "ok",
        "stage": "proposal_generated",
        "session_id": session_id,
        "is_approved": True,
        "topic": result.get("topic", ""),
        "outline_md": result.get("outline_md", ""),
        "book_proposal_data": result.get("book_proposal_data", {}),
        "book_proposal_md": result.get("book_proposal_md", ""),
        "visited_nodes": result.get("visited_nodes", []),
        "execution_trace": result.get("execution_trace", []),
        "output_files": result.get("output_files", {}),
        "llm_mode": result.get("llm_mode", "structured-fallback"),
    }


@app.get("/api/outputs/{filename}")
def read_output_file(filename: str) -> Dict[str, Any]:
    """./outputs/ 디렉터리에 저장된 outline.md 또는 book_proposal.md 내용을 반환한다."""
    allowed = {"outline.md", "book_proposal.md"}
    if filename not in allowed:
        raise HTTPException(status_code=400, detail="허용된 파일은 outline.md 또는 book_proposal.md 입니다.")
    target = OUTPUTS_DIR / filename
    if not target.exists():
        raise HTTPException(status_code=404, detail=f"./outputs/{filename} 파일이 아직 생성되지 않았습니다.")
    return {
        "status": "ok",
        "filename": filename,
        "path": f"./outputs/{filename}",
        "content": target.read_text(encoding="utf-8"),
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=PORT, reload=False)
