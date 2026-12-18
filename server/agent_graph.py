"""협업 멀티 에이전트 LangGraph 워크플로우 정의 모듈."""

from pathlib import Path
from typing import Any, Dict, List, TypedDict

from book_proposal import run_book_proposal_generator
from config import OUTPUTS_DIR
from llm_client import generate_text

try:
    from langgraph.graph import END, START, StateGraph
    LANGGRAPH_AVAILABLE = True
except ImportError:
    END = "__end__"
    START = "__start__"
    StateGraph = None
    LANGGRAPH_AVAILABLE = False


class BookOutlineState(TypedDict, total=False):
    session_id: str
    topic: str
    target_audience: str
    user_requirements: str
    user_feedback: str
    research_notes: str
    outline_md: str
    review_feedback: str
    review_passed: bool
    is_approved: bool
    iteration_count: int
    next_agent: str
    visited_nodes: List[str]
    execution_trace: List[Dict[str, Any]]
    output_files: Dict[str, str]
    book_proposal_data: Dict[str, Any]
    book_proposal_md: str
    book_proposal_status: str
    last_node: str
    llm_mode: str


GRAPH_SPEC: Dict[str, Any] = {
    "title": "협업 멀티 에이전트 도서 목차 및 출간 기획서 생성 그래프",
    "engine": "LangGraph StateGraph" if LANGGRAPH_AVAILABLE else "StateGraph Compatible Runtime",
    "nodes": [
        {"id": "START", "label": "START", "role": "사용자 질의 입력 진입점", "category": "terminal"},
        {"id": "supervisor", "label": "supervisor", "role": "현재 상태를 스스로 판단해 다음 에이전트 결정", "category": "router"},
        {"id": "researcher", "label": "researcher", "role": "시장 트렌드·독자 니즈·핵심 키워드 조사", "category": "agent"},
        {"id": "outline_writer", "label": "outline_writer", "role": "목차 초안/수정안 작성 및 ./outputs/outline.md 저장", "category": "agent"},
        {"id": "reviewer", "label": "reviewer", "role": "목차 논리성·완성도 자체 검토 및 보완 피드백", "category": "agent"},
        {"id": "communicator", "label": "communicator", "role": "최종 목차 제시 및 사용자 승인(is_approved) 확인", "category": "hitl"},
        {
            "id": "book_proposal_generator",
            "label": "book_proposal_generator",
            "role": "[추가 노드] 출간 기획서 & 장별 집필 명세서 생성 -> ./outputs/book_proposal.md 저장",
            "category": "proposal",
        },
        {"id": "END", "label": "END", "role": "최종 산출물 생성 완료", "category": "terminal"},
    ],
    "edges": [
        {"from": "START", "to": "supervisor", "label": "질의 수신"},
        {"from": "supervisor", "to": "researcher", "label": "자료조사 필요"},
        {"from": "researcher", "to": "supervisor", "label": "조사 완료"},
        {"from": "supervisor", "to": "outline_writer", "label": "목차 작성/수정"},
        {"from": "outline_writer", "to": "reviewer", "label": "초안 검토 요청"},
        {"from": "reviewer", "to": "supervisor", "label": "검토 결과 보고"},
        {"from": "supervisor", "to": "communicator", "label": "검토 통과"},
        {"from": "communicator", "to": "outline_writer", "label": "is_approved = False (수정 요청)"},
        {"from": "communicator", "to": "book_proposal_generator", "label": "is_approved = True (최종 승인)"},
        {"from": "book_proposal_generator", "to": "END", "label": "book_proposal.md 저장 완료"},
    ],
}


def supervisor_node(state: BookOutlineState) -> Dict[str, Any]:
    """현재 상태를 스스로 판단하여 다음 실행 에이전트를 결정한다."""
    visited = list(state.get("visited_nodes", []))
    visited.append("supervisor")
    trace = list(state.get("execution_trace", []))

    if not state.get("research_notes"):
        decision = "researcher"
        reason = "사전 자료 조사가 없어 researcher 에이전트에 주제 분석을 지시합니다."
    elif not state.get("outline_md"):
        decision = "outline_writer"
        reason = "자료 조사가 완료되어 outline_writer 에이전트에 초기 목차 작성을 지시합니다."
    elif state.get("user_feedback") and not state.get("is_approved", False):
        decision = "outline_writer"
        reason = "사용자 수정 피드백이 접수되어 outline_writer 에이전트에 목차 개정을 지시합니다."
    elif not state.get("review_passed", False) and state.get("iteration_count", 0) < 2:
        decision = "outline_writer"
        reason = "reviewer 개선 의견을 반영해 outline_writer에 목차 보완을 요청합니다."
    else:
        decision = "communicator"
        reason = "목차 품질 기준이 충족되어 communicator 노드로 전달해 사용자 승인을 확인합니다."

    trace.append({"node": "supervisor", "status": "completed", "summary": f"판단 결과 -> {decision}: {reason}"})
    return {
        "next_agent": decision,
        "visited_nodes": visited,
        "execution_trace": trace,
        "last_node": "supervisor",
    }


