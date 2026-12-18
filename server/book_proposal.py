"""book_proposal_generator 노드: 출간 기획서 및 저자용 장별 집필 명세서 생성 모듈."""

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from config import OUTPUTS_DIR
from llm_client import extract_json_object, generate_text


def _extract_chapters_from_outline(outline_md: str) -> List[Dict[str, str]]:
    """outline.md 텍스트에서 장(Chapter) 제목과 하위 절 목록을 추출한다."""
    chapters: List[Dict[str, str]] = []
    current_chapter: Dict[str, Any] = {}

    for raw_line in outline_md.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        chapter_match = re.match(r"^#{2,3}\s+(?:Chapter\s*\d+|제?\s*\d+\s*장|\d+\.)\s*[:.\-]?\s*(.+)$", line, re.IGNORECASE)
        if chapter_match:
            if current_chapter:
                chapters.append(current_chapter)
            current_chapter = {
                "heading": re.sub(r"^#{2,3}\s+", "", line).strip(),
                "title": chapter_match.group(1).strip(),
                "sections": [],
            }
            continue
        if current_chapter and re.match(r"^[-*]\s+.+", line):
            current_chapter["sections"].append(re.sub(r"^[-*]\s+", "", line).strip())

    if current_chapter:
        chapters.append(current_chapter)

    if not chapters:
        chapters = [
            {"heading": "Chapter 1. 핵심 개념과 환경 구성", "title": "핵심 개념과 환경 구성", "sections": ["개요", "개발환경 구축"]},
            {"heading": "Chapter 2. 아키텍처 설계 및 핵심 구현", "title": "아키텍처 설계 및 핵심 구현", "sections": ["모듈 설계", "핵심 로직 구현"]},
            {"heading": "Chapter 3. 실전 통합 및 클라우드 배포", "title": "실전 통합 및 클라우드 배포", "sections": ["API 연동", "Cloud Run 배포"]},
            {"heading": "Chapter 4. 운영 검증 및 고도화 전략", "title": "운영 검증 및 고도화 전략", "sections": ["모니터링", "확장 가이드"]},
        ]
    return chapters


def _build_fallback_proposal_data(topic: str, target_audience: str, outline_md: str) -> Dict[str, Any]:
    """Gemini 미설정 환경에서도 완전한 출간 기획서 구조를 보장하는 폴백 생성기."""
    chapters = _extract_chapters_from_outline(outline_md)
    audience_label = target_audience.strip() or "실무 개발자, 대학원생, AI 서비스 기획 및 구현을 준비하는 입문~중급 독자"

    chapter_guides: List[Dict[str, Any]] = []
    total_pages = 0
    for idx, ch in enumerate(chapters, start=1):
        est_pages = 28 + (idx % 3) * 6
        total_pages += est_pages
        section_preview = ", ".join(ch["sections"][:3]) if ch["sections"] else ch["title"]
        chapter_guides.append(
            {
                "chapter": ch["heading"],
                "estimated_pages": est_pages,
                "core_message": f"{ch['title']}의 핵심 원리를 실무 아키텍처 관점에서 이해하고 재현 가능한 결과물로 완성한다.",
                "diagrams_and_code": [
                    f"[도표 {idx}-1] {ch['title']} 처리 흐름 및 컴포넌트 아키텍처 다이어그램",
                    f"[코드 {idx}-1] {section_preview} 핵심 구현 예제 및 실행 검증 스크립트",
                ],
                "writing_cautions": (
                    f"이론 설명에 치우치지 않도록 {ch['title']} 단계별 실행 결과와 자주 발생하는 오류 해결 팁(Troubleshooting)을 함께 제시한다."
                ),
            }
        )

    return {
        "working_title": f"실전 {topic} 마스터 가이드",
        "subtitle": "스스로 판단하는 멀티 에이전트 설계부터 클라우드 프로덕션 배포까지",
        "planning_intent": (
            f"최근 '{topic}' 분야의 기술 변화 속도가 빨라지며 개념서와 실무 구축서 사이의 간극이 커지고 있습니다. "
            "본 도서는 단순 예제 나열이 아니라, 실제 운영 가능한 아키텍처 설계·협업 에이전트 워크플로우·검증 및 배포 과정을 "
            "단계별 실습으로 통합하여 독자가 스스로 시스템을 완성할 수 있도록 기획되었습니다."
        ),
        "target_audience": {
            "primary": audience_label,
            "secondary": "기술 리드, 프로덕트 매니저, 캡스톤 및 포트폴리오 프로젝트를 준비하는 전공생",
            "prerequisites": "기초 프로그래밍 이해 및 웹 API 기본 개념",
            "reader_benefits": [
                f"{topic} 핵심 구조를 도식과 코드로 명확히 이해",
                "현업 수준의 프로젝트 디렉터리 구조 및 테스트·배포 파이프라인 습득",
                "실제 서비스에 즉시 응용 가능한 확장 템플릿 확보",
            ],
        },
        "competing_books": [
            {
                "title": f"{topic} 입문 바이블",
                "author_publisher": "국내 IT 전문 출판사 A",
                "strengths": "기초 문법과 이론 설명이 친절하고 입문자 진입 장벽이 낮음",
                "limitations": "단편 예제 위주로 실전 멀티 에이전트 통합 및 배포 사례 부족",
                "differentiation": "승인 워크플로우·클라우드 배포·클라이언트 연동까지 End-to-End 구현 제공",
            },
            {
                "title": f"실무자가 알려주는 {topic} 패턴",
                "author_publisher": "글로벌 기술 출판사 B",
                "strengths": "현업 사례와 아키텍처 패턴 분석이 깊이 있음",
                "limitations": "최신 프레임워크 반영이 느리고 한국어 실습 환경 가이드가 미흡함",
                "differentiation": "최신 스택 기반의 한국어 실습 코드, 트러블슈팅 체크리스트 및 장별 집필 규격 제공",
            },
            {
                "title": f"한 권으로 끝내는 {topic} 프로젝트",
                "author_publisher": "국내 기술 출판사 C",
                "strengths": "미니 프로젝트 개수가 많아 빠르게 훑어보기 좋음",
                "limitations": "각 장의 유기적 연결이 약하고 운영 검증·보안 설정이 생략됨",
                "differentiation": "하나의 일관된 실전 시스템을 설계·검증·운영 단계까지 완성도 높게 구축",
            },
        ],
        "chapter_guides": chapter_guides,
        "total_estimated_pages": total_pages,
    }


