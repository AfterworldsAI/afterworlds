"""#231 M2: an adjudication answer the provider stopped at its output limit
is refused before anything it names is applied.

Both real adapters run with their SDK client replaced by a local stub that
returns the installed SDK's own response types (anthropic ``Message``,
openai ``ChatCompletion``); nothing leaves the process. The answer is a
valid-looking prefix: one of the two rolls the GameMaster meant, which
schema validation alone would accept. The same answer that finished
normally still resolves, so only the stop signal decides.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import anthropic
import openai
import pytest
from anthropic.types import Message, ToolUseBlock, Usage
from openai.types.chat import ChatCompletion, ChatCompletionMessage
from openai.types.chat.chat_completion import Choice
from openai.types.chat.chat_completion_message_function_tool_call import (
    ChatCompletionMessageFunctionToolCall,
    Function,
)
from openai.types.completion_usage import CompletionUsage

from afterworlds.entitlement.enums import PipelinePassId
from afterworlds.models.enums import DiceHandling, RollVisibility
from afterworlds.pipeline._stable_prefix_renderer import RenderedBlock
from afterworlds.pipeline.provider._errors import ProviderCallError
from afterworlds.pipeline.provider._models import ProviderCallRequest
from afterworlds.pipeline.provider.adapters._anthropic import AnthropicDirectAdapter
from afterworlds.pipeline.provider.adapters._openrouter import OpenRouterAdapter
from afterworlds.pipeline.rpg.caller import PRODUCE_ADJUDICATION_PROPOSALS_TOOL_NAME
from afterworlds.pipeline.rpg.config import ADJUDICATION_MAX_TOKENS
from afterworlds.pipeline.rpg.models import AdjudicationPassError
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _make_assembled,
    _make_dice_mock,
    _make_service,
    _make_session,
    _make_sheet,
    _proposal_dict,
)

#: The first of the two rolls meant: a complete, schema-valid prefix.
PREFIX = {"rolls": [_proposal_dict("Climb", RollVisibility.SHOWN)]}


def _anthropic(monkeypatch: pytest.MonkeyPatch, stop: str, sent: list) -> Any:  # type: ignore[type-arg]
    message = Message(
        id="msg_fixture",
        content=[
            ToolUseBlock(
                type="tool_use",
                id="toolu_fixture",
                name=PRODUCE_ADJUDICATION_PROPOSALS_TOOL_NAME,
                input=PREFIX,
            )
        ],
        model="claude-haiku-4-5-20251001",
        role="assistant",
        stop_reason=stop,  # type: ignore[arg-type]
        type="message",
        usage=Usage(input_tokens=900, output_tokens=ADJUDICATION_MAX_TOKENS),
    )

    def create(**kwargs: Any) -> Message:
        sent.append(kwargs)
        return message

    monkeypatch.setattr(
        anthropic,
        "Anthropic",
        lambda **_: SimpleNamespace(messages=SimpleNamespace(create=create)),
    )
    return AnthropicDirectAdapter("sk-fixture")


def _openrouter(
    monkeypatch: pytest.MonkeyPatch,
    finish: str,
    sent: list,  # type: ignore[type-arg]
    arguments: str = json.dumps(PREFIX),
) -> Any:
    completion = ChatCompletion(
        id="gen-fixture",
        created=0,
        model="anthropic/claude-haiku-4-5",
        object="chat.completion",
        choices=[
            Choice(
                index=0,
                finish_reason=finish,  # type: ignore[arg-type]
                message=ChatCompletionMessage(
                    role="assistant",
                    content=None,
                    tool_calls=[
                        ChatCompletionMessageFunctionToolCall(
                            id="call_fixture",
                            type="function",
                            function=Function(
                                name=PRODUCE_ADJUDICATION_PROPOSALS_TOOL_NAME,
                                arguments=arguments,
                            ),
                        )
                    ],
                ),
            )
        ],
        usage=CompletionUsage(
            prompt_tokens=900,
            completion_tokens=ADJUDICATION_MAX_TOKENS,
            total_tokens=900 + ADJUDICATION_MAX_TOKENS,
        ),
    )

    def client(**options: Any) -> Any:
        sent.append({"client": options})

        def create(**kwargs: Any) -> ChatCompletion:
            sent.append(kwargs)
            return completion

        return SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create))
        )

    monkeypatch.setattr(openai, "OpenAI", client)
    return OpenRouterAdapter("anthropic/claude-haiku-4-5", "sk-or-fixture")


def _request() -> ProviderCallRequest:
    return ProviderCallRequest(
        pass_id=PipelinePassId.RPG_ADJUDICATION,
        rendered_blocks=[RenderedBlock(text="Adjudicate.")],
        max_output_tokens=ADJUDICATION_MAX_TOKENS,
    )


def _adjudicate(adapter: Any, dice: MagicMock) -> Any:
    return _make_service().adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        _make_sheet(),
        dice,
        provider=adapter,
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )


CASES = [
    ("anthropic", "max_tokens", True),
    ("anthropic", "model_context_window_exceeded", True),
    ("anthropic", "tool_use", False),
    ("anthropic", "end_turn", False),
    ("openrouter", "length", True),
    ("openrouter", "tool_calls", False),
    ("openrouter", "stop", False),
]


@pytest.mark.parametrize(("provider", "stop", "cut"), CASES)
def test_the_adapter_reports_a_cut_off_answer_and_the_pass_refuses_it(
    monkeypatch: pytest.MonkeyPatch, provider: str, stop: str, cut: bool
) -> None:
    sent: list[dict[str, Any]] = []
    build = _anthropic if provider == "anthropic" else _openrouter
    adapter = build(monkeypatch, stop, sent)
    dice = _make_dice_mock()
    if cut:
        with pytest.raises(AdjudicationPassError, match="cut off at the output limit"):
            _adjudicate(adapter, dice)
        dice.roll.assert_not_called()  # nothing the prefix names was applied
    else:
        result = _adjudicate(adapter, dice)
        assert [r.dc for r in result.proposals] == [15]
        assert result.output_token_count == ADJUDICATION_MAX_TOKENS  # as reported
    calls = [k for k in sent if "client" not in k]
    # One call at the raised cap; no retry and no streaming were added.
    assert len(calls) == 1 and calls[0]["max_tokens"] == ADJUDICATION_MAX_TOKENS == 4096
    if provider == "anthropic":
        assert calls[0]["stream"] is False
    else:
        assert sent[0]["client"]["max_retries"] == 0


@pytest.mark.parametrize("provider", ["anthropic", "openrouter"])
def test_the_flag_is_on_the_result_itself(
    monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    """Any pass reads it from ``ProviderCallResult``; the adapters still return
    the content (a pass that can use a prefix is not refused by the adapter)."""
    stop = "max_tokens" if provider == "anthropic" else "length"
    build = _anthropic if provider == "anthropic" else _openrouter
    result = build(monkeypatch, stop, []).call(_request())
    assert result.truncated is True
    assert result.content_parts[0].tool_input == PREFIX  # type: ignore[union-attr]


def test_cut_off_openrouter_arguments_that_do_not_parse_name_the_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The usual cut: the arguments end mid-JSON. Still the shared operational
    ``ProviderCallError`` (never fallback-eligible), now saying why."""
    sent: list[dict[str, Any]] = []
    cut = json.dumps(PREFIX)[:-20]
    dice = _make_dice_mock()
    adapter = _openrouter(monkeypatch, "length", sent, arguments=cut)
    with pytest.raises(AdjudicationPassError, match="cut off at the output limit"):
        _adjudicate(adapter, dice)
    dice.roll.assert_not_called()
    with pytest.raises(ProviderCallError, match="cut off at the output limit"):
        _openrouter(monkeypatch, "length", [], arguments=cut).call(_request())