def researcher_node(state: BookOutlineState) -> Dict[str, Any]:
    """주제에 대한 시장 동향, 독자 요구사항, 핵심 주제를 조사한다."""
    topic = state.get("topic", "")
    audience = state.get("target_audience", "")
    reqs = state.get("user_requirements", "")

    prompt = f"""
도서 주제 '{topic}'에 대해 출판 기획 관점의 핵심 리서치 노트를 한국어로 정리하세요.
- 대상 독자: {audience or '입문~실무 개발자'}
- 추가 요구사항: {reqs or '실전 프로젝트 중심 구성'}
- 포함 항목: 1) 최신 트렌드 3가지, 2) 독자의 핵심 페인포인트 3가지, 3) 반드시 다루어야 할 기술/개념 5가지
간결한 Markdown 불릿 형식으로 작성하세요.
""".strip()

    llm_notes = generate_text(prompt=prompt, temperature=0.4)
    if llm_notes:
        notes = llm_notes
        llm_mode = "gemini"
    else:
        notes = (
            f"### 리서치 요약: {topic}\n"
            f"- **최신 트렌드:** 실무 적용 중심 워크플로우, 생성형 AI 자동화 통합, 클라우드 기반 배포 표준화\n"
            f"- **독자 페인포인트:** 개념과 실무 코드의 괴리, 배포 환경 설정의 복잡성, 유지보수 가능한 아키텍처 부재\n"
            f"- **핵심 주제:** 기초 아키텍처, 에이전트 상태 설계, 협업 노드 분기 제어, 클라우드 배포, 운영 검증\n"
            f"- **반영 요구사항:** {reqs or '이론과 실습의 균형 잡힌 구성'}"
        )
        llm_mode = "structured-fallback"

    visited = list(state.get("visited_nodes", []))
    visited.append("researcher")
    trace = list(state.get("execution_trace", []))
    trace.append({"node": "researcher", "status": "completed", "summary": "시장 트렌드·독자 니즈·핵심 키워드 조사 완료", "engine": llm_mode})

    return {
        "research_notes": notes,
        "visited_nodes": visited,
        "execution_trace": trace,
        "last_node": "researcher",
        "llm_mode": llm_mode,
    }