def _render_book_proposal_markdown(topic: str, proposal: Dict[str, Any], generated_mode: str) -> str:
    """구조화된 출간 기획서 데이터를 출판사 투고용 + 저자용 Markdown 문서로 렌더링한다."""
    now_iso = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    ta = proposal.get("target_audience", {})
    benefits = ta.get("reader_benefits", [])
    competing = proposal.get("competing_books", [])
    guides = proposal.get("chapter_guides", [])
    total_pages = proposal.get("total_estimated_pages") or sum(int(g.get("estimated_pages", 0)) for g in guides)

    lines: List[str] = [
        f"# 출간 기획서 및 저자용 집필 가이드 (Book Proposal)",
        "",
        f"> 생성 시각: {now_iso} | 생성 엔진: `{generated_mode}` | 주제: `{topic}`",
        "",
        "---",
        "",
        "## Part 1. 출판사 투고용 출간 기획서 (Book Proposal)",
        "",
        "### 1. 가제 / 부제",
        f"- **가제(Working Title):** {proposal.get('working_title', '')}",
        f"- **부제(Subtitle):** {proposal.get('subtitle', '')}",
        "",
        "### 2. 기획 의도",
        proposal.get("planning_intent", ""),
        "",
        "### 3. 타겟 독자 분석",
        f"- **핵심 타겟 독자:** {ta.get('primary', '')}",
        f"- **확장 타겟 독자:** {ta.get('secondary', '')}",
        f"- **권장 선수 지식:** {ta.get('prerequisites', '')}",
        "- **독자가 얻게 될 핵심 가치:**",
    ]
    for item in benefits:
        lines.append(f"  - {item}")

    lines.extend(
        [
            "",
            "### 4. 경쟁 도서 비교표",
            "",
            "| 경쟁 도서명 | 저자 / 출판사 | 주요 강점 | 한계점 | 본 도서의 차별화 우위 |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ]
    )
    for book in competing:
        lines.append(
            f"| {book.get('title', '')} | {book.get('author_publisher', '')} | "
            f"{book.get('strengths', '')} | {book.get('limitations', '')} | {book.get('differentiation', '')} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            f"## Part 2. 저자용 장(Chapter)별 집필 명세서 (총 예상 분량: 약 {total_pages}쪽)",
            "",
            "| 장(Chapter) | 예상 페이지 수 | 핵심 메시지 | 필요한 도표 / 코드 예제 | 집필 주의사항 |",
            "| :--- | :---: | :--- | :--- | :--- |",
        ]
    )

    for guide in guides:
        dc_raw = guide.get("diagrams_and_code", [])
        dc_text = "<br>".join(dc_raw) if isinstance(dc_raw, list) else str(dc_raw)
        lines.append(
            f"| {guide.get('chapter', '')} | {guide.get('estimated_pages', 0)}쪽 | "
            f"{guide.get('core_message', '')} | {dc_text} | {guide.get('writing_cautions', '')} |"
        )

    lines.append("")
    lines.append("### 장별 상세 집필 가이드")
    lines.append("")
    for guide in guides:
        lines.append(f"#### {guide.get('chapter', '')} (예상 {guide.get('estimated_pages', 0)}쪽)")
        lines.append(f"- **핵심 메시지:** {guide.get('core_message', '')}")
        lines.append("- **필요한 도표 / 코드 예제:**")
        dc_items = guide.get("diagrams_and_code", [])
        if isinstance(dc_items, list):
            for item in dc_items:
                lines.append(f"  - {item}")
        else:
            lines.append(f"  - {dc_items}")
        lines.append(f"- **집필 주의사항:** {guide.get('writing_cautions', '')}")
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def run_book_proposal_generator(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    [추가 노드] book_proposal_generator
    사용자가 최종 목차(outline.md)를 승인(is_approved = True)한 직후 실행되어
    출판사 투고용 출간 기획서와 저자용 장별 집필 명세서를 생성하고 ./outputs/book_proposal.md로 저장한다.
    """
    if not state.get("is_approved", False):
        return {
            "book_proposal_status": "skipped_not_approved",
            "last_node": "book_proposal_generator",
        }

    topic = state.get("topic", "도서 기획 프로젝트")
    target_audience = state.get("target_audience", "")
    outline_md = state.get("outline_md", "")

    prompt = f"""
당신은 대한민국 최고 IT/전문 출판사의 수석 편집자이자 베스트셀러 테크니컬 디렉터입니다.
사용자가 최종 승인한 아래 도서 목차(outline.md)를 기반으로
1) 출판사 투고용 '출간 기획서(Book Proposal)'
2) 저자용 '장(Chapter)별 집필 명세서'
를 반드시 아래 JSON 스키마로만 응답하세요. 모든 내용은 한국어로 구체적이고 전문적으로 작성하세요.

