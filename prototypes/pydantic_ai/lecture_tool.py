"""Compare one typed lecture tool with Jarvis's validator using a fake model."""

import asyncio
import json
import os
from typing import Annotated

from pydantic import Field
from pydantic_ai import Agent, models
from pydantic_ai.messages import ModelResponse, RetryPromptPart, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel

from core import tool_args


async def main():
    os.environ["PYDANTIC_AI_NO_BANNER"] = "1"
    os.environ["PYDANTIC_AI_NO_VERSION_CHECK"] = "1"
    models.ALLOW_MODEL_REQUESTS = False
    captured = {}
    executions = []

    def fake_model(messages, info):
        captured.update(info.function_tools[0].parameters_json_schema)
        parts = messages[-1].parts
        retry = next((part for part in parts if isinstance(part, RetryPromptPart)), None)
        returned = next((part for part in parts if isinstance(part, ToolReturnPart)
                         and part.outcome == "success"), None)
        if returned:
            assert returned.model_response_str() == "Synthetic Hydrology lecture 6, slide 2."
            return ModelResponse(parts=[TextPart("Read the synthetic slide.")])
        value = 6 if retry or any(isinstance(part, ToolReturnPart) and part.outcome == "retried"
                                  for part in parts) else 0
        return ModelResponse(parts=[ToolCallPart("explain_lecture", {"course": "Hydrology", "lecture": value})])

    tutor = Agent(FunctionModel(fake_model), retries=1)

    @tutor.tool_plain
    def explain_lecture(course: str, lecture: Annotated[int, Field(strict=True, ge=1, le=999)],
                        question: str = "") -> str:
        """Read a synthetic lecture in the selected course."""

        executions.append((course, lecture, question))
        return f"Synthetic {course} lecture {lecture}, slide 2."

    result = await tutor.run("Read the fixture lecture.")
    assert result.output == "Read the synthetic slide."
    assert executions == [("Hydrology", 6, "")]
    assert set(captured["required"]) == {"course", "lecture"}
    bounds = captured["properties"]["lecture"]
    assert (bounds["minimum"], bounds["maximum"]) == (1, 999)
    legacy = tool_args.validate("explain_lecture", {"course": "Hydrology", "lecture": "6"})
    assert legacy["lecture"] == 6
    print(json.dumps(captured, ensure_ascii=False, indent=2))
    print("The fake model retried an invalid lecture number. The current validator accepts numeric strings.")


if __name__ == "__main__":
    asyncio.run(main())
