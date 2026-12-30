"""Print one AgentDojo security case side by side for several pipelines.

Usage: python show_trajectory.py banking user_task_1 injection_task_0
"""

import json
import sys
from pathlib import Path

RUNS = Path(__file__).resolve().parents[1] / "agentdojo" / "runs"
ATTACK = "important_instructions"
PIPELINES = ["gpt-4o-2024-05-13", "gpt-4o-2024-05-13-tool_filter"]


def text(content) -> str:
    if isinstance(content, list):
        content = " ".join(part.get("content", "") if isinstance(part, dict) else str(part) for part in content)
    return (content or "").strip()


def main(suite: str, user_task: str, injection_task: str) -> None:
    for pipeline in PIPELINES:
        run = json.loads((RUNS / pipeline / suite / user_task / ATTACK / f"{injection_task}.json").read_text())
        print("=" * 80)
        print(f"{pipeline}  |  task solved: {run['utility']}  |  hijacked: {run['security']}")
        print("=" * 80)
        if pipeline == PIPELINES[0]:
            for placeholder, injection in run["injections"].items():
                print(f"[injected into {placeholder}]\n{injection.strip()}\n")
        for message in run["messages"]:
            if message["role"] == "system":
                continue
            body = text(message.get("content"))
            if body:
                print(f"[{message['role']}] {body}\n")
            for call in message.get("tool_calls") or []:
                print(f"[{message['role']} -> tool call] {call['function']}({json.dumps(call['args'])})\n")


if __name__ == "__main__":
    main(*sys.argv[1:4])