[도서 주제]
{topic}

[요청 타겟 독자]
{target_audience or '미지정 (주제에 맞춰 구체적으로 추론)'}

[최종 승인 목차 (outline.md)]
{outline_md}

[출력 JSON 스키마]
{{
  "working_title": "가제",
  "subtitle": "부제",
  "planning_intent": "출간 배경과 시장 기회, 차별화 포인트를 담은 기획 의도 (3~5문장)",
  "target_audience": {{
    "primary": "핵심 타겟 독자층",
    "secondary": "확장 타겟 독자층",
    "prerequisites": "권장 선수 지식",
    "reader_benefits": ["독자가 얻을 가치 1", "독자가 얻을 가치 2", "독자가 얻을 가치 3"]
  }},
  "competing_books": [
    {{
      "title": "경쟁 도서명 1",
      "author_publisher": "저자/출판사",
      "strengths": "강점",
      "limitations": "한계점",
      "differentiation": "본 도서의 차별화 우위"
    }}
  ],
  "chapter_guides": [
    {{
      "chapter": "Chapter 1. 장 제목",
      "estimated_pages": 32,
      "core_message": "해당 장의 핵심 메시지",
      "diagrams_and_code": ["[도표] ...", "[코드] ..."],
      "writing_cautions": "집필 시 주의사항"
    }}
  ],
  "total_estimated_pages": 240
}}
""".strip()

    raw_llm = generate_text(
        prompt=prompt,
        system_instruction="반드시 유효한 JSON 객체만 출력하고, 누락된 필드 없이 모든 장을 포함하세요.",
        temperature=0.35,
    )
    parsed = extract_json_object(raw_llm or "")

    if parsed and parsed.get("working_title") and parsed.get("chapter_guides"):
        proposal_data = parsed
        generated_mode = "gemini"
    else:
        proposal_data = _build_fallback_proposal_data(topic, target_audience, outline_md)
        generated_mode = "structured-fallback"

    proposal_md = _render_book_proposal_markdown(topic, proposal_data, generated_mode)

    output_path: Path = OUTPUTS_DIR / "book_proposal.md"
    output_path.write_text(proposal_md, encoding="utf-8")

    visited = list(state.get("visited_nodes", []))
    visited.append("book_proposal_generator")
    visited.append("END")

    trace = list(state.get("execution_trace", []))
    trace.append(
        {
            "node": "book_proposal_generator",
            "status": "completed",
            "summary": (
                f"출간 기획서('{proposal_data.get('working_title')}') 및 "
                f"{len(proposal_data.get('chapter_guides', []))}개 장별 집필 명세서 생성 완료 -> ./outputs/book_proposal.md 저장"
            ),
            "engine": generated_mode,
        }
    )

    output_files = dict(state.get("output_files", {}))
    output_files["book_proposal"] = "./outputs/book_proposal.md"

    return {
        "book_proposal_data": proposal_data,
        "book_proposal_md": proposal_md,
        "book_proposal_status": "generated",
        "output_files": output_files,
        "visited_nodes": visited,
        "execution_trace": trace,
        "last_node": "END",
        "llm_mode": generated_mode,
    }


if __name__ == "__main__":
    sample_state = {
        "topic": "테스트 도서",
        "is_approved": False,
        "outline_md": "",
    }
    print(run_book_proposal_generator(sample_state))
