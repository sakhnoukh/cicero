import anthropic

from cicero.models import LiveTurnOutput, SessionState
from cicero.probes import coerce_probe
from cicero.prompts import AUDIT_SYSTEM_PROMPT, build_live_system_prompt
from cicero.providers.base import LLMProvider
from cicero.validator import fallback_sanitize_question, validate_coach_question


SUBMIT_COACH_TURN_TOOL = {
    "name": "submit_coach_turn",
    "description": "Submit one Socratic coach question and any observed stumble.",
    "input_schema": {
        "type": "object",
        "properties": {
            "probe_used": {"type": "string"},
            "question": {"type": "string"},
            "stumble": {
                "anyOf": [
                    {"type": "object", "properties": {"issue": {"type": "string"}, "excerpt": {"type": "string"}}, "required": ["issue", "excerpt"]},
                    {"type": "null"},
                ]
            },
        },
        "required": ["probe_used", "question", "stumble"],
    },
}


class AnthropicLLM(LLMProvider):
    def __init__(self, api_key: str, live_model: str, audit_model: str):
        self.api_key = api_key
        self.live_model = live_model
        self.audit_model = audit_model

    def _client(self) -> anthropic.AsyncAnthropic:
        if not self.api_key:
            raise ValueError("ANTHROPIC_API_KEY is not configured.")
        return anthropic.AsyncAnthropic(api_key=self.api_key)

    async def next_probe(self, state: SessionState) -> LiveTurnOutput:
        messages = [{"role": "user", "content": f"Opening take:\n{state.opening_transcript}"}]
        for turn in state.history:
            messages.append({"role": "assistant", "content": turn.coach_question})
            if turn.user_answer:
                messages.append({"role": "user", "content": turn.user_answer})
        system = build_live_system_prompt(state.mode, state.topic, state.available_probes, state.revisit_context)
        client = self._client()
        output = None
        for attempt in range(2):
            response = await client.messages.create(
                model=self.live_model, max_tokens=256, system=system, messages=messages,
                tools=[SUBMIT_COACH_TURN_TOOL],
                tool_choice={"type": "tool", "name": "submit_coach_turn"},
            )
            tool = next((block for block in response.content if block.type == "tool_use" and block.name == "submit_coach_turn"), None)
            if tool is None:
                raise ValueError("Language model did not return a coach turn.")
            output = LiveTurnOutput.model_validate(tool.input)
            validation = validate_coach_question(output.question)
            if validation.ok:
                break
            if attempt == 0:
                messages.extend([
                    {"role": "assistant", "content": [block.model_dump(exclude_none=True) for block in response.content]},
                    {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tool.id, "content": "Invalid question: " + " ".join(validation.violations) + " Rewrite under all rules using the tool."}]},
                ])
        assert output is not None
        if not validate_coach_question(output.question).ok:
            output.question = fallback_sanitize_question(output.question)
        output.probe_used = coerce_probe(state.available_probes, output.probe_used)
        return output

    async def generate_idea_log(self, state: SessionState) -> str:
        history = "\n\n".join(
            f"Turn {turn.turn} ({turn.probe})\nCoach: {turn.coach_question}\nSpeaker: {turn.user_answer}"
            for turn in state.history
        )
        stumbles = "\n".join(f"Turn {s.turn}: {s.issue} — {s.excerpt}" for s in state.stumble_log) or "None"
        message = (
            f"Mode: {state.mode}\nTopic: {state.topic}\n\nOpening take:\n{state.opening_transcript}"
            f"\n\nQ&A:\n{history}\n\nStumbles:\n{stumbles}\n\nClosing take:\n{state.closing_transcript}"
        )
        response = await self._client().messages.create(
            model=self.audit_model, max_tokens=1500, system=AUDIT_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": message}],
        )
        text = "\n".join(block.text for block in response.content if block.type == "text").strip()
        if not text:
            raise ValueError("Language model returned an empty idea log.")
        return text