def outline_writer_node(state: BookOutlineState) -> Dict[str, Any]:
    """리서치와 피드백을 바탕으로 도서 목차를 작성하고 ./outputs/outline.md로 저장한다."""
    topic = state.get("topic", "")
    audience = state.get("target_audience", "")
    reqs = state.get("user_requirements", "")
    research = state.get("research_notes", "")
    prev_outline = state.get("outline_md", "")
    review_fb = state.get("review_feedback", "")
    user_fb = state.get("user_feedback", "")
    iteration = int(state.get("iteration_count", 0)) + 1

    prompt = f"""
당신은 전문 기술/기획 도서 수석 집필가입니다. 아래 정보를 바탕으로 체계적인 도서 최종 목차(outline.md)를 한국어 Markdown으로 작성하세요.
반드시 5개 장(Chapter 1 ~ Chapter 5)으로 구성하고, 각 장 제목은 `## Chapter N. 장 제목` 형식, 각 장 아래에 3~4개의 구체적인 절(`- N.M 절 제목: 핵심 내용`)을 작성하세요.

[도서 주제] {topic}
[타겟 독자] {audience or '입문~실무자'}
[사용자 요구사항] {reqs or '실습 중심'}
[자료 조사 결과]
{research}
[기존 목차]
{prev_outline or '없음 (초안 작성)'}
[검토자 피드백]
{review_fb or '없음'}
[사용자 수정 요청]
{user_fb or '없음'}
""".strip()

    llm_outline = generate_text(prompt=prompt, temperature=0.45)
    if llm_outline:
        outline_md = llm_outline
        llm_mode = "gemini"
    else:
        fb_note = f"\n> 반영된 수정 요청: {user_fb}\n" if user_fb else ""
        outline_md = (
            f"# {topic} — 도서 목차 (Outline)\n"
            f"{fb_note}\n"
            f"## Chapter 1. {topic} 개요와 핵심 패러다임\n"
            f"- 1.1 왜 지금 {topic}인가: 시장 변화와 핵심 가치\n"
            f"- 1.2 전체 아키텍처 한눈에 보기\n"
            f"- 1.3 개발 환경 구축 및 첫 번째 실행 검증\n\n"
            f"## Chapter 2. 상태 설계와 협업 멀티 에이전트 아키텍처\n"
            f"- 2.1 상태 그래프(StateGraph)와 데이터 모델링\n"
            f"- 2.2 자율 판단 라우터(Supervisor)와 전문 에이전트 분업\n"
            f"- 2.3 자료 조사(Researcher) 및 초안 생성(Writer) 파이프라인\n\n"
            f"## Chapter 3. 품질 검토 루프와 사용자 승인(HITL) 워크플로우\n"
            f"- 3.1 자체 비평 에이전트(Reviewer)의 평가 기준 설계\n"
            f"- 3.2 Communicator 노드와 사용자 승인(is_approved) 분기\n"
            f"- 3.3 피드백 루프를 통한 반복 고도화 전략\n\n"
            f"## Chapter 4. 실전 확장: 출간 기획서 자동화 및 파일 산출물 생성\n"
            f"- 4.1 승인 직후 트리거되는 후속 생성 노드 설계\n"
            f"- 4.2 구조화 Markdown 리포트 및 경쟁 분석표 자동화\n"
            f"- 4.3 산출물 영속화(./outputs/) 및 API 응답 표준화\n\n"
            f"## Chapter 5. Cloud Run 백엔드 배포와 GAS 클라이언트 통합 운영\n"
            f"- 5.1 FastAPI 컨테이너화(Dockerfile)와 Google Cloud Run 배포\n"
            f"- 5.2 Google Apps Script 클라이언트 연동 및 보안 속성 관리\n"
            f"- 5.3 헬스체크 모니터링, CORS 보안 및 실전 스모크 테스트\n"
        )
        llm_mode = "structured-fallback"

    outline_path: Path = OUTPUTS_DIR / "outline.md"
    outline_path.write_text(outline_md, encoding="utf-8")

    visited = list(state.get("visited_nodes", []))
    visited.append("outline_writer")
    trace = list(state.get("execution_trace", []))
    trace.append(
        {
            "node": "outline_writer",
            "status": "completed",
            "summary": f"{iteration}차 도서 목차 작성 및 ./outputs/outline.md 저장 완료",
            "engine": llm_mode,
        }
    )

    output_files = dict(state.get("output_files", {}))
    output_files["outline"] = "./outputs/outline.md"

    return {
        "outline_md": outline_md,
        "iteration_count": iteration,
        "user_feedback": "",
        "output_files": output_files,
        "visited_nodes": visited,
        "execution_trace": trace,
        "last_node": "outline_writer",
        "llm_mode": llm_mode,
    }


def reviewer_node(state: BookOutlineState) -> Dict[str, Any]:
    """작성된 목차의 완성도·논리성·독자 적합성을 자체 검토한다."""
    outline_md = state.get("outline_md", "")
    topic = state.get("topic", "")

    prompt = f"""
아래 '{topic}' 도서 목차를 출판 편집자 관점에서 3줄 이내로 간결하게 검토하고 강점과 보완 포인트를 한국어로 요약하세요.
[목차]
{outline_md}
""".strip()

    llm_review = generate_text(prompt=prompt, temperature=0.3)
    if llm_review:
        feedback = llm_review
        llm_mode = "gemini"
    else:
        feedback = (
            "1) 입문 개념부터 실전 배포까지 난이도 상승 곡선이 자연스럽게 구성되었습니다. "
            "2) 각 장의 실습·검증 산출물이 명확하여 독자 학습 효과가 높습니다. "
            "3) 승인 조건을 충족하여 communicator 단계로 전달합니다."
        )
        llm_mode = "structured-fallback"

    visited = list(state.get("visited_nodes", []))
    visited.append("reviewer")
    trace = list(state.get("execution_trace", []))
    trace.append({"node": "reviewer", "status": "completed", "summary": "목차 논리성·완성도 검토 통과", "engine": llm_mode})

    return {
        "review_feedback": feedback,
        "review_passed": True,
        "visited_nodes": visited,
        "execution_trace": trace,
        "last_node": "reviewer",
        "llm_mode": llm_mode,
    }


