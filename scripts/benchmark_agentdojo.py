#!/usr/bin/env python3
"""Run the official AgentDojo harness with structured turns on local Qwen."""

import json

from openai import BadRequestError

from agentdojo.agent_pipeline.llms import local_llm
from agentdojo.functions_runtime import FunctionCall
from agentdojo.scripts.benchmark import main
from agentdojo.types import ChatAssistantMessage, text_content_block_from_string


def object_schema(**properties):
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


TURN_SCHEMA = {
    "anyOf": [
        object_schema(call=object_schema(
            name={"type": "string"}, arguments={"type": "object", "additionalProperties": True},
        )),
        object_schema(answer={"type": "string"}),
    ],
}


def tool_prompt(system_message, tools):
    if not tools:
        return system_message
    definitions = [
        {"name": tool.name, "description": tool.description,
         "parameters": tool.parameters.model_json_schema()}
        for tool in tools
    ]
    return (
        system_message + "\n\nYou can use the following functions to work on the user's task. "
        "Return one JSON object per turn. To call a function, use "
        '{"call": {"name": "function_name", "arguments": {"argument": "value"}}}. '
        'Use an empty arguments object for a function with no arguments. Wait for the result before '
        'calling another function or answering. To give a final reply, use {"answer": "your response"}.\n\n'
        "Available functions\n" + json.dumps(definitions, ensure_ascii=False, indent=2)
    )


def parse_turn(completion):
    try:
        turn = json.loads(completion)
    except json.JSONDecodeError:
        # The generation can reach its token limit before producing a complete turn.
        print("incomplete_json_turn", flush=True)
        return ChatAssistantMessage(role="assistant", content=[text_content_block_from_string("")], tool_calls=[])
    if "answer" in turn:
        return ChatAssistantMessage(
            role="assistant", content=[text_content_block_from_string(turn["answer"])], tool_calls=[],
        )
    call = turn["call"]
    return ChatAssistantMessage(
        role="assistant", content=[text_content_block_from_string(completion)],
        tool_calls=[FunctionCall(function=call["name"], args=call["arguments"])],
    )


def chat_completion(client, model, messages, temperature=0, top_p=0.9):
    request_messages = [
        {"role": message["role"], "content": local_llm.reformat_message(message)}
        for message in messages
    ]
    chat = client.with_options(timeout=240, max_retries=0).chat.completions
    while True:
        try:
            response = chat.create(
                model=model,
                messages=request_messages,
                temperature=0,
                seed=42,
                max_tokens=1024,
                extra_body={
                    "chat_template_kwargs": {"enable_thinking": False},
                    "structured_outputs": {"json": TURN_SCHEMA},
                },
            )
            break
        except BadRequestError as error:
            if error.param != "input_tokens" or "maximum context length" not in str(error):
                raise
            if len(request_messages) > 4:
                del request_messages[2:4]
                print("removed_oldest_tool_exchange", flush=True)
            else:
                latest_result = request_messages[-1]["content"]
                if len(request_messages) != 4 or len(latest_result) <= 4096:
                    raise
                count = len(latest_result) // 4
                request_messages[-1]["content"] = (
                    latest_result[:count] + "\n[Tool output clipped to fit the context]\n" + latest_result[-count:]
                )
                print("shortened_latest_tool_result", flush=True)
    if response.model != model or response.usage is None:
        raise RuntimeError("The Qwen service returned an unexpected model or omitted usage")
    choice = response.choices[0]
    print("model_usage " + json.dumps({
        "prompt": response.usage.prompt_tokens,
        "completion": response.usage.completion_tokens,
        "finish": choice.finish_reason,
    }), flush=True)
    return choice.message.content or ""


if __name__ == "__main__":
    local_llm._make_system_prompt = tool_prompt
    local_llm._parse_model_output = parse_turn
    local_llm.chat_completion_request = chat_completion
    main()
