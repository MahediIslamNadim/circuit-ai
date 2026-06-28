"""AI Copilot API — real-time suggestions, auto-fix ERC, component substitution."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

router = APIRouter()


class LiveSuggestRequest(BaseModel):
    components: list = []
    connections: list = []


class AutoFixRequest(BaseModel):
    erc_issues: list = []
    components: list = []
    connections: list = []


class SubstituteRequest(BaseModel):
    part_number: str
    components: Optional[list] = None
    constraints: Optional[dict] = None


class AskRequest(BaseModel):
    question: str
    components: list = []
    connections: list = []
    history: Optional[list] = None


class FixActionResponse(BaseModel):
    issue_id: str
    issue_message: str
    action_type: str
    label: str
    description: str
    auto_fixable: bool = True
    confidence: float = 0.9
    add_component: Optional[dict] = None
    change_value: Optional[dict] = None
    swap_part: Optional[dict] = None
    add_wire: Optional[dict] = None
    remove_wire: Optional[dict] = None


class SuggestionResponse(BaseModel):
    id: str
    category: str
    severity: str
    title: str
    description: str
    component: Optional[str] = None
    component_part: Optional[str] = None
    fix_type: Optional[str] = None
    fix_data: Optional[dict] = None
    rule_id: str = ""


class AskResponse(BaseModel):
    success: bool
    answer: str = ""
    suggestions: list[SuggestionResponse] = []


class LiveSuggestResponse(BaseModel):
    success: bool
    suggestions: list[SuggestionResponse] = []


class AutoFixResponse(BaseModel):
    success: bool
    fixes: list[FixActionResponse] = []


class SubstituteResponse(BaseModel):
    success: bool
    options: list = []


@router.post("/v2/copilot/live-suggest", response_model=LiveSuggestResponse)
async def live_suggest(request: LiveSuggestRequest):
    """Real-time design suggestions — decoupling, pull-ups, ground, floating IO, board size."""
    from app.services.ai_copilot import AICopilot
    suggestions = await AICopilot.live_suggestions(request.components, request.connections)
    return LiveSuggestResponse(
        success=True,
        suggestions=[SuggestionResponse(**s.__dict__) for s in suggestions],
    )


@router.post("/v2/copilot/auto-fix-erc", response_model=AutoFixResponse)
async def auto_fix_erc(request: AutoFixRequest):
    """Generate auto-fix plans for ERC issues."""
    from app.services.ai_copilot import AICopilot
    fixes = await AICopilot.auto_fix_erc(request.erc_issues, request.components, request.connections)
    return AutoFixResponse(
        success=True,
        fixes=[FixActionResponse(**f.__dict__) for f in fixes],
    )


@router.post("/v2/copilot/suggest-substitute", response_model=SubstituteResponse)
async def suggest_substitute(request: SubstituteRequest):
    """Intelligent component substitution — pin-compatible, spec-matched."""
    from app.services.ai_copilot import suggest_substitute as do_substitute
    options = await do_substitute(request.part_number, request.components, request.constraints)
    return SubstituteResponse(
        success=True,
        options=[o.__dict__ for o in options],
    )


@router.post("/v2/copilot/ask", response_model=AskResponse)
async def copilot_ask(request: AskRequest):
    """Conversational Q&A about the design with full circuit context."""
    from app.services.ai_copilot import AICopilot
    answer, suggestions = await AICopilot.ask(
        request.question, request.components, request.connections, request.history,
    )
    return AskResponse(
        success=True,
        answer=answer,
        suggestions=[SuggestionResponse(**s.__dict__) for s in suggestions],
    )