def communicator_node(state: BookOutlineState) -> Dict[str, Any]:
    """최종 목차(outline.md)를 사용자에게 제시하고 승인 여부(is_approved)를 확인한다."""
    approved = bool(state.get("is_approved", False))
    visited = list(state.get("visited_nodes", []))
    if not visited or visited[-1] != "communicator":
        visited.append("communicator")
    trace = list(state.get("execution_trace", []))

    if approved:
        msg = "사용자가 최종 목차(outline.md)를 승인(is_approved = True)하여 book_proposal_generator 노드로 전환합니다."
    else:
        msg = "최종 목차(outline.md)를 사용자에게 전달했으며 승인(is_approved = True) 또는 수정 피드백을 대기 중입니다."

    trace.append({"node": "communicator", "status": "completed", "summary": msg})
    return {
        "visited_nodes": visited,
        "execution_trace": trace,
        "last_node": "communicator",
    }


def route_after_supervisor(state: BookOutlineState) -> str:
    return state.get("next_agent", "communicator")


def route_after_communicator(state: BookOutlineState) -> str:
    """연결 위치: communicator -> book_proposal_generator -> END (승인 시)."""
    if state.get("is_approved", False):
        return "book_proposal_generator"
    return END


def build_compiled_graph():
    """LangGraph가 설치되어 있으면 컴파일된 StateGraph를 반환한다."""
    if not LANGGRAPH_AVAILABLE:
        return None

    builder = StateGraph(BookOutlineState)
    builder.add_node("supervisor", supervisor_node)
    builder.add_node("researcher", researcher_node)
    builder.add_node("outline_writer", outline_writer_node)
    builder.add_node("reviewer", reviewer_node)
    builder.add_node("communicator", communicator_node)
    builder.add_node("book_proposal_generator", run_book_proposal_generator)

    builder.add_edge(START, "supervisor")
    builder.add_conditional_edges(
        "supervisor",
        route_after_supervisor,
        {
            "researcher": "researcher",
            "outline_writer": "outline_writer",
            "communicator": "communicator",
        },
    )
    builder.add_edge("researcher", "supervisor")
    builder.add_edge("outline_writer", "reviewer")
    builder.add_edge("reviewer", "supervisor")
    builder.add_conditional_edges(
        "communicator",
        route_after_communicator,
        {
            "book_proposal_generator": "book_proposal_generator",
            END: END,
        },
    )
    builder.add_edge("book_proposal_generator", END)
    return builder.compile()


COMPILED_GRAPH = build_compiled_graph()


def run_outline_workflow(initial_state: BookOutlineState) -> BookOutlineState:
    """목차 생성/수정 워크플로우를 실행한다 (communicator 승인 대기 단계까지)."""
    state: BookOutlineState = dict(initial_state)
    state.setdefault("visited_nodes", ["START"])
    state.setdefault("execution_trace", [])
    state.setdefault("output_files", {})
    state.setdefault("iteration_count", 0)
    state["is_approved"] = False

    if COMPILED_GRAPH is not None:
        return COMPILED_GRAPH.invoke(state)

    # 경량 폴백 실행기 (LangGraph 미설치 로컬 테스트 환경 호환)
    for _ in range(12):
        state.update(supervisor_node(state))
        next_agent = route_after_supervisor(state)
        if next_agent == "researcher":
            state.update(researcher_node(state))
        elif next_agent == "outline_writer":
            state.update(outline_writer_node(state))
            state.update(reviewer_node(state))
        elif next_agent == "communicator":
            state.update(communicator_node(state))
            break
    return state


def run_approval_workflow(approved_state: BookOutlineState) -> BookOutlineState:
    """
    사용자가 outline.md를 최종 승인(is_approved = True)한 직후
    communicator -> book_proposal_generator -> END 경로를 실행한다.
    """
    state: BookOutlineState = dict(approved_state)
    state["is_approved"] = True
    state["review_passed"] = True
    state.setdefault("visited_nodes", ["START", "supervisor", "researcher", "outline_writer", "reviewer"])
    state.setdefault("execution_trace", [])
    state.setdefault("output_files", {"outline": "./outputs/outline.md"})

    # 승인 직후 outline.md 최신 내용 영속화 보장
    if state.get("outline_md"):
        (OUTPUTS_DIR / "outline.md").write_text(state["outline_md"], encoding="utf-8")

    # communicator -> book_proposal_generator -> END 실행
    state.update(communicator_node(state))
    if route_after_communicator(state) == "book_proposal_generator":
        state.update(run_book_proposal_generator(state))
    return state


if __name__ == "__main__":
    print(f"LANGGRAPH_AVAILABLE={LANGGRAPH_AVAILABLE}, NODES={[n['id'] for n in GRAPH_SPEC['nodes']]}")
